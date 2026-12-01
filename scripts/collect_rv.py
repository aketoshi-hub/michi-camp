"""くるま旅クラブ（日本RV協会の会員向け情報サイト）から、車中泊を受け入れる施設の事実情報を集める。

対象：RVパーク、湯YOUパーク、RVパーク公認キャンプ場、くるま旅パーク、民泊パークなど
「車中泊できる」と施設が明示している場所だけ。紹介文はコピーせず、可否・料金・時間などの事実だけ使う。
"""
from __future__ import annotations
import html, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from net import get, load, dump

BASE = "https://www.kurumatabi.com"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "rv.json"
TYPES = {"rvpark": "RVパーク", "yypark": "湯YOUパーク", "campjrva": "RVパーク公認キャンプ場", "camp3000": "キャンプ場（車中泊可）",
         "kurumatabipark": "くるま旅パーク", "minpark": "民泊パーク", "gourmet": "グルメパーク"}
INDEX = ["/park/hokkaidou/", "/park/tohoku/", "/park/kantou/", "/park/hokuriku/", "/park/toukai/", "/park/kansai/",
         "/park/chugoku/", "/park/shikoku/", "/park/kyushu/", "/rvpark/", "/yypark/", "/yypark/list.html", "/kurumatabipark/",
         "/minpark/", "/sitemap.xml"]


def text(s: str) -> str:
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    lines = [re.sub(r"[ \t　]+", " ", l).strip() for l in s.split("\n")]
    return "\n".join(l for l in lines if l)


def links(t: str) -> set:
    out = set()
    for typ, pid in re.findall(r"/park/([a-z0-9]+)/(\d+)\.html", t):
        if typ in TYPES:
            out.add((typ, pid))
    return out


def parse(t: str) -> dict:
    d: dict = {}
    m = re.search(r'<h3 class="commonIcoTitle">.*?<span>([^<]+)</span><span class="label">([^<]+)</span>', t, re.S)
    if m:
        d["name"] = html.unescape(m.group(1)).replace("　", " ").strip()
        d["label"] = m.group(2).strip()
    m1 = re.search(r"lat='([\d.]+)'", t); m2 = re.search(r"lon='([\d.]+)'", t)
    if m1 and m2 and float(m1.group(1)) > 0:
        d["lat"], d["lng"] = float(m1.group(1)), float(m2.group(1))
    # 見出しごとに dt/dd を拾う
    parts = re.split(r'<h3 class="commonIcoTitle">', t)
    sec = {}
    baths = []
    for p in parts[1:]:
        title = text(re.search(r"<span>([^<]+)</span>", p).group(1)) if re.search(r"<span>([^<]+)</span>", p) else "?"
        pairs = re.findall(r"<dt>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", p, re.S)
        if title == "最寄の入浴施設":
            cur = {}
            for k, v in pairs:
                k = text(k)
                if k == "入浴施設名" and cur:
                    baths.append(cur); cur = {}
                cur[k] = text(v)[:400]
            if cur:
                baths.append(cur)
            continue
        if title == "周辺施設について":
            d["stores"] = [text(x)[:120] for x in re.findall(r'<h3 class="storeTitle">(.*?)</h3>', p, re.S)][:12]
            continue
        for k, v in pairs:
            sec[text(k)] = text(v)[:1200]
    d["info"] = sec
    d["baths"] = baths
    return d


def main():
    data = load(OUT, {})
    found = set()
    for path in INDEX:
        try:
            found |= links(get(BASE + path, 3).decode("utf-8", "ignore"))
        except Exception as ex:
            print("index err", path, ex)
    print("found", len(found), flush=True)
    t0 = time.time()
    for i, (typ, pid) in enumerate(sorted(found)):
        key = f"{typ}-{pid}"
        if key in data and data[key].get("fetched"):
            continue
        if time.time() - t0 > 250 * 60:
            break
        url = f"{BASE}/park/{typ}/{pid}.html"
        try:
            d = parse(get(url, 3).decode("utf-8", "ignore"))
            d.update({"type": typ, "type_ja": TYPES[typ], "src": url, "fetched": time.strftime("%Y-%m-%d")})
            data[key] = d
        except Exception as ex:
            print("ERR", url, ex)
        if i % 20 == 0:
            dump(OUT, data); print(i, key, flush=True)
    dump(OUT, data)
    print("rv", len(data))


if __name__ == "__main__":
    main()
