#!/usr/bin/env python3
"""Baut aus _tools/termine.json die Terminseiten von drivelink-app.de.

  python3 _tools/build.py            Seiten + Sitemap schreiben
  python3 _tools/build.py --check    nur prüfen, nichts schreiben (Exit 1 bei Fehlern)
  python3 _tools/build.py --touch faq.html   lastmod einer Handseite auf heute setzen

Erzeugt: autotreffen-termine.html, autotreffen-sachsen.html, treffen/<slug>.html,
autotreffen-app-vergleich.html (Text in _tools/vergleich.html),
den Block „Nächste Treffen" in autotreffen-finden.html und sitemap.xml.
lastmod ändert sich nur, wenn sich der Inhalt einer Seite wirklich geändert hat.
"""
import datetime as dt, html, json, math, os, re, sys
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = 'https://drivelink-app.de/'
STORE = 'https://apps.apple.com/de/app/drivelink-carmeets-spots/id6761045574'
TZ = ZoneInfo('Europe/Berlin')
TODAY = dt.datetime.now(TZ).date()
WD = ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag']
MO = ['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember']
DRESDEN = (51.0504, 13.7373)
STATIC = ['', 'autotreffen-termine.html', 'autotreffen-sachsen.html', 'autotreffen-finden.html', 'autotreffen-app-vergleich.html',
          'gemeinsame-ausfahrten.html', 'faq.html', 'support.html', 'datenschutz.html', 'impressum.html',
          'en/', 'en/car-meets.html', 'en/group-drives.html', 'en/faq.html', 'en/support.html', 'en/privacy.html']
LAENDER = {'DE': 'Deutschland', 'AT': 'Österreich', 'CH': 'Schweiz', 'BE': 'Belgien', 'IT': 'Italien', 'CZ': 'Tschechien', 'PL': 'Polen'}
e = html.escape


def day(s): return dt.date.fromisoformat(s[:10])
def last_day(t):
    """Letzter Veranstaltungstag; Ende in der Nacht (bis 6 Uhr) zählt zum Vortag."""
    s = t.get('ende') or t['start']
    d = day(s)
    if 'T' in s and int(s[11:13]) < 6 and d > day(t['start']): d -= dt.timedelta(days=1)
    return d
def kurz(t): return t.get('kurz') or re.sub(r'\s20\d\d$', '', t['name'])
def ort(t): return t.get('ort_lang') or t['ort']


def datum(t, wt=True):
    a, b = day(t['start']), last_day(t)
    if a == b:
        s = f'{a.day}. {MO[a.month-1]} {a.year}'
        return f'{WD[a.weekday()]}, {s}' if wt else s
    if a.month == b.month: return f'{a.day}. bis {b.day}. {MO[a.month-1]} {a.year}'
    return f'{a.day}. {MO[a.month-1]} bis {b.day}. {MO[b.month-1]} {b.year}'


def datum_kurz(t):
    a, b = day(t['start']), last_day(t)
    if a == b: return f'{WD[a.weekday()][:2]} {a:%d.%m.}'
    return f'{a:%d.%m.}–{b:%d.%m.}' if a.month != b.month else f'{a:%d.}–{b:%d.%m.}'


def iso(s):
    if 'T' not in s: return s
    return dt.datetime.fromisoformat(s).replace(tzinfo=TZ).isoformat()


def adresse(t):
    return ', '.join(x for x in [t['venue'], t['strasse'], f"{t['plz']} {t['ort']}"] if x)


def km(t):
    if not t.get('koord'): return None
    (a, b), (c, d) = map(lambda p: (math.radians(p[0]), math.radians(p[1])), (DRESDEN, t['koord']))
    h = math.sin((c-a)/2)**2 + math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return int(round(2*6371*math.asin(math.sqrt(h)), -1))


