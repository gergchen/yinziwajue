from playwright.sync_api import sync_playwright
import time
import sys

sys.stdout.reconfigure(encoding='utf-8')

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1920, 'height': 1080})
    
    page.goto('http://localhost:8501')
    page.wait_for_load_state('networkidle')
    time.sleep(5)
    
    page.screenshot(path='D:/claude/yinziwajue/frontend_overview.png', full_page=False)
    
    # Check for errors
    exceptions = page.query_selector_all('.stException')
    print(f"Exceptions: {len(exceptions)}")
    
    if exceptions:
        print(f"Error: {exceptions[0].inner_text()[:200]}")
    
    browser.close()
    print("Screenshot saved")
