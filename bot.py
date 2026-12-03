

import os
import json
import re
import time
import requests
from bs4 import BeautifulSoup
from datetime import datetime
from urllib.parse import urljoin, urlparse

# SETTINGS
CATALOG_URL = "https://www.firstcry.com/hot-wheels/0/0/113"
DELIVERY_PINCODE = "603313"
STATE_FILE = "seen_products.json"

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    )
}

session = requests.Session()
session.headers.update(HEADERS)


def send_alert(message):
    if not BOT_TOKEN or not CHAT_ID:
        print("Telegram credentials missing!")
        return False

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    try:
        response = requests.post(
            url,
            data={"chat_id": CHAT_ID, "text": message},
            timeout=20
        )
        response.raise_for_status()
        print("Telegram alert sent successfully!")
        return True

    except requests.RequestException as e:
        print("Telegram error:", e)
        return False


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as file:
                return json.load(file)
        except (json.JSONDecodeError, OSError):
            print("Could not read saved product history.")

    return {}


def save_state(state):
    with open(STATE_FILE, "w") as file:
        json.dump(state, file, indent=2)



def find_availability(data):
    if isinstance(data, dict):
        if "offers" in data:
            print("DEBUG OFFERS:", str(data["offers"])[:1000])

        offers = data.get("offers", [])

        if isinstance(offers, dict):
            offers = [offers]

        if isinstance(offers, list):
            for offer in offers:
                if isinstance(offer, dict):
                    status = str(
                        offer.get("availability", "")
                    ).lower()

                    if "instock" in status:
                        return "IN STOCK"

                    if "outofstock" in status:
                        return "OUT OF STOCK"

        for value in data.values():
            result = find_availability(value)
            if result:
                return result

    elif isinstance(data, list):
        for item in data:
            result = find_availability(item)
            if result:
                return result

    return None



def get_price(soup):
    text = soup.get_text(" ", strip=True)

    match = re.search(r"₹\s*[\d,]+(?:\.\d{1,2})?", text)

    if match:
        return match.group(0)


    return "Price not detected"


def discover_products():
    print("Searching FirstCry catalogue...")

    try:
        response = session.get(CATALOG_URL, timeout=30)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        

        print("DEBUG JSON-LD COUNT:", len(soup.find_all("script", type="application/ld+json")))
        print("DEBUG PAGE TITLE:", soup.title.get_text(strip=True) if soup.title else "NO TITLE")
        products = {}

        for link in soup.find_all("a", href=True):
            href = link["href"]

            if "product-detail" not in href.lower():
                continue

            product_url = urljoin(CATALOG_URL, href)
            parsed = urlparse(product_url)

            if parsed.netloc not in ("www.firstcry.com", "firstcry.com"):
                continue

            # Try to get the real product name
            name = link.get("title", "").strip()

            if not name:
                name = link.get("aria-label", "").strip()

            if not name:
                image_tag = link.find("img")
                if image_tag:
                    name = image_tag.get("alt", "").strip()

            # Reject dimensions, rewards and numeric-only names
            def valid_name(text):
                text = text.strip()
                lower = text.lower()

                if len(text) < 5:
                    return False

                if "club cash" in lower:
                    return False

                if re.search(r"\b\d+(\.\d+)?\s*(cm|mm)\b", lower):
                    return False

                if re.fullmatch(r"[\d\s.,₹]+", text):
                    return False

                return True

            if not valid_name(name):
                # Use the product URL as a fallback
                parts = parsed.path.strip("/").split("/")
                slug = ""

            if not valid_name(name):
                parts = parsed.path.strip("/").split("/")
                slug = parts[-3] if len(parts) >= 4 and parts[-1] == "product-detail" else ""
                name = re.sub(r"[-_]+", " ", slug).strip() 

                if not slug:
                    try:
                        index = parts.index("product-detail")
                        if index > 0:
                            slug = parts[index - 1]
                    except ValueError:
                        pass

                name = re.sub(r"[-_]+", " ", slug).strip()

            if valid_name(name):
                products[product_url] = name

        print("Products discovered:", len(products))
        for url, name in list(products.items())[:5]:
            print("DEBUG PRODUCT:", name, url)
        return products

    except requests.RequestException as e:
        print("Catalogue error:", e)
        return {}


