"""
Google Maps Scraper Tool
Extracts business leads from Google Maps based on search term, location, and number of pages.
"""

import asyncio
import csv
import json
import logging
import re
import time
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional
from urllib.parse import quote_plus

from playwright.async_api import async_playwright, Browser, Page, TimeoutError as PlaywrightTimeoutError

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('scraper.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class GoogleMapsScraper:
    """Google Maps scraper for extracting business information."""
    
    def __init__(self, headless: bool = True, timeout: int = 60000):
        """
        Initialize the scraper.
        
        Args:
            headless: Run browser in headless mode
            timeout: Page load timeout in milliseconds
        """
        self.headless = headless
        self.timeout = timeout
        self.browser: Optional[Browser] = None
        self.page: Optional[Page] = None
        
    async def __aenter__(self):
        """Async context manager entry."""
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=self.headless,
            args=['--disable-blink-features=AutomationControlled']
        )
        context = await self.browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        )
        self.page = await context.new_page()
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self.browser:
            await self.browser.close()
        await self.playwright.stop()
        
    async def search_google_maps(self, search_term: str, location: str) -> bool:
        """
        Navigate to Google Maps and perform search.
        
        Args:
            search_term: Business type or keyword
            location: Location to search in
            
        Returns:
            True if search was successful
        """
        try:
            query = f"{search_term} in {location}"
            encoded_query = quote_plus(query)
            url = f"https://www.google.com/maps/search/{encoded_query}"
            
            logger.info(f"Searching Google Maps for: {query}")
            await self.page.goto(url, wait_until='domcontentloaded', timeout=60000)
            await asyncio.sleep(5)  # Wait for page to fully load
            
            # Wait for results to appear
            try:
                await self.page.wait_for_selector('div[role="article"]', timeout=20000)
                logger.info("Search results loaded successfully")
                return True
            except PlaywrightTimeoutError:
                # Try alternative selector
                try:
                    await self.page.wait_for_selector('a[href*="/maps/place/"]', timeout=10000)
                    logger.info("Search results loaded (alternative selector)")
                    return True
                except PlaywrightTimeoutError:
                    logger.warning("No results found or page structure changed")
                    return False
                
        except Exception as e:
            logger.error(f"Error during search: {str(e)}")
            return False
    
    async def scroll_and_load_results(self, num_pages: int) -> List[Dict]:
        """
        Scroll through results and load businesses.
        
        Args:
            num_pages: Number of pages to scroll (approximate)
            
        Returns:
            List of business data dictionaries
        """
        businesses = []
        seen_links = set()
        
        try:
            # Scroll to load more results
            scroll_pause_time = 2
            scrolls_per_page = 3
            
            for page_num in range(num_pages):
                logger.info(f"Loading page {page_num + 1} of {num_pages}")
                
                for scroll in range(scrolls_per_page):
                    # Scroll down
                    try:
                        await self.page.evaluate("""
                            const scrollable = document.querySelector('div[role="main"]');
                            if (scrollable) {
                                scrollable.scrollTop = scrollable.scrollHeight;
                            }
                        """)
                        await asyncio.sleep(scroll_pause_time)
                        
                        # Try to click "More results" button if it exists
                        try:
                            more_results = await self.page.query_selector('button:has-text("More results")', timeout=2000)
                            if more_results:
                                await more_results.click()
                                await asyncio.sleep(2)
                        except:
                            pass
                    except Exception as e:
                        logger.warning(f"Error during scroll {scroll + 1}: {str(e)}")
                
                # Extract businesses from current view
                await asyncio.sleep(1)
                current_businesses = await self.extract_businesses_from_list(seen_links)
                businesses.extend(current_businesses)
                logger.info(f"Extracted {len(current_businesses)} businesses from page {page_num + 1}")
                
                # If no businesses found, break to avoid infinite loop
                if len(current_businesses) == 0 and page_num > 0:
                    logger.warning("No businesses found on this page, stopping")
                    break
            
            # Final extraction to get all businesses that loaded after scrolling
            # This ensures we get all available businesses, not just the first batch
            logger.info("Starting final extraction of all visible businesses...")
            final_businesses = await self.extract_businesses_from_list(seen_links)
            businesses.extend(final_businesses)
            logger.info(f"Final extraction found {len(final_businesses)} additional businesses")
            
            # Remove duplicates based on link
            unique_businesses = []
            seen = set()
            for biz in businesses:
                link = biz.get('google_maps_link', '')
                if link and link not in seen:
                    seen.add(link)
                    unique_businesses.append(biz)
            
            logger.info(f"Total unique businesses found: {len(unique_businesses)}")
            return unique_businesses
            
        except Exception as e:
            logger.error(f"Error during scrolling: {str(e)}")
            return businesses
    
    async def extract_businesses_from_list(self, seen_links: set) -> List[Dict]:
        """Extract business information from the results list."""
        businesses = []
        
        try:
            # Find all business result cards
            business_cards = await self.page.query_selector_all('div[role="article"]')
            logger.info(f"Found {len(business_cards)} business cards to process")
            
            # Limit to first 20 cards to avoid getting stuck
            max_cards = min(20, len(business_cards))
            
            for idx, card in enumerate(business_cards[:max_cards]):
                try:
                    logger.info(f"Processing business {idx + 1}/{max_cards}")
                    
                    # Click on the card to get details
                    await card.click(timeout=5000)
                    await asyncio.sleep(2)  # Wait for details panel to load
                    
                    # Extract business data
                    business_data = await self.extract_business_details()
                    
                    if business_data and business_data.get('google_maps_link'):
                        link = business_data['google_maps_link']
                        if link not in seen_links:
                            seen_links.add(link)
                            businesses.append(business_data)
                            logger.info(f"Extracted: {business_data.get('name', 'Unknown')}")
                            # Output business immediately for streaming
                            try:
                                import json
                                import sys
                                # Output single business as JSON line for real-time display
                                json_str = json.dumps(business_data, ensure_ascii=False)
                                print(f"BUSINESS:{json_str}", flush=True, file=sys.stdout)
                            except Exception as e:
                                logger.debug(f"Error streaming business: {str(e)}")
                        else:
                            logger.debug(f"Skipping duplicate: {link}")
                    else:
                        logger.debug(f"No valid data extracted for card {idx + 1}")
                            
                except Exception as e:
                    logger.warning(f"Error extracting business card {idx + 1}: {str(e)}")
                    continue
                    
        except Exception as e:
            logger.error(f"Error extracting businesses from list: {str(e)}")
        
        logger.info(f"Successfully extracted {len(businesses)} businesses from list")
        return businesses
    
    async def extract_business_details(self) -> Dict:
        """
        Extract detailed information about a business from the details panel.
        
        Returns:
            Dictionary with business information
        """
        business = {
            'name': '',
            'category': '',
            'address': '',
            'phone': '',
            'whatsapp': '',
            'website': '',
            'email': '',
            'opening_hours': '',
            'rating': '',
            'review_count': '',
            'price_range': '',
            'description': '',
            'photos': [],
            'photos_count': '',
            'plus_code': '',
            'seo_title': '',
            'seo_description': '',
            'google_maps_link': '',
            'latitude': '',
            'longitude': ''
        }
        
        try:
            # Extract name
            name_selectors = [
                'h1[data-attrid="title"]',
                'h1.DUwDvf',
                'h1.fontHeadlineLarge',
                'h1'
            ]
            for selector in name_selectors:
                name_elem = await self.page.query_selector(selector)
                if name_elem:
                    business['name'] = (await name_elem.inner_text()).strip()
                    break
            
            # Extract category
            category_selectors = [
                'button[data-value="Directions"] + button',
                'span.DUwDvf',
                'button[jsaction*="category"]'
            ]
            for selector in category_selectors:
                category_elem = await self.page.query_selector(selector)
                if category_elem:
                    business['category'] = (await category_elem.inner_text()).strip()
                    break
            
            # Extract address
            address_selectors = [
                'button[data-item-id="address"]',
                'span[data-value="Address"]',
                '[data-value="Address"]'
            ]
            for selector in address_selectors:
                address_elem = await self.page.query_selector(selector)
                if address_elem:
                    business['address'] = (await address_elem.inner_text()).strip()
                    break
            
            # Extract phone
            phone_selectors = [
                'button[data-item-id*="phone"]',
                'button[data-item-id*="tel:"]',
                '[data-value*="phone"]'
            ]
            for selector in phone_selectors:
                phone_elem = await self.page.query_selector(selector)
                if phone_elem:
                    phone_text = (await phone_elem.inner_text()).strip()
                    # Extract phone number using regex
                    phone_match = re.search(r'[\d\s\(\)\+\-]+', phone_text)
                    if phone_match:
                        business['phone'] = phone_match.group().strip()
                    break
            
            # Extract website
            website_selectors = [
                'a[data-item-id="authority"]',
                'a[aria-label*="Website"]',
                'a[href^="http"]'
            ]
            for selector in website_selectors:
                website_elem = await self.page.query_selector(selector)
                if website_elem:
                    href = await website_elem.get_attribute('href')
                    if href and 'http' in href:
                        business['website'] = href
                        break
            
            # Extract rating and review count
            rating_selectors = [
                'div.F7nice span[aria-hidden="true"]',
                'span[aria-label*="stars"]',
                'div[aria-label*="stars"]'
            ]
            for selector in rating_selectors:
                rating_elem = await self.page.query_selector(selector)
                if rating_elem:
                    rating_text = await rating_elem.inner_text()
                    rating_match = re.search(r'(\d+\.?\d*)', rating_text)
                    if rating_match:
                        business['rating'] = rating_match.group(1)
                    break
            
            # Extract review count
            review_selectors = [
                'span[aria-label*="reviews"]',
                'span:has-text("reviews")',
                'button[jsaction*="reviews"]'
            ]
            for selector in review_selectors:
                review_elem = await self.page.query_selector(selector)
                if review_elem:
                    review_text = await review_elem.inner_text()
                    review_match = re.search(r'(\d+[\d,]*)\s*reviews?', review_text, re.IGNORECASE)
                    if review_match:
                        business['review_count'] = review_match.group(1).replace(',', '')
                    break
            
            # Extract opening hours
            hours_selectors = [
                'div[data-section-id="oh"]',
                'div[jsaction*="hours"]',
                'span[data-value="Hours"]'
            ]
            for selector in hours_selectors:
                hours_elem = await self.page.query_selector(selector)
                if hours_elem:
                    business['opening_hours'] = (await hours_elem.inner_text()).strip()
                    break
            
            # Extract price range
            price_selectors = [
                'span[aria-label*="price"]',
                'span:has-text("$")'
            ]
            for selector in price_selectors:
                price_elem = await self.page.query_selector(selector)
                if price_elem:
                    business['price_range'] = (await price_elem.inner_text()).strip()
                    break
            
            # Extract description/about
            description_selectors = [
                'div[data-section-id="description"]',
                'div[data-section-id="about"]',
                'div[jsaction*="description"]',
                'span[data-value="About"]'
            ]
            for selector in description_selectors:
                desc_elem = await self.page.query_selector(selector)
                if desc_elem:
                    business['description'] = (await desc_elem.inner_text()).strip()[:500]  # Limit to 500 chars
                    break
            
            # Extract photos count
            photos_selectors = [
                'button[aria-label*="photos"]',
                'button[jsaction*="photos"]',
                'span:has-text("photos")'
            ]
            for selector in photos_selectors:
                photos_elem = await self.page.query_selector(selector)
                if photos_elem:
                    photos_text = await photos_elem.inner_text()
                    photos_match = re.search(r'(\d+)\s*photos?', photos_text, re.IGNORECASE)
                    if photos_match:
                        business['photos_count'] = photos_match.group(1)
                    break
            
            # Extract Plus Code
            plus_code_selectors = [
                'button[data-item-id*="plus_code"]',
                'span[data-value*="Plus code"]',
                '[aria-label*="Plus code"]'
            ]
            for selector in plus_code_selectors:
                plus_code_elem = await self.page.query_selector(selector)
                if plus_code_elem:
                    business['plus_code'] = (await plus_code_elem.inner_text()).strip()
                    break
            
            # Get current URL (Google Maps link)
            business['google_maps_link'] = self.page.url
            
            # Try to extract coordinates from URL
            url_match = re.search(r'@(-?\d+\.\d+),(-?\d+\.\d+)', self.page.url)
            if url_match:
                business['latitude'] = url_match.group(1)
                business['longitude'] = url_match.group(2)
            
            # Extract email, WhatsApp, and SEO meta from website if available
            if business['website']:
                business['email'] = await self.extract_email_from_website(business['website'])
                
                # Also try to extract WhatsApp from website
                if not business['whatsapp']:
                    business['whatsapp'] = await self.extract_whatsapp_from_website(business['website'])
                
                # Extract SEO meta tags
                seo_data = await self.extract_seo_meta(business['website'])
                business['seo_title'] = seo_data.get('title', '')
                business['seo_description'] = seo_data.get('description', '')
            
        except Exception as e:
            logger.debug(f"Error extracting business details: {str(e)}")
        
        return business
    
    async def extract_email_from_website(self, website_url: str) -> str:
        """
        Extract email address from business website.
        
        Args:
            website_url: URL of the business website
            
        Returns:
            Email address if found, empty string otherwise
        """
        email = ''
        
        try:
            # Open website in new tab
            new_page = await self.browser.new_page()
            await new_page.goto(website_url, wait_until='networkidle', timeout=15000)
            await asyncio.sleep(2)
            
            # Get page content
            content = await new_page.content()
            
            # Extract emails using regex
            email_patterns = [
                r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
                r'mailto:([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})'
            ]
            
            for pattern in email_patterns:
                matches = re.findall(pattern, content)
                if matches:
                    # Filter out common non-business emails
                    valid_emails = [m for m in matches if not any(
                        skip in m.lower() for skip in ['example.com', 'test.com', 'placeholder']
                    )]
                    if valid_emails:
                        email = valid_emails[0]
                        break
            
            await new_page.close()
            
        except Exception as e:
            logger.debug(f"Error extracting email from {website_url}: {str(e)}")
        
        return email
    
    async def extract_whatsapp_from_website(self, website_url: str) -> str:
        """
        Extract WhatsApp number from business website.
        
        Args:
            website_url: URL of the business website
            
        Returns:
            WhatsApp number if found, empty string otherwise
        """
        whatsapp = ''
        
        try:
            # Open website in new tab
            new_page = await self.browser.new_page()
            await new_page.goto(website_url, wait_until='networkidle', timeout=15000)
            await asyncio.sleep(2)
            
            # Get page content
            content = await new_page.content()
            
            # Extract WhatsApp links
            whatsapp_patterns = [
                r'wa\.me/(\d{10,})',
                r'whatsapp\.com/send\?phone=(\d{10,})',
                r'whatsapp.*?(\d{10,})',
                r'\+?(\d{10,}).*?whatsapp'
            ]
            
            for pattern in whatsapp_patterns:
                matches = re.findall(pattern, content, re.IGNORECASE)
                if matches:
                    whatsapp = matches[0]
                    break
            
            await new_page.close()
            
        except Exception as e:
            logger.debug(f"Error extracting WhatsApp from {website_url}: {str(e)}")
        
        return whatsapp
    
    async def extract_seo_meta(self, website_url: str) -> Dict:
        """
        Extract SEO meta title and description from business website.
        
        Args:
            website_url: URL of the business website
            
        Returns:
            Dictionary with title and description
        """
        seo_data = {'title': '', 'description': ''}
        
        try:
            # Open website in new tab
            new_page = await self.browser.new_page()
            await new_page.goto(website_url, wait_until='domcontentloaded', timeout=10000)
            await asyncio.sleep(1)
            
            # Extract meta title
            try:
                title_elem = await new_page.query_selector('title')
                if title_elem:
                    seo_data['title'] = (await title_elem.inner_text()).strip()
            except:
                pass
            
            # Extract meta description
            try:
                meta_desc = await new_page.query_selector('meta[name="description"]')
                if meta_desc:
                    desc = await meta_desc.get_attribute('content')
                    if desc:
                        seo_data['description'] = desc.strip()[:300]  # Limit to 300 chars
            except:
                pass
            
            await new_page.close()
            
        except Exception as e:
            logger.debug(f"Error extracting SEO meta from {website_url}: {str(e)}")
        
        return seo_data
    
    async def scrape(self, search_term: str, location: str, num_pages: int) -> List[Dict]:
        """
        Main scraping method.
        
        Args:
            search_term: Business type or keyword to search
            location: Location to search in
            num_pages: Number of pages to scrape
            
        Returns:
            List of business dictionaries
        """
        # Perform search
        if not await self.search_google_maps(search_term, location):
            logger.error("Failed to perform search")
            return []
        
        # Scroll and extract results
        businesses = await self.scroll_and_load_results(num_pages)
        
        return businesses


