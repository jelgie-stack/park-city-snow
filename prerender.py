"""Write the latest forecast into index.html as plain text, plus sitemap.xml and robots.txt.

The page normally draws itself from data.json, which search engines and AI crawlers that don't run JavaScript
never see. They (and visitors with JavaScript off) get this text; everyone else sees the usual page, with the
same numbers. Only the part between the two "prerender" comments changes. Run after build.py:  python prerender.py

The site's address comes from the canonical link in index.html, so change it there if the site moves.
"""
import datetime as dt, html, json, os, re, sys

from pages import HUB, HUB_NAME, paths

ROOT = os.path.dirname(os.path.abspath(__file__))
START, END = '<!-- prerender:start (written by prerender.py, do not edit) -->', '<!-- prerender:end -->'
esc = html.escape


def inches(v):   # the page's own rounding
    if v is None: return 'no data'
    if v < 0.05: return '0″'
    if v < 0.95: return f'{v:.1f}″'
    if v < 10: return f'{int(v * 2 + 0.5) / 2:g}″'
    return f'{int(v + 0.5)}″'


def table(caption, head, rows):
    return ('<table><caption>' + esc(caption) + '</caption><thead><tr>' + ''.join(f'<th scope="col">{esc(h)}</th>' for h in head)
            + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{esc(str(c))}</td>' for c in r) + '</tr>' for r in rows) + '</tbody></table>')


def text(d):
    su, to = d['forecast']['summit'], d['forecast']['town']
    a, b = su['days'][0], su['days'][-1]
    day = lambda x: x['label'].split(' ', 1)[1]
    out = ['<h1>Park City snow forecast</h1>',
           f'<p>Updated {esc(d["updated_label"])}. Over the next {len(su["days"])} days ({esc(day(a))} to {esc(day(b))}), about '
           f'{su["total"]["p50"]}″ of snow is expected at the Park City Mountain summit (likely {su["total"]["p10"]}–{su["total"]["p90"]}″) '
           f'and about {to["total"]["p50"]}″ in town (likely {to["total"]["p10"]}–{to["total"]["p90"]}″).</p>']
    town = {x['iso']: x for x in to['days']}
    out.append('<h2>Snow forecast by day</h2>' + table(
        'Typical snow each day, with the 1-in-10 high and the chance of at least 1 inch at the summit',
        ['Day', 'Summit', 'Summit high', 'Chance of 1″+', 'Town'],
        [[x['label'], inches(x['p50']), inches(x['p90']), f'{x["p"]["1"]}%', inches((town.get(x['iso']) or {}).get('p50'))] for x in su['days']]))
    if su.get('total15'):
        t = su['total15']
        out.append(f'<p>15-day total at the summit: about {t["p50"]}″ (likely {t["p10"]}–{t["p90"]}″). Days 11–15 are low confidence.</p>')
    s = d.get('season') or {}; n = s.get('today') or {}
    if n.get('swe') is not None:
        depth = f'{n["depth"]}″ of snow on the ground and ' if n.get('depth') is not None else ''
        pct = f', {n["swe_pct"]}% of normal for the date' if n.get('swe_pct') is not None else ''
        out.append(f'<h2>Park City snowpack this season</h2><p>As of {esc(n["label"])}, the Thaynes Canyon snow station ({s["elev_ft"]:,} ft) has '
                   f'{depth}{n["swe"]}″ of water in the snowpack{pct}.</p>')
    weeks = [w for w in (d.get('longrange') or {}).get('weeks') or [] if w.get('says')]
    if weeks:
        out.append('<h2>Next 4 weeks</h2><ul>' + ''.join(f'<li>{esc(w["label"])} {esc(w["says"])}</li>' for w in weeks) + '</ul><p><a href="30-day-forecast/">Park City’s 30-day snow forecast</a></p>')
    m = d.get('accuracy')
    if m:
        out.append('<h2>Which forecast model has been most accurate?</h2><p>'
                   + (f'{esc(m["leader"])} has been closest so far this season.' if m.get('leader') else 'It is too close to call so far this season.')
                   + f' Average miss per day over {m["days"]} days, from forecasts made 1–3 days ahead: '
                   + ', '.join(f'{esc(k)} {v:.1f}″' for k, v in zip(m['models'], m['avg'])) + '.</p>')
    out.append(f'<p><a href="{HUB}/">{HUB_NAME}</a></p>')
    return '<section id="plain">\n' + '\n'.join(out) + '\n</section>'


def save(name, body):
    path = os.path.join(ROOT, name)
    with open(path + '.tmp', 'w', encoding='utf-8') as f: f.write(body)
    os.replace(path + '.tmp', path)


def main():
    page = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    d = json.load(open(os.path.join(ROOT, 'data.json'), encoding='utf-8'))
    if page.count(START) != 1 or page.count(END) != 1 or page.index(START) > page.index(END):
        sys.exit('index.html has lost its prerender comments; nothing written')
    url = re.search(r'<link rel="canonical" href="(https://[^"]+/)">', page)
    if not url: sys.exit('no canonical link in index.html; nothing written')
    places = paths()
    block = text(d)   # build everything first, so an error leaves every file as it was
    save('index.html', page[:page.index(START)] + START + '\n' + block + '\n' + page[page.index(END):])
    save('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
         f'  <url><loc>{esc(url[1])}</loc><lastmod>{dt.datetime.fromisoformat(d["updated"]).isoformat()}</lastmod></url>\n'
         + ''.join(f'  <url><loc>{esc(url[1] + p)}</loc></url>\n' for p in places) + '</urlset>\n')
    save('robots.txt', f'User-agent: *\nAllow: /\n\nSitemap: {url[1]}sitemap.xml\n')
    print('wrote the forecast text,', len(block), 'characters')


if __name__ == '__main__':
    main()