# ---------- Prüfung ----------
def validate(tr):
    err, seen = [], set()
    for t in tr:
        n = t.get('slug', '?')
        if n in seen: err.append(f'{n}: slug doppelt')
        seen.add(n)
        if not re.fullmatch(r'[a-z0-9-]+', n): err.append(f'{n}: slug ungültig')
        for k in ['name', 'art', 'ort', 'region', 'land', 'plz', 'termine', 'zeit', 'eintritt', 'text', 'punkte', 'veranstalter', 'links', 'quelle', 'geprueft']:
            if not t.get(k): err.append(f'{n}: Feld {k} fehlt')
        if t.get('land') not in LAENDER: err.append(f'{n}: Land unbekannt')
        for x in t.get('termine', []):
            try:
                s = dt.datetime.fromisoformat(x['start'])
                if x.get('ende') and dt.datetime.fromisoformat(x['ende']) < s: err.append(f'{n}: Ende vor Beginn')
                if not 2026 <= s.year <= 2030: err.append(f'{n}: Jahr unplausibel')
            except ValueError: err.append(f'{n}: Datum ungültig {x}')
        for l, u in t.get('links', []):
            if not u.startswith('https://'): err.append(f'{n}: Link ohne https: {u}')
        if t.get('geprueft') and day(t['geprueft']) > TODAY: err.append(f'{n}: Prüfdatum in der Zukunft')
        if re.search(r'[\u200b-\u200f\u2060-\u2064\ufeff]', json.dumps(t, ensure_ascii=False)): err.append(f'{n}: unsichtbare Zeichen')
    return err


# ---------- Rahmen ----------
def page(path, title, desc, body, ld, nav, og='assets/screens/events.jpg', crumbs=None, eyebrow=('DriveLink Roadbook', '')):
    p = '../' if '/' in path else ''
    url = BASE + path
    graph = list(ld)
    if crumbs:
        graph.append({'@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': i, 'name': n, 'item': BASE + u} for i, (n, u) in enumerate(crumbs, 1)]})
    cur = lambda k: ' aria-current="page"' if k == nav else ''
    crumb_html = ''
    if crumbs:
        crumb_html = '<nav class="crumbs" aria-label="Brotkrumen">' + ' <span aria-hidden="true">/</span> '.join(
            f'<a href="{p}{u or "./"}">{e(n)}</a>' if i < len(crumbs) - 1 else f'<span aria-current="page">{e(n)}</span>'
            for i, (n, u) in enumerate(crumbs)) + '</nav>'
    home = p or './'
    ld_json = json.dumps({'@context': 'https://schema.org', '@graph': graph}, ensure_ascii=False, indent=1).replace('</', '<\\/')
    return f'''<!DOCTYPE html>
<html lang="de">
<head>
  <!-- Automatisch erzeugt von _tools/build.py – Änderungen in _tools/termine.json machen -->
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{e(title)}</title>
  <meta name="description" content="{e(desc)}">
  <link rel="canonical" href="{url}">
  <meta name="apple-itunes-app" content="app-id=6761045574">
  <meta name="theme-color" content="#0B0C10">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="DriveLink">
  <meta property="og:title" content="{e(title)}">
  <meta property="og:description" content="{e(desc)}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{BASE}{og}">
  <meta property="og:locale" content="de_DE">
  <link rel="icon" type="image/png" href="{p}assets/drivelink-logo-180.png">
  <link rel="apple-touch-icon" href="{p}assets/drivelink-logo-180.png">
  <link rel="stylesheet" href="{p}styles.css">
  <script>document.documentElement.classList.add('js');</script>
  <script type="application/ld+json">
{ld_json}
  </script>
</head>
<body>

  <header class="site">
    <div class="wrap">
      <a href="{home}" class="brand">
        <img src="{p}assets/drivelink-logo-180.png" alt="" width="28" height="28">
        DriveLink
      </a>
      <nav class="site" aria-label="Hauptmenü">
        <a href="{p}autotreffen-finden.html">Autotreffen</a>
        <a href="{p}autotreffen-termine.html"{cur('termine')}>Termine</a>
        <a href="{p}gemeinsame-ausfahrten.html">Ausfahrten</a>
        <a href="{p}faq.html">FAQ</a>
        <a href="{p}support.html">Support</a>
        <a class="lang" href="{p}en/car-meets.html" hreflang="en" lang="en" title="English version">EN</a>
      </nav>
    </div>
  </header>

  <main class="page wrap">
    <div class="page-eyebrow"><span>{e(eyebrow[0])}</span><span>{e(eyebrow[1])}</span></div>
    {crumb_html}
{body}
  </main>

  <footer class="site">
    <div class="wrap">
      <div class="links">
        <a href="{p}autotreffen-finden.html">Autotreffen finden</a>
        <a href="{p}autotreffen-termine.html">Termine 2027</a>
        <a href="{p}autotreffen-sachsen.html">Autotreffen Sachsen</a>
        <a href="{p}autotreffen-app-vergleich.html">App-Vergleich</a>
        <a href="{p}gemeinsame-ausfahrten.html">Gemeinsame Ausfahrten</a>
        <a href="{p}faq.html">FAQ</a>
        <a href="{p}support.html">Support</a>
        <a href="{p}datenschutz.html">Datenschutz</a>
        <a href="{p}impressum.html">Impressum</a>
        <a href="{p}en/car-meets.html" hreflang="en" lang="en">English</a>
      </div>
      <p class="copy">drivelink-app.de · made in dresden · © 2026 DriveLink · <a href="https://www.instagram.com/drivelink.app/">instagram</a></p>
    </div>
  </footer>

  <script src="{p}script.js"></script>
</body>
</html>
'''


