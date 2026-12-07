"""写真の見直し（12/7）：題名にその施設の名前が入っていない写真、景色・別の施設・道路の写真を外す。photos.py のあとに必ず回す。"""
import json,urllib.parse,re,sys
ph=json.load(open('data/photos.json'))
d={s['sid']:s for s in json.load(open('data/spots.json'))}
BAD=r'(から|眺望|景色|夜景|View of|交差点|蜜柑|雪だるま|パン|Lake|Sunset|夕陽|河川敷|ダイヤモンド|インターチェンジ|ホテル|hotel|新幹線|[市町村].{0,6} - panoramio|前 - panoramio|入口|号 )'
def n(x): return re.sub(r'[\s・　「」（）()]','',x)
keep={};drops=[]
for sid,lst in ph.items():
    s=d.get(sid)
    if not s: continue
    out=[]
    for p in lst:
        t=urllib.parse.unquote(p['title'])[5:]
        tn=n(t);tl=t.lower().replace('-','').replace(' ','').replace('_','')
        ok=False
        if not re.search(BAD,t,re.I):
            if s['kind']=='michi':
                sh=n(re.sub(r'[(（].*?[)）]','',s['short']))
                subs={sh[i:i+3] for i in range(len(sh)-2)} if len(sh)>=3 else set()
                ok = (len(sh)>=2 and sh in tn) or (('道の駅' in t or 'michi' in tl) and any(x in tn for x in subs) and '博物館' not in t) or (re.search(r'michinoeki|roadsidestation|rodesidestation|roadstation',tl) and not re.match(r'^道の駅\s*-',t))
                if re.match(r'^道の駅\s*-\s*panoramio',t): ok=False
            elif s['kind']=='sapa':
                st=n(re.sub(r'(サービスエリア|パーキングエリア|SA|PA|\(.*\)|（.*）)','',s['name']))
                ok = len(st)>=2 and st in tn and re.search(r'(SA|PA|ＳＡ|ＰＡ|サービス|パーキング|NEOPASA|クックラ)',t)
            else:
                core=n(re.sub(r'^(RVパーク|ＲＶパーク)\s*','',s['name']))
                ok = len(core)>=3 and (core.lower() in tn.lower() or core.lower()[:6] in tn.lower())
        (out if ok else drops).append(p if ok else (s['kind'],s['name'],t))
    if out: keep[sid]=out
json.dump(keep,open('data/photos.json','w'),ensure_ascii=False,indent=1,sort_keys=True)
print('sids',len(ph),'->',len(keep),'photos dropped',len(drops))
for x in drops: print('DROP', *x) if '-v' in sys.argv else None
for sid,l in keep.items():
    if d[sid]['kind']!='michi': 0 and print('KEEP',d[sid]['name'],'|',urllib.parse.unquote(l[0]['title'])[5:60])
