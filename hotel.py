import asyncio
import sys

from playwright.async_api import TimeoutError as PlaywrightTimeout
import json

from flight import select_date_range
from hotel_parser import parse_hotel_data
from playwright.async_api import async_playwright

async def select_from_autocomplete(div, page, text_to_type):
    input_field = div.locator("input")
    await input_field.click()
    await input_field.fill(text_to_type)   

    suggestions = page.locator("div.FqLu li")
    try:
        await suggestions.first.wait_for(state="visible", timeout=5000)
    except PlaywrightTimeout:
        print(f"No suggestions appeared for '{text_to_type}'")
        return

    no_result = page.locator(".c2u5p-error")
    if await no_result.is_visible():
        print(f"No results found for '{text_to_type}'")
        return

    await suggestions.first.click()
    await page.wait_for_timeout(300)
    print(f"Selected location: {text_to_type}")


async def main(page, to_, from_month, from_day, to_month, to_day):
    print("Navigating to CheapFlights...")
    await page.goto("https://www.in.cheapflights.com/stays/")
    await page.wait_for_timeout(2000)

    origin_div = page.locator('div[role="search"]')
    await select_from_autocomplete(origin_div, page, to_)

    print("Opening date picker...")
    date_picker_trigger = page.locator('[aria-label="Select start date from calendar input"]').first
    await date_picker_trigger.wait_for(state="visible", timeout=10000)
    await date_picker_trigger.click()

    await page.wait_for_selector('table[role="grid"]', state="visible", timeout=10000)
    print("Calendar loaded")

    print("Selecting date range...")
    await select_date_range(
        page,
        start_date=(from_month, from_day), #("April 2026", 22),
        end_date=(to_month, to_day) #("May 2026", 29)
    )

    print("Clicking Search...")
    search_btn = page.get_by_role("button", name="Search")
    # await search_btn.wait_for(state="visible", timeout=10000)
    print("For Hotel Search 1 - " + await page.title())
    # Try to handle both cases: new page or same page navigation
    new_page = None
    try:
        # Try with a shorter timeout for new page
        async with page.context.expect_page(timeout=5000) as new_page_info:
            await search_btn.click()
            print("hotel search button Clicked, waiting for new page...")
            new_page = await new_page_info.value
    except Exception:
        # If no new page opens, wait for navigation in the same page
        print("No new page opened, waiting for navigation in same page...")
        try:
            await page.wait_for_load_state("networkidle", timeout=30000)
        except:
            await page.wait_for_timeout(3000)  # Fallback wait
        new_page = None

    active_page = new_page if new_page else page

    await active_page.wait_for_load_state()
    print("For Hotel Search 2 - " + await active_page.title())

    await active_page.wait_for_timeout(5000)  # Extra wait to ensure all results are loaded

    hotels_list_page = active_page.locator('section[aria-label="Search results"]')
    json_data = parse_hotel_data(await hotels_list_page.inner_html())

    with open("hotel_summary.json", "w", encoding="utf-8") as f:
        json.dump(json_data, f, indent=2, ensure_ascii=False)

    return json_data

if __name__ == "__main__":
    async def run():
        print("Runnning directly...")
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=False)
            context = await browser.new_context()
            page = await context.new_page()
            
            try:
                await main(page,"Delhi", "April 2026", 22, "May 2026", 29)
            finally:
                await browser.close()
    
    asyncio.run(run())