def cta(h, txt):
    return f'''    <div class="cta-band">
      <h2>{h}</h2>
      <p>{txt}</p>
      <div class="cta-row">
        <a class="btn btn-primary" href="{STORE}">Im App Store laden <span class="arr" aria-hidden="true">→</span></a>
      </div>
    </div>'''


def rows(items, p='', dist=False):
    out = ['<ul class="term-list">']
    for t, x in items:
        sub = f"{t['art']} · {ort(t)}, {t['region']}" + (f' ({LAENDER[t["land"]]})' if t['land'] != 'DE' else '')
        if dist and km(t): sub += f' · rund {km(t)} km Luftlinie ab Dresden'
        extra = f'<span class="t-theme">{e(x["thema"])}</span>' if x.get('thema') else ''
        out.append(f'<li><a href="{p}treffen/{t["slug"]}.html"><time datetime="{x["start"][:10]}">{datum_kurz(x)}</time>'
                   f'<span class="t-main"><strong>{e(kurz(t))}</strong>{extra}<span class="t-sub">{e(sub)}</span></span>'
                   f'<span class="t-fee">{e(eintritt_kurz(t))}</span></a></li>')
    out.append('</ul>')
    return '\n'.join(out)


def eintritt_kurz(t):
    if 'preis' in t:
        if t['preis'] == 0: return 'Eintritt frei'
        z = f"{t['preis']:.2f}".replace('.', ',') if t['preis'] % 1 else str(int(t['preis']))
        return f'ab {z} €'
    return ''


def upcoming(tr):
    it = [(t, x) for t in tr for x in t['termine'] if last_day(x) >= TODAY]
    return sorted(it, key=lambda i: (i[1]['start'][:10], i[0]['name']))


