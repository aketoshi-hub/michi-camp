import os, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from net import get
os.makedirs("work/probe2", exist_ok=True)
for name, u in [("post1.xml", "https://rv-park.jp/wp-sitemap-posts-post-1.xml"), ("page1.xml", "https://rv-park.jp/wp-sitemap-posts-page-1.xml"),
                ("cat.xml", "https://rv-park.jp/wp-sitemap-taxonomies-category-1.xml"), ("top.html", "https://rv-park.jp/"),
                ("search.html", "https://rv-park.jp/?s=")]:
    try:
        b = get(u, delay=3); open("work/probe2/" + name, "wb").write(b); print(name, len(b))
    except Exception as ex:
        print(name, ex)
t = open("work/probe2/post1.xml", encoding="utf-8", errors="ignore").read() if os.path.exists("work/probe2/post1.xml") else ""
locs = re.findall(r"<loc>([^<]+)", t)
print(len(locs), locs[:5])
for i, u in enumerate(locs[:3]):
    try:
        open(f"work/probe2/post_{i}.html", "wb").write(get(u, delay=3))
    except Exception as ex:
        print(u, ex)
