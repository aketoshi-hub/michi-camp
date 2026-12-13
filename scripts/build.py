"""data/spots.json から静的サイトを public/ に作る。

  python3 scripts/build.py            # 試作（検索エンジンに載せない）
  python3 scripts/build.py --public   # 一般公開
"""
from __future__ import annotations

import html
import json
import re
import shutil
import sys
import urllib.parse
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public"
DATA = ROOT / "data"
SITE_URL = "https://michi-camp.pages.dev"
SITE_NAME = "くるま旅 道の駅しるべ"
TAGLINE = "キャンピングカーで行く 道の駅とRVパーク"
KIBA_URL = "https://kiba-meguri.pages.dev"
INDEXNOW_KEY = "7948e4759b1f498295e38b6277120728"
ALL = []  # 近くの道の駅を探すための全スポット（main で入れる）
KIBA = []  # 姉妹サイト 気場めぐりの場所（data/kiba.json）
PUBLIC = "--private" not in sys.argv  # 12/3 あけさんの指示で検索に公開

PREFS = ["北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県", "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県",
         "東京都", "神奈川県", "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県", "静岡県", "愛知県", "三重県",
         "滋賀県", "京都府", "大阪府", "兵庫県", "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県", "広島県", "山口県", "徳島県",
         "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県", "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県"]
AREAS = [("関東", ["茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県"]),
         ("甲信越", ["山梨県", "長野県", "新潟県"]),
         ("静岡・名古屋周辺", ["静岡県", "愛知県", "岐阜県", "三重県"]),
         ("北海道", ["北海道"]),
         ("東北", ["青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県"]),
         ("北陸", ["富山県", "石川県", "福井県"]),
         ("近畿", ["滋賀県", "京都府", "大阪府", "兵庫県", "奈良県", "和歌山県"]),
         ("中国", ["鳥取県", "島根県", "岡山県", "広島県", "山口県"]),
         ("四国", ["徳島県", "香川県", "愛媛県", "高知県"]),
         ("九州・沖縄", ["福岡県", "佐賀県", "長崎県", "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県"])]
FOCUS_AREAS = {"関東", "甲信越", "静岡・名古屋周辺"}
AREA_OF = {p: a for a, ps in AREAS for p in ps}
KIND = {  # 表示名, 色, 短い説明
    "michi": ("道の駅", "#0ca678"),
    "rv": ("泊まれる施設", "#ff6b3d"),
    "camp": ("RV・オートキャンプ場", "#f08c00"),
    "sapa": ("SA・PA", "#2f80ed"),
    "parking": ("大きめの駐車場", "#8e6cd8"),
}
e = html.escape


def pref_no(p):
    return PREFS.index(p) + 1 if p in PREFS else 0


def gq(name, lat, lng):
    return f"https://www.google.com/maps/search/{urllib.parse.quote(name)}/@{lat},{lng},16z"


def gdir(lat, lng):
    return f"https://www.google.com/maps/dir/?api=1&destination={lat},{lng}"


DAYS = {"Mo": "月", "Tu": "火", "We": "水", "Th": "木", "Fr": "金", "Sa": "土", "Su": "日", "PH": "祝"}


def oh_ja(s):
    if not s:
        return ""
    if s.strip() == "24/7":
        return "24時間"
    t = s
    for k, v in DAYS.items():
        t = re.sub(rf"\b{k}\b", v, t)
    t = t.replace(" off", " 休み").replace("off", "休み").replace("; ", " ／ ").replace(";", " ／ ").replace(",", "・")
    t = re.sub(r"(\D)-(\D)", r"\1〜\2", t)
    t = t.replace("closed", "休み")
    return t


def km_txt(k):
    return f"{int(k * 1000)}m" if k < 1 else f"{k:.1f}km"


