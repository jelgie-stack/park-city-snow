"""Build deer-valley/: how much snow Deer Valley is forecast to get, from the top of Empire to East Village.

Writes deer-valley/data.json (the slice through the mountain) and the text between the "now", "table" and "days"
comments in deer-valley/index.html. Run after build.py:  python deervalley.py

Two forecasts, because neither can answer alone:
  the range and the 10 days   build.py's 154 ensemble runs, for the top of Empire Express. One extra Open-Meteo call.
                              All four models put Deer Valley and Park City Mountain in the same grid square, so they
                              can't tell the two apart, or the top of Deer Valley from its base.
  where it falls              the National Weather Service squares build.py already saved in data.json. No extra call.
"""
import datetime as dt, html, json, os, sys
from zoneinfo import ZoneInfo

import build
from prerender import inches

HOME = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HOME, 'deer-valley')
# Top of Empire Express (OpenStreetMap); ground height from the USGS elevation service. It is about 1.5 miles from the
# Thaynes Canyon station and close to its height, so the summit's correction is the one to use.
TOP = dict(label='Deer Valley, top of Empire', elev_ft=9553, lat=40.6124, lon=-111.5275, elev_m=2912)

# The share of each NWS square (column, row) inside each resort's OpenStreetMap outline (ways 682241434 and 918681867)
DEER = {(113, 166): .28, (114, 166): .92, (115, 166): .15, (112, 167): .22, (113, 167): .84, (114, 167): 1, (115, 167): .54,
        (112, 168): .01, (113, 168): .07, (114, 168): .62, (115, 168): .13}
PARK = {(111, 167): .23, (112, 167): .25, (111, 168): .53, (112, 168): .99, (113, 168): .28, (110, 169): .11, (111, 169): .86,
        (112, 169): .51, (113, 169): .24, (110, 170): .53, (111, 170): 1, (112, 170): .1, (110, 171): .37, (111, 171): .44, (112, 171): .13}

# The slice: ground height in feet every 0.1 km (USGS 3DEP) on a line from Jupiter over Empire, Flagstaff Mountain,
# Silver Lake and Bald Mountain to East Village. STOPS: name, 0.1 km along, its NWS square. EDGES: where the squares change.
GROUND = [9195, 9243, 9284, 9331, 9402, 9514, 9656, 9788, 9894, 9978, 9933, 9833, 9755, 9694, 9681, 9738, 9802, 9787, 9725, 9678,
          9642, 9638, 9626, 9623, 9628, 9627, 9624, 9609, 9549, 9523, 9537, 9553, 9401, 9247, 9106, 8996, 8952, 8983, 8932, 8837,
          8764, 8727, 8759, 8903, 8990, 8953, 8842, 8804, 8814, 8860, 8941, 9007, 9081, 9091, 9128, 9163, 9171, 9050, 8995, 8930,
          8863, 8892, 8941, 8945, 8885, 8797, 8693, 8571, 8470, 8380, 8286, 8164, 8122, 8112, 8106, 8199, 8224, 8255, 8396, 8498,
          8558, 8655, 8726, 8836, 8913, 8989, 9102, 9224, 9290, 9335, 9176, 9015, 8852, 8710, 8594, 8493, 8388, 8286, 8174, 8036,
          7961, 7876, 7798, 7772, 7775, 7650, 7563, 7519, 7488, 7501, 7413, 7271, 7175, 7105, 7001, 6913, 6824, 6770, 6782, 6748,
          6699, 6647, 6606, 6569, 6549, 6501, 6467, 6387, 6399, 6350, 6288, 6289, 6287, 6274, 6259]
STOPS = [('Jupiter', 9, (111, 167)), ('Empire', 31, (112, 167)), ('Flagstaff', 56, (113, 167)), ('Bald', 89, (114, 167)), ('East Village', 124, (115, 167))]
EDGES = [19, 45, 84, 113]
FULL = {'Jupiter': 'Jupiter, on the Park City side', 'Flagstaff': 'Flagstaff and Silver Lake', 'Bald': 'Bald Mountain'}
EXTRA = [('Snow Park', (114, 168))]      # off the line, so only in the table

DAY = dt.timedelta(1)
esc = html.escape
def mark(k): return f'<!-- {k}:start (written by deervalley.py, do not edit) -->', f'<!-- {k}:end -->'
def nice(d): return f'{d:%b} {d.day}'
def date(iso): return dt.date.fromisoformat(iso)
def span(a, b): return nice(a) if a == b else f'{nice(a)}–{b.day if a.month == b.month else nice(b)}'
def spread(d): return f'{inches(d["p10"])[:-1]}–{inches(d["p90"])}' if inches(d['p10']) != inches(d['p90']) else inches(d['p90'])


def next_storm(days):
    """(first, last, biggest) day of the next storm, or None. Same test as the home page: a 60% day for 1″ or more, and the 35% days touching it."""
    at = next((i for i, d in enumerate(days) if d['p']['1'] >= 60 and d['p50'] >= 1), None)
    if at is None: return None
    a = b = at
    while a and days[a - 1]['p']['1'] >= 35: a -= 1
    while b < len(days) - 1 and days[b + 1]['p']['1'] >= 35: b += 1
    return days[a], days[b], max(days[a:b + 1], key=lambda d: d['p50'])


