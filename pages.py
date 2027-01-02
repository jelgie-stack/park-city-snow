"""Link the data pages together, from the one list in pages.json. Run after elnino.py and snowtotals.py:  python pages.py

Writes the part between the "snow data" comments in three kinds of place:
  index.html             the Park City snow data group: up to four featured pages
  snow-data/index.html   every page, by topic, each with a small picture of its chart
  <page>/index.html      links to the page's related pages and to the index
It also writes the tip jar into the footer of all of them, between the "tip jar" comments.
prerender.py reads the same list for sitemap.xml.

To add a page: add it to pages.json and put both pairs of comments (START, END and TIP_START, TIP_END) in its index.html,
the tip jar pair inside <footer>, with the .tipjar and .tiplink styles from another data page. To give it a picture on
the index, add a function to PICTURES.
"""
import html, json, os, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
START, END = '<!-- snow data:start (written by pages.py, do not edit) -->', '<!-- snow data:end -->'
TIP_START, TIP_END = '<!-- tip jar:start (written by pages.py, do not edit) -->', '<!-- tip jar:end -->'
TIP_URL = 'https://ko-fi.com/parkcitypow'   # empty takes the tip jar off every page
HUB, HUB_NAME = 'snow-data', 'Park City snow data'
MOST_FEATURED, MOST_RELATED = 4, 3
DAYS = 288                     # the winter curves run from Oct 1 to mid-July
CHEV = '<svg class="chev" viewBox="0 0 18 18" aria-hidden="true"><path d="M4 7l5 5 5-5"/></svg>'
esc = html.escape


def load():
    """The list, checked, so a typing slip stops here and not as a broken link on the site."""
    with open(os.path.join(ROOT, 'pages.json'), encoding='utf-8') as f: d = json.load(f)
    slugs = [p['slug'] for p in d['pages']]
    bad = []
    if len(set(slugs)) < len(slugs): bad.append('a slug is listed twice')
    if len(d['featured']) > MOST_FEATURED: bad.append(f'more than {MOST_FEATURED} featured pages')
    bad += [f'featured page {s} is not in the list' for s in d['featured'] if s not in slugs]
    for p in d['pages']:
        if p['topic'] not in d['topics']: bad.append(f'{p["slug"]}: unknown topic {p["topic"]}')
        if len(p['related']) > MOST_RELATED: bad.append(f'{p["slug"]}: more than {MOST_RELATED} related pages')
        bad += [f'{p["slug"]}: related page {s} is itself or not in the list' for s in p['related'] if s not in slugs or s == p['slug']]
        if not os.path.exists(os.path.join(ROOT, p['slug'], 'index.html')): bad.append(f'{p["slug"]}/index.html does not exist')
    if bad: sys.exit('pages.json: ' + '; '.join(bad))
    return d


def paths():
    """Every page's folder, the index first, for the sitemap. Unchecked: a slip in the list must not hold up the forecast text."""
    with open(os.path.join(ROOT, 'pages.json'), encoding='utf-8') as f: return [HUB + '/'] + [p['slug'] + '/' for p in json.load(f)['pages']]


def data(slug):
    with open(os.path.join(ROOT, slug, 'data.json'), encoding='utf-8') as f: return json.load(f)


# ---------- the home page ----------
def home(d):
    by = {p['slug']: p for p in d['pages']}
    row = lambda href, top, text, cls='': (f'<div class="card"><a class="sdrow{cls}" href="{href}/"><span>{top}<span class="acc-t">{esc(text)}</span></span>{CHEV}</a></div>')
    links = ''.join(row(s, f'<span class="acc-k">{esc(by[s]["label"])}</span>', by[s]['title']) for s in d['featured'])
    return (f'<div class="ghead">\n<h2 id="gData">{HUB_NAME} <small>Charts of every winter on record</small></h2>\n</div>\n'
            f'<div class="stack sdata" id="sec-data">\n<div class="sdlinks">{links}{row(HUB, "", "See all snow data", " all")}</div>\n</div>')


# ---------- small pictures for the index, drawn from each page's own data ----------
def svg(body): return f'<svg viewBox="0 0 320 140" aria-hidden="true">{body}</svg>'


def dots():
    d = data('el-nino'); now = d['now']; top = max([p['peak'] for p in d['winters']] + [now['water']])
    x = lambda i: 160 + max(-2.5, min(2.5, i)) * 60
    y = lambda w: 132 - w / top * 120
    return svg(f'<path class="ax" d="M0 {y(d["median"]):.0f}H320" stroke-dasharray="5 4"/>'
               + ''.join(f'<circle class="{p["kind"]}" cx="{x(p["index"]):.0f}" cy="{y(p["peak"]):.0f}" r="5"/>' for p in d['winters'])
               + f'<circle class="now" cx="{x(now["index"]):.0f}" cy="{y(now["water"]):.0f}" r="6"/>')


def columns():
    d = data('snow-totals'); rows, now = d['winters'], d['now']['water']
    top = max([sum(p['layers']) for p in rows] + [now]); w = 320 / (len(rows) + 1); h = now / top * 132
    out = f'<rect class="now" x="{320 - w:.1f}" y="{138 - h:.1f}" width="{w - 1.5:.1f}" height="{h:.1f}"/>'   # this winter, last in line
    for i, p in enumerate(rows):
        y = 138
        for k, v in enumerate(p['layers']):
            h = v / top * 132
            if h < .3: continue
            y -= h; out += f'<rect class="m{k}" x="{i * w:.1f}" y="{y:.1f}" width="{w - 1.5:.1f}" height="{h:.1f}"/>'
    return svg(out + '<path class="base" d="M0 139H320"/>')