CSS = """
:root{color-scheme:light;--bg:#ffffff;--bg2:#f1f6ff;--ink:#1d2440;--ink2:#5b6480;--line:#e2e8f3;--card:#ffffff;--green:#0ca678;--orange:#ff6b3d;
--blue:#2f80ed;--yellow:#ffc933;--pink:#ff5c8a;--warn:#e03131;--ok:#0ca678;
--pop:linear-gradient(90deg,#ff6b3d,#ffc933 35%,#0ca678 65%,#2f80ed)}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font-family:"Noto Sans JP",system-ui,-apple-system,sans-serif;line-height:1.75;font-size:16px}
a{color:var(--blue)}
header.site{position:sticky;top:0;z-index:50;background:rgba(255,255,255,.94);backdrop-filter:blur(6px);box-shadow:0 2px 10px rgba(29,36,64,.06)}
header.site:after{content:"";display:block;height:4px;background:var(--pop)}
header.site .in{max-width:1100px;margin:0 auto;padding:8px 16px;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.logo{font-weight:900;font-size:19px;color:var(--orange);text-decoration:none;letter-spacing:.04em;line-height:1.2}
.logo small{display:block;font-size:10px;font-weight:400;color:var(--ink2);letter-spacing:.06em}
nav.main{display:flex;gap:2px;margin-left:auto;flex-wrap:wrap}
nav.main a{color:var(--ink);text-decoration:none;font-size:14px;padding:6px 10px;border-radius:999px}
nav.main a{font-weight:700}nav.main a:hover{background:#fff3c4}
main{max-width:1100px;margin:0 auto;padding:0 16px 64px}
.hero{margin:18px -4px 6px;padding:26px 20px 18px;border-radius:24px;background:radial-gradient(circle at 92% 12%,#ffe066 0 60px,transparent 61px),linear-gradient(135deg,#fff4cc 0%,#ffe3ec 45%,#dff0ff 100%)}
.hero h1{font-size:clamp(26px,6vw,40px);line-height:1.35;margin:0 0 10px}
.hero p{color:#3d4566;margin:0 0 6px;max-width:720px}
.stats{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}
.stats div{background:#fff;border:0;box-shadow:0 2px 8px rgba(29,36,64,.08);border-radius:14px;padding:8px 12px;font-size:13px;color:var(--ink2)}
.stats b{display:block;font-size:22px;color:var(--orange)}.stats div:nth-child(2) b{color:var(--green)}.stats div:nth-child(3) b{color:var(--blue)}.stats div:nth-child(4) b{color:#8e6cd8}
.search{position:relative;margin:16px 0 8px}
.search input{width:100%;font-size:17px;padding:14px 16px;border-radius:14px;border:3px solid var(--blue);box-shadow:0 4px 14px rgba(47,128,237,.15);background:var(--card);color:var(--ink);font-family:inherit}
.panel{background:var(--bg2);border:0;border-radius:16px;padding:12px 14px;margin:10px 0 16px}
.lab{font-size:12px;color:var(--ink2);font-weight:700;margin:6px 0 2px}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin:4px 0 6px}
.chip{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:6px 12px;font-size:13px;cursor:pointer;font-family:inherit;text-decoration:none;line-height:1.3}
.chip.on{background:var(--blue);color:#fff;border-color:var(--blue);font-weight:700}
.chip.focus{border-color:var(--orange);color:var(--orange);font-weight:700}
.chip.focus.on{background:var(--orange);color:#fff}
.count{font-size:14px;color:var(--ink2);margin:6px 0 10px}.count b{font-size:20px;color:var(--ink)}
.list{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}
.card{display:flex;gap:12px;background:var(--card);border:1px solid var(--line);box-shadow:0 2px 8px rgba(29,36,64,.05);transition:transform .15s,box-shadow .15s;border-left:5px solid var(--c);border-radius:14px;padding:10px 12px;text-decoration:none;color:var(--ink)}
.card:hover{transform:translateY(-2px);box-shadow:0 8px 18px rgba(29,36,64,.12)}
.card .ph{flex:0 0 84px;height:84px;border-radius:10px;background:var(--bg2) center/cover no-repeat}
.card .nm{font-weight:700;line-height:1.4}
.card .sub{font-size:12px;color:var(--ink2)}
.card .ic{display:flex;gap:4px;flex-wrap:wrap;margin-top:4px}
.ic span{font-size:11px;border-radius:5px;padding:1px 6px;background:var(--bg2);color:var(--ink2)}
.ic span.g{background:color-mix(in srgb,var(--green) 16%,transparent);color:var(--green)}
.ic span.o{background:color-mix(in srgb,var(--orange) 16%,transparent);color:var(--orange)}
.kb{display:inline-block;font-size:11px;font-weight:700;color:#fff;background:var(--c);border-radius:4px;padding:0 6px;margin-right:4px}
.more{display:block;margin:16px auto;padding:12px 28px;border-radius:999px;border:0;background:var(--orange);color:#fff;font-weight:700;box-shadow:0 4px 12px rgba(255,107,61,.3);font-size:15px;cursor:pointer;font-family:inherit}
.area-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px;margin:12px 0 24px}
.area{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px}
.area h3{margin:0 0 6px;font-size:16px}.area.f{border-color:var(--orange);border-width:2px;background:#fff8f3}
.area a{display:inline-block;margin:2px 8px 2px 0;font-size:14px}
h2.sec{font-size:21px;margin:30px 0 8px}h2.sec:after{content:"";display:block;width:56px;height:5px;border-radius:3px;background:var(--pop);margin-top:4px}
/* スポット */
.sp-head{padding:20px 0 6px}
.sp-head h1{font-size:clamp(24px,5.5vw,36px);margin:4px 0;line-height:1.35}
.sp-head .where{color:var(--ink2);font-size:14px}
.gallery{display:flex;gap:8px;overflow-x:auto;scroll-snap-type:x mandatory;margin:10px -16px;padding:0 16px}
.gallery figure{margin:0;flex:0 0 min(86%,520px);scroll-snap-align:start}
.gallery img{width:100%;aspect-ratio:3/2;object-fit:cover;border-radius:12px;background:var(--bg2)}
.gallery figcaption{font-size:10px;color:var(--ink2);line-height:1.4;margin-top:2px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px;margin:14px 0}
.tile{background:var(--bg2);border:0;border-radius:12px;padding:8px 10px}
.tile .k{font-size:11px;color:var(--ink2)}.tile .v{font-weight:700;line-height:1.4}
.tile .v small{font-weight:400;font-size:12px;color:var(--ink2)}
.btns{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px;margin:12px 0}
.btn{display:flex;justify-content:center;align-items:center;padding:12px;border-radius:12px;border:1px solid var(--ink);color:var(--ink);background:var(--card);text-decoration:none;font-weight:700;font-size:15px}
.btn.pri{background:var(--orange);border-color:var(--orange);color:#fff;box-shadow:0 4px 12px rgba(255,107,61,.3)}
.note{font-size:13px;border-radius:12px;padding:10px 12px;margin:10px 0;background:color-mix(in srgb,var(--orange) 10%,var(--card));border:1px solid color-mix(in srgb,var(--orange) 40%,transparent)}
.note.ok{background:color-mix(in srgb,var(--ok) 10%,var(--card));border-color:color-mix(in srgb,var(--ok) 40%,transparent)}
section.blk{margin:26px 0}
section.blk h2{font-size:19px;margin:0 0 8px;padding:2px 0 4px 12px;border-left:6px solid var(--yellow);border-bottom:2px dashed var(--line)}
.affbox{background:#fffbea;border:1px solid #f5e3a3;border-radius:14px;padding:14px 16px}
.affbox h3{font-size:15px;margin:12px 0 6px}
.affbox .pr{font-size:11px;font-weight:700;background:var(--ink2);color:#fff;border-radius:4px;padding:1px 6px;margin-left:8px;vertical-align:2px}
ul.aff{list-style:none;margin:0;padding:0;display:grid;gap:8px}
ul.aff a{display:flex;gap:10px;align-items:center;background:#fff;border:1px solid var(--line);border-radius:10px;padding:8px 10px;text-decoration:none;color:var(--ink)}
ul.aff img.px{position:absolute;width:1px;height:1px;border:0}
ul.aff a img{width:56px;height:56px;object-fit:contain;border-radius:6px}
ul.aff a{flex-wrap:wrap}ul.aff .n{font-weight:700;flex:1 1 auto}ul.aff .d{font-size:13px;color:var(--ink2);flex-basis:100%}
section.blk h2 small{font-size:12px;font-weight:400;color:var(--ink2);margin-left:6px}
table.info{width:100%;border-collapse:collapse;font-size:14px}
table.info th{text-align:left;white-space:nowrap;color:var(--ink2);font-weight:400;padding:6px 10px 6px 0;vertical-align:top;width:7em}
table.info td{padding:6px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere;word-break:break-word}
main{overflow-wrap:anywhere}body{overflow-x:hidden}
ul.pois{list-style:none;margin:0;padding:0}
ul.pois li{padding:8px 0;border-bottom:1px dashed var(--line);font-size:14px}
ul.pois .n{font-weight:700}
ul.pois .d{color:var(--ink2);font-size:12px;margin-left:6px}
ul.pois .h{display:block;color:var(--ink2);font-size:12px}
ul.pois a.m{font-size:12px;margin-left:6px;white-space:nowrap}
.fac{display:flex;gap:4px;flex-wrap:wrap}.fac span{font-size:12px;border:1px solid var(--line);border-radius:6px;padding:1px 7px}
iframe.gmap{width:100%;height:320px;border:0;border-radius:12px}
.src{font-size:12px;color:var(--ink2)}
.picks{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:6px;margin:4px 0 10px}
.pk{background:var(--bg2);border-radius:10px;padding:6px}
.pk>a{display:flex;gap:8px;align-items:center;text-decoration:none;color:var(--ink)}
.pk-img{flex:0 0 52px;height:52px;border-radius:8px;background:#fff center/cover no-repeat}
.pk-img.none{display:flex;align-items:center;justify-content:center;font-size:20px;color:#fff}
.pk-img.onsen{background:linear-gradient(135deg,#ff9a76,#ff5c8a)}.pk-img.food{background:linear-gradient(135deg,#ffd43b,#ff922b)}.pk-img.sight{background:linear-gradient(135deg,#63e6be,#4dabf7)}
.pk-n{font-weight:700;font-size:13px;line-height:1.35}
.pk-d{font-size:11px;color:var(--ink2);margin-top:2px}
.pk-cr{display:block;font-size:9px;color:var(--ink2);line-height:1.3}
footer .op{font-weight:700;color:var(--ink);margin-bottom:6px}
.mm{height:340px;border-radius:14px;border:1px solid var(--line);z-index:0}
.mm-leg{display:flex;gap:6px;flex-wrap:wrap;margin:4px 0 8px}
.mm-b{font-family:inherit;font-size:12px;border-radius:999px;padding:4px 10px;border:2px solid var(--c);background:#fff;color:var(--c);font-weight:700;cursor:pointer}
.mm-b.on{background:var(--c);color:#fff}
.mm-pin,.mm-me{background:none;border:0}
.mm-pin span{display:flex;width:26px;height:26px;border-radius:50%;align-items:center;justify-content:center;color:#fff;font-size:13px;border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.3)}
.mm-pin b,.mm-me b{position:absolute;left:28px;top:4px;white-space:nowrap;font-size:11px;font-weight:700;color:#1d2440;text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 3px #fff}
.mm-me span{display:flex;width:34px;height:34px;border-radius:9px;align-items:center;justify-content:center;background:#1d2440;color:#ffc933;font-weight:900;font-size:18px;border:3px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,.35)}
.mm-me b{left:38px;top:7px;font-size:13px}
.tvbadge{display:inline-block;margin:2px 0 4px;font-size:12px;font-weight:700;color:#fff;background:linear-gradient(90deg,#2f80ed,#8e6cd8);border-radius:999px;padding:3px 10px;text-decoration:none}
.tvban{display:flex;flex-direction:column;margin:12px 0 4px;padding:12px 16px;border-radius:16px;color:#fff;text-decoration:none;background:linear-gradient(90deg,#2f80ed,#8e6cd8);box-shadow:0 4px 12px rgba(47,128,237,.25)}
.tvban b{font-size:16px}.tvban span{font-size:12px;opacity:.9}
.tvb{background:#f3f0ff;border-radius:14px;padding:12px 14px}
.nearbox{margin:14px 0 4px;text-align:center}
.nearbtn{width:100%;font-family:inherit;font-size:17px;font-weight:800;color:#fff;border:0;border-radius:16px;padding:15px;cursor:pointer;background:linear-gradient(90deg,#ff6b3d,#ff922b);box-shadow:0 4px 14px rgba(255,107,61,.35)}
.nearoff{margin-top:6px;font-family:inherit;font-size:12px;border:1px solid var(--line);background:#fff;border-radius:999px;padding:4px 12px;cursor:pointer}
.kmb{color:var(--orange)}
.notes{background:#fff8e1;border:2px solid #ffc933;border-radius:14px;padding:12px 14px;margin:14px 0}.notes ul{margin:4px 0;padding-left:20px}.notes li{margin:4px 0}
.kini{background:#fff0f5;border:2px solid #ff8fb1;border-radius:14px;padding:12px 14px}
.tvban.kiniban{background:linear-gradient(90deg,#ff5c8a,#ff922b)}
.disc{font-size:11px;line-height:1.6;color:var(--ink2);margin:-4px 0 8px}
footer{border-top:4px solid transparent;border-image:var(--pop) 1;background:var(--bg2);padding:24px 16px;color:var(--ink2);font-size:12px;text-align:center}
#map{height:calc(100vh - 140px);min-height:420px;border-radius:12px;border:1px solid var(--line)}
.legend{display:flex;gap:10px;flex-wrap:wrap;font-size:12px;margin:6px 0}
.legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;vertical-align:-1px}
.crumb{font-size:12px;color:var(--ink2);margin-top:12px}.crumb a{color:var(--ink2)}
"""


def page(title, body, desc="", path="/", extra_head=""):
    robots = "" if PUBLIC else '<meta name="robots" content="noindex,nofollow">'
    full = f"{title}｜{SITE_NAME}" if title != SITE_NAME else f"{SITE_NAME}｜{TAGLINE}"
    return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(full)}</title><meta name="description" content="{e(desc or TAGLINE)}">{robots}