def check_product(name, url, state):
    price = "Check price on FirstCry"
    try:
        response = session.get(url, timeout=30)
        response.raise_for_status()

        if "24194169" in url:
            print("DEBUG REQUESTED URL:", url)
            print("DEBUG FINAL URL:", response.url)
            print("DEBUG STATUS CODE:", response.status_code)
            print("DEBUG RESPONSE SIZE:", len(response.text))

        
        soup = BeautifulSoup(response.text, "html.parser")
        if "24194169" in url:
            match = re.search(
                r'CurrentProductDetailJSON=(\{.*?\}),CurrentProductDetailJSONColor=',
                response.text,
                re.S
            )

            if match:
                try:
                    data = json.loads(match.group(1))
                    product = data.get("24194169", {})

                    print("DEBUG PARSED PRODUCT DATA:")
                    print("PColor:", data.get("PColor"))

                    for key in ["mrp", "Dis", "Rqty", "qty", "CS", "Af", "At"]:
                        print(key, "=", product.get(key))

                except Exception as e:
                    print("DEBUG JSON PARSE ERROR:", e)
            else:
                print("DEBUG PRODUCT JSON NOT FOUND")
        if "24194169" in url:
            for marker in [
                "ProductDetailJSON",
                "CurrentProductDetailJSON",
                "StockT",
                "instock"
            ]:
                pos = response.text.find(marker)

                if pos != -1:
                    print(
                        "DEBUG HTML PRODUCT DATA:",
                        marker,
                        repr(response.text[max(0, pos - 300):pos + 1500])
                    )

        if "24194169" in url:
            for script in soup.find_all("script", src=True):
                src = script.get("src", "")

                if "pdprevamp" in src:
                    js_url = urljoin(response.url, src)

                    print("DEBUG PRODUCT JS URL:", js_url)

                    js_response = session.get(js_url, timeout=30)
                    js_response.raise_for_status()

                    js_text = js_response.text

                    print("DEBUG PRODUCT JS SIZE:", len(js_text))

                    for keyword in [
                        "instock",
                        "instock=",
                        "let instock",
                        "instockcol",
                        "CS>0",
                        "CS<=0",
                        "var instock",
                        "const instock",
                        "qty",
                        "Rqty",
                        "outofstock"
                    ]:
                        pos = js_text.lower().find(keyword)

                        if pos != -1:
                            print(
                                "DEBUG JS CONTEXT:",
                                keyword,
                                repr(js_text[max(0, pos - 200):pos + 500])
                            )

        
        if "24194169" in url:
            for script in soup.find_all("script", src=True):
                print("DEBUG JS FILE:", script.get("src"))

            marker = "24194169"
            start = 0

            for i in range(5):
                pos = response.text.find(marker, start)

                if pos == -1:
                    break

                print(
                    "DEBUG PRODUCT ID CONTEXT:",
                     repr(response.text[max(0, pos - 300):pos + 700])
                )     

                start = pos + len(marker)

        status = None 
        # Extract price from FirstCry product data
        price_match = re.search(
            r'CurrentProductDetailJSON=(\{.*?\}),CurrentProductDetailJSONColor=',
            response.text,
            re.S
        )

        if price_match:
            try:
                product_data = json.loads(price_match.group(1))

                id_match = re.search(r"/(\d+)/product-detail", url)
                product_id = id_match.group(1) if id_match else None
                product_info = product_data.get(product_id) if product_id else None

                if product_info:
                    # Extract stock status from FirstCry
                    stock_count = product_info.get("CS")
                    print("DEBUG STOCK COUNT:", stock_count)

                    if stock_count is not None:
                        status = "IN STOCK" if float(stock_count) > 0 else "OUT OF STOCK"
                    mrp = product_info.get("mrp")
                    discount = product_info.get("Dis", 0)
                    
                    print("DEBUG RAW MRP:", mrp)
                    print("DEBUG RAW DISCOUNT:", discount)

                    if mrp is not None:
                        selling_price = round(
                            float(mrp) * (1 - float(discount or 0) / 100)
                        )
                        price = f"₹{selling_price}"

                print("DEBUG PRODUCT ID:", product_id)
                print("DEBUG PRODUCT INFO FOUND:", bool(product_info))
                print("DEBUG EXTRACTED PRICE:", price)

            except (json.JSONDecodeError, TypeError, ValueError) as e:
                print("DEBUG PRICE ERROR:", e)

        # Check structured product information
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or script.get_text())

                
                if "24194169" in url:
                    print("DEBUG JSON-LD DATA:", json.dumps(data, indent=2)[:5000])

                
                found_status = find_availability(data)
                if found_status and status is None:
                    status = found_status

                def find_product_price(obj):
                    if isinstance(obj, dict):
                        offers = obj.get("offers", [])
                        if isinstance(offers, dict):
                            offers = [offers]

                        for offer in offers:
                            if isinstance(offer, dict):
                                amount = offer.get("price")
                                if amount:
                                    return f"₹{amount}"

                        for value in obj.values():
                            result = find_product_price(value)
                            if result:
                                return result

                    elif isinstance(obj, list):
                        for item in obj:
                            result = find_product_price(item)
                            if result:
                                return result

                    return None

                found_price = find_product_price(data)
                if found_price:
                    price = found_price

            except (json.JSONDecodeError, TypeError):
                continue

        print(datetime.now(), name, status or "UNKNOWN", price)

        previous_status = state.get(url, {}).get("status")

        # Alert only when a product changes from OUT OF STOCK to IN STOCK
        if status == "IN STOCK" and previous_status == "OUT OF STOCK":
            alert = (
                "🔥 HOT WHEELS STOCK ALERT!\n\n"
                f"🚗 {name}\n"
                f"💰 Price: {price}\n"
                f"📍 Pincode to check: {DELIVERY_PINCODE}\n\n"
                f"🔗 BUY HERE:\n{url}"
            )

            if send_alert(alert):
                state[url] = {"name": name, "status": status}
                save_state(state)

        elif status:
            state[url] = {"name": name, "status": status}
            save_state(state)

    except requests.RequestException as e:
        print("Product checking error:", name, e)
       
               
     



