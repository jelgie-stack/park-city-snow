"""Build snow-totals/: recent snow, this winter's storms, and every winter's snowpack at Thaynes Canyon.

Writes snow-totals/data.json (the big chart) and the text between the "now", "table" and "facts" comments in
snow-totals/index.html. Past winters are kept from the last run and only this winter is downloaded, until a new
winter starts (or with --all):  python snowtotals.py [--all]

Source: USDA NRCS SNOTEL station 814. It measures snow depth and the water in the snowpack, not snowfall, so nothing
here may be called snowfall. Readings are taken at midnight as the day starts: what Dec 31 added is the Jan 1 reading
minus the Dec 31 one. Storms come from build.py's find_storms, so they match the home page.
"""
import csv, datetime as dt, json, os, statistics, sys
from zoneinfo import ZoneInfo

from build import find_storms
from elnino import get, name, nice, save, winter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'snow-totals')
URL = ('https://wcc.sc.egov.usda.gov/reportGenerator/view_csv/customSingleStationReport/daily/start_of_period/'
       '814:UT:SNTL%7Cid=%22%22%7Cname/{},{}/WTEQ::value,SNWD::value,WTEQ::median_1991')
FIRST, LAST_DAY = 1989, 288      # first full winter; the curves run from Oct 1 to mid-July
BANDS = ['Oct–Nov', 'Dec', 'Jan', 'Feb', 'Mar', 'Apr on']
MONTHS = [(10, 'Oct'), (11, 'Nov'), (12, 'Dec'), (1, 'Jan'), (2, 'Feb'), (3, 'Mar'), (4, 'Apr'), (5, 'May')]
DAY = dt.timedelta(1)


def mark(k): return f'<!-- {k}:start (written by snowtotals.py, do not edit) -->', f'<!-- {k}:end -->'
def num(x): return float(x) if x else None
def signed(v, unit='″', n=0): return f'{v:+.{n}f}{unit}'.replace('-', '−') if round(v, n) else '0' + unit
def span(a, b): return nice(a) if a == b else f'{nice(a)}–{b.day if a.month == b.month else nice(b)}'
def band(d): return {10: 0, 11: 0, 12: 1, 1: 2, 2: 3, 3: 4}.get(d.month, 5)
def count(k, one, many): return f'{["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"][k] if k < 10 else k} {one if k == 1 else many}'


def readings(a, b):
    """{day: (water, depth, normal water)}"""
    rows = csv.reader(l for l in get(URL.format(a, b)).splitlines() if l and not l.startswith('#'))
    next(rows)
    return {dt.date.fromisoformat(r[0]): tuple(num(x) for x in r[1:4]) for r in rows}


def gains(water):
    """(day, water it added) for each day with a reading at both ends"""
    return [(d, round(water[d + DAY] - water[d], 1)) for d in sorted(water) if d + DAY in water]


def layers(water, end):
    """The pack at the reading on `end`, split by when its snow fell. Water it lost comes off the newest snow first."""
    pack = []
    for d, g in gains(water):
        if d >= end: break
        if g > 0: pack.append([band(d), g])
        while g < 0 and pack:
            g += pack[-1][1]
            if g > 0: pack[-1][1] = g
            else: pack.pop()
    out = [0.0] * len(BANDS)
    for b, g in pack: out[b] += g
    return [round(x, 1) for x in out]


def months(water):
    """Water each month added, counting only the days the pack grew"""
    out = {m: 0.0 for m, _ in MONTHS}
    for d, g in gains(water):
        if g > 0 and d.month in out: out[d.month] += g
    return {m: round(v, 1) for m, v in out.items()}


def summary(y, s):
    """One finished winter, from its {day: (water, depth, normal)}"""
    w = {d: v[0] for d, v in s.items() if v[0] is not None}
    depth = [v[1] for v in s.values() if v[1] is not None]
    if len(w) < 350: sys.exit(f'winter {name(y)} is incomplete; nothing written')
    peak = max(w.values()); on = min(d for d in w if w[d] == peak); o = dt.date(y - 1, 10, 1)
    up = sorted((g for d, g in gains(w) if g > 0 and d < on), reverse=True)
    return dict(y=y, name=name(y), peak=peak, on=nice(on), day=(on - o).days, deepest=int(max(depth)) if len(depth) > 350 else None,
                layers=layers(w, on), months={str(m): v for m, v in months(w).items()}, top10=round(sum(up[:10]) / sum(up), 3),
                big=[[str(d), g] for d, g in gains(w) if g >= 1.5], curve=[w.get(o + k * DAY) for k in range(LAST_DAY + 1)])


