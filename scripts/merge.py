"""集めたデータを1つにまとめ、スポットごとに周辺情報を付ける。

入力: data/michi_list.json, data/michi_detail.json, data/rv.json, data/raw/osm/*.json.gz
出力: data/spots.json（サイトの元データ）

  python3 scripts/merge.py
"""
from __future__ import annotations

import gzip
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from net import load, dump  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data"

PREFS = ["北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県", "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県",
         "東京都", "神奈川県", "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県", "静岡県", "愛知県", "三重県",
         "滋賀県", "京都府", "大阪府", "兵庫県", "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県", "広島県", "山口県", "徳島県",
         "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県", "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県"]
# 特に厚くする地域（関東・甲信越・静岡・名古屋周辺）
FOCUS = {"茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県", "山梨県", "長野県", "新潟県", "静岡県", "愛知県",
         "岐阜県", "三重県"}

CHAINS = ["セブン-イレブン", "セブンイレブン", "ファミリーマート", "ローソン", "ミニストップ", "デイリーヤマザキ", "セイコーマート",
          "マクドナルド", "すき家", "吉野家", "松屋", "ガスト", "サイゼリヤ", "スターバックス", "ドトール", "モスバーガー",
          "ケンタッキー", "ココス", "バーミヤン", "ジョイフル", "コメダ", "はま寿司", "スシロー", "くら寿司", "かっぱ寿司",
          "なか卯", "丸亀製麺", "CoCo壱番屋", "ココイチ", "幸楽苑", "ロッテリア", "ミスタードーナツ", "びっくりドンキー",
          "ジョナサン", "デニーズ", "ロイヤルホスト", "ほっともっと", "ほっかほっか亭", "ほっかほっか", "てんや", "日高屋", "餃子の王将",
          "大阪王将", "リンガーハット", "サブウェイ", "バーガーキング", "タリーズ", "コンビニ"]