def check_catalog():
    state = load_state()

    # Six priority products: always check these first
    priority_products = {
        "https://www.firstcry.com/hot-wheels/hot-wheels-nissan-skyline-gt-rbnr34-die-cast-car-from-hw-j-importss-series-199-250-black/25045161/product-detail":
            "Nissan Skyline GT-R (BNR34)",

        "https://www.firstcry.com/hot-wheels/hot-wheels-ferrari-308-gts-die-cast-carferrari-series-33-250-red/25052440/product-detail":
            "Ferrari 308 GTS",

        "https://www.firstcry.com/hot-wheels/hot-wheels-bmw-m4-gt3-die-cast-car-hw-starting-grid-73-250-black/25053204/product-detail":
            "BMW M4 GT3",

        "https://www.firstcry.com/hot-wheels/hot-wheels-64-lincoln-continental-die-cast-model-best-in-class-series-38-250-purple/25045679/product-detail":
            "64 Lincoln Continental",

        "https://www.firstcry.com/Hot-Wheels/Hot-Wheels-Porsche-911-Gt3-Rs-Die-Cast-Model-Cyan/25045656/product-detail":
            "Porsche 911 GT3 RS",

        "https://www.firstcry.com/hot-wheels/hot-wheels-mclaren-f1hw-fan-driven-series-die-cast-mode-royal-blue/25045642/product-detail":
            "McLaren F1"
    }

    print("⭐ Checking priority products first...")

    priority_ids = set()

    # Check all six priority products
    for url, name in priority_products.items():

        id_match = re.search(r"/(\d+)/product-detail", url)

        if id_match:
            priority_ids.add(id_match.group(1))

        check_product(name, url, state)
        time.sleep(1)

    print("⭐ Priority product scan completed!")

    # Discover and check the full FirstCry catalogue
    products = discover_products()

    if not products:
        print("No products discovered. Check catalogue response.")
        return

    print("Checking remaining catalogue products...")

    for url, name in products.items():

        # Skip priority products already checked above
        id_match = re.search(r"/(\d+)/product-detail", url)

        if id_match and id_match.group(1) in priority_ids:
            continue

        check_product(name, url, state)
        time.sleep(1)

    print("🔥 Full catalogue scan completed!")



if __name__ == "__main__":
    print("🔥 HOT WHEELS FIRSTCRY BOT STARTED")
    check_catalog()



   
    
