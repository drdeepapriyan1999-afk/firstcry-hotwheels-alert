
import os
import json
import requests
from bs4 import BeautifulSoup
from datetime import datetime

PRODUCTS = {
    "Hot Wheels Mazda RX-3 Turquoise": 
    "https://www.firstcry.com/hot-wheels/hot-wheels-mazda-rx-3-hw-compact-kings-series-die-cast-model-turquoise/25045658/product-detail"
}

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


def send_alert(message):
    if not BOT_TOKEN or not CHAT_ID:
        print("Telegram credentials missing!")
        return

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    try:
        response = requests.post(
            url,
            data={"chat_id": CHAT_ID, "text": message},
            timeout=20
        )
        response.raise_for_status()
        print("Telegram alert sent successfully!")

    except requests.RequestException as e:
        print("Telegram error:", e)

def find_availability(data):
    if isinstance(data, dict):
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


def check_product(name, url):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                      "AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    }

    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=30
        )
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        status = None

        for script in soup.find_all(
            "script",
            type="application/ld+json"
        ):
            try:
                data = json.loads(script.string or script.get_text())
                status = find_availability(data)

                if status:
                    break

            except (json.JSONDecodeError, TypeError):
                continue

        page_text = soup.get_text(" ", strip=True).lower()

        if "notify me" in page_text:
            status = "OUT OF STOCK"
        elif "add to cart" in page_text:
            status = "IN STOCK"

        print(datetime.now(), name, status or "UNKNOWN")

        if status == "IN STOCK":
            send_alert(
                f"🚗 HOT WHEELS STOCK ALERT!\n\n"
                f"{name}\n\n"
                f"Available on FirstCry!\n\n"
                f"{url}"
            )

    except requests.RequestException as e:
        print("Website checking error:", e)

if __name__ == "__main__":
    print("🔥 HOT WHEELS FIRSTCRY BOT STARTED")
    send_alert("🚗 TEST: Your Hot Wheels Telegram bot is connected!")

    for name, url in PRODUCTS.items():
        check_product(name, url)
