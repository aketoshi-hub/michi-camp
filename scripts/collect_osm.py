"""OpenStreetMap（Overpass API）から、スポット候補と周辺施設を都道府県ごとに集める。

出力は data/osm/<JIS番号>.json（必要な項目だけに絞る）。データは © OpenStreetMap contributors（ODbL）。
"""
from __future__ import annotations
import gzip, json, os, subprocess, sys, time, urllib.parse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from net import get, dump

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "raw" / "osm"
EPS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
       "https://overpass.private.coffee/api/interpreter"]

PREFS = ["北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県", "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県",
         "東京都", "神奈川県", "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県", "静岡県", "愛知県", "三重県",
         "滋賀県", "京都府", "大阪府", "兵庫県", "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県", "広島県", "山口県", "徳島県",
         "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県", "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県"]

SEL = """
nwr["amenity"="public_bath"](area.a);
nwr["natural"="hot_spring"]["name"](area.a);
nwr["leisure"="spa"](area.a);
nwr["amenity"~"^(restaurant|cafe|fast_food|food_court)$"]["name"](area.a);
nwr["shop"~"^(supermarket|convenience|laundry|farm|seafood)$"](area.a);
nwr["amenity"="marketplace"]["name"](area.a);
nwr["leisure"="dog_park"](area.a);
nwr["leisure"~"^(park|nature_reserve)$"]["name"](area.a);
nwr["natural"="beach"]["name"](area.a);
nwr["dog"~"^(yes|leashed|outside)$"](area.a);
nwr["tourism"~"^(attraction|viewpoint|museum|zoo|aquarium|theme_park|gallery)$"]["name"](area.a);
nwr["historic"~"^(castle|ruins|monument|archaeological_site)$"]["name"](area.a);
nwr["natural"~"^(waterfall|peak|cape|gorge)$"]["name"]["wikidata"](area.a);
nwr["waterway"="waterfall"]["name"](area.a);
nwr["amenity"="place_of_worship"]["name"]["wikidata"](area.a);
nwr["tourism"~"^(caravan_site|camp_site)$"](area.a);
nwr["name"~"RVパーク|ＲＶパーク|オートキャンプ|車中泊"](area.a);
nwr["amenity"="sanitary_dump_station"](area.a);
nwr["amenity"="parking"]["capacity"](if: t["capacity"] >= 80)(area.a);
nwr["amenity"="parking"]["hgv"~"yes|designated"](area.a);
nwr["amenity"="parking"]["capacity:bus"](area.a);
nwr["highway"~"^(services|rest_area)$"](area.a);
nwr["name"~"^道の駅"](area.a);
"""

KEEP = ["name", "name:ja", "amenity", "shop", "leisure", "tourism", "historic", "natural", "waterway", "highway", "opening_hours",
        "website", "contact:website", "phone", "contact:phone", "cuisine", "dog", "bath:type", "fee", "capacity", "capacity:hgv",
        "capacity:bus", "hgv", "caravans", "motorhome", "wikidata", "wikipedia", "brand", "operator", "addr:full", "addr:province",
        "addr:city", "addr:quarter", "addr:neighbourhood", "addr:block_number", "addr:housenumber", "religion", "access",
        "maxlength", "maxheight", "toilets", "drinking_water", "power_supply", "shower", "check_in", "check_out", "image",
        "description", "description:ja", "parking", "surface"]


GROUPS = None


def groups():
    lines = [l for l in SEL.strip().split("\n") if l.strip()]
    food = [l for l in lines if "restaurant" in l]
    shop = [l for l in lines if '"shop"' in l or "marketplace" in l]
    rest = [l for l in lines if l not in food and l not in shop]
    half = len(rest) // 2
    return [food, shop, rest[:half], rest[half:]]


def fetch_one(pref: str, sel: str) -> list:
    q = f'[out:json][timeout:400];area["name"="{pref}"]["admin_level"="4"]->.a;({sel});out tags center qt;'
    data = urllib.parse.urlencode({"data": q}).encode()
    last = None
    for n, ep in enumerate(EPS * 3):
        try:
            b = get(ep, delay=5, timeout=500, tries=1, data=data)
            j = json.loads(b)
            if j.get("remark") and ("error" in j["remark"].lower() or "timed out" in j["remark"].lower()):
                raise RuntimeError(j["remark"])
            return j["elements"]
        except Exception as ex:
            last = ex
            print("  retry", ep, ex, flush=True)
            time.sleep(30 + 30 * n)
    raise RuntimeError(last)


def fetch(pref: str) -> list:
    out = []
    for g in groups():
        out += fetch_one(pref, "\n".join(g))
        time.sleep(5)
    return out


def slim(e: dict) -> dict | None:
    lat = e.get("lat") or (e.get("center") or {}).get("lat")
    lon = e.get("lon") or (e.get("center") or {}).get("lon")
    if lat is None:
        return None
    t = e.get("tags", {})
    return {"osm": f"{e['type'][0]}{e['id']}", "lat": round(lat, 6), "lng": round(lon, 6),
            **{k: t[k] for k in KEEP if k in t}}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1:]
    focus = ["東京都", "神奈川県", "埼玉県", "千葉県", "茨城県", "栃木県", "群馬県", "山梨県", "長野県", "新潟県", "静岡県", "愛知県", "岐阜県", "三重県"]
    order = sorted(enumerate(PREFS, 1), key=lambda x: (x[1] not in focus, x[0]))
    for i, pref in order:
        if only and pref not in only:
            continue
        p = OUT / f"{i:02d}.json.gz"
        if p.exists():
            continue
        t0 = time.time()
        try:
            els = fetch(pref)
        except Exception as ex:
            print("SKIP", pref, ex, flush=True)
            continue
        rows = [r for r in (slim(e) for e in els) if r]
        with gzip.open(p, "wt", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False)
        print(pref, len(rows), f"{time.time()-t0:.0f}s", flush=True)
        if i % 8 == 0 and os.environ.get("GITHUB_ACTIONS") and not os.environ.get("NOSAVE"):
            subprocess.run(["bash", "scripts/save.sh", "OSMデータ（途中）", str(OUT)])
        time.sleep(10)


if __name__ == "__main__":
    main()
