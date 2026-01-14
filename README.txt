GOOGLE MAPS SCRAPER - SETUP INSTRUCTIONS
=========================================

1. INSTALL PYTHON DEPENDENCIES:
   python -m pip install -r requirements.txt
   python -m playwright install chromium

2. START THE FRONTEND:
   cd frontend
   npm run dev

3. OPEN IN BROWSER:
   http://localhost:3000

4. USE THE FRONTEND:
   - Enter search term (e.g., "coffee shop")
   - Enter location (e.g., "New York")
   - Enter number of pages (e.g., 1)
   - Click "Start Scraping"
   - Results will appear in a table below

5. TEST COMMAND (if you want to test Python directly):
   python scraper_api.py "coffee shop" "New York" 1 json

