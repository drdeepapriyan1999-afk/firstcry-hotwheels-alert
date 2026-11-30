
import requests
from bs4 import BeautifulSoup

URL = "https://www.firstcry.com/hotwheels/0/0/113"

def check_hotwheels():
    headers = {
        "User-Agent": "Mozilla/5.0"
    }

    print("Checking FirstCry Hot Wheels stock...")

    response = requests.get(
        URL,
        headers=headers,
        timeout=30
    )

    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    print("Website:", response.status_code)
    print("Page title:", soup.title.get_text(strip=True)
          if soup.title else "Not found")

    found = set()

    for link in soup.find_all("a", href=True):
        name = link.get_text(" ", strip=True)

        if "hot wheels" in name.lower():
            product_url = link["href"]

            if product_url.startswith("/"):
                product_url = (
                    "https://www.firstcry.com" + product_url
                )

            if product_url.startswith("http"):
                found.add((name, product_url))

    print("Hot Wheels products detected:", len(found))

    for name, product_url in sorted(found):
        print("\nProduct:", name)
        print("Link:", product_url)

if __name__ == "__main__":
    check_hotwheels()