def squares(where, today):
    """The NWS forecast from tomorrow on: days, and {square: (height, [inches per day])}"""
    keys = [(x, y) for y, (a, b) in build.NWS_ROWS.items() for x in range(a, b + 1)]   # the order build.py saves them in
    if len(keys) != len(where['squares']): sys.exit('the NWS squares have changed; nothing written')
    keep = [i for i, d in enumerate(where['days']) if date(d) > today]
    if not keep: sys.exit('the NWS forecast is out of date; nothing written')
    return [where['days'][i] for i in keep], {k: (s['e'], [s['s'][i] for i in keep]) for k, s in zip(keys, where['squares'])}


def average(sq, share):
    """Snow per day, and height, averaged over a resort's ground"""
    n = sum(share.values())
    days = len(next(iter(sq.values()))[1])
    return [sum(sq[k][1][i] * w for k, w in share.items()) / n for i in range(days)], round(sum(sq[k][0] * w for k, w in share.items()) / n)


def slope(top, base):
    """The heading over the slice: how the top of Empire compares with East Village"""
    if max(top, base) < .5: return 'Little or no snow on either side'
    if base < .5: return 'The snow stays up high, on the west side'
    r = top / base
    if r < .87: return 'East Village gets more snow than Empire'
    if r < 1.15: return 'Top and bottom get about the same'
    if r < 1.75: return 'Empire gets more snow than East Village'
    for lim, word in ((2.25, 'twice'), (2.75, '2½ times'), (3.25, '3 times'), (3.75, '3½ times'), (4.5, '4 times')):
        if r < lim: return f'Empire gets about {word} the snow of East Village'
    return 'Empire gets most of the snow'


def now_text(f, storm):
    t, days = f['total'], f['days']; a, b = date(days[0]['iso']), date(days[-1]['iso'])
    if t['p90'] < 1: lede = f'Little or no snow is expected at Deer Valley through {nice(b)}.'
    else:
        lede = f'Expect about {t["p50"]}″ of snow near the top of Deer Valley by {nice(b)}, and less lower down.'
        if storm: lede += f' The next storm starts {date(storm[0]["iso"]):%A}.'
        else: lede += ' No single storm stands out yet.'
    likely = f', likely {t["p10"]}–{t["p90"]}″' if t['p90'] > t['p10'] else ''
    tiles = f'<li><h2>Next 10 days</h2><small>{span(a, b)}</small><b>{t["p50"]}″</b><span>near the top{likely}</span></li>'
    if storm:
        x, y, big = storm; d0, d1 = date(x['iso']), date(y['iso'])
        when = f'{d0:%a}' if x is y else f'{d0:%a}–{d1:%a}'
        tail = f'about {inches(big["p50"])}' + ('' if x is y else f' on {date(big["iso"]):%A}, the biggest day')
        tiles += f'<li><h2>Next storm</h2><small>{span(d0, d1)}</small><b>{when}</b><span>{tail}</span></li>'
    else:
        tiles += '<li><h2>Next storm</h2><small>Next 10 days</small><b>None yet</b><span>no day has a good chance of 1″ or more</span></li>'
    return f'<p class="lede">{lede}</p>\n<ul class="tiles">{tiles}</ul>'


def days_text(f, dv, pc, hv, hp, days):
    top = max(1, max(d['p90'] for d in f['days']))
    rows = ''.join(f'<li><h3>{esc(d["dow"])} <small>{nice(date(d["iso"]))}</small></h3>'
                   f'<div aria-hidden="true"><u style="left:{100 * d["p10"] / top:.1f}%;right:{100 - 100 * d["p90"] / top:.1f}%"></u><i style="width:{100 * d["p50"] / top:.1f}%"></i></div>'
                   f'<p><b>{inches(d["p50"])}</b><span>{spread(d)}</span></p><em><span class="vh">Chance of 1″ or more: </span>{d["p"]["1"]}%</em></li>' for d in f['days'])
    out = f'''<section>
<h2>Day by day near the top</h2>
<p class="sub">The likely amount each day at the top of Empire, {TOP["elev_ft"]:,} ft. The pale bar is the likely range.</p>
<p class="dhead" aria-hidden="true"><span>Chance of 1″+</span></p>
<ol class="days">{rows}</ol>
<p class="note">Most days’ amounts are far from certain, above all after the first five or so. Daily amounts don’t add up to the 10-day total, because the storms could land on different days.</p>
</section>'''
    a, b = sum(dv), sum(pc); end = nice(date(days[-1]))
    if max(a, b) < .5: head, say = 'Is Deer Valley getting more snow than Park City?', f'Neither side is forecast to get much through {end}.'
    elif abs(a - b) < 1 or abs(a - b) / max(a, b) < .1: head, say = 'Deer Valley and Park City look about even', f'Averaged over all the ground at each resort, both get about {inches((a + b) / 2)} through {end}.'
    else:
        more, less, x, y = ('Park City', 'Deer Valley', b, a) if b > a else ('Deer Valley', 'Park City', a, b)
        head = f'{more} is forecast to get more than {less}'
        say = f'Averaged over all the ground at each resort, Park City Mountain gets about {inches(b)} through {end} and Deer Valley about {inches(a)}.'
    peak = max(.1, max(dv + pc))
    cols = ''.join(f'<li><h3>{date(d):%a}</h3><div aria-hidden="true"><i class="pc" style="height:{100 * p / peak:.1f}%"></i><i class="dv" style="height:{100 * v / peak:.1f}%"></i></div>'
                   f'<span><span class="vh">Park City Mountain </span>{inches(p)}</span><b><span class="vh">Deer Valley </span>{inches(v)}</b></li>' for d, v, p in zip(days, dv, pc))
    return out + f'''
<section>
<h2>{head}</h2>
<p class="sub">{say} Deer Valley’s ground is lower, about {round(hv, -2):,} ft on average against {round(hp, -2):,} ft, and farther east. Storms here mostly come from the west.</p>
<p class="key"><span><i class="pc"></i>Park City Mountain</span><span><i class="dv"></i><b>Deer Valley</b></span></p>
<ul class="pairs" style="--n:{len(days)}">{cols}</ul>
</section>'''


