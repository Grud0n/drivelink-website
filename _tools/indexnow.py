#!/usr/bin/env python3
"""Meldet geänderte Seiten an IndexNow (Bing und andere). Google macht nicht mit.
  python3 _tools/indexnow.py            alle Seiten mit lastmod = heute
  python3 _tools/indexnow.py --all      alle Seiten der Sitemap
Erst ausführen, wenn die Seiten online sind. Der Schlüssel ist absichtlich öffentlich."""
import datetime, json, os, re, sys, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = '0c5854021b25b2e140e508ac207bec39'
sm = open(os.path.join(ROOT, 'sitemap.xml'), encoding='utf-8').read()
heute = datetime.date.today().isoformat()
urls = [u for u, d in re.findall(r'<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>', sm) if '--all' in sys.argv or d == heute]
if not urls: print('Nichts zu melden'); sys.exit()
body = json.dumps({'host': 'drivelink-app.de', 'key': KEY, 'keyLocation': f'https://drivelink-app.de/{KEY}.txt', 'urlList': urls}).encode()
r = urllib.request.urlopen(urllib.request.Request('https://api.indexnow.org/indexnow', body, {'Content-Type': 'application/json; charset=utf-8'}), timeout=20)
print(r.status, len(urls), 'Seiten gemeldet')