# ---------- Seiten ----------
def detail(t, tr):
    path = f'treffen/{t["slug"]}.html'
    multi = len(t['termine']) > 1
    kommend = [x for x in t['termine'] if last_day(x) >= TODAY]
    haupt = (kommend or t['termine'][-1:])[0]
    vorbei = not kommend
    jahr = day(haupt['start']).year
    wo = ort(t)
    title = f"{kurz(t)} {jahr} {t.get('wo') or 'in ' + wo}: Termin, Ort und Eintritt"
    if wo.split(' ')[0].split('/')[0] in kurz(t): title = f'{kurz(t)} {jahr}: Termin, Ort und Eintritt'
    if len(title) > 66: title = title.replace('Termin, Ort und Eintritt', 'Termin und Ort')
    if multi: title = title.replace(': Termin', ': Termine')
    wann = ('nächster Termin: ' if multi else '') + datum(haupt)
    desc = f"{kurz(t)} {jahr}: {wann}, {t['venue'] or wo}{', ' + wo if t['venue'] and wo not in t['venue'] else ''}. Eintritt: {t['eintritt']}."
    if len(desc) > 158: desc = f"{kurz(t)} {jahr}: {wann}, {wo}. Ort, Uhrzeit, Eintritt und Programm im Überblick."
    dl = []
    if multi:
        dl.append(('Termine', '<ul class="t-dates">' + ''.join(
            f'<li{" class=past" if last_day(x) < TODAY else ""}><time datetime="{x["start"][:10]}">{datum(x)}</time>{" · " + e(x["thema"]) if x.get("thema") else ""}</li>' for x in t['termine']) + '</ul>'))
    else:
        dl.append(('Datum', f'<time datetime="{haupt["start"][:10]}">{datum(haupt)}</time>'))
    dl += [('Uhrzeit', e(t['zeit'])),
           ('Ort', f'<a href="https://maps.apple.com/?q={quote_plus(adresse(t))}">{e(adresse(t))}</a>'),
           ('Eintritt', e(t['eintritt'])), ('Veranstalter', e(t['veranstalter']))]
    facts = '<dl class="facts">' + ''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in dl) + '</dl>'
    links = ''.join(f'<a class="btn btn-secondary" href="{e(u)}" rel="noopener">{e(l)}</a>' for l, u in t['links'])
    others = [i for i in upcoming([o for o in tr if o is not t])]
    same = [i for i in others if i[0]['region'] == t['region']]
    pick, seen = [], set()
    for i in same + sorted(others, key=lambda i: abs((day(i[1]['start']) - day(haupt['start'])).days)):
        if i[0]['slug'] in seen: continue
        seen.add(i[0]['slug']); pick.append(i)
        if len(pick) == 4: break
    pick.sort(key=lambda i: i[1]['start'])
    note = '<p class="t-past">Dieses Treffen ist vorbei. Aktuelle Termine findest du im <a href="../autotreffen-termine.html">Kalender</a>.</p>' if vorbei else ''
    body = f'''
    <h1>{e(t['name'])}</h1>
    {note}
    <p class="lead">{e(t['text'])}</p>
    {facts}
    <h2>Was dich erwartet</h2>
    <ul>{''.join(f'<li>{e(x)}</li>' for x in t['punkte'])}</ul>
    <h2>Infos beim Veranstalter</h2>
    <p>DriveLink ist nicht der Veranstalter. Programm, Preise und Zeiten können sich ändern, schau deshalb vor der Anfahrt noch einmal beim Veranstalter nach.</p>
    <div class="related">{links}</div>
    <p class="t-src">Zuletzt geprüft am {day(t['geprueft']).day}. {MO[day(t['geprueft']).month-1]} {day(t['geprueft']).year} · Quelle: {e(t['quelle'])}</p>
    {'' if vorbei else f"""<h2>Gemeinsam hinfahren</h2>
    <p>{e(kurz(t))} ist in DriveLink eingetragen. Du kannst dort zusagen, die Navigation zum Treffpunkt starten und mit deinen Leuten <a href="../gemeinsame-ausfahrten.html">als Kolonne hinfahren</a>. Die App ist kostenlos und läuft auf dem iPhone.</p>
    <div class="cta-row"><a class="btn btn-primary" href="{STORE}">Im App Store laden <span class="arr" aria-hidden="true">→</span></a></div>"""}
    <h2>Weitere Treffen</h2>
    {rows(pick, '../')}
    <p><a href="../autotreffen-termine.html">Alle Autotreffen-Termine →</a></p>'''
    ld = []
    for x in t['termine']:
        ev = {'@type': 'Event', 'name': kurz(t) + (f": {x['thema']}" if x.get('thema') else f' {day(x["start"]).year}'),
              'startDate': iso(x['start']), 'eventStatus': 'https://schema.org/EventScheduled',
              'eventAttendanceMode': 'https://schema.org/OfflineEventAttendanceMode', 'description': t['text'], 'url': BASE + path,
              'location': {'@type': 'Place', 'name': t['venue'] or t['ort'], 'address': {k: v for k, v in {
                  '@type': 'PostalAddress', 'streetAddress': t['strasse'], 'postalCode': t['plz'], 'addressLocality': t['ort'],
                  'addressRegion': t['region'], 'addressCountry': t['land']}.items() if v}},
              'organizer': {'@type': 'Organization', 'name': t['veranstalter'], 'url': t['links'][0][1]}}
        if x.get('ende'): ev['endDate'] = iso(x['ende'])
        if t.get('preis') == 0: ev['isAccessibleForFree'] = True
        ld.append(ev)
    return path, page(path, title, desc, body, ld, 'termine', crumbs=[('DriveLink', ''), ('Autotreffen-Termine', 'autotreffen-termine.html'), (kurz(t), path)], eyebrow=('DriveLink Roadbook', f"{t['art']} / {t['region']}"))


