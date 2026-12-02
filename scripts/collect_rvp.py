"""日本RV協会の公式予約サイト RV-Park.jp（web.rv-park.jp）に載っているRVパークの事実情報を集める。

/spaces/detail/{id} を順に見る。名前・住所・位置・料金の目安・利用できる車種・設備の有無だけを取り出す。
"""
from __future__ import annotations
import html, os, re, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from net import get, load, dump

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "rvp.json"
BASE = "https://web.rv-park.jp/spaces/detail/"
FAC = ["ごみ処理可能", "電源あり", "水道あり", "施設内入浴施設あり", "近隣入浴施設あり", "ペットOK", "24時間トイレあり", "ダンプステーションあり",
       "ドッグランあり", "焚火OK", "サイドオーニングＯＫ", "車外のテーブル利用ＯＫ", "Wi-Fiあり", "コインランドリーあり", "シャワーあり"]
CARS = ["フルコン", "セミフルコン", "バスコン", "キャブコン", "バンコン", "トラベルトレーラー", "軽キャンピングカー", "一般車"]


def text(s):
    s = re.sub(r"<(script|style).*?</\1>", " ", s, flags=re.S)
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ")
    return re.sub(r"[ \t　]+", " ", s)


def parse(t):
    d = {}
    m = re.search(r"<title>([^<|｜]+)", t)
    if m:
        d["name"] = html.unescape(m.group(1)).strip()
    m = re.search(r"class=['\"]title-text['\"][^>]*>\s*([^<]+)<", t)
    if m:
        d["name"] = html.unescape(m.group(1)).strip()
    for pat in (r"lat(?:itude)?['\"]?\s*[:=]\s*['\"]?(\d{2}\.\d+)", r"LatLng\(\s*(\d{2}\.\d+)\s*,\s*(\d{3}\.\d+)", r"q=(\d{2}\.\d+),(\d{3}\.\d+)",
                r"center=(\d{2}\.\d+)(?:,|%2C)(\d{3}\.\d+)", r"@(\d{2}\.\d+),(\d{3}\.\d+)"):
        m = re.search(pat, t)
        if m:
            if m.lastindex == 2:
                d["lat"], d["lng"] = float(m.group(1)), float(m.group(2))
            else:
                m2 = re.search(r"(?:lng|lon(?:gitude)?)['\"]?\s*[:=]\s*['\"]?(\d{3}\.\d+)", t)
                if m2:
                    d["lat"], d["lng"] = float(m.group(1)), float(m2.group(1))
            if "lat" in d:
                break
    # 設備・車種はアイコン画像で出ているので alt / ファイル名も残す
    d["icons"] = sorted(set(re.findall(r"<img[^>]+(?:alt|title)=['\"]([^'\"]{2,30})['\"]", t)) |
                        set(re.findall(r"/img/[^'\"]*?/([a-z0-9_\-]+)\.(?:png|svg|jpg)", t)))
    s = text(t)
    m = re.search(r"検索結果一覧\s*>\s*([^\n]+)", s)
    if m:
        d["name"] = m.group(1).strip()
    m = re.search(r"((?:北海道|東京都|京都府|大阪府|[^\s]{2,3}県)[^\s\n]{2,60})", s)
    if m:
        d["address"] = m.group(1)
    m = re.search(r"¥\s*([\d,]+)\s*〜\s*/\s*日", s)
    if m:
        d["price_from"] = int(m.group(1).replace(",", ""))
    d["cars"] = [c for c in CARS if c in s]
    d["fac"] = [f for f in FAC if f in s]
    lines = [l.strip() for l in s.split("\n") if l.strip()]
    d["text"] = "\n".join(lines)[:6000]
    return d


def main():
    data = load(OUT, {})
    miss = 0
    t0 = time.time()
    i = 0
    first = True
    while True:
        i += 1
        if time.time() - t0 > 280 * 60 or (i > 900 and miss > 200):
            break
        k = str(i)
        if k in data and "icons" in data[k]:
            miss = 0
            continue
        try:
            t = get(BASE + k, 3).decode("utf-8", "ignore")
        except Exception as ex:
            miss += 1
            continue
        if first:
            os.makedirs("work/probe2", exist_ok=True)
            open("work/probe2/rvp_detail.html", "w").write(t)
            first = False
        d = parse(t)
        if not d.get("name") or "検索" in d.get("name", "") or not d.get("address"):
            miss += 1
            continue
        miss = 0
        d["src"] = BASE + k
        d["fetched"] = time.strftime("%Y-%m-%d")
        data[k] = d
        if len(data) % 100 == 0:
            dump(OUT, data)
            if os.environ.get("GITHUB_ACTIONS"):
                subprocess.run(["bash", "scripts/save.sh", "RV-Park.jp（途中）", str(OUT), "work/probe2"])
        print(i, d.get("name"), d.get("lat"), flush=True)
    dump(OUT, data)
    print("rvp", len(data), "last id", i)


if __name__ == "__main__":
    main()
