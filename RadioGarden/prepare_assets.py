#!/usr/bin/env python3
"""
Download assets for the Anbernic Radio Garden 3D Globe application:
1. Cloud-free NASA Blue Marble satellite Earth texture -> earth_2048.jpg (2048x1024)
2. Complete Radio Garden global places catalog (12,800+ cities) -> places.json
"""

import json
import os
import time
import urllib.request

APP_DIR = os.path.dirname(os.path.abspath(__file__))
HEADERS = {"User-Agent": "AnbernicRadioGlobe/1.0"}

EARTH_URLS = [
    "https://raw.githubusercontent.com/turban/webgl-earth/master/images/2_no_clouds_4k.jpg",
    "https://raw.githubusercontent.com/mrdoob/three.js/dev/examples/textures/planets/earth_atmos_2048.jpg",
]
PLACES_URL = "https://radio.garden/api/ara/content/places"


def download_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def prepare_earth_texture():
    out_path = os.path.join(APP_DIR, "earth_2048.jpg")
    raw = None
    used_url = ""
    for url in EARTH_URLS:
        try:
            print(f"[1/2] Downloading satellite Earth texture: {url}")
            raw = download_bytes(url)
            used_url = url
            break
        except Exception as exc:
            print(f"      Failed ({exc}), trying fallback...")
    if not raw:
        raise RuntimeError("Could not download Earth texture")

    # Resize cleanly to 2048x1024 if Pillow is available (optimal for RG35XX H Mali GPU)
    try:
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        print(f"      Source image: {im.size[0]}x{im.size[1]} ({used_url.rsplit('/', 1)[-1]})")
        if im.size != (2048, 1024):
            im = im.resize((2048, 1024), Image.Resampling.LANCZOS)
        im.save(out_path, format="JPEG", quality=88, optimize=True)
    except Exception as exc:
        print(f"      PIL resize skipped ({exc}); saving raw texture")
        with open(out_path, "wb") as f:
            f.write(raw)

    print(f"      Saved {out_path} ({os.path.getsize(out_path) / 1024:.1f} KB)")


def prepare_places():
    print(f"[2/2] Downloading global Radio Garden places from {PLACES_URL}...")
    raw = download_bytes(PLACES_URL)
    data = json.loads(raw.decode("utf-8", "ignore"))
    plist = data.get("data", {}).get("list", [])

    # Keep compact fields: [id, title, country, lon, lat, size]
    # Sort descending by size so biggest cities get priority & clean ordering
    places = []
    for p in plist:
        geo = p.get("geo")
        if not geo or len(geo) < 2:
            continue
        lon, lat = float(geo[0]), float(geo[1])
        places.append({
            "id": p.get("id", ""),
            "title": p.get("title", ""),
            "country": p.get("country", ""),
            "lon": round(lon, 4),
            "lat": round(lat, 4),
            "size": int(p.get("size", 1)),
        })

    places.sort(key=lambda x: (-x["size"], x["title"].lower()))
    out_path = os.path.join(APP_DIR, "places.json")
    payload = {
        "source": PLACES_URL,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(places),
        "places": places,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

    countries = len({p["country"] for p in places if p["country"]})
    total_stations = sum(p["size"] for p in places)
    print(f"      Saved {out_path} ({os.path.getsize(out_path) / 1024:.1f} KB)")
    print(f"      Cities: {len(places)}, Countries: {countries}, Approx stations: {total_stations}")


def main():
    os.makedirs(APP_DIR, exist_ok=True)
    prepare_earth_texture()
    prepare_places()


if __name__ == "__main__":
    main()
