import os, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from net import get
os.makedirs("work/probe2", exist_ok=True)
for name, u in [("web_search.html", "https://web.rv-park.jp/search"), ("web_robots.txt", "https://web.rv-park.jp/robots.txt"),
                ("web_search2.html", "https://web.rv-park.jp/search?page=2"), ("web_top.html", "https://web.rv-park.jp/")]:
    try:
        b = get(u, delay=3); open("work/probe2/" + name, "wb").write(b); print(name, len(b))
    except Exception as ex:
        print(name, ex)
t = open("work/probe2/web_search.html", encoding="utf-8", errors="ignore").read()
links = sorted(set(re.findall(r'href="([^"]*(?:park|facility|spot|detail)[^"]*)"', t)))
print(links[:40])
for i, u in enumerate([l for l in links if re.search(r"\d", l)][:2]):
    if u.startswith("/"):
        u = "https://web.rv-park.jp" + u
    try:
        open(f"work/probe2/web_park_{i}.html", "wb").write(get(u, delay=3))
    except Exception as ex:
        print(u, ex)