def itemlist(items):
    seen, li = set(), []
    for t, _ in items:
        if t['slug'] in seen: continue
        seen.add(t['slug'])
        li.append({'@type': 'ListItem', 'position': len(li) + 1, 'name': kurz(t), 'url': f"{BASE}treffen/{t['slug']}.html"})
    return {'@type': 'ItemList', 'itemListElement': li}


def stand(tr):
    d = max(day(t['geprueft']) for t in tr)
    return f'{d.day}. {MO[d.month-1]} {d.year}'


def kalender(tr):
    up = upcoming(tr)
    jahre = sorted({day(x['start']).year for _, x in up})
    j = '/'.join(map(str, jahre))
    n = len({t['slug'] for t, _ in up})
    months = {}
    for i in up: months.setdefault((day(i[1]['start']).year, day(i[1]['start']).month), []).append(i)
    jump = ' '.join(f'<a href="#{MO[m-1].lower().replace("ä", "ae")}-{y}">{MO[m-1]}</a>' for y, m in months)
    blocks = '\n'.join(f'    <h2 id="{MO[m-1].lower().replace("ä", "ae")}-{y}">Autotreffen im {MO[m-1]} {y}</h2>\n{rows(v)}' for (y, m), v in months.items())
    reg = {}
    for t, x in up: reg.setdefault(t['region'], {})[t['slug']] = t
    regs = ''.join(f'<div class="topic-card"><h3>{e(r)}</h3><p>' + ', '.join(f'<a href="treffen/{s}.html">{e(kurz(t))}</a> ({e(ort(t))})' for s, t in v.items()) + '</p></div>' for r, v in sorted(reg.items()))
    frei = [t for t in {t['slug']: t for t, _ in up}.values() if t.get('preis') == 0]
    frei_txt = ' und '.join(f'<a href="treffen/{t["slug"]}.html">{e(kurz(t))}</a>' for t in frei)
    nxt, nx = up[0]
    body = f'''
    <h1>Autotreffen {j}: Termine</h1>
    <p class="lead">{n} Tuningtreffen, Markentreffen und Auto-Festivals in Deutschland und Österreich mit {len(up)} Terminen. Datum, Ort und Eintritt stammen aus den Angaben der Veranstalter.</p>
    <p>Als Nächstes: <a href="treffen/{nxt['slug']}.html"><strong>{e(kurz(nxt))}</strong></a> am {datum(nx)} in {e(ort(nxt))}. Diese Liste zeigt eine Auswahl. Alle eingetragenen Treffen siehst du in der <a href="./">DriveLink-App</a> auf der Karte, auch spontane und kleinere.</p>
    <nav class="jump" aria-label="Monate">{jump}</nav>
    <p class="t-src">Zuletzt geprüft am {stand(tr)}</p>
{blocks}
    <h2>Treffen nach Region</h2>
    <div class="topic-grid">{regs}</div>
    <p>Mehr zur Szene rund um Dresden, Zwickau und Chemnitz steht auf der Seite <a href="autotreffen-sachsen.html">Autotreffen in Sachsen</a>.</p>
    <h2>Häufige Fragen</h2>
    <h3>Wann beginnt die Tuning-Saison?</h3>
    <p>Die meisten Treffen im Freien laufen von April bis Oktober. Im Winter gibt es vor allem Hallentreffen und Eisrennen.</p>
    {f'<h3>Welche Treffen sind kostenlos?</h3><p>Freien Eintritt haben zurzeit in dieser Liste: {frei_txt}.</p>' if frei else ''}
    <h3>Mein Treffen fehlt. Wie kommt es in die Liste?</h3>
    <p>Trag es kostenlos in der <a href="{STORE}">DriveLink-App</a> ein, unter „Events“, oder schreib uns an <a href="mailto:support.drivelink.app@gmail.com?subject=Treffen%20eintragen">support.drivelink.app@gmail.com</a> mit Datum, Ort und Link. Wir prüfen die Angaben und nehmen das Treffen auf.</p>
{cta('Treffen auf der Karte sehen', 'In DriveLink findest du Treffen in deiner Nähe, sagst zu und fährst mit deinen Leuten gemeinsam hin. Kostenlos fürs iPhone.')}'''
    return 'autotreffen-termine.html', page('autotreffen-termine.html', f'Autotreffen {j}: Termine für Tuningtreffen & Carmeets',
        f'Autotreffen {j} mit geprüften Terminen: {n} Tuningtreffen, Markentreffen und Auto-Festivals nach Monat und Region, mit Ort und Eintritt.',
        body, [itemlist(up)], 'termine', crumbs=[('DriveLink', ''), ('Autotreffen-Termine', 'autotreffen-termine.html')], eyebrow=('DriveLink Roadbook', 'Kalender'))


