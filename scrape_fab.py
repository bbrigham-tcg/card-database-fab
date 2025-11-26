from playwright.sync_api import sync_playwright
import csv
import os
import time
import requests

# Configuration
START_URL = "https://cards.fabtcg.com/products/super-slam/"
OUTPUT_CSV = "cards.csv"
IMAGES_DIR = "images"

def setup_directories():
    if not os.path.exists(IMAGES_DIR):
        os.makedirs(IMAGES_DIR)

def download_image(img_url, card_id):
    if not img_url:
        return ""
    
    try:
        filename = f"{card_id}.png"
        filepath = os.path.join(IMAGES_DIR, filename)
        
        if os.path.exists(filepath):
            return filepath

        response = requests.get(img_url, stream=True)
        response.raise_for_status()
        
        with open(filepath, 'wb') as f:
            for chunk in response.iter_content(1024):
                f.write(chunk)
        
        return filepath
    except Exception as e:
        print(f"Error downloading image for {card_id}: {e}")
        return ""

def clean_text(text):
    if not text:
        return ""
    return text.strip()

def scrape_fab():
    setup_directories()
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        page = context.new_page()
        
        print(f"Navigating to {START_URL}...")
        page.goto(START_URL)
        
        # Wait for card links to load
        try:
            page.wait_for_selector('a.search-result__link', timeout=30000)
        except:
            print("Timeout waiting for card links. Page might not have loaded correctly.")
            browser.close()
            return

        # Get all card links
        # We extract hrefs first to avoid stale element handles if we navigate away
        links = page.locator('a.search-result__link').all()
        card_urls = []
        for link in links:
            href = link.get_attribute('href')
            if href:
                # Handle relative URLs
                if href.startswith('/'):
                    href = "https://cards.fabtcg.com" + href
                card_urls.append(href)
        
        print(f"Found {len(card_urls)} cards.")
        
        all_cards = []
        
        for i, url in enumerate(card_urls):
            print(f"[{i+1}/{len(card_urls)}] Scraping {url}...")
            try:
                page.goto(url)
                # Wait for title text which we confirmed exists
                page.wait_for_selector('.card-details-data__title-text', timeout=30000)
                
                card_data = {}
                
                # Extract ID from URL
                try:
                    url_parts = url.strip('/').split('/')
                    card_id = url_parts[-1]
                except:
                    card_id = "unknown"
                
                card_data['id'] = card_id
                card_data['url'] = url
                
                # Name
                # Found in .card-details-data__title-text p
                if page.locator('.card-details-data__title-text p').count() > 0:
                    card_data['name'] = clean_text(page.locator('.card-details-data__title-text p').first.inner_text())
                elif page.locator('.card-details__name').count() > 0:
                    card_data['name'] = clean_text(page.locator('.card-details__name').inner_text())
                else:
                    card_data['name'] = "Unknown"
                
                # Type
                # Found in .card-details-data__footer-text p
                if page.locator('.card-details-data__footer-text p').count() > 0:
                    card_data['type'] = clean_text(page.locator('.card-details-data__footer-text p').first.inner_text())
                elif page.locator('.card-details__type').count() > 0:
                    card_data['type'] = clean_text(page.locator('.card-details__type').inner_text())
                else:
                    card_data['type'] = ""
                
                # Stats
                # Found in .card-details-data__corner
                # Structure: span.sr-only (Label) + span (Value)
                corners = page.locator('.card-details-data__corner').all()
                for corner in corners:
                    if corner.locator('.sr-only').count() > 0:
                        label = clean_text(corner.locator('.sr-only').inner_text()).lower().replace(':', '')
                        # Value is the next span or text
                        # The HTML shows <span class="sr-only">Pitch: </span><span>3</span>
                        # We can get the full text and remove the label, or try to find the value span
                        full_text = clean_text(corner.inner_text())
                        # If full_text is "Pitch: 3", and label is "pitch", we can parse it.
                        # But inner_text of sr-only is hidden? No, playwright inner_text gets it.
                        # Let's try to get the value span specifically if it exists
                        value = ""
                        if corner.locator('span').count() > 1:
                            value = clean_text(corner.locator('span').nth(1).inner_text())
                        else:
                            # Fallback
                            value = full_text.replace(label, '').replace(':', '').strip()
                        
                        if label and value:
                            card_data[label] = value

                # Fallback for old stats structure
                stats = page.locator('.card-details__stats .stat').all()
                for stat in stats:
                    label = stat.locator('.stat__label').inner_text().lower()
                    value = stat.locator('.stat__value').inner_text()
                    card_data[clean_text(label)] = clean_text(value)
                
                # Text
                # Found in .card-details-data__blurb
                if page.locator('.card-details-data__blurb').count() > 0:
                    card_data['text'] = clean_text(page.locator('.card-details-data__blurb').first.inner_text())
                elif page.locator('.card-details__text-content').count() > 0:
                    card_data['text'] = clean_text(page.locator('.card-details__text-content').inner_text())
                elif page.locator('.card-text').count() > 0:
                    card_data['text'] = clean_text(page.locator('.card-text').inner_text())
                else:
                    card_data['text'] = ""
                
                # Image
                # Found in .card-details__face img
                img_locator = page.locator('.card-details__face img')
                if img_locator.count() == 0:
                     img_locator = page.locator('.card-details__art img')
                
                if img_locator.count() > 0:
                    img_url = img_locator.first.get_attribute('src')
                    card_data['image_url'] = img_url
                    local_path = download_image(img_url, card_id)
                    card_data['local_image_path'] = local_path
                else:
                    card_data['image_url'] = ""
                    card_data['local_image_path'] = ""

                # Alternate Printings
                printings = []
                variants = page.locator('a.card-details__variant').all()
                for variant in variants:
                    try:
                        set_name = clean_text(variant.locator('dt strong').inner_text())
                        printing_id = clean_text(variant.locator('dd').inner_text())
                        if printing_id:
                            printings.append(f"{set_name}: {printing_id}")
                    except Exception as e:
                        print(f"Error parsing variant: {e}")
                
                card_data['printings'] = " | ".join(printings)
                
                all_cards.append(card_data)
                
            except Exception as e:
                print(f"Error scraping {url}: {e}")
        
        browser.close()
        
        if not all_cards:
            print("No cards scraped.")
            return

        # CSV Export
        keys = set()
        for card in all_cards:
            keys.update(card.keys())
        
        fieldnames = sorted(list(keys))
        priority_fields = ['id', 'name', 'type', 'cost', 'attack', 'defense', 'life', 'intellect', 'text', 'printings']
        for field in reversed(priority_fields):
            if field in fieldnames:
                fieldnames.insert(0, fieldnames.pop(fieldnames.index(field)))

        print(f"Writing {len(all_cards)} cards to {OUTPUT_CSV}...")
        with open(OUTPUT_CSV, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(all_cards)
        
        print("Done.")

if __name__ == "__main__":
    scrape_fab()
