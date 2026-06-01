import time
from playwright.sync_api import sync_playwright

# Wait for Streamlit to start
time.sleep(10)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    page = browser.new_page()
    page.goto("http://localhost:8501")
    # Keep browser open
    time.sleep(3600) 
