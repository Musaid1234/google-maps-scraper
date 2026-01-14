"""
Google Maps Scraper - COMPLETE WORKING VERSION
XHR interception + DOM fallback
"""

import asyncio
import csv
import json
import logging
import re
import time
import sys
from datetime import datetime
from typing import List, Dict, Optional
from urllib.parse import quote_plus

from playwright.async_api import async_playwright, Browser, Page, TimeoutError as PlaywrightTimeoutError

# Fix Windows encoding
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('scraper.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class GoogleMapsScraper:
    """Google Maps scraper with XHR interception and DOM fallback."""
    
    def __init__(self, headless: bool = True, timeout: int = 60000, search_term: str = ''):
        self.headless = headless
        self.timeout = timeout
        self.browser: Optional[Browser] = None
        self.page: Optional[Page] = None
        self.search_term = search_term
        self.place_data = []
        
    async def __aenter__(self):
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=self.headless,
            args=[
                '--disable-blink-features=AutomationControlled',
                '--disable-dev-shm-usage',
                '--no-sandbox'
            ]
        )

        context = await self.browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        )

        # Block only images/fonts for speed
        await context.route(
            "**/*",
            lambda route: route.abort()
            if route.request.resource_type in ["image", "font", "media"]
            else route.continue_()
        )

        self.place_data = []
        self.page = await context.new_page()
        self.page.on("response", self._handle_response)

        return self

    async def _handle_response(self, response):
        """Intercept XHR responses."""
        try:
            url = response.url
            if "preview/place" in url or "preview/review/listugcposts" in url:
                text = await response.text()
                if text and len(text) > 100:
                    self.place_data.append(text)
        except:
            pass
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.browser:
            await self.browser.close()
        await self.playwright.stop()
    
    @staticmethod
    def clean_website_url(url: str) -> str:
        """Fast URL cleaning - extract actual URL from Google redirect format."""
        if not url:
            return ""
        
        try:
            # Handle Google redirect URLs: /url?q=actual-url or http://localhost:3000/url?q=actual-url
            if "/url?" in url or url.startswith("/url?"):
                # Fast string extraction
                q_idx = url.find("q=")
                if q_idx != -1:
                    start = q_idx + 2
                    end = url.find("&", start)
                    if end == -1:
                        end = len(url)
                    url = url[start:end]
                    # Decode URL encoding (basic)
                    url = url.replace("%3A", ":").replace("%2F", "/").replace("%3F", "?")
            
            # Remove localhost
            if "localhost" in url.lower():
                return ""
            
            # Ensure scheme
            if url and not url.startswith(("http://", "https://")):
                if "." in url and not url.startswith("/"):
                    url = "https://" + url
                else:
                    return ""
            
            return url
        except:
            return ""
        
    async def search_google_maps(self, search_term: str, location: str) -> bool:
        """Navigate and search."""
        try:
            query = f"{search_term} in {location}"
            url = f"https://www.google.com/maps/search/{quote_plus(query)}"
            
            logger.info(f"Searching: {query}")
            logger.info(f"Full URL: {url}")
            await self.page.goto(url, wait_until='domcontentloaded', timeout=self.timeout)
            await asyncio.sleep(3)
            
            # Log the actual URL after navigation (in case of redirects)
            actual_url = self.page.url
            logger.info(f"Actual URL after navigation: {actual_url}")
            
            try:
                await self.page.wait_for_selector('div[role="article"]', timeout=20000)
                return True
            except:
                return False
        except Exception as e:
            logger.error(f"Search error: {str(e)}")
            return False
    
    async def scroll_and_load_results(self, num_pages: int) -> List[Dict]:
        """Scroll and load results."""
        businesses = []
        
        try:
            target = num_pages * 20
            max_scrolls = num_pages * 25
            
            logger.info(f"Target: {target} businesses")
            
            prev_count = 0
            no_change = 0
            
            # Scroll phase
            for scroll in range(max_scrolls):
                try:
                    count = await self.page.evaluate("() => document.querySelectorAll('div[role=\"article\"]').length")
                    
                    if scroll % 5 == 0:
                        logger.info(f"Scroll {scroll + 1}/{max_scrolls}: {count} cards, {len(self.place_data)} XHR")
                    
                    if count >= target and count == prev_count:
                        no_change += 1
                        if no_change >= 5:
                            break
                    else:
                        no_change = 0
                    
                    prev_count = count
                except:
                    pass
                
                # Scroll
                try:
                    await self.page.evaluate("""
                        () => {
                            const el = document.querySelector('div[role="feed"]');
                            if (el) el.scrollTop = el.scrollHeight;
                        }
                    """)
                    await asyncio.sleep(1.5)
                except:
                    pass
            
            # Parse XHR
            logger.info("Parsing XHR responses...")
            await asyncio.sleep(1)
            businesses = self.parse_xhr()
            
            # Fallback to DOM
            if len(businesses) == 0:
                logger.warning("XHR failed. Using DOM fallback...")
                businesses = await self.extract_dom()
            
            # Remove duplicates - use Title + Address for better detection
            unique = []
            seen = set()
            for b in businesses:
                title = (b.get('Title') or '').strip().lower()
                address = (b.get('Address') or '').strip().lower()
                # Use Title + Address as unique key (more reliable than Google_id)
                key = f"{title}|{address}" if title and address else (b.get('Google_id') or '')
                if key and key not in seen:
                    seen.add(key)
                    unique.append(b)
            
            logger.info(f"Extracted {len(unique)} unique businesses")
            return unique
            
        except Exception as e:
            logger.error(f"Error: {str(e)}")
            return businesses
    
    def parse_xhr(self) -> List[Dict]:
        """Parse XHR responses."""
        businesses = []
        seen = set()

        logger.info(f"Parsing {len(self.place_data)} XHR responses...")

        for raw in self.place_data:
            try:
                if raw.startswith(")]}'\n"):
                    raw = raw[5:]
                
                data = json.loads(raw)
                
                if isinstance(data, list):
                    for item in data:
                        if isinstance(item, list):
                            for el in item:
                                if isinstance(el, list) and len(el) > 20:
                                    self._parse_place(el, businesses, seen)
            except:
                continue

        logger.info(f"XHR: {len(businesses)} businesses")
        return businesses
    
    def _parse_place(self, place, businesses, seen):
        """Parse place data."""
        try:
            if not isinstance(place, list) or len(place) < 10:
                return
            
            gid = str(place[0]) if place[0] else None
            if not gid or gid in seen:
                return
            
            seen.add(gid)
            
            business = {
                "keyword": self.search_term,
                "Title": str(place[1]) if len(place) > 1 and place[1] else "",
                "Rating": str(place[4]) if len(place) > 4 and place[4] else "",
                "Review_Count": str(place[5]) if len(place) > 5 and place[5] else "",
                "Address": str(place[18]) if len(place) > 18 and place[18] else "",
                "Website": str(place[7]) if len(place) > 7 and place[7] else "",
                "Phone": str(place[20]) if len(place) > 20 and place[20] else "",
                "Google_id": gid,
                "Place_id": str(place[78]) if len(place) > 78 and place[78] else "",
                "Category": str(place[13]) if len(place) > 13 and place[13] else "",
                "Page_URL": "",
                "Latitude": "",
                "Longitude": "",
                "Country": "",
                "City": "",
                "State": "",
                "Email": "",
                "Open_Time": "",
                "Additional_info": "",
                "Main_image": "",
                "Image_1": "",
                "Image_2": "",
                "Image_3": "",
                "Description": "",
                "Price_Range": "",
                "Current_Status": "",
                "Plus_code_URL": "",
                "Plus_code": "",
                "Delivery": "",
                "Open_Time_Monday": "",
                "Open_Time_Tuesday": "",
                "Open_Time_Wednesday": "",
                "Open_Time_Thursday": "",
                "Open_Time_Friday": "",
                "Open_Time_Saturday": "",
                "Open_Time_Sunday": "",
                "Popular_times_0": "",
                "Popular_times_1": "",
                "Popular_times_2": "",
                "Popular_times_3": "",
                "Popular_times_4": "",
                "Popular_times_5": "",
                "Popular_times_6": ""
            }
            
            # Coordinates
            if len(place) > 9 and isinstance(place[9], list) and len(place[9]) > 3:
                business["Latitude"] = str(place[9][2]) if place[9][2] else ""
                business["Longitude"] = str(place[9][3]) if place[9][3] else ""
            
            # Clean website URL (fast)
            if business["Website"]:
                business["Website"] = self.clean_website_url(business["Website"])
            
            # URL
            if business["Place_id"]:
                business["Page_URL"] = f"https://www.google.com/maps/place/?q=place_id:{business['Place_id']}"
            
            # Address parsing
            if business["Address"]:
                parts = business["Address"].split(',')
                if len(parts) >= 1:
                    business["Country"] = parts[-1].strip()
                if len(parts) >= 2:
                    business["State"] = parts[-2].strip()
                if len(parts) >= 3:
                    business["City"] = parts[-3].strip()
            
            if business["Title"]:
                businesses.append(business)
                print(f"BUSINESS:{json.dumps(business, ensure_ascii=False)}", flush=True)
        except:
            pass
    
    async def extract_dom(self) -> List[Dict]:
        """DOM fallback - click each card and extract full details."""
        businesses = []
        logger.info("DOM extraction with detail scraping started...")
        
        try:
            total = 50
            logger.info(f"Will process up to {total} businesses")
            
            for idx in range(total):
                try:
                    if (idx + 1) % 5 == 0 or idx == 0:
                        logger.info(f"Processing {idx + 1}/{total}...")
                    
                    # Find the specific card by index using a more reliable selector
                    card = await self.page.evaluate(f"""
                        (index) => {{
                            const cards = Array.from(document.querySelectorAll('div[role="article"]'));
                            return cards[index] ? true : false;
                        }}
                    """, idx)
                    
                    if not card:
                        logger.info(f"No more cards at index {idx}")
                        break
                    
                    # Click the card using JavaScript (more reliable)
                    await self.page.evaluate(f"""
                        (index) => {{
                            const cards = Array.from(document.querySelectorAll('div[role="article"]'));
                            if (cards[index]) {{
                                const link = cards[index].querySelector('a[href*="/maps/place/"]');
                                if (link) {{
                                    link.click();
                                }} else {{
                                    cards[index].click();
                                }}
                            }}
                        }}
                    """, idx)
                    
                    await asyncio.sleep(2.5)  # Wait for detail panel
                    
                    # Extract details from detail panel
                    business = await self.extract_details()
                    
                    # Validate we got real business data
                    if business and business.get("Title") and business["Title"] not in ["Results", "Result", ""]:
                        businesses.append(business)
                        print(f"BUSINESS:{json.dumps(business, ensure_ascii=False)}", flush=True)
                    else:
                        logger.debug(f"Skipped invalid business at index {idx}")
                        
                except Exception as e:
                    logger.debug(f"Error on card {idx + 1}: {str(e)}")
                    continue
            
            logger.info(f"DOM: {len(businesses)} businesses extracted")
            
        except Exception as e:
            logger.error(f"DOM error: {str(e)}")
        
        return businesses
    
    async def extract_details(self) -> Dict:
        """Extract full business details from detail panel."""
        business = {
            "keyword": self.search_term,
            "Title": "",
            "Rating": "",
            "Review_Count": "",
            "Address": "",
            "Website": "",
            "Phone": "",
            "Google_id": "",
            "Place_id": "",
            "Category": "",
            "Page_URL": "",
            "Latitude": "",
            "Longitude": "",
            "Country": "",
            "City": "",
            "State": "",
            "Email": "",
            "Open_Time": "",
            "Additional_info": "",
            "Main_image": "",
            "Image_1": "",
            "Image_2": "",
            "Image_3": "",
            "Description": "",
            "Price_Range": "",
            "Current_Status": "",
            "Plus_code_URL": "",
            "Plus_code": "",
            "Delivery": "",
            "Open_Time_Monday": "",
            "Open_Time_Tuesday": "",
            "Open_Time_Wednesday": "",
            "Open_Time_Thursday": "",
            "Open_Time_Friday": "",
            "Open_Time_Saturday": "",
            "Open_Time_Sunday": "",
            "Popular_times_0": "",
            "Popular_times_1": "",
            "Popular_times_2": "",
            "Popular_times_3": "",
            "Popular_times_4": "",
            "Popular_times_5": "",
            "Popular_times_6": ""
        }
        
        try:
            # Wait a bit more for the panel to load
            await asyncio.sleep(0.5)
            
            # Extract from URL first
            url = self.page.url
            
            # Only accept valid Google Maps place URLs
            if "/maps/place/" not in url or "localhost" in url:
                logger.debug(f"Invalid URL detected: {url[:100]}")
                return business
            
            business["Page_URL"] = url
            
            gid_match = re.search(r'0x[0-9a-f]+:0x[0-9a-f]+', url)
            if gid_match:
                business["Google_id"] = gid_match.group(0)
            
            coord_match = re.search(r'@(-?\d+\.\d+),(-?\d+\.\d+)', url)
            if coord_match:
                business["Latitude"] = coord_match.group(1)
                business["Longitude"] = coord_match.group(2)
            
            # Use JavaScript to extract all data at once (faster)
            data = await self.page.evaluate("""
                () => {
                    const get = (sel) => {
                        const el = document.querySelector(sel);
                        return el ? el.textContent.trim() : '';
                    };
                    
                    const getAttr = (sel, attr) => {
                        const el = document.querySelector(sel);
                        return el ? (el.getAttribute(attr) || '') : '';
                    };
                    
                    // Title - get from h1 tag
                    let title = get('h1.DUwDvf') || get('h1.fontHeadlineLarge') || get('h1');
                    
                    // Skip if title is "Results" or similar
                    if (!title || title.toLowerCase().includes('result')) {
                        title = '';
                    }
                    
                    // Rating & Reviews  
                    const ratingText = get('div.F7nice span[aria-hidden="true"]');
                    const rating = ratingText.match(/(\d+\.?\d*)/)?.[1] || '';
                    
                    const reviewText = get('button[aria-label*="reviews"]') || get('span[aria-label*="reviews"]');
                    const reviews = reviewText.match(/(\d+[\d,]*)/)?.[1]?.replace(/,/g, '') || '';
                    
                    // Address
                    const address = get('button[data-item-id="address"]') || 
                                  get('[data-tooltip="Copy address"]') ||
                                  get('button[data-item-id*="address"]');
                    
                    // Phone
                    let phone = get('button[data-item-id*="phone"]');
                    if (!phone) {
                        const phoneLink = getAttr('a[href^="tel:"]', 'href');
                        phone = phoneLink ? phoneLink.replace('tel:', '').replace(/\s/g, '') : '';
                    }
                    
                    // Website - extract actual URL from Google redirect
                    let website = getAttr('a[data-item-id="authority"]', 'href');
                    if (website) {
                        try {
                            // Handle relative URLs (/url?q=...) and absolute URLs
                            if (website.includes('/url?q=') || website.includes('/url?')) {
                                const qIdx = website.indexOf('q=');
                                if (qIdx !== -1) {
                                    const start = qIdx + 2;
                                    const endIdx = website.indexOf('&', start);
                                    const end = endIdx === -1 ? website.length : endIdx;
                                    website = decodeURIComponent(website.substring(start, end));
                                }
                            } else {
                                // Try URL object for absolute URLs
                                const urlObj = new URL(website, 'https://www.google.com');
                                if (urlObj.searchParams.has('q')) {
                                    website = decodeURIComponent(urlObj.searchParams.get('q'));
                                }
                            }
                        } catch (e) {
                            // fallback: keep original
                        }
                    }
                    
                    // Category
                    const category = get('button[jsaction*="category"]') || get('button.DkEaL');
                    
                    return {
                        title,
                        rating,
                        reviews,
                        address,
                        phone,
                        website,
                        category
                    };
                }
            """)
            
            business["Title"] = data.get("title", "")
            business["Rating"] = data.get("rating", "")
            business["Review_Count"] = data.get("reviews", "")
            business["Address"] = data.get("address", "")
            business["Phone"] = data.get("phone", "")
            website = data.get("website", "")
            # Clean website URL
            business["Website"] = self.clean_website_url(website)
            business["Category"] = data.get("category", "")
            
            # Parse address
            if business["Address"]:
                parts = business["Address"].split(',')
                if len(parts) >= 1:
                    business["Country"] = parts[-1].strip()
                if len(parts) >= 2:
                    business["State"] = parts[-2].strip()
                if len(parts) >= 3:
                    business["City"] = parts[-3].strip()
            
        except Exception as e:
            logger.debug(f"Error extracting details: {str(e)}")
        
        return business
    
    async def scrape(self, search_term: str, location: str, num_pages: int) -> List[Dict]:
        """Main scrape method."""
        self.search_term = search_term
        
        if not await self.search_google_maps(search_term, location):
            logger.error("Search failed")
            return []
        
        return await self.scroll_and_load_results(num_pages)


