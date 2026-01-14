"""
API wrapper for Google Maps scraper
Can be called from Next.js API route
"""

import asyncio
import json
import sys
import os

# Add current directory to path to import main
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from main import GoogleMapsScraper, save_to_csv, save_to_json

async def scrape_maps(search_term: str, location: str, num_pages: int, output_format: str = 'json'):
    """
    Scrape Google Maps and return results.
    
    Args:
        search_term: Business type or keyword
        location: Location to search
        num_pages: Number of pages to scrape
        output_format: 'json' or 'csv'
    
    Returns:
        List of business dictionaries
    """
    import logging
    logger = logging.getLogger(__name__)
    
    businesses = []
    
    # Log the exact parameters received
    logger.info(f"API called with: search_term='{search_term}', location='{location}', num_pages={num_pages}")
    print(f"API called with: search_term='{search_term}', location='{location}', num_pages={num_pages}", file=sys.stderr)
    
    try:
        async with GoogleMapsScraper(headless=True, search_term=search_term) as scraper:
            businesses = await scraper.scrape(
                search_term=search_term,
                location=location,
                num_pages=num_pages
            )
        logger.info(f"Scraping completed: {len(businesses)} businesses found")
        print(f"Scraping completed: {len(businesses)} businesses found", file=sys.stderr)
    except Exception as e:
        error_msg = f"Error: {str(e)}"
        logger.error(error_msg)
        print(error_msg, file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        return []
    
    return businesses

def main():
    """CLI entry point for API"""
    import sys
    import codecs
    
    # Fix Windows encoding for stdout
    if sys.platform == 'win32':
        sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
        sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')
    
    if len(sys.argv) < 4:
        print("Usage: python scraper_api.py <search_term> <location> <num_pages> [format]")
        sys.exit(1)
    
    search_term = sys.argv[1]
    location = sys.argv[2]
    num_pages = int(sys.argv[3])
    output_format = sys.argv[4] if len(sys.argv) > 4 else 'json'
    
    businesses = asyncio.run(scrape_maps(search_term, location, num_pages, output_format))
    
    if output_format == 'json':
        # Use ensure_ascii=False but handle encoding properly
        json_str = json.dumps(businesses, indent=2, ensure_ascii=False)
        print(json_str)
    else:
        # CSV output
        import csv
        import io
        output = io.StringIO()
        if businesses:
            fieldnames = businesses[0].keys()
            writer = csv.DictWriter(output, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(businesses)
        print(output.getvalue())

if __name__ == '__main__':
    main()

