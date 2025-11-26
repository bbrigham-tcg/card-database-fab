from playwright.sync_api import sync_playwright

URL = "https://cards.fabtcg.com/card/authority-of-ataya-3/SUP000-CF/"

def debug_scrape():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        page = context.new_page()
        
        print(f"Navigating to {URL}...")
        page.goto(URL)
        
        try:
            page.wait_for_selector('body', timeout=30000)
            # Wait a bit more for JS
            page.wait_for_timeout(5000)
            
            content = page.content()
            print(content)
            
        except Exception as e:
            print(f"Error: {e}")
        
        browser.close()

if __name__ == "__main__":
    debug_scrape()