def save_to_csv(businesses: List[Dict], output_file: str):
    """Save to CSV."""
    if not businesses:
        logger.warning("No data to save")
        return
    
    fieldnames = [
        'keyword', 'Title', 'Review_Count', 'Rating', 'Address', 'Country', 'City', 'State',
        'Website', 'Phone', 'Email', 'Open_Time', 'Page_URL', 'Google_id', 'Place_id', 'Additional_info',
        'Latitude', 'Longitude', 'Category', 'Main_image', 'Image_1', 'Image_2', 'Image_3',
        'Description', 'Price_Range', 'Current_Status', 'Plus_code_URL', 'Plus_code', 'Delivery',
        'Open_Time_Monday', 'Open_Time_Tuesday', 'Open_Time_Wednesday', 'Open_Time_Thursday',
        'Open_Time_Friday', 'Open_Time_Saturday', 'Open_Time_Sunday',
        'Popular_times_0', 'Popular_times_1', 'Popular_times_2', 'Popular_times_3',
        'Popular_times_4', 'Popular_times_5', 'Popular_times_6'
    ]
    
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(businesses)
    
    logger.info(f"Saved {len(businesses)} to {output_file}")


def save_to_json(businesses: List[Dict], output_file: str):
    """Save to JSON."""
    if not businesses:
        logger.warning("No data to save")
        return
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(businesses, f, indent=2, ensure_ascii=False)
    
    logger.info(f"Saved {len(businesses)} to {output_file}")