def km(a1, o1, a2, o2):
    r = 6371.0
    p1, p2 = math.radians(a1), math.radians(a2)
    dp, dl = p2 - p1, math.radians(o2 - o1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


class Grid:
    """近くの点を速く探すための0.1度の格子。"""

    def __init__(self, rows):
        self.g = defaultdict(list)
        for r in rows:
            self.g[(int(r["lat"] * 10), int(r["lng"] * 10))].append(r)

    def near(self, lat, lng, rkm):
        n = int(rkm / 9) + 1
        ci, cj = int(lat * 10), int(lng * 10)
        out = []
        for i in range(ci - n, ci + n + 1):
            for j in range(cj - n, cj + n + 1):
                for r in self.g.get((i, j), ()):
                    d = km(lat, lng, r["lat"], r["lng"])
                    if d <= rkm:
                        out.append((d, r))
        out.sort(key=lambda x: x[0])
        return out


def nm(t):
    return (t.get("name:ja") or t.get("name") or "").replace(";", "・")


def is_chain(t):
    n = nm(t) + " " + t.get("brand", "")
    return any(c in n for c in CHAINS)


def addr_of(t):
    if t.get("addr:full"):
        return t["addr:full"]
    parts = [t.get(k, "") for k in ("addr:province", "addr:city", "addr:quarter", "addr:neighbourhood", "addr:block_number", "addr:housenumber")]
    s = "".join(p for p in parts if p)
    return s


def cat_of(t) -> set:
    c = set()
    a, sh, le, to, hi, na = (t.get(k, "") for k in ("amenity", "shop", "leisure", "tourism", "historic", "natural"))
    name = nm(t)
    if a == "public_bath" or le == "spa" or (na == "hot_spring" and name):
        if t.get("bath:type") in (None, "", "onsen", "hot_spring") or "温泉" in name or "湯" in name:
            c.add("onsen")
        else:
            c.add("bath")
    if a in ("restaurant", "cafe", "fast_food", "food_court") and name:
        c.add("food")
    if sh == "supermarket":
        c.add("super")
    if sh == "convenience":
        c.add("conv")
    if sh == "laundry":
        c.add("laundry")
    if sh in ("farm", "seafood") or (a == "marketplace" and name):
        c.add("market")
    if le == "dog_park":
        c.add("dogrun")
    if le in ("park", "nature_reserve") and name:
        c.add("park")
    if na == "beach" and name:
        c.add("beach")
    if t.get("dog") in ("yes", "leashed", "outside") and (a in ("restaurant", "cafe", "fast_food") or to or le):
        c.add("dogok")
    if (to in ("attraction", "viewpoint", "museum", "zoo", "aquarium", "theme_park", "gallery")
            or hi in ("castle", "ruins", "archaeological_site")
            or na in ("waterfall", "peak", "cape", "gorge") or t.get("waterway") == "waterfall"
            or (a == "place_of_worship" and t.get("wikidata"))) and name:
        c.add("sight")
    if a == "sanitary_dump_station":
        c.add("dump")
    if to in ("caravan_site", "camp_site") or re.search(r"RVパーク|ＲＶパーク|オートキャンプ|車中泊", name):
        c.add("camp")
    if a == "parking":
        c.add("parking")
    if t.get("highway") in ("services", "rest_area"):
        c.add("sapa")
    return c


def load_osm(stations):
    """OSMの行を読む。県は一番近い道の駅の県で決める（境界付近は多少ずれる）。"""
    rows = []
    seen = set()
    sg = Grid(stations)
    for p in sorted((D / "raw" / "osm").glob("*.json.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for r in json.load(f):
                if r["osm"] in seen:
                    continue
                seen.add(r["osm"])
                r["_cat"] = cat_of(r)
                if not r["_cat"]:
                    continue
                pref = r.get("addr:province") if r.get("addr:province") in PREFS else None
                if not pref:
                    for rk in (15, 40, 120):
                        nn = sg.near(r["lat"], r["lng"], rk)
                        if nn:
                            pref = nn[0][1]["pref"]
                            break
                r["_pref"] = pref or ""
                rows.append(r)
    return rows


def poi(d, r, extra=()):
    o = {"name": nm(r), "km": round(d, 1), "lat": r["lat"], "lng": r["lng"], "osm": r["osm"]}
    for k in ("opening_hours", "website", "contact:website", "phone", "contact:phone", "cuisine", "dog", "fee", "wikidata", "wikipedia",
              *extra):
        if r.get(k):
            o[k.replace("contact:", "")] = r[k]
    return o


def pick(grid_rows, lat, lng, rkm, n, key=None, cond=None):
    out = []
    names = set()
    cand = grid_rows.near(lat, lng, rkm)
    if cond:
        cand = [(d, r) for d, r in cand if cond(r)]
    if key:
        cand.sort(key=lambda x: key(x[0], x[1]))
    for d, r in cand:
        n0 = nm(r)
        if not n0 or n0 in names:
            continue
        names.add(n0)
        out.append((d, r))
        if len(out) >= n:
            break
    return out


def sight_rank(d, r):
    score = d
    if r.get("wikidata"):
        score -= 4
    if r.get("wikipedia"):
        score -= 3
    if r.get("tourism") in ("viewpoint", "museum", "aquarium", "zoo"):
        score -= 1
    if r.get("historic") == "castle" or r.get("natural") == "waterfall" or r.get("waterway") == "waterfall":
        score -= 2
    return score


def food_rank(d, r):
    s = d
    if r.get("opening_hours"):
        s -= 0.8
    if is_chain(r):
        s += 2.5  # 地元の店を先に
    if r.get("cuisine"):
        s -= 0.3
    return s


CUISINE = {"japanese": "和食", "ramen": "ラーメン", "noodle": "麺", "soba": "そば", "udon": "うどん", "sushi": "寿司", "coffee_shop": "カフェ",
           "italian": "イタリアン", "chinese": "中華", "curry": "カレー", "burger": "ハンバーガー", "pizza": "ピザ", "yakiniku": "焼肉",
           "regional": "郷土料理", "seafood": "海鮮", "tonkatsu": "とんかつ", "teishoku": "定食", "steak_house": "ステーキ",
           "french": "フレンチ", "korean": "韓国料理", "indian": "インド料理", "bakery": "パン", "cake": "ケーキ", "ice_cream": "アイス",
           "barbecue": "バーベキュー", "okonomiyaki": "お好み焼き", "unagi": "うなぎ", "tempura": "天ぷら", "western": "洋食",
           "chicken": "鶏料理", "gyudon": "牛丼", "fish": "魚料理", "sandwich": "サンドイッチ", "donut": "ドーナツ", "tea": "お茶",
           "izakaya": "居酒屋", "family_restaurant": "ファミレス", "beef_bowl": "牛丼", "yakitori": "焼き鳥", "hamburger": "ハンバーグ"}


def cuisine_ja(c):
    if not c:
        return ""
    return "・".join(dict.fromkeys(CUISINE.get(x.strip(), "") for x in c.split(";") if CUISINE.get(x.strip())))


def build_nearby(s, G, stays):
    lat, lng = s["lat"], s["lng"]
    nb = {}
    nb["onsen"] = [poi(d, r, ("bath:type",)) for d, r in pick(G["onsen"], lat, lng, 20, 6)]
    if len(nb["onsen"]) < 2:
        nb["bath"] = [poi(d, r) for d, r in pick(G["bath"], lat, lng, 10, 2)]
    food = pick(G["food"], lat, lng, 3, 12, key=food_rank)
    if len(food) < 5:
        food = pick(G["food"], lat, lng, 8, 10, key=food_rank)
    nb["food"] = [dict(poi(d, r), kind=cuisine_ja(r.get("cuisine")) or {"cafe": "カフェ", "fast_food": "軽食", "food_court": "フードコート"}.get(r.get("amenity"), ""),
                       chain=is_chain(r)) for d, r in food]
    nb["super"] = [poi(d, r) for d, r in pick(G["super"], lat, lng, 10, 3)]
    nb["conv"] = [poi(d, r) for d, r in pick(G["conv"], lat, lng, 10, 2)]
    nb["laundry"] = [poi(d, r) for d, r in pick(G["laundry"], lat, lng, 15, 2)]
    nb["market"] = [poi(d, r) for d, r in pick(G["market"], lat, lng, 10, 4)]
    nb["dogrun"] = [poi(d, r) for d, r in pick(G["dogrun"], lat, lng, 25, 3)]
    nb["park"] = [poi(d, r) for d, r in pick(G["park"], lat, lng, 3, 5)]
    nb["beach"] = [poi(d, r) for d, r in pick(G["beach"], lat, lng, 10, 2)]
    nb["dogok"] = [dict(poi(d, r), cat=sorted(r["_cat"] - {"dogok"})) for d, r in pick(G["dogok"], lat, lng, 15, 5)]
    nb["sight"] = [dict(poi(d, r), kind=sight_kind(r)) for d, r in pick(G["sight"], lat, lng, 15, 12, key=sight_rank)]
    nb["dump"] = [poi(d, r) for d, r in pick(G["dump"], lat, lng, 40, 2)]
    st = []
    for d, o in stays.near(lat, lng, 25):
        if o["sid"] == s["sid"]:
            continue
        st.append({"sid": o["sid"], "name": o["name"], "km": round(d, 1), "kind": o["kind_ja"]})
        if len(st) >= 5:
            break
    nb["stay"] = st
    return {k: v for k, v in nb.items() if v}


def sight_kind(r):
    to, hi, na, a = r.get("tourism", ""), r.get("historic", ""), r.get("natural", ""), r.get("amenity", "")
    return ({"viewpoint": "展望", "museum": "博物館・資料館", "zoo": "動物園", "aquarium": "水族館", "theme_park": "テーマパーク",
             "gallery": "美術館", "attraction": "見どころ"}.get(to)
            or {"castle": "城", "ruins": "史跡", "archaeological_site": "遺跡"}.get(hi)
            or {"waterfall": "滝", "peak": "山", "cape": "岬", "gorge": "渓谷"}.get(na)
            or ("滝" if r.get("waterway") == "waterfall" else "")
            or ("寺社" if a == "place_of_worship" else "見どころ"))


def pref_from_addr(a):
    m = re.match(r"(北海道|東京都|京都府|大阪府|.{2,3}県)", a or "")
    return m.group(1) if m else ""


def main():
    mlist = load(D / "michi_list.json", {})
    mdet = load(D / "michi_detail.json", {})
    rv = load(D / "rv.json", {})
    osm = None
    print("michi", len(mlist), "detail", len(mdet), "rv", len(rv))

    code_pref0 = defaultdict(Counter)
    for m in mlist.values():
        if m.get("pref"):
            code_pref0[m["mne_pref"]][m["pref"]] += 1
    st_pts = [{"lat": m["lat"], "lng": m["lng"], "pref": m.get("pref") or code_pref0[m["mne_pref"]].most_common(1)[0][0]}
              for m in mlist.values() if m.get("lat")]
    osm = load_osm(st_pts)
    print("osm", len(osm))
    G = defaultdict(list)
    for r in osm:
        for c in r["_cat"]:
            G[c].append(r)
    G = defaultdict(lambda: Grid([]), {k: Grid(v) for k, v in G.items()})

    spots = []
    # 一覧の2ページ目以降は県名が取れないので、同じ一覧（mne_pref）の県名で補う
    code_pref = defaultdict(Counter)
    for m in mlist.values():
        if m.get("pref"):
            code_pref[m["mne_pref"]][m["pref"]] += 1
    for m in mlist.values():
        if not m.get("pref") and code_pref.get(m["mne_pref"]):
            m["pref"] = code_pref[m["mne_pref"]].most_common(1)[0][0]
    # 道の駅
    for vid, m in mlist.items():
        if m.get("lat") is None:
            continue
        det = mdet.get(vid, {})
        s = {"sid": f"m{vid}", "kind": "michi", "kind_ja": "道の駅", "name": "道の駅 " + m["name"], "short": m["name"],
             "lat": m["lat"], "lng": m["lng"], "pref": m.get("pref") or pref_from_addr(det.get("address")), "city": m.get("city", ""),
             "src": f"https://www.michi-no-eki.jp/stations/views/{vid}"}
        for k in ("address", "zip", "tel", "parking_text", "park_large", "park_normal", "hours", "web", "mapcode", "facilities",
                  "registered", "fetched"):
            if det.get(k) not in (None, "", []):
                s[k] = det[k]
        spots.append(s)

    # 車中泊を受け入れる施設（RVパーク等）
    for key, r in rv.items():
        if not r.get("lat") or not r.get("name"):
            continue
        info = r.get("info", {})
        addr = re.sub(r"^〒\s*\d{3}-\d{4}\s*", "", info.get("所在地", "")).strip()
        s = {"sid": "r" + key, "kind": "rv", "rvtype": r["type"], "kind_ja": r.get("label") or r["type_ja"], "name": r["name"],
             "lat": r["lat"], "lng": r["lng"], "address": addr, "pref": pref_from_addr(addr), "src": r["src"], "fetched": r.get("fetched")}
        tel = info.get("電話番号", "").split("\n")[0].strip()
        if re.match(r"^[\d\-()（）]+$", tel):
            s["tel"] = tel
        s["rv"] = rv_facts(info, r)
        spots.append(s)

    # RV-Park.jp（日本RV協会の公式予約サイト）：くるま旅クラブと重なるものは予約ページを足し、ないものは新しく載せる
    rvp = load(D / "rvp.json", {})
    rvg = Grid([{"lat": s["lat"], "lng": s["lng"], "s": s} for s in spots if s["kind"] == "rv"])
    for k, r in rvp.items():
        if not r.get("lat") or not r.get("name") or r["name"] in ("施設", "エラー"):
            continue
        f = rvp_facts(r)
        hit = None
        for d, o in rvg.near(r["lat"], r["lng"], 5):
            if d <= 0.4 or (norm_rv(o["s"]["name"]) and (norm_rv(o["s"]["name"]) in norm_rv(r["name"]) or norm_rv(r["name"]) in norm_rv(o["s"]["name"]))):
                hit = o["s"]
                break
        if hit:
            hit["rv"]["book"] = r["src"]
            for kk, vv in f.items():
                hit["rv"].setdefault(kk, vv)
            continue
        addr = re.sub(r"^〒\s*\d{3}-?\d{4}\s*", "", r.get("address", "")).strip()
        s = {"sid": "p" + k, "kind": "rv", "rvtype": "rvpark", "kind_ja": "RVパーク", "name": r["name"], "lat": r["lat"],
             "lng": r["lng"], "address": addr, "pref": pref_from_addr(addr), "src": r["src"], "fetched": r.get("fetched"), "rv": f,
             "srcname": "rvpark"}
        if f.get("tel"):
            s["tel"] = f.pop("tel")
        spots.append(s)
        rvg = Grid([{"lat": x["lat"], "lng": x["lng"], "s": x} for x in spots if x["kind"] == "rv"])

    # OSM：SA・PA、大きめの駐車場、RV・オートキャンプ場（上と重ならないもの）
    exist = Grid([{"lat": s["lat"], "lng": s["lng"], "name": s["name"], "sid": s["sid"], "kind": s["kind"]} for s in spots])
    for r in osm:
        c = r["_cat"]
        name = nm(r)
        if not name or name.startswith("道の駅"):
            continue
        if any(d < 0.35 for d, _ in exist.near(r["lat"], r["lng"], 0.35)):
            continue
        if "sapa" in c and (r.get("highway") == "services" or re.search(r"SA|PA|ＳＡ|ＰＡ|サービスエリア|パーキングエリア|ハイウェイオアシス|スマートIC", name)):
            if re.search(r"(上り|下り|内回り|外回り)線?(?:側)?[)）]?$", name) and False:
                pass
            kind = "sapa"
            kja = ("SA" if re.search(r"SA|ＳＡ|サービスエリア", name) else "PA" if re.search(r"PA|ＰＡ|パーキングエリア", name)
                   else "ハイウェイオアシス" if "オアシス" in name else "ドライブイン・休憩所")
        elif "camp" in c and (r.get("tourism") == "caravan_site" or r.get("caravans") == "yes" or r.get("motorhome") == "yes"
                              or re.search(r"RVパーク|ＲＶパーク|オートキャンプ|車中泊", name)):
            kind, kja = "camp", "RVパーク" if re.search(r"RVパーク|ＲＶパーク", name) else "オートキャンプ場"
        elif "parking" in c and r["_pref"] in FOCUS:
            cap = to_int(r.get("capacity"))
            if not (cap and cap >= 100) and not r.get("capacity:bus") and r.get("hgv") not in ("yes", "designated"):
                continue
            if r.get("access") in ("private", "customers", "no"):
                continue
            kind, kja = "parking", "大きめの駐車場"
        else:
            continue
        s = {"sid": "o" + r["osm"], "kind": kind, "kind_ja": kja, "name": name, "lat": r["lat"], "lng": r["lng"],
             "pref": r["_pref"], "address": addr_of(r), "src": f"https://www.openstreetmap.org/{ {'n': 'node', 'w': 'way', 'r': 'relation'}[r['osm'][0]] }/{r['osm'][1:]}",
             "osmtags": {k: r[k] for k in ("capacity", "capacity:hgv", "capacity:bus", "hgv", "fee", "opening_hours", "maxheight",
                                            "maxlength", "website", "phone", "operator", "toilets", "access", "caravans", "motorhome")
                         if r.get(k)}}
        spots.append(s)
        exist = exist  # 近すぎる重複は上で除外済み

    # 周辺情報
    stays = Grid([{"lat": s["lat"], "lng": s["lng"], "sid": s["sid"], "name": s["name"], "kind_ja": s["kind_ja"]}
                  for s in spots if s["kind"] in ("rv", "camp")])
    for s in spots:
        s["focus"] = s.get("pref") in FOCUS
        s["nearby"] = build_nearby(s, G, stays)
        if s["kind"] == "michi":
            # 併設のRVパーク（400m以内、または名前に道の駅名）
            att = [x for x in s["nearby"].get("stay", []) if x["km"] <= 0.5 or s["short"] in x["name"]]
            if att:
                s["rv_attached"] = att
        s["score"] = score(s)
    spots.sort(key=lambda s: (PREFS.index(s["pref"]) if s.get("pref") in PREFS else 99, s["kind"] != "michi", s["name"]))
    dump(D / "spots.json", spots)
    print(Counter(s["kind"] for s in spots), "focus", sum(s["focus"] for s in spots))


def to_int(v):
    try:
        return int(str(v).split(";")[0])
    except Exception:
        return None


def first_line(v):
    return (v or "").split("\n")[0].strip()


def rv_facts(info, r):
    f = {}
    if info.get("利用料金"):
        f["price"] = info["利用料金"][:600]
    if info.get("利用可能期間"):
        f["season"] = first_line(info["利用可能期間"])
    if info.get("チェックイン・チェックアウト"):
        f["checkin"] = " / ".join(info["チェックイン・チェックアウト"].split("\n")[:2])
    if info.get("利用条件"):
        f["cond"] = first_line(info["利用条件"])
    if info.get("ペット連れ"):
        f["pet"] = first_line(info["ペット連れ"])
    if info.get("駐車可能車両サイズ"):
        f["sizes"] = [x for x in info["駐車可能車両サイズ"].split("\n") if x in ("フルコン", "セミフルコン", "バスコン", "キャブコン", "バンコン", "トレーラー", "軽キャン", "一般車")]
    if info.get("駐車場"):
        m = re.search(r"長さ\s*([\d.]+)\s*m\s*幅\s*([\d.]+)\s*m(?:\s*高さ\s*([\d.]+)\s*m)?", info["駐車場"])
        if m:
            f["lot"] = {"len": m.group(1), "wid": m.group(2), "hgt": m.group(3)}
        m = re.search(r"利用可能台数\s*\n?\s*(\d+)", info["駐車場"])
        if m:
            f["slots"] = int(m.group(1))
        f["outside"] = "車外での\n椅子・テーブル展開\n可" in info["駐車場"]
    for k, key in (("トイレ", "toilet"), ("ダンプステーション", "dump"), ("ゴミ処理対応", "trash"), ("電源の有無", "power"),
                   ("水道", "water"), ("ドッグランの利用", "dogrun"), ("コインランドリー", "laundry"), ("Wi-Fiの利用", "wifi"),
                   ("発電機の使用", "generator")):
        if info.get(k):
            f[key] = first_line(info[k])[:80]
    rs = info.get("予約", "")
    if rs:
        bits = []
        for lab in ("予約期限", "電話予約", "WEB予約"):
            m = re.search(lab + r"\n([^\n]+)", rs)
            if m:
                bits.append(f"{lab}：{m.group(1).strip()}")
        if "予約不要" in rs:
            bits.insert(0, "予約不要")
        if "当日空き予約可" in rs:
            bits.append("当日空きがあれば可")
        if bits:
            f["reserve"] = " ／ ".join(bits)[:160]
    if r.get("baths"):
        f["baths"] = [{"name": b.get("入浴施設名", "")[:60], "access": first_line(b.get("距離・アクセス"))[:80],
                       "fee": b.get("入浴料金", "")[:160], "hours": b.get("営業日時", "")[:160], "spring": b.get("温泉名", "")[:60]}
                      for b in r["baths"][:3] if b.get("入浴施設名")]
    if r.get("stores"):
        f["stores"] = [x.replace("\n", " ") for x in r["stores"][:8]]
    return f


def norm_rv(n):
    n = re.sub(r"【.*?】|\(.*?\)|（.*?）", "", n)
    n = re.sub(r"RVパーク|ＲＶパーク|RVPARK|ライト|湯YOUパーク|くるま旅パーク|[\s　・]", "", n, flags=re.I)
    return n.lower()


def rvp_facts(r):
    t = r.get("text", "")
    ic = set(r.get("icons", []))
    f = {"book": r["src"]}
    m = re.search(r"1泊\n([\d,]+)\s*円", t)
    if m:
        f["price"] = f"1泊 {m.group(1)}円〜／1台（区画・人数で変わる）"
    m = re.search(r"利用可能台数\n(\d+)", t)
    if m:
        f["slots"] = int(m.group(1))
    m = re.search(r"チェックイン ([^\n]+)\nチェックアウト ([^\n]+)", t)
    if m:
        f["checkin"] = f"チェックイン {m.group(1)} / チェックアウト {m.group(2)}"
    bits = [x for x in re.findall(r"(WEB予約: [◯×]|電話予約: [◯×]|メール予約: [◯×])", t)]
    if bits:
        f["reserve"] = " ／ ".join(b.replace("◯", "可").replace("×", "不可") for b in bits)
    m = re.search(r"電話：\s*([\d\-]+)", t)
    if m:
        f["tel"] = m.group(1)
    m = re.search(r"休業期間\n([^\n]+)", t)
    if m and "予約方法" not in m.group(1):
        f["season"] = m.group(1)[:80]
    f["sizes"] = [c.replace("トラベルトレーラー", "トレーラー").replace("軽キャンピングカー", "軽キャン") for c in r.get("cars", [])]
    f["pet"] = "可" if "ペットOK" in ic else ""
    f["power"] = "あり" if "電源あり" in ic else ""
    f["toilet"] = "24時間" if "24時間トイレあり" in ic else ""
    f["trash"] = "可" if "ごみ処理可能" in ic else ""
    f["water"] = "あり" if "水道あり" in ic else ""
    f["dump"] = "あり" if "ダンプステーションあり" in ic else ""
    f["dogrun"] = "あり" if "ドッグランあり" in ic else ""
    f["outside"] = "車外のテーブル利用ＯＫ" in ic
    f["generator"] = "可" if "発電機OK" in ic else ""
    f["fire"] = "可" if "焚火OK" in ic else ""
    f["bath_in"] = "施設内入浴施設あり" in ic
    f["bath_near"] = "近隣入浴施設あり" in ic
    return {k: v for k, v in f.items() if v not in ("", [], None, False)}


def score(s):
    """車中泊・仮眠の過ごしやすさの目安（0〜5）。許可の有無ではなく、設備と周りの便利さから計算する。"""
    nb = s.get("nearby", {})
    p = 0.0
    if s["kind"] in ("rv", "camp"):
        p += 2.5
    elif s["kind"] == "michi":
        p += 1.0
        n = s.get("park_normal") or 0
        p += 0.8 if n >= 150 else 0.5 if n >= 60 else 0.2 if n else 0
        if s.get("rv_attached"):
            p += 1.2
    elif s["kind"] == "sapa":
        p += 0.8
    else:
        p += 0.3
    o = nb.get("onsen", [])
    if o and o[0]["km"] <= 3:
        p += 1.0
    elif o and o[0]["km"] <= 10:
        p += 0.5
    c = nb.get("conv", [])
    if c and c[0]["km"] <= 2:
        p += 0.5
    if nb.get("food"):
        p += 0.3
    if nb.get("laundry") and nb["laundry"][0]["km"] <= 8:
        p += 0.2
    if "温泉施設" in s.get("facilities", []):
        p += 0.5
    if "シャワー" in s.get("facilities", []):
        p += 0.2
    return round(min(5.0, p), 1)


if __name__ == "__main__":
    main()