def main():
    path = os.path.join(ROOT, 'data.json')
    today = dt.datetime.now(ZoneInfo('America/Denver')).date()
    this = winter(today)
    old = json.load(open(path, encoding='utf-8')) if os.path.exists(path) and '--all' not in sys.argv else {}
    full = old.get('this') != this
    r = readings(f'{FIRST - 1}-10-01' if full else f'{this - 1}-09-20', today)
    if full:
        by = {}
        for d, v in r.items(): by.setdefault(winter(d), {})[d] = v
        past = [summary(y, by.get(y, {})) for y in range(FIRST, this)]
    else:
        past = old['winters']

    o = dt.date(this - 1, 10, 1)
    w = {d: v[0] for d, v in r.items() if v[0] is not None and d >= o}
    if not w: sys.exit('no readings yet this winter; nothing written')
    last = max(w); n = (last - o).days; peak = max(w.values()); top_day = min(d for d in w if w[d] == peak); normal = r[last][2]

    def at(p):                            # a past winter's water on the same date (its Feb 29 shifts the days after it)
        k = (dt.date(p['y'] - (last.month >= 10), last.month, min(last.day, 28) if last.month == 2 else last.day) - dt.date(p['y'] - 1, 10, 1)).days
        return min(k, LAST_DAY), (p['curve'][k] if k <= LAST_DAY else 0) or 0
    for p in past: p['same'], p['then'] = at(p)
    now = dict(name=name(this), on=nice(last), day=n, water=w[last], normal=normal, peak=peak, peak_on=nice(top_day), peak_day=(top_day - o).days,
               peaked=w[last] < .9 * peak and peak >= 5,
               depth=None if r[last][1] is None else int(r[last][1]), beats=sum(p['then'] < w[last] for p in past),
               curve=[w.get(o + k * DAY) for k in range(min(n, LAST_DAY) + 1)])
    med = round(statistics.median(p['peak'] for p in past), 1)
    blocks = dict(now=recent(r, last, now, past, this), table=table(past, now, w, r), facts=facts(past, now, w, r))
    page_path = os.path.join(ROOT, 'index.html')
    page = open(page_path, encoding='utf-8').read()
    for k, body in blocks.items():
        a, b = mark(k)
        if page.count(a) != 1 or page.count(b) != 1: sys.exit(f'snow-totals/index.html has lost its {k} comments; nothing written')
        page = page[:page.index(a)] + a + '\n' + body + '\n' + page[page.index(b):]
    save(path, json.dumps(dict(this=this, median=med, bands=BANDS, now=now, winters=past), ensure_ascii=False, separators=(',', ':')))
    save(page_path, page)
    print('snow-totals:', len(past), 'winters, this winter', now['water'], 'on', now['on'])


def recent(r, last, now, past, this):
    """The answer at the top: the last 1, 3 and 7 days, and the season against normal."""
    pct = round(100 * now['water'] / now['normal']) if now['normal'] else None
    if not now['water']:
        which, top, on = ('This past', now['peak'], now['peak_on']) if now['peaked'] else ('Last', past[-1]['peak'], past[-1]['on'])
        lede = f'There’s no snow at the station above Park City right now. {which} winter’s snowpack peaked at {top:.1f}″ of water on {on}.'
    else:
        deep = f'is {now["depth"]}″ deep and ' if now['depth'] is not None else ''
        cmp = '' if pct is None else ', right at normal for the date' if pct == 100 else f', {abs(pct - 100)}% {"more" if pct > 100 else "less"} than normal for the date'
        lede = f'On {now["on"]}, the snow in the mountains above Park City {deep}holds {now["water"]:.1f}″ of water{cmp}.'
    tiles = []
    for k, label in ((1, 'Last day'), (3, 'Last 3 days'), (7, 'Last 7 days')):
        a, b = r.get(last - k * DAY, (None,) * 3), r[last]
        when = span(last - k * DAY, last - DAY)
        depth = '<b>No reading</b>' if a[1] is None or b[1] is None else f'<b>{signed(b[1] - a[1])}</b><span>snow depth</span>'
        water = '' if a[0] is None else f'<span>{signed(b[0] - a[0], n=1)} water</span>'
        tiles.append(f'<li><h2>{label}</h2><small>{when}</small>{depth}{water}</li>')
    if not now['water']: pct = None
    season = f'<b>{pct}%</b><span>of normal for the date</span>' if pct is not None else f'<b>{now["water"]:.1f}″</b><span>of water</span>'
    beats = f'<span>more than {now["beats"]} of {len(past)} past winters</span>' if now['beats'] else ''
    tiles.append(f'<li class="season"><h2>This season</h2><small>as of {now["on"]}</small>{season}{beats}</li>')
    return (f'<p class="lede">{lede}</p>\n<ul class="tiles">{"".join(tiles)}</ul>\n'
            '<p class="note">These are changes in depth at one mountain weather station, not snowfall. New snow settles quickly, so depth shows less than what fell, and a week can show less than a day.</p>')