async def main():
    """Main function."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Google Maps Scraper')
    parser.add_argument('-s', '--search', help='Search term')
    parser.add_argument('-l', '--location', help='Location')
    parser.add_argument('-p', '--pages', type=int, default=1, help='Pages (default: 1)')
    parser.add_argument('-t', '--task', help='Task name')
    parser.add_argument('-o', '--output', help='Output file')
    parser.add_argument('--json', action='store_true', help='JSON output')
    parser.add_argument('--headless', action='store_true', default=True)
    parser.add_argument('--no-headless', dest='headless', action='store_false')
    
    args = parser.parse_args()
    
    # Interactive mode
    if not args.search or not args.location or not args.task:
        print("\n" + "="*60)
        print("Google Maps Scraper - Interactive Mode")
        print("="*60 + "\n")
        
        if not args.search:
            args.search = input("Search term: ").strip()
        if not args.location:
            args.location = input("Location: ").strip()
        if not args.task:
            args.task = input("Task name: ").strip()
        
        pages = input(f"Pages (default: {args.pages}): ").strip()
        if pages:
            try:
                args.pages = int(pages)
            except:
                pass
        
        json_out = input("JSON output? (y/n): ").strip().lower()
        if json_out == 'y':
            args.json = True
        
        print("\n" + "="*60 + "\n")
    
    if not args.search or not args.location or not args.task:
        logger.error("Missing required inputs")
        return
    
    # Set output
    if not args.output:
        ext = 'json' if args.json else 'csv'
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        args.output = f"{args.task}_{timestamp}.{ext}"
    
    logger.info("Starting scraper")
    logger.info(f"Search: {args.search}")
    logger.info(f"Location: {args.location}")
    logger.info(f"Pages: {args.pages}")
    logger.info(f"Output: {args.output}")
    
    start = time.time()
    
    try:
        async with GoogleMapsScraper(headless=args.headless, search_term=args.search) as scraper:
            businesses = await scraper.scrape(
                search_term=args.search,
                location=args.location,
                num_pages=args.pages
            )
            
            if businesses:
                if args.json:
                    save_to_json(businesses, args.output)
                else:
                    save_to_csv(businesses, args.output)
                
                elapsed = time.time() - start
                logger.info(f"SUCCESS: {len(businesses)} businesses in {elapsed:.1f}s")
                logger.info(f"Speed: {len(businesses)/elapsed:.2f} per second")
            else:
                logger.warning("No businesses found")
                
    except KeyboardInterrupt:
        logger.info("Interrupted")
    except Exception as e:
        logger.error(f"Error: {str(e)}", exc_info=True)


if __name__ == '__main__':
    asyncio.run(main())