def sachsen(tr):
    up = upcoming(tr)
    sn = [i for i in up if i[0]['region'] == 'Sachsen']
    nb = [i for i in up if i[0]['region'] in ('Thüringen', 'Sachsen-Anhalt', 'Brandenburg')]
    j = '/'.join(map(str, sorted({day(x['start']).year for _, x in sn} or {TODAY.year})))
    orte = list(dict.fromkeys(ort(t) for t, _ in sn))
    body = f'''
    <h1>Autotreffen in Sachsen {j}</h1>
    <p class="lead">{len(sn)} geprüfte Termine in Sachsen, dazu {len(nb)} in Thüringen und Sachsen-Anhalt. Die sächsischen Treffen finden in {e(', '.join(orte[:-1]))} und {e(orte[-1])} statt.</p>
    <p class="t-src">Zuletzt geprüft am {stand([t for t, _ in sn + nb])}</p>
    <h2>Tuningtreffen und Autotreffen in Sachsen</h2>
{rows(sn, dist=True)}
    <h2>Autotreffen in Dresden</h2>
    <p>Ein regelmäßiger Treff in Dresden ist die <strong>Elbeparkreihe 12</strong> am Elbepark in Pieschen. In der Saison trifft man sich dort freitags um 22 Uhr, der Eintritt ist frei. Im Winter pausiert der Treff, wann es weitergeht, steht auf Instagram bei <a href="https://www.instagram.com/elbeparkreihe12/" rel="noopener">@elbeparkreihe12</a> und in DriveLink.</p>
    <p>Kleinere Treffen in Dresden werden oft erst kurz vorher angekündigt, meistens in Storys. Wenn du sie nicht verpassen willst, öffne in DriveLink den Tab „Events“ und sortiere nach Entfernung.</p>
    <h2>In der Nähe: Thüringen und Sachsen-Anhalt</h2>
{rows(nb, dist=True)}
    <h2>Du organisierst ein Treffen in Sachsen?</h2>
    <p>DriveLink kommt aus Dresden. Trag dein Treffen kostenlos in der App ein oder schick uns Datum, Ort und Link an <a href="mailto:support.drivelink.app@gmail.com?subject=Treffen%20in%20Sachsen">support.drivelink.app@gmail.com</a>. Dann steht es auch auf dieser Seite.</p>
    <div class="related"><a class="btn btn-secondary" href="autotreffen-termine.html">Alle Termine {j}</a><a class="btn btn-secondary" href="autotreffen-finden.html">So findest du Treffen</a></div>
{cta('Zusammen hinfahren', 'Zusagen, Navigation starten, als Kolonne fahren. DriveLink ist kostenlos fürs iPhone.')}'''
    return 'autotreffen-sachsen.html', page('autotreffen-sachsen.html', f'Autotreffen in Sachsen {j}: Dresden, Zwickau, Chemnitz',
        f'Autotreffen und Tuningtreffen in Sachsen {j}: geprüfte Termine in {", ".join(orte[:4])} und der regelmäßige Treff am Elbepark Dresden.',
        body, [itemlist(sn + nb)], 'termine', crumbs=[('DriveLink', ''), ('Autotreffen-Termine', 'autotreffen-termine.html'), ('Sachsen', 'autotreffen-sachsen.html')], eyebrow=('DriveLink Roadbook', 'Region / Sachsen'))