def save_to_csv(businesses: List[Dict], output_file: str):
    """
    Save businesses data to CSV file.
    
    Args:
        businesses: List of business dictionaries
        output_file: Path to output CSV file
    """
    if not businesses:
        logger.warning("No businesses to save")
        return
    
    fieldnames = [
        'name', 'category', 'address', 'phone', 'website', 'email',
        'opening_hours', 'rating', 'review_count', 'price_range',
        'google_maps_link', 'latitude', 'longitude'
    ]
    
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(businesses)
    
    logger.info(f"Saved {len(businesses)} businesses to {output_file}")


def save_to_json(businesses: List[Dict], output_file: str):
    """
    Save businesses data to JSON file.
    
    Args:
        businesses: List of business dictionaries
        output_file: Path to output JSON file
    """
    if not businesses:
        logger.warning("No businesses to save")
        return
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(businesses, f, indent=2, ensure_ascii=False)
    
    logger.info(f"Saved {len(businesses)} businesses to {output_file}")


async def main():
    """Main function to run the scraper."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Google Maps Scraper Tool')
    parser.add_argument('-s', '--search', help='Search term (e.g., "restaurant", "coffee shop")')
    parser.add_argument('-l', '--location', help='Location to search (e.g., "New York", "Mumbai")')
    parser.add_argument('-p', '--pages', type=int, default=1, help='Number of pages to scrape (default: 1)')
    parser.add_argument('-t', '--task', help='Task name for output file')
    parser.add_argument('-o', '--output', help='Output file path (default: {task_name}_results.csv)')
    parser.add_argument('--json', action='store_true', help='Output as JSON instead of CSV')
    parser.add_argument('--headless', action='store_true', default=True, help='Run browser in headless mode')
    parser.add_argument('--no-headless', dest='headless', action='store_false', help='Run browser in visible mode')
    
    args = parser.parse_args()
    
    # Interactive mode if required arguments are missing
    if not args.search or not args.location or not args.task:
        print("\n" + "="*60)
        print("Google Maps Scraper - Interactive Mode")
        print("="*60 + "\n")
        
        if not args.search:
            args.search = input("Enter search term (e.g., 'restaurant', 'coffee shop', 'barber shop'): ").strip()
        if not args.location:
            args.location = input("Enter location (e.g., 'New York', 'Mumbai'): ").strip()
        if not args.task:
            args.task = input("Enter task name (for output file): ").strip()
        
        pages_input = input(f"Enter number of pages to scrape (default: {args.pages}): ").strip()
        if pages_input:
            try:
                args.pages = int(pages_input)
            except ValueError:
                print(f"Invalid input, using default: {args.pages}")
        
        json_input = input("Output as JSON? (y/n, default: n): ").strip().lower()
        if json_input == 'y':
            args.json = True
        
        print("\n" + "="*60 + "\n")
    
    # Validate required inputs
    if not args.search or not args.location or not args.task:
        logger.error("Missing required inputs: search term, location, and task name are required")
        print("\nError: Search term, location, and task name are required!")
        return
    
    # Set output file
    if not args.output:
        extension = 'json' if args.json else 'csv'
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        args.output = f"{args.task}_{timestamp}.{extension}"
    
    logger.info(f"Starting Google Maps scraper")
    logger.info(f"Search term: {args.search}")
    logger.info(f"Location: {args.location}")
    logger.info(f"Pages: {args.pages}")
    logger.info(f"Task name: {args.task}")
    logger.info(f"Output file: {args.output}")
    
    try:
        async with GoogleMapsScraper(headless=args.headless) as scraper:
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
                logger.info(f"Successfully extracted {len(businesses)} businesses")
            else:
                logger.warning("No businesses found")
                
    except KeyboardInterrupt:
        logger.info("Scraping interrupted by user")
    except Exception as e:
        logger.error(f"Error during scraping: {str(e)}", exc_info=True)


if __name__ == '__main__':
    asyncio.run(main())

