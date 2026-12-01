"""RVパーク一覧の取り方を確かめる（一時）。"""
import re, sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from net import get
os.makedirs("work/probe", exist_ok=True)
for name, u in [("kt_park_index.html", "https://www.kurumatabi.com/park/"), ("kt_rvpark_index.html", "https://www.kurumatabi.com/park/rvpark/"),
                ("kt_sitemap.xml", "https://www.kurumatabi.com/sitemap.xml"), ("rv_wp_sitemap.xml", "https://rv-park.jp/wp-sitemap.xml"),
                ("kt_search.html", "https://www.kurumatabi.com/park/search.html"), ("kt_top.html", "https://www.kurumatabi.com/")]:
    try:
        b = get(u, delay=3); open("work/probe/" + name, "wb").write(b); print(name, len(b))
    except Exception as ex:
        print(name, ex)