VERGLEICH_STAND = '2026-12-23'  # nur ändern, wenn alle Angaben neu geprüft sind


def vergleich():
    d = day(VERGLEICH_STAND)
    body = read('_tools/vergleich.html').replace('{{STAND}}', f'{d.day}. {MO[d.month-1]} {d.year}').replace('{{CTA}}', cta('DriveLink ausprobieren', 'Treffen finden, Route planen, als Kolonne fahren. Kostenlos fürs iPhone.'))
    path = 'autotreffen-app-vergleich.html'
    return path, page(path, 'Welche App für Autotreffen? 9 Apps im Vergleich', 'Apps für Autotreffen und gemeinsame Ausfahrten im Vergleich: Blinker, CARlender, DeepDays, DriveLink, REVGARAGE, STRADA1, WEhicles und mehr.',
        body, [], 'vergleich', crumbs=[('DriveLink', ''), ('Autotreffen finden', 'autotreffen-finden.html'), ('App-Vergleich', path)], eyebrow=('DriveLink Roadbook', 'App-Vergleich'))


def finden_block(tr, old):
    seen, pick = set(), []
    for i in upcoming(tr):
        if i[0]['slug'] in seen: continue
        seen.add(i[0]['slug']); pick.append(i)
        if len(pick) == 6: break
    a, b = '<!-- TERMINE:START -->', '<!-- TERMINE:ENDE -->'
    assert old.count(a) == 1 and old.count(b) == 1, 'Marker in autotreffen-finden.html fehlen'
    new = f'''{a}
    <h2>Die nächsten Autotreffen</h2>
{rows(pick)}
    <p><a href="autotreffen-termine.html">Alle Autotreffen-Termine →</a></p>
    {b}'''
    return old[:old.index(a)] + new + old[old.index(b) + len(b):]


def read(p):
    f = os.path.join(ROOT, p)
    return open(f, encoding='utf-8').read() if os.path.exists(f) else None


def main():
    tr = json.load(open(os.path.join(ROOT, '_tools/termine.json'), encoding='utf-8'))['treffen']
    err = validate(tr)
    if err: print('\n'.join('FEHLER ' + x for x in err)); sys.exit(1)
    out = dict([kalender(tr), sachsen(tr), vergleich()] + [detail(t, tr) for t in tr])
    out['autotreffen-finden.html'] = finden_block(tr, read('autotreffen-finden.html'))
    changed = {p for p, c in out.items() if read(p) != c}
    if '--check' in sys.argv:
        print(f'OK: {len(tr)} Treffen, {len(changed)} Seiten würden sich ändern'); return
    for p in changed:
        f = os.path.join(ROOT, p); os.makedirs(os.path.dirname(f), exist_ok=True)
        open(f, 'w', encoding='utf-8').write(out[p])
    if '--touch' in sys.argv: changed |= set(sys.argv[sys.argv.index('--touch') + 1:])
    old = dict(re.findall(r'<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>', read('sitemap.xml') or ''))
    urls = [u for u in STATIC if read(u + 'index.html' if u in ('', 'en/') else u)] + [f'treffen/{t["slug"]}.html' for t in tr]
    lm = lambda u: TODAY.isoformat() if u in changed or (u + 'index.html') in changed else old.get(BASE + u, TODAY.isoformat())
    sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + ''.join(
        f'  <url><loc>{BASE}{u}</loc><lastmod>{lm(u)}</lastmod></url>\n' for u in urls) + '</urlset>\n'
    open(os.path.join(ROOT, 'sitemap.xml'), 'w', encoding='utf-8').write(sm)
    print(f'{len(changed)} Seiten geschrieben:', ', '.join(sorted(changed)) or '-')


if __name__ == '__main__': main()
