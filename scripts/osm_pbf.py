"""Geofabrik の地域別OSMデータ（.osm.pbf）を丸ごと落とし、osmium で必要な施設だけ抜き出す。

Overpass API が混んでいて取れないときの本命。地域ごとに data/raw/osm/r-<地域>.json.gz を作る。
データは © OpenStreetMap contributors（ODbL）。

  python3 scripts/osm_pbf.py kanto
"""
from __future__ import annotations
import gzip, json, subprocess, sys, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from collect_osm import KEEP  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "raw" / "osm"
FILTERS = [
    "nwr/amenity=public_bath,restaurant,cafe,fast_food,food_court,marketplace,sanitary_dump_station,parking,place_of_worship",
    "nwr/natural=hot_spring,beach,waterfall,peak,cape,gorge",
    "nwr/leisure=spa,dog_park,park,nature_reserve",
    "nwr/shop=supermarket,convenience,laundry,farm,seafood",
    "nwr/dog",
    "nwr/tourism=attraction,viewpoint,museum,zoo,aquarium,theme_park,gallery,caravan_site,camp_site",
    "nwr/historic=castle,ruins,monument,archaeological_site",
    "nwr/waterway=waterfall",
    "nwr/highway=services,rest_area",
]


def wanted(t: dict) -> bool:
    name = t.get("name") or t.get("name:ja")
    a, le, to, na, hi = (t.get(k, "") for k in ("amenity", "leisure", "tourism", "natural", "historic"))
    if a == "parking":
        try:
            cap = int(str(t.get("capacity", "0")).split(";")[0])
        except ValueError:
            cap = 0
        return cap >= 80 or t.get("hgv") in ("yes", "designated") or "capacity:bus" in t
    if a == "place_of_worship":
        return bool(name and t.get("wikidata"))
    if a in ("restaurant", "cafe", "fast_food", "food_court", "marketplace"):
        return bool(name)
    if na in ("peak", "cape", "gorge"):
        return bool(name and t.get("wikidata"))
    if na in ("hot_spring", "beach", "waterfall") or le in ("park", "nature_reserve") or hi or to in (
            "attraction", "viewpoint", "museum", "zoo", "aquarium", "theme_park", "gallery") or t.get("waterway") == "waterfall":
        return bool(name)
    return True


def centroid(g):
    pts = []

    def walk(c):
        if isinstance(c[0], (int, float)):
            pts.append(c)
        else:
            for x in c:
                walk(x)
    walk(g["coordinates"])
    if not pts:
        return None
    return sum(p[1] for p in pts) / len(pts), sum(p[0] for p in pts) / len(pts)


def main():
    region = sys.argv[1]
    pbf = Path(f"/tmp/{region}.osm.pbf")
    if not pbf.exists():
        url = f"https://download.geofabrik.de/asia/japan/{region}-latest.osm.pbf"
        print("download", url, flush=True)
        for _ in range(6):
            r = subprocess.run(["curl", "-fL", "--retry", "8", "--retry-all-errors", "-C", "-", "-o", str(pbf), url])
            if r.returncode == 0:
                break
    subprocess.run(["osmium", "tags-filter", "-O", "-o", f"/tmp/{region}-f.osm.pbf", str(pbf), *FILTERS], check=True)
    subprocess.run(["osmium", "export", "-O", "-f", "geojsonseq", "--add-unique-id=type_id", "-o", f"/tmp/{region}.geojsonseq",
                    f"/tmp/{region}-f.osm.pbf"], check=True)
    rows = []
    seen = set()
    with open(f"/tmp/{region}.geojsonseq", encoding="utf-8") as f:
        for line in f:
            line = line.strip().lstrip("\x1e")
            if not line:
                continue
            ft = json.loads(line)
            t = ft.get("properties") or {}
            uid = ft.get("id") or t.get("@id", "")
            if not uid or uid in seen or not wanted(t):
                continue
            c = centroid(ft["geometry"])
            if not c:
                continue
            seen.add(uid)
            # n123 / w123 / r123 にそろえる（osmium の type_id は "n123" か "a246"（面）形式）
            if uid[0] == "a":
                num = int(uid[1:])
                uid = ("w" if num % 2 == 0 else "r") + str(num // 2)
            rows.append({"osm": uid, "lat": round(c[0], 6), "lng": round(c[1], 6), **{k: t[k] for k in KEEP if k in t}})
    # 面（a）とその元の線（w）が両方出ることがあるので重複を除く
    uniq = {}
    for r in rows:
        uniq.setdefault(r["osm"], r)
    OUT.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUT / f"r-{region}.json.gz", "wt", encoding="utf-8") as f:
        json.dump(list(uniq.values()), f, ensure_ascii=False)
    print(region, len(uniq))


if __name__ == "__main__":
    main()
