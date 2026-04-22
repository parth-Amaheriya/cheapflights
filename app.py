from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from datetime import datetime
import asyncio
import sys
import flight
import hotel
from playwright.async_api import async_playwright

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class SearchRequest(BaseModel):
    from_location: str
    to_location: str
    arrival_date: str  # Format: YYYY-MM-DD
    return_date: str   # Format: YYYY-MM-DD

@app.get("/")
def home():
    return {"message": "Welcome to the Cheap Flights API!"}

@app.get("/ui", response_class=HTMLResponse)
def get_ui():
    with open("index.html", "r") as f:
        return f.read()

@app.post("/search")
async def search_flights_and_hotels(request: SearchRequest):
    try:
        # Parse dates
        arrival = datetime.strptime(request.arrival_date, "%Y-%m-%d")
        return_ = datetime.strptime(request.return_date, "%Y-%m-%d")
        
        # Format for the scraping functions
        from_month = arrival.strftime("%B %Y")
        from_day = arrival.day
        to_month = return_.strftime("%B %Y")
        to_day = return_.day

        async with async_playwright() as playwright:
            # Single browser with both pages as tabs
            browser = await playwright.chromium.launch(headless=False)
            context = await browser.new_context()
            
            try:
                flight_page = await context.new_page()
                hotel_page = await context.new_page()
                
                # Run both scrapers in parallel
                print("Starting flight and hotel scrapers in parallel...")
                flight_data, hotel_data = await asyncio.gather(
                    flight.main(
                        flight_page,
                        request.from_location,
                        request.to_location,
                        from_month,
                        from_day,
                        to_month,
                        to_day,
                    ),
                    hotel.main(
                        hotel_page,
                        request.to_location,
                        from_month,
                        from_day,
                        to_month,
                        to_day,
                    ),
                    return_exceptions=True
                )
                
                # Handle potential exceptions from gather
                if isinstance(flight_data, Exception):
                    raise flight_data
                if isinstance(hotel_data, Exception):
                    raise hotel_data
                
                return {
                    "flights": flight_data,
                    "hotels": hotel_data,
                }
            finally:
                await context.close()
                await browser.close()
                print("Browser closed.")
                
    except Exception as e:
        import traceback
        error_msg = str(e)
        error_details = traceback.format_exc()
        if "NotImplementedError" in error_msg:
            return {
                "error": "Playwright browsers not installed. Please run 'playwright install' in your terminal to install the required browser binaries.",
                "details": "This application requires browser automation for web scraping. Install browsers with: playwright install"
            }
        else:
            return {
                "error": f"An error occurred: {error_msg}",
                "details": f"Traceback: {error_details}"
            }
