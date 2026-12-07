"""各道の駅の公式サイトから、連絡用のメールアドレスを集める（写真の許可依頼用、12/7）。
トップページと、同じサイト内の「お問い合わせ・会社概要・アクセス」らしいページを最大4つ読む。
結果は公開リポジトリに入れず、Actions の成果物（artifact）として保存する。
"""
from __future__ import annotations
import json, re, sys, urllib.parse, html
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from net import get  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EM = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
LINKW = re.compile(r"(contact|inquiry|toiawase|otoiawase|お問い?合わ?せ|問合せ|会社概要|運営|access|アクセス|about|info)", re.I)
BADEM = re.compile(r"(\.(png|jpg|gif|webp|svg)$|example|sentry|wixpress|@2x|domain\.)", re.I)


def text(url):
    b = get(url, delay=2.0, timeout=30, tries=2)
    for enc in ("utf-8", "cp932", "euc-jp"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode("utf-8", "ignore")


def emails(t):
    t = html.unescape(t).replace("＠", "@").replace("(at)", "@").replace("[at]", "@")
    return {e.strip(".").lower() for e in EM.findall(t) if not BADEM.search(e)}


def one(item):
    sid, urls = item
    found, forms, seen = set(), [], set()
    for u in urls[:2]:
        try:
            t = text(u)
        except Exception as ex:
            continue
        seen.add(u)
        found |= emails(t)
        host = urllib.parse.urlparse(u).netloc
        links = []
        for href, label in re.findall(r'<a[^>]+href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', t, re.S | re.I):
            full = urllib.parse.urljoin(u, href)
            if full.startswith("mailto:"):
                found |= emails(full)
                continue
            if urllib.parse.urlparse(full).netloc == host and LINKW.search(href + " " + re.sub("<[^>]+>", "", label)):
                links.append(full)
        for l in list(dict.fromkeys(links))[:4]:
            if l in seen:
                continue
            seen.add(l)
            try:
                lt = text(l)
            except Exception:
                continue
            found |= emails(lt)
            if re.search(r"<form", lt, re.I) and re.search(r"(お問い?合わ?せ|contact)", lt, re.I):
                forms.append(l)
    return sid, {"emails": sorted(found), "forms": forms[:2], "web": urls[:2]}


def main():
    det = json.load(open(ROOT / "data" / "michi_detail.json", encoding="utf-8"))
    items = [("m" + k, [w for w in (v.get("web") or []) if w.startswith("http")]) for k, v in det.items()]
    items = [x for x in items if x[1]]
    out = {}
    with ThreadPoolExecutor(8) as ex:
        for n, (sid, r) in enumerate(ex.map(one, items)):
            out[sid] = r
            if n % 100 == 0:
                print(n, sum(1 for v in out.values() if v["emails"]), flush=True)
    Path("contacts.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("done", len(out), "with email", sum(1 for v in out.values() if v["emails"]))


if __name__ == "__main__":
    main()