def table(sq, days):
    row = lambda name, k: (f'<tr><th scope="row">{esc(FULL.get(name, name))}</th><td>{sq[k][0]:,} ft</td><td><b>{inches(sum(sq[k][1]))}</b></td>'
                           + ''.join(f'<td>{inches(v)}</td>' for v in sq[k][1]) + '</tr>')
    rows = [row(n, k) for n, _, k in STOPS]
    rows[-1:-1] = [row(n, k) for n, k in EXTRA]
    head = ''.join(f'<th scope="col">{h}</th>' for h in ['Area', 'Average height', 'Total'] + [f'{date(d):%a} {date(d).day}' for d in days])
    return (f'<details class="all"><summary>See every area and day as a table</summary><div class="scroll" tabindex="0" role="region" aria-label="Snow by area and day">'
            f'<table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div></details>')


def save(path, text):
    with open(path + '.tmp', 'w', encoding='utf-8') as f: f.write(text)
    os.replace(path + '.tmp', path)


def main():
    now = dt.datetime.now(ZoneInfo(build.TZ)); today = now.date()
    with open(os.path.join(HOME, 'data.json'), encoding='utf-8') as f: home = json.load(f)
    days, sq = squares(home['where'], today)
    build.SITES['deer-valley'], build.BIAS['deer-valley'] = TOP, build.BIAS['summit']
    f = build.forecast('deer-valley', today)[0]
    if len(f['days']) < 8: sys.exit(f'only {len(f["days"])} days of forecast; nothing written')

    (dv, hv), (pc, hp) = average(sq, DEER), average(sq, PARK)
    at = {n: sq[k] for n, _, k in STOPS}; end = date(days[-1])
    top, base = sum(at['Empire'][1]), sum(at['East Village'][1])
    updated = f'{now:%a} {nice(today)}, {now.hour % 12 or 12}:{now:%M %p} MT'
    slice_head = (f'<h2>{slope(top, base)}</h2>\n<p class="sub">A slice through the mountain from west to east, with the National Weather Service’s snow forecast lying on it. '
                  f'Empire gets about {inches(top)} through {nice(end)} and East Village about {inches(base)}.</p>')
    blocks = dict(now=now_text(f, next_storm(f['days'])), slice=slice_head, table=table(sq, days), days=days_text(f, dv, pc, hv, hp, days),
                  updated=f'<p>Updated {updated}. The National Weather Service forecast is from {esc(home["where"]["issued"])}.</p>')
    path = os.path.join(ROOT, 'index.html')
    page = open(path, encoding='utf-8').read()
    for k, body in blocks.items():           # build everything first, so an error leaves both files as they were
        a, b = mark(k)
        if page.count(a) != 1 or page.count(b) != 1: sys.exit(f'deer-valley/index.html has lost its {k} comments; nothing written')
        page = page[:page.index(a)] + a + '\n' + body + '\n' + page[page.index(b):]
    data = dict(updated=now.isoformat(timespec='minutes'), updated_label=updated, days=days, ground=GROUND, edges=EDGES,
                stops=[dict(name=n, full=FULL.get(n, n), at=i, ft=at[n][0], snow=at[n][1]) for n, i, _ in STOPS],
                top=dict(total=f['total'], days=[{k: d[k] for k in ('iso', 'p10', 'p50', 'p90')} for d in f['days']]),
                resorts=dict(deer_valley=[round(v, 2) for v in dv], park_city=[round(v, 2) for v in pc]))
    save(os.path.join(ROOT, 'data.json'), json.dumps(data, ensure_ascii=False, separators=(',', ':')))
    save(path, page)
    print('deer-valley: top', f['total'], 'Empire', round(top, 1), 'East Village', round(base, 1), 'resorts', round(sum(dv), 1), round(sum(pc), 1))


if __name__ == '__main__':
    main()