def facts(past, now, w, r):
    out = []
    days = sorted(w); swe = [w[d] for d in days]
    storms = [(days[a], days[b], round(swe[b] - swe[a], 1)) for a, b in find_storms(swe)]
    if storms:
        top = max(g for _, _, g in storms); rows = []
        for a, b, g in reversed(storms):
            d0, d1 = r[a][1], r[b][1]
            deep = '' if d0 is None or d1 is None else f'<span>{signed(d1 - d0)} depth</span>'
            rows.append(f'<li><h3>{span(a, b - DAY)}</h3><i style="--w:{100 * g / top:.0f}%"></i><p><b>{g:.1f}″ water</b>{deep}</p></li>')
        more = f'<details class="all"><summary>See all {len(rows)} storms</summary><ul class="storms">{"".join(rows[6:])}</ul></details>' if len(rows) > 6 else ''
        big_day, big = max(gains(w), key=lambda x: x[1])
        ahead = sum(g > big for p in past for _, g in p['big'])
        record = '' if big < 1.5 or ahead > 9 else (
            f' {nice(big_day)} alone added {big:.1f}″. ' + (f'Only {count(ahead, "day", "days")} since 1988 added more.' if ahead else 'No day since 1988 added more.'))
        share = 100 * statistics.median(p['top10'] for p in past)
        out.append(f'''<section>
<h2>This winter’s storms</h2>
<p class="sub">How much water each storm added to the snowpack, newest first.{record}</p>
<ul class="storms">{"".join(rows[:6])}</ul>{more}
<p class="note">A few big days make a winter. In a typical one, the 10 biggest bring about {share:.0f}% of the water the snowpack gains on its way to its peak.</p>
</section>''')

    mine = months(w); typical = {m: statistics.median(p['months'][str(m)] for p in past) for m, _ in MONTHS}
    top = max(list(typical.values()) + list(mine.values())); cols = ''
    started = {d.month for d, _ in gains(w)}
    for m, label in MONTHS:
        v = mine[m] if m in started else None
        bar = '' if v is None else f'<i style="--h:{100 * v / top:.1f}%"></i>'
        text = '' if v is None else f'<b>{v:.1f}″</b>'
        cols += f'<li><h3>{label}</h3><div><u style="--h:{100 * typical[m] / top:.1f}%"></u>{bar}</div><span>{int(typical[m] * 10 + .501) / 10:.1f}″</span>{text or "<b>–</b>"}</li>'
    ready = statistics.median(p['then'] / p['peak'] for p in past)
    still = '' if now['peaked'] or not .05 < ready < .95 or not now['water'] else (
        f' By {now["on"].replace(" ", "&nbsp;")}, a typical winter has about {100 * ready:.0f}% of its peak snowpack on the ground.')
    out.append(f'''<section>
<h2>A typical winter, month by month</h2>
<p class="sub">Water added to the snowpack each month.{still}</p>
<ul class="months" aria-label="Typical and this winter’s water by month">{cols}</ul>
<p class="key"><span><i class="ty"></i>Typical</span><span><i class="me"></i><b>This winter{"" if now["peaked"] else " so far"}</b></span></p>
</section>''')
    return '\n'.join(out)


def table(past, now, w, r):
    lay = lambda p: ''.join(f'<td>{v:.1f}″</td>' for v in p['layers'])
    rows = ''.join(f'<tr><th scope="row">{p["name"]}</th><td>{p["peak"]:.1f}″</td><td>{p["on"]}</td><td>{p["then"]:.1f}″</td>'
                   f'<td>{"–" if p["deepest"] is None else str(p["deepest"]) + "″"}</td>{lay(p)}</tr>' for p in reversed(past))
    top_day = min(d for d in w if w[d] == now['peak'])
    depths = [v[1] for d, v in r.items() if d in w and v[1] is not None]
    rows = (f'<tr class="this"><th scope="row">{now["name"]}{"" if now["peaked"] else " so far"}</th><td>{now["peak"]:.1f}″</td><td>{nice(top_day)}</td><td>{now["water"]:.1f}″</td>'
            f'<td>{"–" if not depths else str(int(max(depths))) + "″"}</td>{lay(dict(layers=layers(w, top_day)))}</tr>') + rows
    head = ''.join(f'<th scope="col">{h}</th>' for h in ['Winter', 'Peak water', 'Peak date', f'Water {now["on"]}', 'Deepest snow'] + [f'From {b}' for b in BANDS])
    return (f'''<details class="all"><summary>See every winter as a table</summary><div class="scroll" tabindex="0" role="region" aria-label="Every winter in numbers"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div></details>''')


if __name__ == '__main__':
    main()
