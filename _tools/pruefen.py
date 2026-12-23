#!/usr/bin/env python3
"""Prüft die ganze Website vor dem Veröffentlichen: Links, JSON-LD, Titel, Canonicals, Sitemap. Exit 1 bei Fehlern."""
import glob, json, os, re, sys
from html.parser import HTMLParser
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT)
BASE = 'https://drivelink-app.de/'
err, titles, descs = [], {}, {}
VOID = {'area','base','br','col','embed','hr','img','input','link','meta','source','track','wbr'}
class P(HTMLParser):
    def __init__(s): super().__init__(); s.links=[]; s.ids=set(); s.h1=0; s.stack=[]; s.bad=[]
    def handle_starttag(s,t,a):
        a=dict(a); s.h1+=t=='h1'
        if a.get('id'): s.ids.add(a['id'])
        for k in ('href','src'):
            if a.get(k): s.links.append(a[k])
        if t not in VOID: s.stack.append(t)
    def handle_startendtag(s,t,a): s.handle_starttag(t,a); s.stack and t not in VOID and s.stack.pop()
    def handle_endtag(s,t):
        if t in VOID: return
        if s.stack and s.stack[-1]==t: s.stack.pop()
        else: s.bad.append(t)
pages = {f: P() for f in sorted(glob.glob('*.html')+glob.glob('en/*.html')+glob.glob('treffen/*.html'))}
src = {f: open(f, encoding='utf-8').read() for f in pages}
for f,p in pages.items(): p.feed(src[f])
for f,p in pages.items():
    s=src[f]
    if p.bad or p.stack: err.append(f'{f}: HTML nicht sauber verschachtelt {p.bad[:3]} {p.stack[:3]}')
    if p.h1!=1: err.append(f'{f}: {p.h1} h1')
    t=re.search(r'<title>([^<]+)',s); d=re.search(r'name="description" content="([^"]+)',s); c=re.search(r'rel="canonical" href="([^"]+)',s)
    for n,m,store in (('Titel',t,titles),('Beschreibung',d,descs)):
        if not m: err.append(f'{f}: {n} fehlt'); continue
        if m[1] in store: err.append(f'{f}: {n} doppelt mit {store[m[1]]}')
        store[m[1]]=f
    want=BASE+re.sub(r'index\.html$','',f)
    if not c or c[1]!=want: err.append(f'{f}: canonical {c and c[1]} statt {want}')
    for j in re.findall(r'<script type="application/ld\+json">(.*?)</script>',s,re.S):
        try: json.loads(j)
        except ValueError as x: err.append(f'{f}: JSON-LD kaputt {x}')
    for l in p.links:
        if re.match(r'(https?:|mailto:|tel:|data:)',l): 
            if l.startswith('http:'): err.append(f'{f}: http-Link {l}')
            continue
        path,_,frag=l.partition('#'); tgt=os.path.normpath(os.path.join(os.path.dirname(f),path)) if path else f
        if os.path.isdir(tgt): tgt=os.path.normpath(tgt+'/index.html')
        if not os.path.exists(tgt): err.append(f'{f}: toter Link {l}')
        elif frag and tgt in pages and frag not in pages[tgt].ids: err.append(f'{f}: Anker fehlt {l}')
    if re.search(r'\{\{|TODO|None|undefined',re.sub(r'(?s)<(script|style).*?</\1>','',s)): err.append(f'{f}: Platzhalter im Text')
sm=re.findall(r'<loc>([^<]+)',open('sitemap.xml').read())
have={BASE+re.sub(r'index\.html$','',f) for f in pages}
err+=[f'Sitemap: {u} fehlt als Datei' for u in sm if u not in have]+[f'Sitemap: {u} nicht gelistet' for u in have-set(sm)]
print('\n'.join('FEHLER '+x for x in err) or f'OK: {len(pages)} Seiten, {len(sm)} in der Sitemap'); sys.exit(bool(err))