<link rel="canonical" href="{SITE_URL}{path}"><link rel="alternate" type="application/rss+xml" title="{SITE_NAME}" href="{SITE_URL}/feed.xml"><meta name="p:domain_verify" content="57d09d8fd7ce5f23b177ba4f20d070d5"/>
<meta property="og:title" content="{e(full)}"><meta property="og:description" content="{e(desc or TAGLINE)}"><meta property="og:type" content="website">
<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2290%22>🚐</text></svg>">
<link rel="stylesheet" href="/style.css">{extra_head}</head><body>
<header class="site"><div class="in"><a class="logo" href="/">{SITE_NAME}<small>{TAGLINE}</small></a>
<nav class="main"><a href="/">さがす</a><a href="/map/">地図</a><a href="/area/">地域別</a><a href="/about/">このサイトについて</a></nav></div></header>
<main>{body}</main>
<footer><div class="op">運営：未来エージェンシー株式会社　<a href="{KIBA_URL}/">姉妹サイト 気場めぐり（全国のパワースポット）</a></div>{SITE_NAME}　道の駅の基本情報：道の駅公式ホームページ（全国「道の駅」連絡会）／車中泊施設：くるま旅クラブ・RV-Park.jp（日本RV協会）の掲載情報／周辺施設：© OpenStreetMap contributors（ODbL）／写真：Wikimedia Commons（写真ごとに撮影者とライセンスを表示）<br>営業時間や料金は変わります。出かける前に各施設の公式情報で確かめてください。<br>車中泊・宿泊ができるかどうかは、利用する前に必ずご自身で施設へ連絡して確かめてください。掲載情報は取得した時点のもので、古い場合があります。道の駅・SA・PAは休憩のための施設で、宿泊を目的とした利用はできません。</footer>
<script>document.addEventListener('click',function(ev){{var a=ev.target.closest&&ev.target.closest('a[href]');if(!a)return;var h=a.getAttribute('href');if(/^[/]s[/]/.test(h)||(/^https?:/.test(h)&&a.host!==location.host)){{a.target='_blank';a.rel='noopener'}}}},true)</script>
</body></html>"""


def photos_for(s, photos):
    return photos.get(s["sid"], [])


def icons(s):
    nb = s.get("nearby", {})
    out = []
    if s["kind"] in ("rv", "camp"):
        out.append(("o", "泊まれる"))
    if s.get("rv_attached"):
        out.append(("o", "RVパーク併設"))
    if s.get("park_large"):
        out.append(("g", f"大型{s['park_large']}台"))
    o = nb.get("onsen")
    if o and o[0]["km"] <= 5:
        out.append(("g", f"温泉{km_txt(o[0]['km'])}"))
    if "温泉施設" in s.get("facilities", []):
        out.append(("g", "温泉併設"))
    if nb.get("dogrun") and nb["dogrun"][0]["km"] <= 10:
        out.append(("g", "ドッグラン近い"))
    if (s.get("rv") or {}).get("pet", "").startswith("可"):
        out.append(("g", "ペット可"))
    c = nb.get("conv")
    if c and c[0]["km"] <= 1.5:
        out.append(("", f"コンビニ{km_txt(c[0]['km'])}"))
    return out


def index_row(s, photos):
    nb = s.get("nearby", {})
    ph = photos_for(s, photos)
    o = nb.get("onsen", [])
    return {
        "i": s["sid"], "n": s["name"], "k": s["kind"], "kj": s["kind_ja"], "p": pref_no(s.get("pref")), "c": s.get("city", ""),
        "la": round(s["lat"], 5), "lo": round(s["lng"], 5), "sc": s.get("score", 0),
        "on": o[0]["km"] if o else None, "lg": s.get("park_large") or 0,
        "dg": 1 if (nb.get("dogrun") and nb["dogrun"][0]["km"] <= 10) or nb.get("dogok") or (s.get("rv") or {}).get("pet", "").startswith("可") else 0,
        "st": 1 if s["kind"] in ("rv", "camp") or s.get("rv_attached") else 0,
        "cv": nb["conv"][0]["km"] if nb.get("conv") else None,
        "ph": ph[0]["thumb"] if ph else "", "ic": [x[1] for x in icons(s)][:4],
    }


def stance(s):
    k = s["kind"]
    if k == "michi":
        t = ("道の駅は、誰でも24時間使える休憩施設です。運転の疲れをとるための仮眠はできますが、国土交通省は「宿泊を目的とした利用はご遠慮ください」としています。"
             "駅によっては車中泊禁止の掲示があります。現地の案内に従い、キャンプ行為（椅子やテーブルを出す、調理する、発電機を回す）はしないでください。")
        if s.get("rv_attached"):
            names = "、".join(f'<a href="/s/{x["sid"]}/">{e(x["name"])}</a>' for x in s["rv_attached"])
            return f'<div class="note ok">敷地内または隣に、泊まれる有料施設があります：{names}。泊まるならこちらを使ってください。</div><div class="note">{t}</div>'
        return f'<div class="note">{t}</div>'
    if k == "rv":
        return ('<div class="note ok">車中泊を受け入れていると施設が明示している場所です（有料・予約制のことが多い）。'
                '料金・受付時間・ルールは変わることがあるので、予約や問い合わせのときに確かめてください。</div>')
    if k == "camp":
        return ('<div class="note ok">オートキャンプ場・RVサイトとして地図データに登録されている場所です。車中泊できるかどうか、料金や予約は、施設の公式情報で確かめてください（このサイトでは未確認）。</div>')
    if k == "sapa" and s["kind_ja"] == "ドライブイン・休憩所":
        return ('<div class="note">一般道沿いのドライブイン・休憩施設として地図データに登録されている場所です。車中泊できるかどうかは確かめていません。営業時間外は駐車場が閉まることもあります。</div>')
    if k == "sapa":
        return ('<div class="note">高速道路のSA・PAは休憩のための場所です。仮眠はできますが、宿泊目的の長時間駐車やキャンプ行為はできません。大型車は大型車用のマスに停めます。</div>')
    return ('<div class="note">駐車できる場所として地図データに登録されている駐車場です。車中泊できるかどうかは確かめていません。'
            '夜間閉鎖や高さ制限があることもあるので、泊まる場所としては使わず、立ち寄りや日中の駐車に使ってください。</div>')


POIPH = {}
NOTES = {}
CUR = [""]
EMO = {"onsen": "♨", "food": "🍴", "sight": "★"}


def web_link(p):
    w = (p.get("website") or "").split(";")[0].strip()
    if w.startswith("http"):
        return f'<a class="m" href="{e(w)}" target="_blank" rel="noopener">公式サイト</a>'
    q = urllib.parse.quote(p["name"] + " " + CUR[0])
    return f'<a class="m" href="https://www.google.com/search?q={q}" target="_blank" rel="noopener">検索</a>'


def picks(items, kind, pref=""):
    """おすすめ3件を写真つきカードで。"""
    if not items:
        return ""
    cards = []
    for p in items[:3]:
        ph = POIPH.get(p.get("osm"))
        w = (p.get("website") or "").split(";")[0].strip()
        href = w if w.startswith("http") else gq(p["name"], p["lat"], p["lng"])
        if ph:
            img = f'<div class="pk-img" style="background-image:url(\'{e(ph["thumb"])}\')"></div>'
            cr = f'<a class="pk-cr" href="{e(ph["page"])}" target="_blank" rel="noopener">写真：{e(ph["author"][:30])}／{e(ph["license"])}</a>'
        else:
            img = f'<div class="pk-img none {kind}"><span>{EMO[kind]}</span></div>'
            cr = ""
        cards.append(f'<div class="pk"><a href="{e(href)}" target="_blank" rel="noopener">{img}<div class="pk-n">{e(p["name"])}</div></a>'
                     f'<div class="pk-d">{km_txt(p["km"])}{"・公式サイトあり" if w.startswith("http") else ""}</div>{cr}</div>')
    return f'<div class="lab">おすすめ</div><div class="picks">{"".join(cards)}</div><div class="lab">一覧</div>'


MM_CAT = [("onsen", "温泉", "♨", "#ff5c8a", ["onsen", "bath"]), ("food", "食べる", "🍴", "#ff922b", ["food"]),
          ("shop", "買う", "🛒", "#2f80ed", ["market", "super", "conv"]), ("sight", "寄り道", "★", "#0ca678", ["sight"]),
          ("dog", "犬・公園", "🐕", "#8e6cd8", ["dogrun", "park", "dogok", "beach"]), ("stay", "泊まれる", "🚐", "#f08c00", ["stay"])]


def minimap(s, by_id):
    """周辺の目印マップ（Leaflet＋地理院タイル）。データはページに埋め込む。"""
    nb = s.get("nearby", {})
    pts = []
    for key, label, emo, col, srcs in MM_CAT:
        for src in srcs:
            for p in nb.get(src, []):
                if src == "stay":
                    t = by_id.get(p.get("sid"))
                    if not t:
                        continue
                    pts.append([key, p["name"], t["lat"], t["lng"], p["km"], f'/s/{p["sid"]}/'])
                elif p.get("lat") is not None:
                    pts.append([key, p["name"], p["lat"], p["lng"], p["km"], gq(p["name"], p["lat"], p["lng"])])
    if not pts:
        return ""
    cnt = {}
    for x in sorted(pts, key=lambda x: x[4]):
        cnt[x[0]] = cnt.get(x[0], 0) + 1
        x.append(1 if cnt[x[0]] <= 2 else 0)
    data = json.dumps({"c": [s["lat"], s["lng"], s["name"]], "p": pts,
                       "k": {k: [l, em, c] for k, l, em, c, _ in MM_CAT}}, ensure_ascii=False).replace("</", "<\\/")
    leg = "".join(f'<button class="mm-b on" data-k="{k}" style="--c:{c}">{em} {l}</button>'
                  for k, l, em, c, _ in MM_CAT if any(x[0] == k for x in pts))
    return (f'<section class="blk"><h2>まわりの目印マップ<small>だいたいの位置関係</small></h2>'
            f'<div class="mm-leg">{leg}</div><div id="mm" class="mm"></div>'
            f'<p class="src">印をタップすると名前と距離が出ます。位置は地図データ（OpenStreetMap）によるもので、目安です。</p>'
            f'<script id="mmd" type="application/json">{data}</script></section>')


MM_JS = """(function(){var el=document.getElementById('mm');if(!el)return;var D=JSON.parse(document.getElementById('mmd').textContent);
function init(){var m=L.map(el,{scrollWheelZoom:false,tap:true});
L.tileLayer('https://cyberjapandata.gsi.go.jp/xyz/pale/{z}/{x}/{y}.png',{maxZoom:18,attribution:'<a href="https://maps.gsi.go.jp/development/ichiran.html" target="_blank">国土地理院</a>'}).addTo(m);
var me=L.marker(D.c,{icon:L.divIcon({className:'mm-me',html:'<span>P</span><b>'+D.c[2]+'</b>',iconSize:[34,34],iconAnchor:[17,17]}),zIndexOffset:1000}).addTo(m);
var G={},near=[D.c];
D.p.forEach(function(p){var k=D.k[p[0]];G[p[0]]=G[p[0]]||L.layerGroup().addTo(m);
var nm=p[1].length>9?p[1].slice(0,9)+'…':p[1];
var mk=L.marker([p[2],p[3]],{icon:L.divIcon({className:'mm-pin',html:'<span style="background:'+k[2]+'">'+k[1]+'</span>'+(p[6]?'<b>'+nm+'</b>':''),iconSize:[26,26],iconAnchor:[13,13]})});
var km=p[4]<1?Math.round(p[4]*1000)+'m':p[4].toFixed(1)+'km';
mk.bindPopup('<b>'+p[1]+'</b><br>'+k[0]+'・'+km+'<br><a href="'+p[5]+'" target="_blank" rel="noopener">'+(p[5].charAt(0)=='/'?'詳しく見る':'Googleマップで見る')+'</a>');
mk.addTo(G[p[0]]);if(p[4]<=3)near.push([p[2],p[3]])});
if(near.length<5){D.p.slice().sort(function(a,b){return a[4]-b[4]}).slice(0,6).forEach(function(p){near.push([p[2],p[3]])})}
m.fitBounds(L.latLngBounds(near).pad(0.15),{maxZoom:16});
document.querySelectorAll('.mm-b').forEach(function(b){b.onclick=function(){var g=G[b.dataset.k];if(!g)return;
if(b.classList.toggle('on'))g.addTo(m);else m.removeLayer(g)}})}
if('IntersectionObserver' in window){var io=new IntersectionObserver(function(es){if(es[0].isIntersecting){io.disconnect();init()}},{rootMargin:'300px'});io.observe(el)}else init()})();"""


# Prime Video「道の駅へ行こう！」で紹介された道の駅（data/tv.json）。画像・映像は使わず、リンクだけ
TV_SHOW = "道の駅へ行こう！"
TV_ASIN = {1: "B085RB4R3F", 2: "B09KKTFDC1", 3: "B0CVR4HBQN"}
AMAZON_TAG = ""  # Amazonアソシエイト承認後にトラッキングIDを入れる
TV = {}
TVL = []


def tv_link(season):
    u = f"https://www.amazon.co.jp/gp/video/detail/{TV_ASIN[season]}"
    return u + (f"?tag={AMAZON_TAG}" if AMAZON_TAG else "")


def tv_block(sid):
    eps = TV.get(sid)
    if not eps:
        return ""
    lis = "".join(f'<li>シーズン{x["season"]} 第{x["ep"]}話「{e(x["title"])}」'
                  f'<a class="m" href="{tv_link(x["season"])}" target="_blank" rel="noopener sponsored">Prime Videoで見る</a></li>' for x in eps)
    return (f'<section class="blk tvb"><h2>📺 番組で紹介されました</h2><p>Prime Video の番組「{TV_SHOW}」でこの道の駅が紹介されています。</p>'
            f'<ul class="pois">{lis}</ul><p class="src"><a href="/tv/">番組で紹介された道の駅の一覧</a></p></section>')


def poi_list(items, show_hours=True, extra=None):
    if not items:
        return ""
    lis = []
    for p in items:
        h = ""
        if show_hours and p.get("opening_hours"):
            h = f'<span class="h">営業時間（地図データ・未確認）：{e(oh_ja(p["opening_hours"]))}</span>'
        kind = f'<span class="d">{e(p["kind"])}</span>' if p.get("kind") else ""
        if p.get("memo"):
            h = '<span class="h">⭐ 編集部のおすすめ</span>' + h
        x = extra(p) if extra else ""
        lis.append(f'<li><span class="n">{e(p["name"])}</span>{kind}<span class="d">{km_txt(p["km"])}</span>'
                   f'<a class="m" href="{gq(p["name"], p["lat"], p["lng"])}" target="_blank" rel="noopener">地図</a>{web_link(p)}{x}{h}</li>')
    return '<ul class="pois">' + "".join(lis) + "</ul>"


AFF = {"groups": []}


def aff_groups(kind):
    out = []
    for g in AFF.get("groups", []):
        if g.get("only") and kind not in g["only"]:
            continue
        items = [x for x in g.get("items", []) if x.get("url")]
        if items:
            out.append((g, items))
    return out


def aff_section(s):
    gs = aff_groups(s["kind"])
    if not gs:
        return ""
    body = ""
    for g, items in gs:
        lis = "".join(
            f'<li><a href="{e(x["url"])}" target="_blank" rel="sponsored noopener">'
            + (f'<img src="{e(x["img"])}" alt="" loading="lazy">' if x.get("img") else "")
            + f'<span class="n">{e(x["name"])}</span>' + (f'<span class="d">{e(x["desc"])}</span>' if x.get("desc") else "")
            + '</a>' + (f'<img class="px" src="{e(x["px"])}" width="1" height="1" alt="">' if x.get("px") else "") + '</li>' for x in items)
        body += f'<h3>{e(g["title"])}</h3><ul class="aff">{lis}</ul>'
    return (f'<section class="blk affbox"><h2>くるま旅の準備<span class="pr">PR</span></h2>{body}'
            '<p class="src">この枠には広告（アフィリエイトリンク）が入っています。リンク先での申し込みや購入により、運営者が紹介料を受け取ることがあります。</p></section>')


def spot_page(s, photos, by_id):
    ov = (NOTES.get(s["sid"]) or {}).get("rv")
    if ov and s.get("rv") is not None:
        s = dict(s)
        rv = dict(s["rv"])
        for k, v in ov.items():
            if k == "price_add":
                rv["price"] = (rv.get("price", "") + "\n" + v).strip()
            else:
                rv[k] = v
        s["rv"] = rv
    CUR[0] = s.get("pref", "")
    nb = s.get("nearby", {})
    c = KIND[s["kind"]][1]
    ph = photos_for(s, photos)
    gal = ""
    if ph:
        figs = "".join(
            f'<figure><a href="{e(p["page"])}" target="_blank" rel="noopener"><img loading="lazy" src="{e(p["thumb"])}" alt="{e(s["name"])}の写真"></a>'
            f'<figcaption>写真：{e(p.get("author") or "不明")}／{e(p.get("license") or "")}／Wikimedia Commons</figcaption></figure>' for p in ph[:6])
        gal = f'<div class="gallery">{figs}</div>'
    where = " ".join(x for x in (s.get("pref", ""), s.get("city", "")) if x)
    tiles = []

    def tile(k, v, sub=""):
        tiles.append(f'<div class="tile"><div class="k">{k}</div><div class="v">{v}{f" <small>{sub}</small>" if sub else ""}</div></div>')

    tile("立ち寄りやすさの目安", f'{"★" * int(round(s.get("score", 0)))}{"☆" * (5 - int(round(s.get("score", 0))))}', f'{s.get("score", 0)}')
    if s["kind"] == "michi":
        tile("利用", "休憩・仮眠の施設", "" if not s.get("rv_attached") else "併設のRVパーク等あり")
        if s.get("park_large") is not None:
            tile("大型車の駐車", f'{s["park_large"]}台' if s["park_large"] else "なし", "公式の台数")
        if s.get("park_normal") is not None:
            tile("普通車の駐車", f'{s["park_normal"]}台')
    elif s["kind"] == "rv":
        rv = s.get("rv", {})
        tile("泊まり", "泊まれる", e(rv.get("stay_sub") or rv.get("cond", ""))[:30])
        if rv.get("lot"):
            L = rv["lot"]
            tile("区画の大きさ", f'長さ{L["len"]}m×幅{L["wid"]}m', f'高さ{L["hgt"]}m' if L.get("hgt") else "")
        if rv.get("pet"):
            tile("ペット", e(rv["pet"]))
        if rv.get("power"):
            tile("電源", e(rv["power"]))
    else:
        tg = s.get("osmtags", {})
        if tg.get("capacity"):
            tile("駐車台数", f'{e(tg["capacity"])}台', "地図データ")
        if tg.get("maxheight"):
            tile("高さ制限", e(tg["maxheight"]) + "m")
        if tg.get("fee"):
            tile("料金", "有料" if tg["fee"] == "yes" else "無料" if tg["fee"] == "no" else e(tg["fee"]), "地図データ")
    o = nb.get("onsen", [])
    if o:
        tile("いちばん近い温泉", km_txt(o[0]["km"]), e(o[0]["name"])[:18])
    if nb.get("dogrun"):
        tile("ドッグラン", km_txt(nb["dogrun"][0]["km"]), e(nb["dogrun"][0]["name"])[:18])
    if nb.get("conv"):
        tile("コンビニ", km_txt(nb["conv"][0]["km"]))
    if nb.get("super"):
        tile("スーパー", km_txt(nb["super"][0]["km"]))
    if nb.get("dump"):
        tile("ダンプステーション", km_txt(nb["dump"][0]["km"]))

    lat, lng = s["lat"], s["lng"]
    btns = (f'<div class="btns"><a class="btn pri" href="{gdir(lat, lng)}" target="_blank" rel="noopener">ここへのルート</a>'
            f'<a class="btn" href="{gq(s["name"], lat, lng)}" target="_blank" rel="noopener">Googleマップで開く</a>'
            + (f'<a class="btn" href="tel:{re.sub(r"[^0-9]", "", s["tel"])}">電話する</a>' if s.get("tel") else "") + "</div>")

    # 基本情報
    rows = []

    def row(k, v):
        if v:
            rows.append(f"<tr><th>{k}</th><td>{v}</td></tr>")

    row("住所", e(s.get("address", "")))
    row("電話", e(s.get("tel", "")))
    if s["kind"] == "michi":
        row("営業時間", e(s.get("hours", "")) + ('<br><span class="src">駐車場とトイレは24時間使えます（道の駅の登録条件）</span>' if s.get("hours") else ""))
        row("駐車場", e(s.get("parking_text", "")))
        row("マップコード", e(s.get("mapcode", "")))
        if s.get("facilities"):
            row("設備", '<div class="fac">' + "".join(f"<span>{e(f)}</span>" for f in s["facilities"]) + "</div>")
        row("公式サイト", " ".join(f'<a href="{e(u)}" target="_blank" rel="noopener">{e(u)}</a>' for u in s.get("web", [])))
        row("登録", e(s.get("registered", "")))
    if s["kind"] == "rv":
        rv = s.get("rv", {})
        row("種類", e(s["kind_ja"]))
        row("料金", e(rv.get("price", "")).replace("\n", "<br>"))
        row("受付", e(rv.get("checkin", "")))
        row("営業期間", e(rv.get("season", "")))
        row("利用条件", e(rv.get("cond", "")))
        row("予約", e(rv.get("reserve", "")))
        if rv.get("sizes"):
            row("停められる車", "、".join(rv["sizes"]))
        if rv.get("slots"):
            row("区画数", f'{rv["slots"]}台')
        row("車外での椅子・テーブル", "可" if rv.get("outside") else "")
        row("焚火", e(rv.get("fire", "")))
        row("お風呂", "施設内にあり" if rv.get("bath_in") else ("近くにあり" if rv.get("bath_near") else ""))
        if rv.get("book"):
            row("空き・予約", f'<a href="{e(rv["book"])}" target="_blank" rel="noopener">RV-Park.jp（日本RV協会の予約サイト）で見る</a>')
        for k, lab in (("toilet", "トイレ"), ("power", "電源"), ("dump", "ダンプ"), ("trash", "ゴミ"), ("water", "水道"),
                       ("dogrun", "ドッグラン"), ("laundry", "コインランドリー"), ("wifi", "Wi-Fi"), ("generator", "発電機")):
            row(lab, e(rv.get(k, "")))
    if s["kind"] in ("camp", "sapa", "parking"):
        tg = s.get("osmtags", {})
        row("営業時間", e(oh_ja(tg.get("opening_hours", ""))))
        row("運営", e(tg.get("operator", "")))
        row("大型車", "可" if tg.get("hgv") in ("yes", "designated") else "")
        if tg.get("capacity:hgv"):
            row("大型車の台数", e(tg["capacity:hgv"]) + "台")
        if tg.get("capacity:bus"):
            row("バスの台数", e(tg["capacity:bus"]) + "台")
        if tg.get("website"):
            row("公式サイト", f'<a href="{e(tg["website"])}" target="_blank" rel="noopener">{e(tg["website"])}</a>')
    src = {"michi": f'道の駅公式ホームページ（全国「道の駅」連絡会）の掲載情報（{e(s.get("fetched", ""))}に取得）',
           "rv": (f'RV-Park.jp（日本RV協会）の掲載情報（{e(s.get("fetched", ""))}に取得）' if s.get("srcname") == "rvpark"
                  else f'くるま旅クラブ（日本RV協会）の掲載情報（{e(s.get("fetched", ""))}に取得）'),
           }.get(s["kind"], "© OpenStreetMap contributors（地図データ。施設に確認していない情報です）")
    info = (f'<section class="blk"><h2>基本情報</h2><table class="info">{"".join(rows)}</table>'
            f'<p class="src">出典：<a href="{e(s["src"])}" target="_blank" rel="noopener">{src}</a>。変わることがあるので、行く前に確かめてください。</p></section>')

    secs = []
    nt = NOTES.get(s["sid"])
    if nt:
        lis = "".join(f"<li>{e(x)}</li>" for x in nt["items"])
        notes_html = (f'<section class="blk notes"><h2>📝 現地で聞いた・見た情報<small>編集部 {e(nt.get("date", ""))}</small></h2><ul>{lis}</ul>'
                    '<p class="src">編集部が現地で確かめた情報です。料金やルールは変わることがあるので、利用の前に施設へ確かめてください。</p></section>')
    else:
        notes_html = ""
    tvb = tv_block(s["sid"])
    if tvb:
        secs.append(tvb)
    mm = minimap(s, by_id)
    if mm:
        secs.append(mm)
    # 温泉
    on = ""
    if s["kind"] == "rv" and s.get("rv", {}).get("baths"):
        lis = "".join(f'<li><span class="n">{e(b["name"])}</span><span class="h">{e(b.get("access", ""))}</span>'
                      f'<span class="h">料金：{e(b.get("fee", ""))}</span><span class="h">営業：{e(b.get("hours", ""))}</span></li>'
                      for b in s["rv"]["baths"])
        on += f'<p class="src">施設が案内している入浴先</p><ul class="pois">{lis}</ul>'
    if o:
        on += picks(o, "onsen") + poi_list(o)
    if nb.get("bath"):
        on += '<p class="src">温泉ではない銭湯・入浴施設</p>' + poi_list(nb["bath"])
    if on:
        secs.append(f'<section class="blk"><h2>近くの温泉・お風呂<small>20km以内・近い順</small></h2>{on}</section>')
    # 犬
    dog = ""
    if s.get("rv", {}).get("pet"):
        dog += f'<p>この施設のペット同伴：<b>{e(s["rv"]["pet"])}</b></p>'
    if nb.get("dogrun"):
        dog += "<p class=src>ドッグラン</p>" + poi_list(nb["dogrun"])
    if nb.get("park"):
        dog += "<p class=src>散歩できそうな公園（3km以内）</p>" + poi_list(nb["park"], False)
    if nb.get("beach"):
        dog += "<p class=src>海岸・浜（ペットのルールは現地で確認）</p>" + poi_list(nb["beach"], False)
    if nb.get("dogok"):
        dog += "<p class=src>犬連れOKと地図データにある場所</p>" + poi_list(nb["dogok"])
    if dog:
        secs.append(f'<section class="blk"><h2>犬と楽しむ</h2>{dog}<p class="src">公園や浜のペットのルールは場所ごとに違います。リードとマナー袋は必ず。</p></section>')
    # 食べる（編集部のおすすめを先頭に）
    nfood = (NOTES.get(s["sid"]) or {}).get("food")
    if nfood:
        nb = dict(nb)
        names = {x["name"] for x in nfood}
        nb["food"] = [dict(x, osm="note:" + x["name"]) for x in nfood] + [x for x in nb.get("food", []) if x["name"] not in names]
    nkini = (NOTES.get(s["sid"]) or {}).get("kininaru")
    if nkini:
        lis = "".join(f'<li><span class="n">{e(x["name"])}</span><span class="d">{e(x.get("kind", ""))}</span><span class="d">{km_txt(x["km"])}</span>'
                      f'<a class="m" href="{gq(x["name"], x["lat"], x["lng"])}" target="_blank" rel="noopener">地図</a>{web_link(x)}'
                      f'<span class="h">{e(x.get("memo", ""))}</span></li>' for x in nkini)
        secs.append(f'<section class="blk kini"><h2>👀 編集部が気になるお店<small>まだ行っていないけど気になった店</small></h2><ul class="pois">{lis}</ul>'
                    '<p class="src"><a href="/kininaru/">ほかの場所の「編集部が気になるお店」も見る</a></p></section>')
    if nb.get("food"):
        local = [p for p in nb["food"] if not p.get("chain")]
        chain = [p for p in nb["food"] if p.get("chain")]
        f = picks(local or chain, "food") + poi_list(local) + (("<p class=src>チェーン店</p>" + poi_list(chain)) if chain else "")
        secs.append(f'<section class="blk"><h2>食べる<small>近い順、地元の店を先に</small></h2>{f}'
                    '<p class="src">営業時間は地図データ（OpenStreetMap）の登録内容で、店に確かめた情報ではありません。「地図」からGoogleマップで最新の営業時間を見てください。</p></section>')
    # 買う
    buy = ""
    if nb.get("market"):
        buy += "<p class=src>直売所・市場・鮮魚店</p>" + poi_list(nb["market"])
    if nb.get("super"):
        buy += "<p class=src>スーパー</p>" + poi_list(nb["super"])
    if nb.get("conv"):
        buy += "<p class=src>コンビニ</p>" + poi_list(nb["conv"])
    if s.get("rv", {}).get("stores"):
        buy += "<p class=src>施設が案内している周辺の店</p><ul class=pois>" + "".join(f"<li>{e(x)}</li>" for x in s["rv"]["stores"]) + "</ul>"
    if nb.get("laundry"):
        buy += "<p class=src>コインランドリー</p>" + poi_list(nb["laundry"])
    if nb.get("dump"):
        buy += "<p class=src>ダンプステーション（汚水の処理）</p>" + poi_list(nb["dump"])
    if buy:
        secs.append(f'<section class="blk"><h2>買う・旅の用事</h2>{buy}</section>')
    # 寄り道
    if nb.get("sight"):
        secs.append(f'<section class="blk"><h2>近くで寄りたい場所<small>15km以内</small></h2>{picks(nb["sight"], "sight")}{poi_list(nb["sight"])}</section>')
    # 泊まれる場所
    if nb.get("stay"):
        lis = "".join(f'<li><a class="n" href="/s/{x["sid"]}/">{e(x["name"])}</a><span class="d">{e(x["kind"])}</span><span class="d">{km_txt(x["km"])}</span></li>'
                      for x in nb["stay"])
        secs.append(f'<section class="blk"><h2>近くの泊まれる場所<small>25km以内</small></h2><ul class="pois">{lis}</ul></section>')
    # 近くの道の駅（ほかの道の駅のページへ）
    near_m = sorted(((km_between(lat, lng, x["lat"], x["lng"]), x) for x in ALL if x["kind"] == "michi" and x["sid"] != s["sid"] and x.get("lat")), key=lambda z: z[0])
    near_m = [(d, x) for d, x in near_m if d <= 40][:5]
    if near_m:
        lis = "".join(f'<li><a class="n" href="/s/{x["sid"]}/">{e(x["name"])}</a><span class="d">{e(x.get("city", ""))}</span><span class="d">{km_txt(d)}</span></li>' for d, x in near_m)
        pn0 = pref_no(s.get("pref"))
        more = f'<p class="src"><a href="/area/{pn0:02d}/">{e(s.get("pref", ""))}の道の駅をすべて見る</a></p>' if pn0 else ""
        secs.append(f'<section class="blk"><h2>近くの道の駅<small>40km以内</small></h2><ul class="pois">{lis}</ul>{more}</section>')
    # 近くのパワースポット（姉妹サイト 気場めぐり）
    near_k = sorted(((km_between(lat, lng, x["lat"], x["lng"]), x) for x in KIBA), key=lambda z: z[0])
    near_k = [(d, x) for d, x in near_k if d <= 30][:3]
    if near_k:
        lis = "".join(f'<li><a class="n" href="{KIBA_URL}/spots/{x["id"]}/">{e(x["name"])}</a><span class="d">{e(x.get("kind", ""))}</span><span class="d">{km_txt(d)}</span></li>' for d, x in near_k)
        secs.append(f'<section class="blk"><h2>近くのパワースポット<small>姉妹サイト 気場めぐり</small></h2><ul class="pois">{lis}</ul></section>')
    # PR枠（広告リンクが入っているときだけ）
    if aff_section(s):
        secs.append(aff_section(s))
    # 地図
    secs.append(f'<section class="blk"><h2>地図</h2><iframe class="gmap" loading="lazy" referrerpolicy="no-referrer-when-downgrade" '
                f'src="https://maps.google.com/maps?q={lat},{lng}&z=14&output=embed" title="{e(s["name"])}の地図"></iframe></section>')

    pn = pref_no(s.get("pref"))
    crumb = f'<div class="crumb"><a href="/">トップ</a> › <a href="/area/{pn:02d}/">{e(s.get("pref", ""))}</a> › {e(s["name"])}</div>' if pn else ""
    body = (f'{crumb}<div class="sp-head"><span class="kb" style="--c:{c};background:{c}">{e(s["kind_ja"])}</span>'
            f'<h1>{e(s["name"])}</h1>{"<a class=tvbadge href=/tv/>📺 番組「" + TV_SHOW + "」で紹介</a>" if s["sid"] in TV else ""}<div class="where">{e(where)}</div></div>{gal}'
            f'{stance(s)}<p class="disc">車中泊・宿泊ができるかどうかは、利用する前に必ずご自身で施設へ連絡して確かめてください。掲載情報は取得した時点のもので、古い場合があります。道の駅・SA・PAは休憩のための施設で、宿泊を目的とした利用はできません。</p>{notes_html}<div class="tiles">{"".join(tiles)}</div>{btns}{info}{"".join(secs)}'
            '<p class="src">「立ち寄りやすさの目安」は、駐車台数、併設の泊まれる施設、近くの温泉・コンビニ・飲食店などから計算した点数で、車中泊の許可を表すものではありません。</p>')
    desc = f'{s["name"]}（{where}）。' + "、".join(x[1] for x in icons(s)) + "。近くの温泉、犬の散歩場所、食事処、寄り道スポットまで。"
    if mm:
        body += f'<script src="/leaflet/leaflet.js"></script><script>{MM_JS}</script>'
    parts = (["温泉"] if nb.get("onsen") else []) + (["ごはん"] if nb.get("food") else []) + (["犬の散歩"] if any(nb.get(k) for k in ("dogrun", "park", "dogok", "beach")) else [])
    title = f'{s["name"]}（{s.get("city") or s.get("pref", "")}）' + (f'近くの{"・".join(parts)}' if parts else "")
    return page(title, body, desc, f'/s/{s["sid"]}/', ('<link rel="stylesheet" href="/leaflet/leaflet.css">' if mm else "") + spot_ld(s, ph, where))


def km_between(a_lat, a_lng, b_lat, b_lng):
    import math
    r = math.radians
    dlat, dlng = r(b_lat - a_lat), r(b_lng - a_lng)
    h = math.sin(dlat / 2) ** 2 + math.cos(r(a_lat)) * math.cos(r(b_lat)) * math.sin(dlng / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def spot_ld(s, ph, where):
    """検索結果に場所として出るための構造化データ（JSON-LD）と、共有されたときの画像"""
    url = f'{SITE_URL}/s/{s["sid"]}/'
    place = {"@context": "https://schema.org", "@type": "TouristAttraction" if s["kind"] == "michi" else "Place", "name": s["name"], "url": url,
             "address": {"@type": "PostalAddress", "addressCountry": "JP", "addressRegion": s.get("pref", ""), "addressLocality": s.get("city", ""),
                         "streetAddress": s.get("address", ""), "postalCode": s.get("zip", "")},
             "geo": {"@type": "GeoCoordinates", "latitude": s["lat"], "longitude": s["lng"]}}
    if s.get("tel"):
        place["telephone"] = s["tel"]
    if s.get("web"):
        place["sameAs"] = s["web"]
    og = ""
    if ph:
        place["image"] = [p["thumb"] for p in ph[:3]]
        og = f'<meta property="og:image" content="{e(ph[0]["thumb"])}"><meta name="twitter:card" content="summary_large_image">'
    items = [{"@type": "ListItem", "position": 1, "name": SITE_NAME, "item": f"{SITE_URL}/"}]
    pn = pref_no(s.get("pref"))
    if pn:
        items.append({"@type": "ListItem", "position": 2, "name": s["pref"], "item": f"{SITE_URL}/area/{pn:02d}/"})
    items.append({"@type": "ListItem", "position": len(items) + 1, "name": s["name"], "item": url})
    crumb = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}
    return og + "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False).replace("</", "<\\/")}</script>' for x in (place, crumb))


def feed(spots, photos, pins):
    """feed.xml は読者・ニュースアプリ用、pins.xml は写真つきの道の駅だけを並べた Pinterest の自動ピン用"""
    from email.utils import formatdate
    import datetime as dt
    xs = [s for s in spots if s["kind"] == "michi" and (photos_for(s, photos) or not pins)]
    xs.sort(key=lambda s: -s.get("score", 0))
    items = []
    for s in xs[:100]:
        u = f'{SITE_URL}/s/{s["sid"]}/'
        where = " ".join(x for x in (s.get("pref", ""), s.get("city", "")) if x)
        nb = s.get("nearby", {})
        bits = []
        if nb.get("onsen"):
            bits.append(f'温泉 {nb["onsen"][0]["name"]}まで{km_txt(nb["onsen"][0]["km"])}')
        if nb.get("dogrun"):
            bits.append("ドッグランあり" if nb["dogrun"][0]["km"] <= 10 else "")
        desc = f'{s["name"]}（{where}）。' + "、".join(b for b in bits if b) + ("。" if any(bits) else "") + "近くの温泉、犬の散歩場所、食事処まで。"
        img = ""
        ph = photos_for(s, photos)
        if ph:
            desc += f'　写真：{ph[0].get("author") or "不明"}／{ph[0].get("license") or ""}（Wikimedia Commons）'
            img = f'<enclosure url="{e(ph[0]["thumb"])}" type="image/jpeg" length="0"/><media:content url="{e(ph[0]["thumb"])}" medium="image"/>'
        try:
            pd = formatdate(dt.datetime.strptime(s.get("fetched") or "2026-12-01", "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp())
        except ValueError:
            pd = formatdate()
        items.append(f'<item><title>{e(s["name"])}｜{e(s.get("pref", ""))}の道の駅</title><link>{u}</link><guid isPermaLink="true">{u}</guid>'
                     f'<pubDate>{pd}</pubDate><description>{e(desc)}</description>{img}</item>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel>'
            f'<title>{SITE_NAME}</title><link>{SITE_URL}/</link><description>{e(TAGLINE)}</description><language>ja</language>'
            + "".join(items) + "</channel></rss>\n")


JS_INDEX = r"""
const AREAS=__AREAS__,PREFS=__PREFS__,KIND=__KIND__;
let DATA=[],shown=60;const st={q:'',area:'',pref:0,kind:'',f:new Set(),me:null};
function dist(a,b,c,d){const r=Math.PI/180,x=Math.sin((c-a)*r/2)**2+Math.cos(a*r)*Math.cos(c*r)*Math.sin((d-b)*r/2)**2;return 12742*Math.asin(Math.sqrt(x))}
const $=s=>document.querySelector(s);
function esc(s){return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function match(d){
 if(st.pref&&d.p!==st.pref)return false;
 if(st.area&&!AREAS[st.area].includes(d.p))return false;
 if(st.kind&&d.k!==st.kind&&!(st.kind==='stay'&&d.st))return false;
 if(st.f.has('on')&&!(d.on!==null&&d.on<=5))return false;
 if(st.f.has('dg')&&!d.dg)return false;
 if(st.f.has('lg')&&!(d.lg>0||d.k==='rv'||d.k==='sapa'))return false;
 if(st.f.has('cv')&&!(d.cv!==null&&d.cv<=1.5))return false;
 if(st.q){const q=st.q.toLowerCase();if(!(d.n+' '+PREFS[d.p-1]+' '+d.c+' '+d.kj).toLowerCase().includes(q))return false}
 return true}
function card(d){const c=KIND[d.k][1];
 return `<a class="card" style="--c:${c}" href="/s/${d.i}/"><div class="ph" style="${d.ph?`background-image:url('${esc(d.ph)}')`:''}"></div><div><div class="nm"><span class="kb" style="background:${c}">${esc(d.kj)}</span>${esc(d.n)}</div><div class="sub">${d.km!=null?`<b class="kmb">📍${d.km<1?Math.round(d.km*1000)+'m':d.km.toFixed(1)+'km'}</b> `:''}${esc(PREFS[d.p-1]||'')} ${esc(d.c)}　目安${'★'.repeat(Math.round(d.sc))}</div><div class="ic">${d.ic.map(x=>`<span class="${/温泉|ドッグ|ペット|大型/.test(x)?'g':/泊|RV/.test(x)?'o':''}">${esc(x)}</span>`).join('')}</div></div></a>`}
function render(){const r=DATA.filter(match);
 if(st.me){r.forEach(d=>d.km=dist(st.me[0],st.me[1],d.la,d.lo));r.sort((a,b)=>a.km-b.km)}else
 {r.forEach(d=>d.km=null);const F=new Set([...AREAS['関東'],...AREAS['甲信越'],...AREAS['静岡・名古屋周辺']]);r.sort((a,b)=>(st.q||st.pref||st.area)?(a.k==='michi'?0:1)-(b.k==='michi'?0:1)||b.sc-a.sc:(F.has(b.p)-F.has(a.p))||b.sc-a.sc)}
 $('#count').innerHTML=`<b>${r.length.toLocaleString()}</b> 件`;
 $('#list').innerHTML=r.slice(0,shown).map(card).join('');
 $('#more').style.display=r.length>shown?'block':'none';
 const pf=$('#prefs');pf.innerHTML=st.area?AREAS[st.area].map(p=>`<button class="chip ${st.pref===p?'on':''}" data-p="${p}">${PREFS[p-1]}</button>`).join(''):'';
 document.querySelectorAll('[data-a]').forEach(b=>b.classList.toggle('on',b.dataset.a===st.area));
 document.querySelectorAll('[data-k]').forEach(b=>b.classList.toggle('on',b.dataset.k===st.kind));
 document.querySelectorAll('[data-f]').forEach(b=>b.classList.toggle('on',st.f.has(b.dataset.f)));
}
document.addEventListener('click',ev=>{const b=ev.target.closest('button');if(!b)return;
 if(b.dataset.a!==undefined){st.area=st.area===b.dataset.a?'':b.dataset.a;st.pref=0}
 else if(b.dataset.p){const p=+b.dataset.p;st.pref=st.pref===p?0:p}
 else if(b.dataset.k!==undefined){st.kind=st.kind===b.dataset.k?'':b.dataset.k}
 else if(b.dataset.f){st.f.has(b.dataset.f)?st.f.delete(b.dataset.f):st.f.add(b.dataset.f)}
 else if(b.id==='more'){shown+=60}else if(b.id==='near'){near();return}else if(b.id==='nearoff'){st.me=null;$('#nearmsg').textContent='';$('#nearoff').hidden=true}else return;
 if(b.id!=='more')shown=60;render()});
$('#q').addEventListener('input',ev=>{st.q=ev.target.value.trim();shown=60;render()});
function near(){const m=$('#nearmsg');if(!navigator.geolocation){m.textContent='この端末では現在地が使えません';return}
 m.textContent='現在地を確かめています…';
 navigator.geolocation.getCurrentPosition(p=>{st.me=[p.coords.latitude,p.coords.longitude];st.area='';st.pref=0;st.q='';$('#q').value='';shown=60;
  m.textContent='現在地から近い順に並べました';$('#nearoff').hidden=false;render();$('#count').scrollIntoView({behavior:'smooth'})},
  e=>{m.textContent=e.code===1?'位置情報の使用が許可されていません。ブラウザの設定で許可してください':'現在地が取れませんでした。もう一度お試しください'},
  {enableHighAccuracy:false,timeout:15000,maximumAge:300000})}
fetch('/index.json').then(r=>r.json()).then(d=>{DATA=d;render()});
"""

JS_MAP = r"""
const KIND=__KIND__,PREFS=__PREFS__;
const map=L.map('map',{preferCanvas:true}).setView([35.6,138.6],7);
L.tileLayer('https://cyberjapandata.gsi.go.jp/xyz/pale/{z}/{x}/{y}.png',{maxZoom:18,attribution:'<a href="https://maps.gsi.go.jp/development/ichiran.html" target="_blank">国土地理院</a>'}).addTo(map);
const layers={};const on=new Set(Object.keys(KIND));
fetch('/index.json').then(r=>r.json()).then(D=>{
 for(const k in KIND)layers[k]=L.layerGroup().addTo(map);
 D.forEach(d=>{const c=KIND[d.k][1];
  L.circleMarker([d.la,d.lo],{radius:d.k==='michi'||d.k==='rv'?6:4,color:'#fff',weight:1,fillColor:c,fillOpacity:.9})
   .bindPopup(`<b>${d.n}</b><br>${d.kj}　${PREFS[d.p-1]||''}<br>${d.ic.join('・')}<br><a href="/s/${d.i}/">詳しく見る</a>`).addTo(layers[d.k])});
});
document.querySelectorAll('[data-k]').forEach(b=>b.addEventListener('click',()=>{const k=b.dataset.k;
 if(on.has(k)){on.delete(k);map.removeLayer(layers[k]);b.classList.remove('on')}else{on.add(k);map.addLayer(layers[k]);b.classList.add('on')}}));
document.getElementById('loc').addEventListener('click',()=>map.locate({setView:true,maxZoom:11}));
"""


def kml(spots, name):
    pm = []
    for s in spots:
        d = f'{s["kind_ja"]}　{SITE_URL}/s/{s["sid"]}/'
        pm.append(f'<Placemark><name>{e(s["name"])}</name><description>{e(d)}</description><styleUrl>#{s["kind"]}</styleUrl>'
                  f'<Point><coordinates>{s["lng"]},{s["lat"]},0</coordinates></Point></Placemark>')
    colors = {"michi": "ff78a60c", "rv": "ff3d6bff", "camp": "ff008cf0", "sapa": "ffed802f", "parking": "ffd86c8e"}
    styles = "".join(f'<Style id="{k}"><IconStyle><color>{v}</color></IconStyle></Style>' for k, v in colors.items())
    return f'<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>{e(name)}</name>{styles}{"".join(pm)}</Document></kml>'


def main():
    spots = json.load(open(DATA / "spots.json", encoding="utf-8"))
    try:
        photos = json.load(open(DATA / "photos.json", encoding="utf-8"))
    except FileNotFoundError:
        photos = {}
    try:
        NOTES.update(json.load(open(DATA / "notes.json", encoding="utf-8")))
    except FileNotFoundError:
        pass
    TVL[:] = json.load(open(DATA / "tv.json", encoding="utf-8"))
    for x in TVL:
        if x["sid"]:
            TV.setdefault(x["sid"], []).append(x)
    try:
        AFF.update(json.load(open(DATA / "affiliates.json", encoding="utf-8")))
    except FileNotFoundError:
        pass
    try:
        POIPH.update(json.load(open(DATA / "poi_photos.json", encoding="utf-8")))
    except FileNotFoundError:
        pass
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    (OUT / "style.css").write_text(CSS, encoding="utf-8")
    shutil.copytree(ROOT / "site" / "static", OUT, dirs_exist_ok=True)
    by_id = {s["sid"]: s for s in spots}
    ALL[:] = spots
    try:
        KIBA[:] = json.load(open(DATA / "kiba.json", encoding="utf-8"))
    except FileNotFoundError:
        pass
    (OUT / "feed.xml").write_text(feed(spots, photos, False), encoding="utf-8")
    (OUT / "pins.xml").write_text(feed(spots, photos, True), encoding="utf-8")
    (OUT / f"{INDEXNOW_KEY}.txt").write_text(INDEXNOW_KEY, encoding="utf-8")
    idx = [index_row(s, photos) for s in spots]
    (OUT / "index.json").write_text(json.dumps(idx, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    for s in spots:
        d = OUT / "s" / s["sid"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(spot_page(s, photos, by_id), encoding="utf-8")

    cnt = Counter(s["kind"] for s in spots)
    focus_n = sum(1 for s in spots if AREA_OF.get(s.get("pref")) in FOCUS_AREAS)
    areas_js = {a: [pref_no(p) for p in ps] for a, ps in AREAS}
    kind_js = {k: list(v) for k, v in KIND.items()}
    js = (JS_INDEX.replace("__AREAS__", json.dumps(areas_js, ensure_ascii=False)).replace("__PREFS__", json.dumps(PREFS, ensure_ascii=False))
          .replace("__KIND__", json.dumps(kind_js, ensure_ascii=False)))
    area_chips = "".join(f'<button class="chip {"focus" if a in FOCUS_AREAS else ""}" data-a="{a}">{a}</button>' for a, _ in AREAS)
    kind_chips = ('<button class="chip" data-k="michi">道の駅</button><button class="chip" data-k="stay">泊まれる場所</button>'
                  '<button class="chip" data-k="sapa">SA・PA</button><button class="chip" data-k="parking">大きめの駐車場</button>')
    f_chips = ('<button class="chip" data-f="on">温泉5km以内</button><button class="chip" data-f="dg">犬連れ情報あり</button>'
               '<button class="chip" data-f="lg">大型車OK</button><button class="chip" data-f="cv">コンビニ近い</button>')
    body = f"""<div class="hero"><h1>次はどこへ走る？<br>近くに温泉、犬と歩ける道、うまい店。</h1>
<p>全国の道の駅と、RVパーク・湯YOUパークなど泊まれる施設、SA・PA、大きめの駐車場を1か所に。関東・甲信越・静岡・名古屋周辺は特に細かく載せています。</p>
<div class="stats"><div><b>{cnt['michi']:,}</b>道の駅</div><div><b>{cnt['rv']:,}</b>泊まれる施設</div><div><b>{cnt['sapa']:,}</b>SA・PA</div><div><b>{cnt['parking']:,}</b>大きめの駐車場</div><div><b>{focus_n:,}</b>関東・甲信越・東海</div></div></div>
<a class="tvban kiniban" href="/kininaru/"><b>👀 編集部が気になるお店</b><span>くるま旅の途中で見つけたお店</span></a>
<a class="tvban" href="/tv/"><b>📺 番組で紹介された道の駅</b><span>Prime Video「道の駅へ行こう！」に出てきた{len([x for x in TVL if x["sid"]])}駅</span></a>
<div class="nearbox"><button class="nearbtn" id="near">📍 現在地から近い道の駅を探す</button><button class="nearoff" id="nearoff" hidden>近い順をやめる</button><div id="nearmsg" class="src"></div></div>
<div class="search"><input id="q" type="search" placeholder="道の駅の名前、市町村、温泉地で探す（例：富士、箱根、諏訪）" autocomplete="off"></div>
<div class="panel"><div class="lab">地域</div><div class="chips">{area_chips}</div><div class="chips" id="prefs"></div>
<div class="lab">種類</div><div class="chips">{kind_chips}</div><div class="lab">条件</div><div class="chips">{f_chips}</div></div>
<div class="count" id="count"></div><div class="list" id="list"></div><button class="more" id="more">もっと見る</button>
<script>{js}</script>"""
    (OUT / "index.html").write_text(page(SITE_NAME, body, TAGLINE + "。全国の道の駅とRVパークなど泊まれる施設に、温泉・犬の散歩・食事処・寄り道情報を添えて。", "/"),
                                    encoding="utf-8")

    # 地図
    mjs = JS_MAP.replace("__KIND__", json.dumps(kind_js, ensure_ascii=False)).replace("__PREFS__", json.dumps(PREFS, ensure_ascii=False))
    legend = "".join(f'<button class="chip on" data-k="{k}"><i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:{v[1]};margin-right:4px"></i>{v[0]}</button>'
                     for k, v in KIND.items())
    mbody = (f'<h1 style="font-size:22px;margin:14px 0 4px">地図でさがす</h1><div class="chips">{legend}<button class="chip" id="loc">現在地</button></div>'
             f'<div id="map"></div><p class="src">Googleマップに取り込む：<a href="/kml/">マイマップ用ファイル（KML）</a></p>'
             f'<script src="/leaflet/leaflet.js"></script><script>{mjs}</script>')
    (OUT / "map").mkdir()
    (OUT / "map" / "index.html").write_text(page("地図", mbody, "全国の道の駅・RVパークの地図", "/map/", '<link rel="stylesheet" href="/leaflet/leaflet.css">'), encoding="utf-8")

    # 地域別
    by_pref = defaultdict(list)
    for s in spots:
        by_pref[s.get("pref")].append(s)
    blocks = []
    for a, ps in AREAS:
        links = "".join(f'<a href="/area/{pref_no(p):02d}/">{p}（{len(by_pref[p])}）</a>' for p in ps)
        blocks.append(f'<div class="area {"f" if a in FOCUS_AREAS else ""}"><h3>{a}</h3>{links}</div>')
    (OUT / "area").mkdir()
    (OUT / "area" / "index.html").write_text(page("地域別", f'<h1 style="font-size:24px;margin:16px 0 0">地域別</h1><div class="area-grid">{"".join(blocks)}</div>', "都道府県別の道の駅・RVパークなど泊まれるスポット一覧", "/area/"), encoding="utf-8")
    for p in PREFS:
        ss = by_pref.get(p, [])
        secs = []
        for k, (lab, col) in KIND.items():
            xs = [s for s in ss if s["kind"] == k]
            if not xs:
                continue
            xs.sort(key=lambda s: -s.get("score", 0))
            cards = "".join(
                f'<a class="card" style="--c:{col}" href="/s/{s["sid"]}/"><div class="ph" style="{("background-image:url(" + e(photos_for(s, photos)[0]["thumb"]) + ")") if photos_for(s, photos) else ""}"></div>'
                f'<div><div class="nm">{e(s["name"])}</div><div class="sub">{e(s.get("city", ""))}</div><div class="ic">{"".join(f"<span class={c}>{e(t)}</span>" for c, t in icons(s)[:4])}</div></div></a>'
                for s in xs)
            secs.append(f'<h2 class="sec">{lab}（{len(xs)}）</h2><div class="list">{cards}</div>')
        d = OUT / "area" / f"{pref_no(p):02d}"
        d.mkdir()
        d.joinpath("index.html").write_text(page(f"{p}の道の駅・RVパーク", f'<div class="crumb"><a href="/">トップ</a> › <a href="/area/">地域別</a> › {p}</div><h1 style="font-size:24px;margin:8px 0">{p}の道の駅・車中泊スポット</h1>{"".join(secs)}',
                                                 f"{p}の道の駅、RVパーク、SA・PA。温泉・犬連れ・食事処の情報つき", f"/area/{pref_no(p):02d}/"), encoding="utf-8")

    # KML
    (OUT / "kml").mkdir()
    links = []
    for a, ps in AREAS:
        xs = [s for s in spots if s.get("pref") in ps]
        fn = f"{AREAS.index((a, ps)) + 1:02d}.kml"
        (OUT / "kml" / fn).write_text(kml(xs, f"{SITE_NAME} {a}"), encoding="utf-8")
        links.append(f'<li><a href="/kml/{fn}" download>{a}（{len(xs)}か所）</a></li>')
    kbody = (f'<h1 style="font-size:24px;margin:16px 0 4px">Googleマイマップ用ファイル</h1><p>地域ごとのKMLファイルです。Googleマイマップ（<a href="https://www.google.com/mymaps" target="_blank">https://www.google.com/mymaps</a>）で「新しい地図を作成」→「インポート」から読み込むと、自分のGoogleマップにスポットが並びます。マイマップは1レイヤー2,000か所までなので、地域ごとに分けています。</p><ul>{"".join(links)}</ul>')
    (OUT / "kml" / "index.html").write_text(page("マイマップ用ファイル", kbody, "", "/kml/"), encoding="utf-8")

    # このサイトについて
    about = f"""<h1 style="font-size:24px;margin:16px 0 4px">このサイトについて</h1>
<section class="blk"><h2>車中泊の考え方</h2><p>道の駅とSA・PAは休憩のための施設です。仮眠はできますが、宿泊を目的にした利用はできません。このサイトで「泊まれる」と書くのは、RVパーク、湯YOUパーク、車中泊を受け入れているキャンプ場など、施設自身が車中泊を受け入れると明示している場所だけです。地図データだけで載せているオートキャンプ場や駐車場は「未確認」と書いています。</p>
<p>「立ち寄りやすさの目安」の星は、駐車台数、併設の泊まれる施設、近くの温泉・コンビニ・飲食店などから自動で計算した点数です。車中泊の許可や施設の評価ではありません。</p></section>
<section class="blk"><h2>広告について</h2><p>このサイトには、キャンピングカーのレンタル、ポータブル電源、旅の道具、RVパークや宿の予約などの広告（アフィリエイトリンク）が入ることがあります。広告の枠には「PR」と表示しています。リンク先での申し込みや購入により、運営者が紹介料を受け取ることがあります。スポットの掲載や紹介の内容は、広告とは関係なく決めています。</p><p>このサイトはアフィリエイト広告（Amazonアソシエイト、楽天アフィリエイトを含む）を掲載しています。Amazonのアソシエイトとして、当サイトは適格販売により収入を得ています。</p></section>
<section class="blk"><h2>情報の出どころ</h2><ul>
<li>道の駅の名前・位置・住所・電話・駐車台数・営業時間・設備：<a href="https://www.michi-no-eki.jp/" target="_blank">道の駅公式ホームページ</a>（全国「道の駅」連絡会）の掲載内容から事実情報だけを取り出しています。</li>
<li>RVパーク・湯YOUパークなど：<a href="https://www.kurumatabi.com/" target="_blank">くるま旅クラブ</a>と<a href="https://rv-park.jp/" target="_blank">RV-Park.jp</a>（どちらも日本RV協会）の掲載内容から、料金・受付時間・ペット可否などの事実情報を取り出しています。予約はそれぞれの施設へ。</li>
<li>温泉、飲食店、店、公園、ドッグラン、観光地、SA・PA、駐車場：<a href="https://www.openstreetmap.org/copyright" target="_blank">© OpenStreetMap contributors</a>（ODbL）。営業時間はボランティアが登録した内容で、店には確かめていません。</li>
<li>写真：Wikimedia Commons。撮影者とライセンスを写真ごとに表示し、非営利限定のものは使っていません。</li>
<li>地図：国土地理院の地理院タイル、Googleマップ。</li></ul>
<p>運営：未来エージェンシー株式会社</p>
<p>営業時間・料金・ルールは変わります。出かける前に、各施設の公式情報で確かめてください。間違いを見つけたら教えてください。</p></section>"""
    # 番組で紹介された道の駅
    rows = []
    for se in sorted({x["season"] for x in TVL}):
        lis = []
        for x in [x for x in TVL if x["season"] == se]:
            nm_ = f'<a class="n" href="/s/{x["sid"]}/">{e(x["station"])}</a>' if x["sid"] else f'<span class="n">{e(x["station"])}</span><span class="d">現在は道の駅の一覧にありません</span>'
            lis.append(f'<li><span class="d">第{x["ep"]}話</span> {nm_}<span class="d">{e(x["pref"])}</span><span class="h">「{e(x["title"])}」</span></li>')
        rows.append(f'<section class="blk"><h2>シーズン{se}<small><a href="{tv_link(se)}" target="_blank" rel="noopener sponsored">Prime Videoで見る</a></small></h2><ul class="pois">{"".join(lis)}</ul></section>')
    tvbody = (f'<div class="crumb"><a href="/">トップ</a> › 番組で紹介された道の駅</div><h1 style="font-size:24px;margin:12px 0 4px">📺 番組で紹介された道の駅</h1>'
              f'<p>Prime Video で見られる番組「{TV_SHOW}」（2020年〜）で紹介された道の駅の一覧です。見てから行くと、旅がぐっと楽しくなります。</p>{"".join(rows)}'
              f'<p class="src">番組の内容はPrime Videoの番組ページの各話の題名から確かめたもので、番組の画像・映像は使っていません。</p>')
    (OUT / "tv").mkdir()
    (OUT / "tv" / "index.html").write_text(page("番組「道の駅へ行こう！」で紹介された道の駅", tvbody, f"Prime Videoの番組「{TV_SHOW}」で紹介された道の駅の一覧。", "/tv/"), encoding="utf-8")

    # 編集部が気になるお店（一覧）
    byid = {x["sid"]: x for x in spots}
    blocks = []
    for sid, nt in NOTES.items():
        if not nt.get("kininaru") or sid not in byid:
            continue
        sp = byid[sid]
        lis = "".join(f'<li><span class="n">{e(x["name"])}</span><span class="d">{e(x.get("kind", ""))}</span>'
                      f'<a class="m" href="{gq(x["name"], x["lat"], x["lng"])}" target="_blank" rel="noopener">地図</a>'
                      f'<span class="h">{e(x.get("memo", ""))}</span></li>' for x in nt["kininaru"])
        blocks.append(f'<section class="blk kini"><h2><a href="/s/{sid}/">{e(sp["name"])}</a><small>{e(sp.get("pref", ""))}</small></h2><ul class="pois">{lis}</ul></section>')
    kbody = (f'<div class="crumb"><a href="/">トップ</a> › 編集部が気になるお店</div><h1 style="font-size:24px;margin:12px 0 4px">👀 編集部が気になるお店</h1>'
             f'<p>くるま旅の途中で編集部が見つけた、まだ行っていないけど気になるお店を泊まれる場所・道の駅ごとにまとめています。</p>{"".join(blocks)}'
             '<p class="src">営業時間や料金は変わります。出かける前にお店へ確かめてください。</p>')
    (OUT / "kininaru").mkdir()
    (OUT / "kininaru" / "index.html").write_text(page("編集部が気になるお店", kbody, "くるま旅の編集部が見つけた、道の駅・RVパーク近くの気になるお店。", "/kininaru/"), encoding="utf-8")

    (OUT / "about").mkdir()
    (OUT / "about" / "index.html").write_text(page("このサイトについて", about, "", "/about/"), encoding="utf-8")

    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n" if PUBLIC else "User-agent: *\nDisallow: /\n", encoding="utf-8")
    urls = ["/", "/map/", "/area/", "/about/", "/tv/", "/kininaru/"] + [f"/area/{i:02d}/" for i in range(1, 48)] + [f'/s/{s["sid"]}/' for s in spots]
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                     + "".join(f"<url><loc>{SITE_URL}{u}</loc></url>" for u in urls) + "</urlset>", encoding="utf-8")
    print("built", len(spots), "spots")


if __name__ == "__main__":
    main()
