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
    
    # Check current state
    exceptions = page.query_selector_all('.stException')
    print(f"Exceptions: {len(exceptions)}")
    
    # Check sidebar nav
    nav_links = page.query_selector_all('[data-testid="stSidebarNavLink"]')
    active_links = page.query_selector_all('[data-testid="stSidebarNavLink"][aria-current="page"]')
    
    print(f"Nav links: {len(nav_links)}")
    print(f"Active: {len(active_links)}")
    if active_links:
        print(f"Current page: {active_links[0].inner_text().strip()}")
    
    # Take screenshot
    page.screenshot(path='D:/claude/yinziwajue/verify_current.png', full_page=False)
    
    # Test all pages
    print("\n=== All Pages ===")
    for link in nav_links[1:]:
        text = link.inner_text().strip()
        link.click()
        time.sleep(2)
        exc = page.query_selector_all('.stException')
        print(f"{text}: {'OK' if len(exc) == 0 else 'ERROR'}")
    
    browser.close()
