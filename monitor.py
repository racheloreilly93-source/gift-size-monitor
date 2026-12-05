import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

STATE_FILE = Path("state.json")

ITEMS = {
    "45720682430599": {
        "name": "Dairy Boy Garden Bed Sleep Set (Tomato in Blue Pinstripe)",
        "size": "L",
        "url": "https://dairyboy.com/products/garden-bed-sleep-set-tomato-in-blue-pinstripe",
    },
    "46255993225351": {
        "name": "Dairy Boy Funky Fleece (Decoy Camo in Pink)",
        "size": "XS/S",
        "url": "https://dairyboy.com/products/funky-fleece-decoy-camo-in-pink",
    },
    "42726087753813": {
        "name": "SET Cheetah Contrast Base Bra (Savannah)",
        "size": "S",
        "url": "https://setactive.co/products/aeraline-breathe-cheetah-contrast-base-bra-savannah",
        "partner": "42726088147029",
    },
    "42726088147029": {
        "name": "SET Cheetah Control Shorts (Savannah)",
        "size": "S",
        "url": "https://setactive.co/products/aeraline-breathe-cheetah-control-shorts-savannah",
        "partner": "42726087753813",
    },
    "42920697233493": {
        "name": "SET LA Scoop Bra (Birdie)",
        "size": "S",
        "url": "https://setactive.co/products/aeraline-breathe-la-scoop-bra-birdie",
        "partner": "42920698871893",
    },
    "42920698871893": {
        "name": "SET Axis Shorts (Birdie)",
        "size": "S",
        "url": "https://setactive.co/products/aeraline-breathe-axis-shorts-birdie",
        "partner": "42920697233493",
    },
}


def fetch_all():
    session = requests.Session()
    session.headers["User-Agent"] = "GiftSizeMonitor/1.0 (personal, checks every ~10 min)"
    results = {}
    for variant_id, item in ITEMS.items():
        response = session.get(item["url"] + ".js", timeout=30)
        response.raise_for_status()
        variants = {str(v["id"]): v for v in response.json()["variants"]}
        variant = variants.get(variant_id)
        if variant is None:
            raise RuntimeError(f"{item['name']}: size {item['size']} not found on page")
        if item["size"] not in variant["options"]:
            raise RuntimeError(f"{item['name']}: expected size {item['size']}, got {variant['title']}")
        if not isinstance(variant.get("available"), bool):
            raise RuntimeError(f"{item['name']}: no stock status on page")
        results[variant_id] = variant["available"]
    return results


def notify(title, message, click):
    topic = os.environ.get("NTFY_TOPIC")
    if not topic:
        print(f"NTFY_TOPIC not set; would have sent: {title} | {message}")
        return
    response = requests.post(
        f"https://ntfy.sh/{topic}",
        data=message.encode("utf-8"),
        headers={"Title": title, "Priority": "urgent", "Tags": "gift", "Click": click},
        timeout=30,
    )
    response.raise_for_status()


def alert_text(variant_id, results):
    item = ITEMS[variant_id]
    text = f"{item['name']} is back in stock in size {item['size']}."
    partner = item.get("partner")
    if partner:
        status = "IN STOCK too" if results[partner] else "still sold out"
        text += f"\nMatching piece ({ITEMS[partner]['name']}, size S): {status}."
    return text + f"\n{item['url']}?variant={variant_id}"


def main():
    if os.environ.get("TEST_ALERT") == "true":
        notify("Gift monitor test", "Test alert: gift size alerts are working.", "https://dairyboy.com")

    try:
        results = fetch_all()
    except Exception as error:
        print(f"CHECK FAILED (no stock reported): {error}")
        sys.exit(1)

    old_state = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
    new_state = {"_keepalive_month": datetime.now(timezone.utc).strftime("%Y-%m")}

    for variant_id, in_stock in results.items():
        item = ITEMS[variant_id]
        was_in_stock = old_state.get(variant_id, {}).get("in_stock", False)
        print(f"{item['name']} size {item['size']}: {'IN STOCK' if in_stock else 'sold out'}")
        if in_stock and not was_in_stock:
            notify("Back in stock!", alert_text(variant_id, results), f"{item['url']}?variant={variant_id}")
            print("  -> alert sent")
        new_state[variant_id] = {"in_stock": in_stock, "name": item["name"]}

    if new_state != old_state:
        STATE_FILE.write_text(json.dumps(new_state, indent=2) + "\n")


if __name__ == "__main__":
    main()
