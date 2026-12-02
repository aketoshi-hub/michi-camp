"""近くの温泉・食事処・寄り道先（各スポットで上位3件）の写真を Wikimedia Commons から探す。

- OSM に Wikidata があれば代表画像（P18）
- なければ、その場所の150m以内で撮られ、題名に施設名を含む写真
- 非営利限定（NC）・ライセンス不明は使わない（license_rules.py）。撮影者とライセンスをページに出す

出力: data/poi_photos.json {osm_id: {thumb, page, author, license}}、data/poi_photos_done.json
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from net import load, dump  # noqa: E402
from photos import geo_photos, file_photos, wd_images  # noqa: E402
import photos as P  # noqa: E402

P.WIDTH = 480
ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data"
KINDS = ("onsen", "food", "sight")


def slim(i):
    return {k: i[k] for k in ("thumb", "page", "author", "license")}


def save(out, done, msg=None):
    dump(D / "poi_photos.json", out)
    dump(D / "poi_photos_done.json", done)
    if msg and os.environ.get("GITHUB_ACTIONS"):
        subprocess.run(["bash", "scripts/save.sh", msg, "data/poi_photos.json", "data/poi_photos_done.json"])


def main():
    spots = load(D / "spots.json", [])
    out = load(D / "poi_photos.json", {})
    done = load(D / "poi_photos_done.json", {})
    pois = {}
    for s in sorted(spots, key=lambda s: not s.get("focus")):
        for k in KINDS:
            for p in (s.get("nearby") or {}).get(k, [])[:3]:
                if p["osm"] not in pois:
                    pois[p["osm"]] = (p, s.get("focus", False))
    t0 = time.time()
    # 1) Wikidata の代表画像
    wd = {o: p["wikidata"] for o, (p, _) in pois.items() if p.get("wikidata") and o not in done}
    print("wikidata", len(wd), flush=True)
    qids = sorted(set(wd.values()))
    imgs = {}
    for i in range(0, len(qids), 50):
        try:
            imgs.update(wd_images(qids[i:i + 50]))
        except Exception as ex:
            print("ERR wd", ex, flush=True)
    for n, (o, q) in enumerate(wd.items()):
        files = imgs.get(q) or []
        if files:
            try:
                got = file_photos(files[:1])
                if got:
                    out[o] = slim(got[0])
            except Exception as ex:
                print("ERR file", o, ex, flush=True)
        if o in out or not files:
            done[o] = 1
        if n % 200 == 0:
            print("wd", n, len(out), flush=True)
            save(out, done)
    save(out, done, "寄り道先などの写真（Wikidata）")
    # 2) 近くで撮られた写真（施設名で照合）
    rest = [(o, p) for o, (p, f) in sorted(pois.items(), key=lambda x: not x[1][1]) if o not in done]
    print("geo", len(rest), flush=True)
    for n, (o, p) in enumerate(rest):
        if time.time() - t0 > 300 * 60:
            break
        name = re.sub(r"\s+", "", p["name"])
        names = [name]
        short = re.sub(r"(温泉|の湯|日帰り温泉|店|本店)$", "", name)
        if len(short) >= 3:
            names.append(short)
        try:
            got = geo_photos(p["lat"], p["lng"], 150, [x for x in names if len(x) >= 2])
            if got:
                out[o] = slim(got[0])
            done[o] = 1
        except Exception as ex:
            print("ERR", o, ex, flush=True)
        if n % 100 == 0:
            print("geo", n, len(out), flush=True)
            save(out, done)
        if n and n % 1000 == 0:
            save(out, done, "寄り道先などの写真（途中）")
    save(out, done)
    print("poi photos", len(out))


if __name__ == "__main__":
    main()
