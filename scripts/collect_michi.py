"""道の駅公式ホームページ（全国「道の駅」連絡会）から、全駅の事実情報を集める。

紹介文や写真は使わない。名前・位置・住所・電話・駐車台数・営業時間・設備の有無・公式URLだけ。
robots.txt の Crawl-delay 10 を守る。途中で止まっても、次の実行で続きから取る。

  python3 scripts/collect_michi.py --budget 300   # 分
"""
from __future__ import annotations
import argparse, html, os, re, subprocess, time, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from net import get, load, dump

BASE = "https://www.michi-no-eki.jp"
ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "data" / "michi_list.json"
DETAIL = ROOT / "data" / "michi_detail.json"
DELAY = 10.5
FAC = ["ATM", "ベビーベッド", "レストラン", "軽食・喫茶", "宿泊施設", "温泉施設", "キャンプ場等", "公園", "展望台",
       "美術館・博物館", "ガソリンスタンド", "EV充電施設", "無線LAN", "シャワー", "体験施設", "観光案内", "身障者トイレ", "ショップ"]


def text(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"[ \t\r\n　]+", " ", html.unescape(s)).strip()


def crawl_list(stations: dict):
    for code in range(10, 57):
        page = 0
        while True:
            url = f"{BASE}/stations/search/{code}/all/all" + (f"?page={page}" if page else "")
            t = get(url, DELAY).decode("utf-8", "ignore")
            new = 0
            for m in re.finditer(r'class="js-data-box" data-name="([^"]*)" data-link="/stations/views/(\d+)" data-lat="([^"]*)" data-lng="([^"]*)"', t):
                name, vid, lat, lng = m.groups()
                if vid not in stations:
                    new += 1
                stations[vid] = {"id": vid, "name": html.unescape(name).replace("　", " ").strip(),
                                 "lat": float(lat) if lat else None, "lng": float(lng) if lng else None, "mne_pref": code}
            # 一覧の「県名 市町村名」
            for m in re.finditer(r'href="/stations/views/(\d+)">.*?<div class="txt">([^<]*)</div>', t, re.S):
                vid, tx = m.group(1), text(m.group(2))
                mm = re.match(r"(北海道|東京都|京都府|大阪府|\S{2,3}県)\s*(\S+)?", tx)
                if vid in stations and mm:
                    stations[vid]["pref"] = mm.group(1)
                    if mm.group(2):
                        stations[vid]["city"] = mm.group(2)
            nxt = re.search(r'class="next[^"]*"><a[^>]*href="[^"]*\?page=(\d+)"', t)
            print(code, page, "new", new, flush=True)
            if not nxt or int(nxt.group(1)) <= page or new == 0:
                break
            page = int(nxt.group(1))


def parse_detail(t: str) -> dict:
    d = {}
    for dt, dd in re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", t, re.S):
        k = text(dt)
        v = text(dd)
        if k in ("ホームページ", "ホームページ2"):
            m = re.search(r'href="(https?://[^"]+)"', dd)
            v = m.group(1) if m else ""
        if v:
            d[k] = v
    out = {}
    if "所在地" in d:
        m = re.match(r"(\d{3}-\d{4})\s*(.*)", d["所在地"])
        out["zip"], out["address"] = (m.group(1), m.group(2)) if m else ("", d["所在地"])
    if "TEL" in d:
        out["tel"] = d["TEL"]
    if "駐車場" in d:
        out["parking_text"] = d["駐車場"]
        m = re.search(r"大型[：:]\s*(\d+)", d["駐車場"]); out["park_large"] = int(m.group(1)) if m else None
        m = re.search(r"普通車?[：:]\s*(\d+)", d["駐車場"]); out["park_normal"] = int(m.group(1)) if m else None
    if "営業時間" in d:
        out["hours"] = d["営業時間"]
    out["web"] = [d[k] for k in ("ホームページ", "ホームページ2") if d.get(k)]
    if "マップコード" in d:
        out["mapcode"] = d["マップコード"]
    fac = {}
    for cls, name in re.findall(r'<li( class="off")?><img src="/assets/img/stations/facility\d+(?:_off)?\.svg"[^>]*><span>([^<]+)</span>', t):
        fac[name] = not cls
    out["facilities"] = [f for f in FAC if fac.get(f)]
    m = re.search(r"＜第(\d+)回（(\d{4})\.(\d+)）登録＞", text(t))
    if m:
        out["registered"] = f"{m.group(2)}-{int(m.group(3)):02d}"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=float, default=300, help="分")
    ap.add_argument("--relist", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    stations = load(LIST, {})
    if a.relist or not stations:
        crawl_list(stations)
        dump(LIST, stations)
    print("stations", len(stations))
    detail = load(DETAIL, {})
    todo = [k for k in stations if k not in detail]
    print("todo", len(todo))
    for i, vid in enumerate(todo):
        if time.time() - t0 > a.budget * 60:
            print("budget over"); break
        try:
            t = get(f"{BASE}/stations/views/{vid}", DELAY).decode("utf-8", "ignore")
            detail[vid] = parse_detail(t)
            detail[vid]["fetched"] = time.strftime("%Y-%m-%d")
        except Exception as ex:
            print("ERR", vid, ex)
        if i % 25 == 0:
            dump(DETAIL, detail); print(i, vid, flush=True)
        if i and i % 150 == 0 and os.environ.get("GITHUB_ACTIONS"):
            subprocess.run(["bash", "scripts/save.sh", "道の駅データ（途中）", str(LIST), str(DETAIL)])
    dump(DETAIL, detail)
    print("detail", len(detail))


if __name__ == "__main__":
    main()
