import asyncio
import sys

from playwright.async_api import TimeoutError as PlaywrightTimeout
import json
from parser import *
from playwright.async_api import async_playwright


async def wait_until_enabled(locator, timeout=5000):
    await locator.wait_for(state="visible", timeout=timeout)
    try:
        await locator.page.wait_for_function(
            """
            (element) => {
                return !element.disabled && 
                       element.getAttribute('aria-disabled') !== 'true' &&
                       !element.closest('[aria-disabled="true"]')
            }
            """,
            arg=await locator.element_handle(),
            timeout=timeout
        )
        return True
    except PlaywrightTimeout:
        return False


async def select_date(page, month_year: str, day: int, date_type: str = "start"):
    date_label = f"{month_year.split()[0]} {day} {month_year.split()[1]}"
    print(f" Looking for {date_type} date: {date_label}")
    
    await page.wait_for_selector('table[role="grid"]', state="visible")
    await page.wait_for_timeout(200)
    
    month_name, year = month_year.split()
    selectors = [
        f'table[role="grid"] [role="button"][aria-label*="{month_name}"][aria-label*="{day}"][aria-label*="{year}"]',
        f'table[role="grid"] [role="button"][aria-label*="{day}"][aria-label*="{month_name}"][aria-label*="{year}"]',
        f'table[role="grid"] div[role="button"]:has-text("{day}")',
    ]
    
    date_button = None
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if await locator.is_visible():
                is_disabled = await locator.evaluate(
                    "el => el.closest('[aria-disabled]')?.getAttribute('aria-disabled')"
                )
                if is_disabled != "true":
                    date_button = locator
                    print(f"✓ Found date button")
                    break
        except Exception:
            continue
    
    if not date_button:
        print(f"⚠ Could not find clickable date: {date_label}")
        all_dates = page.locator('div[role="button"][aria-label*="2026"]')
        for i in range(min(10, await all_dates.count())):
            label = await all_dates.nth(i).get_attribute("aria-label")
            print(f"  - {label}")
        raise Exception(f"Could not find clickable date: {date_label}")
    
    await date_button.scroll_into_view_if_needed()
    await page.wait_for_timeout(100)
    await date_button.click(timeout=5000)
    print(f"✓ Selected {date_type} date: {date_label}")
    return True


async def select_date_range(page, start_date: tuple, end_date: tuple):
    await select_date(page, start_date[0], start_date[1], "start")
    await page.wait_for_timeout(500)
    
    end_month = end_date[0]
    month_caption = page.locator(f'caption:has-text("{end_month}")')
    if await month_caption.is_visible():
        await month_caption.scroll_into_view_if_needed()
        await page.wait_for_timeout(200)
    
    await select_date(page, end_date[0], end_date[1], "end")
    print("Date range confirmed")


async def select_from_autocomplete(div, page, text_to_type):
    remove_btn = div.locator('[aria-label="Remove value"]')
    if await remove_btn.count() > 0:
        await remove_btn.first.click()
        await page.wait_for_timeout(200)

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


# ==================== MAIN ====================

async def main(page,from_, to_, from_month, from_day, to_month, to_day):
    
    print("Navigating to CheapFlights...")
    await page.goto("https://www.in.cheapflights.com/")
    await page.wait_for_timeout(2000)
    
    origin_div = page.locator('div[aria-label="Flight origin input"]')
    await select_from_autocomplete(origin_div, page,from_)
    
    destination_div = page.locator('div[aria-label="Flight destination input"]')
    await select_from_autocomplete(destination_div, page,to_)
    
    print("Opening date picker...")
    date_picker_trigger = page.locator('[aria-label="Departure date"]').first
    await date_picker_trigger.wait_for(state="visible", timeout=10000)
    await date_picker_trigger.click()
    
    await page.wait_for_selector('table[role="grid"]', state="visible", timeout=10000)
    print("Calendar loaded")
    
    print("Selecting date range...")
    await select_date_range(
        page,
        start_date=(from_month, from_day),  #start_date=("April 2026", 22),
        end_date=(to_month, to_day) # end_date=("May 2026", 29)
    )
    


    print("Clicking Search...")
    search_btn = page.get_by_role("button", name="Search")
  
    print("For flight Search 1- " + await page.title())

    new_page = None
    try:
       
        async with page.context.expect_page(timeout=5000) as new_page_info:
            await search_btn.click()
            print("flight search button Clicked, waiting for new page...")
            new_page = await new_page_info.value
            
    except Exception:
        print("No new page opened, waiting for navigation in same page...")
        try:
            await page.wait_for_load_state("networkidle", timeout=30000)
        except:
            await page.wait_for_timeout(3000)  # Fallback wait
        new_page = None

    active_page = new_page if new_page else page
    print("For flight Search 2- " + await active_page.title())

    # Wait for results to load
    try:
        await active_page.get_by_text("Book now", exact=True).wait_for(state="visible", timeout=45000)
    except PlaywrightTimeout:
        print(" Timeout waiting for 'Book now' - continuing anyway")

    print(" Waiting for search results to load...")
    flight_list = active_page.locator("div[id='flight-results-list-wrapper']")   
    final_json = parse_flight_data(await flight_list.inner_html())
    
    with open("flight_summary.json", "w", encoding="utf-8") as f:
        json.dump(final_json, f, indent=4, ensure_ascii=False)
    
    
    return final_json
if __name__ == "__main__":
    async def run():
        print("Runnning directly...")

        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=False)
            context = await browser.new_context()
            page = await context.new_page()
            
            try:
                await main(page, "Mumbai", "Delhi", "April 2026", 22, "May 2026", 29)
            finally:
                await browser.close()
    
    asyncio.run(run())