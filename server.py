"""
FastAPI server for Google Maps Scraper
Run with: uvicorn server:app --reload
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Dict, Optional
import asyncio
import logging

from scraper_api import scrape_maps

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

app = FastAPI(title="Google Maps Scraper API")

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ScrapeRequest(BaseModel):
    search_term: str
    location: str
    num_pages: int = 1
    output_format: str = "json"


class ScrapeResponse(BaseModel):
    success: bool
    data: List[Dict]
    count: int
    message: Optional[str] = None


@app.get("/")
async def root():
    """Health check endpoint"""
    return {"status": "ok", "message": "Google Maps Scraper API is running"}


@app.get("/health")
async def health():
    """Health check endpoint"""
    return {"status": "healthy"}


@app.post("/api/scrape", response_model=ScrapeResponse)
async def scrape_endpoint(request: ScrapeRequest):
    """
    Scrape Google Maps for businesses
    
    Args:
        request: ScrapeRequest with search_term, location, num_pages, output_format
    
    Returns:
        ScrapeResponse with businesses data
    """
    try:
        logger.info(f"API request received: {request.search_term} in {request.location}, pages: {request.num_pages}")
        
        businesses = await scrape_maps(
            search_term=request.search_term,
            location=request.location,
            num_pages=request.num_pages,
            output_format=request.output_format
        )
        
        if not businesses:
            return ScrapeResponse(
                success=False,
                data=[],
                count=0,
                message="No businesses found"
            )
        
        logger.info(f"Scraping completed: {len(businesses)} businesses found")
        
        return ScrapeResponse(
            success=True,
            data=businesses,
            count=len(businesses),
            message=f"Successfully scraped {len(businesses)} businesses"
        )
        
    except Exception as e:
        logger.error(f"Error during scraping: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Scraping failed: {str(e)}"
        )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

