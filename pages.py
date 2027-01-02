"""Link the data pages together, from the one list in pages.json. Run after elnino.py and snowtotals.py:  python pages.py

Writes the part between the "snow data" comments in three kinds of place:
  index.html             the Past winters group: this winter's chart, its featured pages, up to five, and a link to the index
                         (the "trip" comments hold the Plan your trip group, made the same way)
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
TRIP_START, TRIP_END = '<!-- trip:start (written by pages.py, do not edit) -->', '<!-- trip:end -->'
TRIP, PAST = 'Plan your trip', 'Past winters'   # the topics with a group on the home page
HUB, HUB_NAME = 'snow-data', 'Park City snow data'
MOST_FEATURED, MOST_RELATED = 5, 3
DAYS = 288                     # the winter curves run from Oct 1 to mid-July
STEP = 5                       # a point every 5 days is plenty for the home page's chart
MONTHS = [('Oct', 0), ('Dec', 61), ('Feb', 123), ('Apr', 182), ('Jun', 243)]
CHEV = '<svg class="chev" viewBox="0 0 18 18" aria-hidden="true"><path d="M4 7l5 5 5-5"/></svg>'
esc = html.escape


def load():
    """The list, checked, so a typing slip stops here and not as a broken link on the site."""
    with open(os.path.join(ROOT, 'pages.json'), encoding='utf-8') as f: d = json.load(f)
    slugs = [p['slug'] for p in d['pages']]
    bad = []
    if len(set(slugs)) < len(slugs): bad.append('a slug is listed twice')
    topic = {p['slug']: p['topic'] for p in d['pages']}
    for g in (TRIP, PAST):
        n = sum(topic.get(s) == g for s in d['featured'])
        if not 0 < n <= MOST_FEATURED: bad.append(f'{g}: {n} featured pages, should be 1 to {MOST_FEATURED}')
    bad += [f'featured page {s} is in a topic the home page does not show' for s in d['featured'] if s in topic and topic[s] not in (TRIP, PAST)]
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


# ---------- this winter against all the others (home page) ----------
def line(curve, top, last=None):
    """A curve as an SVG path in a 288 x 100 box"""
    last = len(curve) - 1 if last is None else last
    days = sorted(set(range(0, last + 1, STEP)) | {last})
    out, pen = '', False
    for d in days:
        if curve[d] is None: pen = False; continue
        out += f'{"L" if pen else "M"}{d} {100 - curve[d] / top * 100:.0f}'; pen = True
    return out


def melted(curve):
    """The day the snow was gone, or the last day if it never was"""
    day = max(range(len(curve)), key=lambda i: curve[i] or 0)
    return next((i for i in range(day, len(curve)) if curve[i] == 0), len(curve) - 1)


def standing(now, total):
    if now['water'] < 1 and now['day'] < 60: return 'The snowpack is just getting started'
    n = now['beats']
    who = f'all {total}' if n == total else f'{n or "none"} of the past {total}'
    return f'Ahead of {who} {"past " if n == total else ""}winters on {now["on"]}'


def chart():
    d = data('el-nino'); now, past = d['now'], d['winters']
    best = max(past, key=lambda p: p['peak'])
    top = max(best['peak'], max(v or 0 for v in now['curve']))
    at = lambda day: round(day / DAYS * 100, 1)
    day = min(now['day'], DAYS); x, y = at(day), round(100 - now['water'] / top * 100, 1)
    bx = min(80, max(20, at(best['curve'].index(best['peak']))))
    left = 'left:0' if day < 60 else f'right:{100 - x:.1f}%'   # early in the winter there is no room to the left of the dot
    ghosts = ''.join(line(p['curve'], top, melted(p['curve'])) for p in past if p is not best)
    says = f'{standing(now, len(past))}. The snowpack at Thaynes Canyon holds {now["water"]}″ of water. The biggest winter, {best["name"]}, peaked at {best["peak"]}″.'
    return (f'<div class="sdfig card"><h3><span class="acc-k">Park City snowpack</span><span class="acc-t">{esc(standing(now, len(past)))}</span></h3>'
            f'<div class="sdplot" role="img" aria-label="{esc(says)}"><svg viewBox="0 0 {DAYS} 100" preserveAspectRatio="none" aria-hidden="true">'
            f'<path class="g" d="{ghosts}"/><path class="b" d="{line(best["curve"], top, melted(best["curve"]))}"/>'
            f'<path class="h" d="{line(now["curve"], top, day)}"/><path class="n" d="{line(now["curve"], top, day)}"/></svg>'
            f'<i style="left:{x}%;top:{y}%"></i><b style="{left};bottom:{100 - y:.1f}%">This winter</b>'   # its label takes the top in a near-record winter
            + ('' if y < 25 and abs(x - bx) < 35 else f'<span style="left:{bx}%">{best["name"]}, the most</span>') + '</div>'
            f'<div class="sdmon" aria-hidden="true">{"".join(f"<span style=left:{at(k)}%>{m}</span>" for m, k in MONTHS)}</div></div>')


# ---------- the home page ----------
def home(d, topic, sec, about, hub=False, top=''):
    def row(href, top, text, cls='', hook=''):
        return f'<div class="card"><a class="sdrow{cls}" href="{href}/"><span>{top}<span class="acc-t"{hook}>{esc(text)}</span></span>{CHEV}</a></div>'
    # the page swaps the 30-day row's question for the latest outlook (renderLong in index.html)
    links = ''.join(row(p['slug'], f'<span class="acc-k">{esc(p["label"])}</span>', p['title'], hook=' id="lh"' if p['slug'] == '30-day-forecast' else '')
                    for s in d['featured'] for p in d['pages'] if p['slug'] == s and p['topic'] == topic)
    if hub: links += row(HUB, '', 'See all snow data', ' all')
    live = '<div class="live" id="live" hidden></div>\n' if topic == TRIP else ''      # filled in by index.html, from live/worker.js
    return (f'<section id="sec-{sec}" aria-labelledby="g-{sec}">\n<div class="ghead">\n<h2 id="g-{sec}" tabindex="-1">{esc(topic)} <small>{esc(about)}</small></h2>\n</div>\n'
            f'{live}'
            f'<div class="stack sdata">{top}<div class="sdlinks">{links}</div></div>\n</section>')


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


def rush():
    d = data('park-city-traffic'); a, b = d['hours']; w, h = 320 / (b - a + 1), 138 / 7; out = ''
    for i, v in enumerate(d['into']):
        for k in range(a, b + 1):
            out += f'<rect opacity="{.1 + .9 * min(1, v[k] / 1900) ** 1.5:.2f}" x="{(k - a) * w:.1f}" y="{i * h:.1f}" width="{w - 1.5:.1f}" height="{h - 1.5:.1f}"/>'
    return svg(f'<g style="fill:var(--link)">{out}</g>')


def melt():
    d = data('snow-melt'); h = 138 / len(d['years']); x = lambda n: (n - 74) / 112 * 320; out = ''
    for i, (a, b) in enumerate(zip(d['low'], d['high'])):
        y = (i + .5) * h
        out += f'<path d="M{x(a):.0f} {y:.1f}H{x(b):.0f}" style="stroke:var(--link);stroke-width:2;opacity:.45"/><circle class="nino" cx="{x(a):.0f}" cy="{y:.1f}" r="2.6" style="stroke:none"/><circle class="nina" cx="{x(b):.0f}" cy="{y:.1f}" r="2.6" style="stroke:none"/>'
    return svg(out)


def planes():
    d = data('slc-flight-delays')['snow']; top = max(s['bad'] for s in d); out = ''
    for i, s in enumerate(d):
        h = 132 * s['bad'] / top
        out += f'<rect x="{i * 64 + 4}" y="{138 - h:.1f}" width="52" height="{h:.1f}"/>'
    return svg(f'<g style="fill:var(--link)">{out}</g>')


def models():
    with open(os.path.join(ROOT, 'data.json'), encoding='utf-8') as f: days = json.load(f)['forecast']['summit']['days']
    rows = [[d['by_model'].get(m) or 0 for d in days] for m in days[0]['by_model']]
    top, w, h, out = max([v for r in rows for v in r] + [1]), 320 / len(days), 138 / max(1, len(rows)), ''
    for i, r in enumerate(rows):
        for k, v in enumerate(r):
            t = v / top * (h - 8)
            out += f'<rect class="{"now" if v == max(r) else ""}" style="{"" if v == max(r) else "fill:var(--link);opacity:.35"}" x="{k * w:.1f}" y="{(i + 1) * h - t:.1f}" width="{w - 3:.1f}" height="{t:.1f}"/>'
        out += f'<path class="base" d="M0 {(i + 1) * h:.1f}H320"/>'
    return svg(out)


def warmer():
    d = data('park-city-vs-salt-lake-city-weather')['days'][-20:]; h = 138 / len(d); out = ''
    for i, r in enumerate(reversed(d)):
        out += f'<rect x="0" y="{i * h:.1f}" width="320" height="{h - 1.5:.1f}" style="fill:var(--link);opacity:.15"/>'
        out += ''.join(f'<rect x="{k * 320 / 90:.1f}" y="{i * h:.1f}" width="3.6" height="{h - 1.5:.1f}"/>' for k, v in enumerate(r) if v)
    return svg(f'<g class="nino" style="stroke:none">{out}</g>')


PICTURES = {'snow-forecast-models': models, 'utah-snowpack': lines, '30-day-forecast': weeks, 'el-nino': dots, 'snow-totals': columns, 'best-time-to-ski': calendar, 'deer-valley': mountain, 'park-city-traffic': rush, 'snow-melt': melt, 'slc-flight-delays': planes, 'park-city-vs-salt-lake-city-weather': warmer}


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
    blocks = [('index.html', [(TRIP_START, TRIP_END, home(d, TRIP, 'plan', 'When to come and where the snow is')),
                              (START, END, home(d, PAST, 'past', 'Charts of every winter on record', hub=True, top=chart()))]),
              (HUB + '/index.html', [(START, END, hub(d))])] + [(p['slug'] + '/index.html', [(START, END, related(d, p))]) for p in d['pages']]
    done = []
    for name, parts in blocks:       # build everything first, so an error leaves every file as it was
        with open(os.path.join(ROOT, name), encoding='utf-8') as f: t = f.read()
        for start, end, block in parts + [(TIP_START, TIP_END, tipjar())]: t = fill(name, t, start, end, block)
        done.append((name, t))
    for name, t in done:
        path = os.path.join(ROOT, name)
        with open(path + '.tmp', 'w', encoding='utf-8') as f: f.write(t)
        os.replace(path + '.tmp', path)
    print('linked', len(d['pages']), 'data pages')


if __name__ == '__main__':
    main()
