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
KINDS = ("onsen", "sight")  # 飲食店は施設そのものの写真か確かめられないので使わない（12/5）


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
    # 近くで撮られた写真を名前で照合する方法は、別の店・建物を拾うので使わない（12/5 あけさん指摘）
    save(out, done)
    print("poi photos", len(out))


if __name__ == "__main__":
    main()
