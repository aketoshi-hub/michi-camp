"""Wikimedia Commons から、スポットの写真（撮影者・ライセンスが確かめられるもの）を探す。

- 道の駅：近く（400m以内）で撮られた写真のうち、題名に駅名や「道の駅」「Michi-no-eki」「Roadside Station」を含むもの
  ＋ OpenStreetMap に Wikidata が付いていれば、その代表画像（P18）
- 非営利限定（NC）・ライセンス不明は使わない（license_rules.py）
- 画像は Commons のサムネイルURLをそのまま使い、撮影者とライセンスをページに出す

出力: data/photos.json  {sid: [{thumb, page, author, license, title}]}
"""
from __future__ import annotations

import gzip
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from net import get, load, dump  # noqa: E402
from license_rules import classify_license, strip_html, AUTO  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data"
CM = "https://commons.wikimedia.org/w/api.php"
WD = "https://www.wikidata.org/w/api.php"
UA = "michi-camp-photo-bot/0.1 (license-checked photos for a roadside-station guide; https://github.com/aketoshi-hub/michi-camp)"
SKIP = ["map", "地図", "logo", "ロゴ", "plan", "案内図", "stamp", "スタンプ", "diagram", "seal", "signboard", "route", "路線図", "標識", "sign "]
WIDTH = 800


def api(url, params):
    q = urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    return json.loads(get(f"{url}?{q}", delay=1.0, ua=UA))


def info_of(page) -> dict | None:
    ii = (page.get("imageinfo") or [None])[0]
    if not ii:
        return None
    md = ii.get("extmetadata", {})
    lic = classify_license((md.get("LicenseShortName") or {}).get("value"))
    if lic["decision"] != AUTO:
        return None
    if (md.get("Restrictions") or {}).get("value"):
        return None
    if not ii.get("mime", "").startswith("image/jpeg") and not ii.get("mime", "").startswith("image/png"):
        return None
    return {"thumb": ii.get("thumburl") or ii["url"], "page": ii.get("descriptionurl"), "title": page["title"],
            "author": strip_html((md.get("Artist") or {}).get("value"))[:80],
            "license": (md.get("LicenseShortName") or {}).get("value", "")}


def geo_photos(lat, lng, radius, names) -> list:
    j = api(CM, {"action": "query", "generator": "geosearch", "ggscoord": f"{lat}|{lng}", "ggsradius": radius,
                 "ggslimit": 50, "ggsnamespace": 6, "prop": "imageinfo", "iiprop": "url|extmetadata|mime",
                 "iiurlwidth": WIDTH})
    out = []
    for p in (j.get("query") or {}).get("pages", []):
        t = p["title"]
        tl = t.lower()
        if any(w in tl for w in SKIP):
            continue
        if not any(n and n.lower() in tl for n in names):
            continue
        i = info_of(p)
        if i:
            out.append(i)
    return out


def file_photos(files) -> list:
    if not files:
        return []
    j = api(CM, {"action": "query", "titles": "|".join("File:" + f for f in files[:20]), "prop": "imageinfo",
                 "iiprop": "url|extmetadata|mime", "iiurlwidth": WIDTH})
    return [i for i in (info_of(p) for p in (j.get("query") or {}).get("pages", [])) if i]


def wd_images(qids) -> dict:
    out = {}
    qids = list(qids)
    for i in range(0, len(qids), 50):
        j = api(WD, {"action": "wbgetentities", "ids": "|".join(qids[i:i + 50]), "props": "claims"})
        for q, ent in (j.get("entities") or {}).items():
            cl = (ent.get("claims") or {}).get("P18") or []
            out[q] = [c["mainsnak"]["datavalue"]["value"] for c in cl if c.get("mainsnak", {}).get("datavalue")][:2]
    return out


def osm_wikidata():
    """道の駅のOSM要素に付いた Wikidata（位置と名前で照合する）。"""
    rows = []
    for p in sorted((D / "raw" / "osm").glob("*.json.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for r in json.load(f):
                if r.get("wikidata") and (r.get("name") or "").startswith("道の駅"):
                    rows.append(r)
    return rows


def main():
    spots = load(D / "spots.json", [])
    photos = load(D / "photos.json", {})
    done = load(D / "photos_done.json", {})
    wdrows = osm_wikidata()
    t0 = time.time()
    targets = [s for s in spots if s["kind"] in ("michi", "rv", "sapa") and s["sid"] not in done]
    # 関東・甲信越・東海を先に
    targets.sort(key=lambda s: not s.get("focus"))
    print("targets", len(targets), flush=True)
    for n, s in enumerate(targets):
        if time.time() - t0 > 300 * 60:
            break
        try:
            names = []
            if s["kind"] == "michi":
                names = [s["short"], s["short"].replace(" ", ""), "道の駅", "michi-no-eki", "michinoeki", "michi no eki", "roadside station"]
                # 駅名だけのとき別の場所を拾わないよう、短すぎる名前は道の駅の語と組み合わせる
                if len(s["short"]) <= 2:
                    names = ["道の駅" + s["short"], "michi-no-eki", "roadside station"]
            elif s["kind"] == "rv":
                names = [re.sub(r"^(RVパーク|ＲＶパーク)\s*", "", s["name"])[:8]]
            else:
                names = [re.sub(r"(サービスエリア|パーキングエリア|SA|PA)$", "", s["name"]).strip()]
            got = geo_photos(s["lat"], s["lng"], 400, [x for x in names if len(x) >= 2])
            if s["kind"] == "michi":
                q = None
                best = 9
                for r in wdrows:
                    d = abs(r["lat"] - s["lat"]) + abs(r["lng"] - s["lng"])
                    if d < best and d < 0.01:
                        best, q = d, r["wikidata"]
                if q:
                    files = wd_images([q]).get(q, [])
                    got = file_photos(files) + got
            seen = set()
            uniq = []
            for g in got:
                if g["title"] in seen:
                    continue
                seen.add(g["title"])
                uniq.append(g)
            if uniq:
                photos[s["sid"]] = uniq[:6]
            done[s["sid"]] = len(uniq)
        except Exception as ex:
            print("ERR", s["sid"], ex, flush=True)
        if n and n % 300 == 0 and os.environ.get("GITHUB_ACTIONS"):
            dump(D / "photos.json", photos); dump(D / "photos_done.json", done)
            subprocess.run(["bash", "scripts/save.sh", "写真（途中）", "data/photos.json", "data/photos_done.json"])
        if n % 50 == 0:
            dump(D / "photos.json", photos)
            dump(D / "photos_done.json", done)
            print(n, s["sid"], len(photos), flush=True)
    dump(D / "photos.json", photos)
    dump(D / "photos_done.json", done)
    print("photos", len(photos))


if __name__ == "__main__":
    main()