def calendar():
    d = data('best-time-to-ski'); rows = d['winters']; n = len(d['weeks']); w, h = 320 / n, 138 / len(rows); out = ''
    for i, p in enumerate(rows):
        for k in range(n):
            v = p['depth'][k * 7 + 3] or 0
            out += f'<rect opacity="{.1 + .9 * min(1, v / 90):.2f}" x="{k * w:.1f}" y="{i * h:.1f}" width="{w:.1f}" height="{h - .6:.1f}"/>'
    a, b = d['window']
    return svg(f'<g style="fill:var(--link)">{out}</g><rect x="{a * w:.1f}" y="1" width="{(b - a + 1) * w:.1f}" height="137" style="fill:none;stroke:var(--text);stroke-width:2.5"/>')


def mountain():
    d = data('deer-valley'); g, s = d['ground'], [sum(p['snow']) for p in d['stops']]
    x = lambda i: i / (len(g) - 1) * 320
    y = lambda f: 138 - (f - 5300) / 4678 * 100
    deep = lambda i: s[sum(i >= e for e in d['edges'])] / max(1, *s) * 30
    up = 'L'.join(f'{x(i):.0f} {y(f) - deep(i):.1f}' for i, f in enumerate(g))
    return svg(f'<path class="m2" d="M0 138L{up}L320 138Z"/><path class="now" d="M0 138L{"L".join(f"{x(i):.0f} {y(f):.1f}" for i, f in enumerate(g))}L320 138Z"/>')


def weeks():
    d = data('30-day-forecast'); w = (d['weeks'] or [None])[0]
    if not w: return ''
    top, out = max(w['runs'] + [v for v in w['past'] if v is not None] + [3]), ''
    for kind, vals, way in (('now', w['runs'], -1), ('neutral', w['past'], 1)):
        tall = {}
        for v in sorted(v for v in vals if v is not None):
            k = round(v / top * 38); tall[k] = tall.get(k, 0) + 1
            out += f'<circle class="{kind}" cx="{6 + k * 8}" cy="{70 + way * (tall[k] * 8 - 2)}" r="3.4"/>'
    return svg(out + '<path class="base" d="M0 70H320"/>')


def lines():
    with open(os.path.join(ROOT, 'utah-snowpack', 'utah', 'data.json'), encoding='utf-8') as f: old = json.load(f)
    now = data('utah-snowpack')['places'][0]['curve']
    top = max(v or 0 for c in old['curves'] + [now] for v in c)
    def path(c): return 'M' + 'L'.join(f'{k / DAYS * 320:.0f} {136 - c[k] / top * 130:.0f}' for k in range(0, len(c), 6) if c[k] is not None)
    return svg(f'<path d="{"".join(map(path, old["curves"]))}" style="fill:none;stroke:var(--link);opacity:.4"/>'
               f'<path d="{path(now)}" style="fill:none;stroke:var(--bg);stroke-width:8"/><path d="{path(now)}" style="fill:none;stroke:var(--text);stroke-width:4"/><path class="base" d="M0 139H320"/>')


PICTURES = {'utah-snowpack': lines, '30-day-forecast': weeks, 'el-nino': dots, 'snow-totals': columns, 'best-time-to-ski': calendar, 'deer-valley': mountain}


def hub(d):
    groups = [(t, [p for p in d['pages'] if p['topic'] == t]) for t in d['topics']]
    groups = [g for g in groups if g[1]]
    out = ''
    for t, ps in groups:
        cards = ''.join(f'<li><a href="../{p["slug"]}/">{PICTURES[p["slug"]]() if p["slug"] in PICTURES else ""}<h3>{esc(p["title"])}</h3></a><p>{esc(p["about"])}</p></li>' for p in ps)
        out += f'<section>\n<h2>{esc(t)}</h2>\n<ul class="pages">{cards}</ul>\n</section>\n'
    return out.rstrip()


def related(d, p):
    by = {q['slug']: q for q in d['pages']}
    links = ''.join(f'<li><a class="next" href="../{s}/">{esc(by[s]["title"])}</a></li>' for s in p['related'])
    return (f'<section>\n<h2>More snow data</h2>\n<ul style="list-style:none;padding:0;margin:0 0 14px">{links}'
            f'<li><a class="next" href="../{HUB}/">See all snow data</a></li></ul>\n</section>')


def tipjar():
    if not TIP_URL: return ''
    return ('<div class="tipjar">\n'
            '<div><h2>Find this useful?</h2><p>This site is free and has no ads. Tips are optional.</p></div>\n'
            f'<a class="tiplink" id="tipLink" href="{esc(TIP_URL)}" target="_blank" rel="noopener">Leave a tip</a>\n</div>')


def fill(name, t, start, end, block):
    if t.count(start) != 1 or t.count(end) != 1 or t.index(start) > t.index(end): sys.exit(f'{name} needs the two comments {start} and {end}; nothing written')
    return t[:t.index(start)] + start + '\n' + block + '\n' + t[t.index(end):]


def main():
    d = load()
    blocks = [('index.html', home(d)), (HUB + '/index.html', hub(d))] + [(p['slug'] + '/index.html', related(d, p)) for p in d['pages']]
    done = []
    for name, block in blocks:       # build everything first, so an error leaves every file as it was
        with open(os.path.join(ROOT, name), encoding='utf-8') as f: t = f.read()
        done.append((name, fill(name, fill(name, t, START, END, block), TIP_START, TIP_END, tipjar())))
    for name, t in done:
        path = os.path.join(ROOT, name)
        with open(path + '.tmp', 'w', encoding='utf-8') as f: f.write(t)
        os.replace(path + '.tmp', path)
    print('linked', len(d['pages']), 'data pages')


if __name__ == '__main__':
    main()
