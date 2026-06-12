from playwright.sync_api import sync_playwright
import time

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1920, 'height': 1080})
    page.goto('http://localhost:8501')
    page.wait_for_load_state('networkidle')
    time.sleep(3)
    page.screenshot(path='D:/claude/yinziwajue/dashboard_preview.png', full_page=False)
    browser.close()
    print('Screenshot saved')
