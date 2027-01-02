"""Build utah-snowpack/: this winter's snowpack against every winter since 1980-81, for the state, its regions and Park City.

Writes utah-snowpack/data.json (this winter everywhere, and the map's stations), utah-snowpack/<place>/data.json (that
place's past winters, fetched when it is picked), and the text between the "now", "table" and "regions" comments in
utah-snowpack/index.html. Run after snowtotals.py, whose past winters it reuses for Park City:  python utahsnowpack.py

Source: USDA NRCS SNOTEL. Its basin files hold the average water in the snowpack (not snowfall) across an area's
stations at the start of each day, one column per winter, with a row for Feb 29. Curves here count those rows from
Oct 1, so the same position is the same date in every winter. Values are tenths of an inch.
"""
import csv, datetime as dt, html, json, os, sys
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

from elnino import get, name, nice, save, winter
from snowtotals import readings

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, 'utah-snowpack')
BASIN = 'https://nwcc-apps.sc.egov.usda.gov/awdb/basin-plots/POR/WTEQ/{}.csv'
STATIONS = ('https://wcc.sc.egov.usda.gov/reportGenerator/view_csv/customMultipleStationReport/daily/start_of_period/'
            'state=%22UT%22%20AND%20network=%22SNTL%22%7Cname/{0},{0}/name,stationId,latitude,longitude,elevation,WTEQ::value,WTEQ::median_1991')
NORMAL = "Median ('91-'20)"
FIRST, LAST_DAY = 1981, 288      # first winter with a statewide average; the curves run from Oct 1 to mid-July
# The USDA's own regions. Left out: the Raft River and Deep Creek mountains, with one or two stations since the 2010s.
REGIONS = [('bear', 'Bear River'), ('weber-ogden', 'Weber and Ogden'), ('provo-utah_lake-jordan', 'Provo, Utah Lake and Jordan'),
           ('tooele_valley-vernon_creek', 'Tooele Valley'), ('northeastern_uintas', 'Northeastern Uintas'), ('duchesne', 'Duchesne'),
           ('price-san_rafael', 'Price and San Rafael'), ('san_pitch', 'San Pitch'), ('lower_sevier', 'Lower Sevier'),
           ('upper_sevier', 'Upper Sevier'), ('beaver', 'Beaver'), ('dirty_devil', 'Dirty Devil'), ('escalante-paria', 'Escalante and Paria'),
           ('southeastern_utah', 'Southeastern Utah'), ('southwestern_utah', 'Southwestern Utah')]
DATES = [dt.date(1999, 10, 1) + dt.timedelta(k) for k in range(366)]     # a winter with a Feb 29
SLOT = {f'{d:%m-%d}': k for k, d in enumerate(DATES)}
esc = html.escape


def tenths(x): return None if x in ('', None) else round(float(x) * 10, 4)     # rounded to whole tenths only when written
def whole(c): return [None if v is None else round(v) for v in c]
def mark(k): return f'<!-- {k}:start (written by utahsnowpack.py, do not edit) -->', f'<!-- {k}:end -->'
def inches(v): return f'{v / 10:.1f}″'
def on(k): return nice(DATES[k])


def basin(path, this):
    """(normal curve, {winter: curve}) from one of the USDA's files"""
    rows = list(csv.reader(get(BASIN.format(path)).splitlines()))
    head = rows[0]
    if len(rows) != 367 or [r[0] for r in rows[1:]] != list(SLOT): sys.exit(f'{path}: not one row per date; nothing written')
    if NORMAL not in head or str(this) not in head: sys.exit(f'{path}: no column for this winter or for normal; nothing written')
    col = lambda h: [tenths(r[head.index(h)]) for r in rows[1:]]
    return col(NORMAL), {int(h): col(h) for h in head if h.isdigit() and int(h) >= FIRST}


def park_city(this, today):
    """The same for Thaynes Canyon, the station above Park City"""
    with open(os.path.join(HERE, 'snow-totals', 'data.json'), encoding='utf-8') as f: old = json.load(f)
    if old['this'] != this: sys.exit('snow-totals/data.json is from another winter; run snowtotals.py first')
    out = {}
    for p in old['winters']:
        c, o = [None] * 366, dt.date(p['y'] - 1, 10, 1)
        for k, v in enumerate(p['curve']): c[SLOT[f'{o + dt.timedelta(k):%m-%d}']] = tenths(v)
        out[p['y']] = c
    now, normal = [None] * 366, [None] * 366
    for d, v in readings(f'{this - 2}-10-01', today).items():     # last winter too, for the normal on dates still to come
        k = SLOT[f'{d:%m-%d}']
        if v[2] is not None: normal[k] = tenths(v[2])
        if winter(d) == this: now[k] = tenths(v[0])
    out[this] = now
    return normal, out


def at(c, k):
    """The value on a date; Feb 29 falls back to Feb 28"""
    return c[k] if c[k] is not None else c[k - 1] if k and k == SLOT['02-29'] else None


def best(c):
    top = max(v for v in c if v is not None)
    return top, c.index(top)


def share(water, normal):
    """Percent of normal, left out when normal is too small for it to mean much"""
    return round(100 * water / normal) if water is not None and normal and normal >= 10 else None


def place(slug, label, normal, by, this, day):
    past = {y: c for y, c in sorted(by.items()) if y < this and sum(v is not None for v in c[:274]) >= 268}
    water, norm = by[this][day], at(normal, day)
    if water is None: return None      # left off the page until it reports again
    then = [at(c, day) or 0 for c in past.values()]
    top, when = best(by[this])
    info = dict(id=slug, name=label, water=round(water), normal=None if norm is None else round(norm), pct=share(water, norm), beats=sum(v < water for v in then), of=len(past),
                peak=round(top), peak_day=when, curve=whole(by[this][:min(day, LAST_DAY) + 1]))
    return info, dict(years=list(past), peaks=[best(c)[1] for c in past.values()], normal=whole(normal[:LAST_DAY + 1]), curves=[whole(c[:LAST_DAY + 1]) for c in past.values()]), past


def stations(day):
    rows = list(csv.reader(l for l in get(STATIONS.format(day)).splitlines() if l and not l.startswith('#')))[1:]
    out = []
    for r in rows:
        n, _, lat, lon, ft, v, m = r[-7:]      # a date comes first when one is asked for
        if v: out.append([n.replace('  ', ' '), round(float(lat), 3), round(float(lon), 3), int(float(ft)), *whole([tenths(v), tenths(m)])])
    if len(out) < 80: sys.exit(f'only {len(out)} stations have a reading; nothing written')
    return sorted(out)


def main():
    today = dt.datetime.now(ZoneInfo('America/Denver')).date()
    this = winter(today)
    jobs = [('utah', 'All of Utah', 'assocHUCut3/state_of_utah')] + [(s.replace('_', '-'), n, 'assocHUCut_8/' + s) for s, n in REGIONS]
    with ThreadPoolExecutor(6) as ex:
        got = list(ex.map(lambda j: basin(j[2], this), jobs))
        days = [k for k, v in enumerate(got[0][1][this]) if v is not None]
        if not days: sys.exit('no statewide reading yet this winter; nothing written')
        day = max(days)
        date = dt.date(this - (DATES[day].month >= 10), DATES[day].month, DATES[day].day)
        spots = ex.submit(stations, date)
        pc = park_city(this, today)
        spots = spots.result()
    got = [(s, n, *g) for (s, n, _), g in zip(jobs, got)]
    got.insert(1, ('park-city', 'Park City', *pc))
    done = [p for p in (place(s, n, normal, by, this, day) for s, n, normal, by in got) if p]
    state, past = done[0][0], done[0][2]

    blocks = dict(now=lede(state, day), table=table(state, past, day, this), regions=regions(done, day))
    page_path = os.path.join(ROOT, 'index.html')
    with open(page_path, encoding='utf-8') as f: page = f.read()
    for k, body in blocks.items():
        a, b = mark(k)
        if page.count(a) != 1 or page.count(b) != 1: sys.exit(f'utah-snowpack/index.html has lost its {k} comments; nothing written')
        page = page[:page.index(a)] + a + '\n' + body + '\n' + page[page.index(b):]
    pack = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':'))
    for info, old, _ in done:
        os.makedirs(os.path.join(ROOT, info['id']), exist_ok=True)
        save(os.path.join(ROOT, info['id'], 'data.json'), pack(old))
    save(os.path.join(ROOT, 'data.json'), pack(dict(this=this, day=day, on=on(day), places=[d[0] for d in done], stations=spots)))
    save(page_path, page)
    print('utah-snowpack:', len(done), 'places,', len(spots), 'stations, statewide', inches(state['water']), 'on', on(day))


def versus(pct):
    return 'right at normal for the date' if pct == 100 else f'{abs(pct - 100)}% {"more" if pct > 100 else "less"} than normal for the date'


def lede(s, day):
    if s['water'] < 3:
        more = f' This winter’s snowpack peaked at {inches(s["peak"])} on {on(s["peak_day"])}.' if s['peak'] >= 30 else ''
        text = f'There’s almost no snow at Utah’s mountain weather stations on {on(day)}.{more}'
    else:
        cmp = f', {versus(s["pct"])}' if s['pct'] is not None else ''
        rank = f' That’s the most in {s["of"] + 1} winters.' if s['beats'] == s['of'] else f' That’s more than {s["beats"]} of the past {s["of"]} winters.' if s['beats'] else f' That’s the least in {s["of"] + 1} winters.'
        text = f'On {on(day)}, the snow in Utah’s mountains holds {inches(s["water"])} of water on average{cmp}.{rank}'
    return f'<p class="lede">{text}</p>'


def table(s, past, day, this):
    peaks = {y: best(c) for y, c in past.items()}
    order = sorted(peaks, key=lambda y: -peaks[y][0])
    row = lambda y: f'<li><b>{inches(peaks[y][0])}</b><span>{name(y)}</span><small>{on(peaks[y][1])}</small></li>'
    lists = (f'<div class="two"><div><h3>Biggest</h3><ol>{"".join(map(row, order[:5]))}</ol></div>'
             f'<div><h3>Smallest</h3><ol>{"".join(map(row, order[:-6:-1]))}</ol></div></div>')
    head = ''.join(f'<th scope="col">{h}</th>' for h in ('Winter', 'Peak water', 'Peak date', f'Water {on(day)}'))
    body = f'<tr class="this"><th scope="row">{name(this)} so far</th><td>{inches(s["peak"])}</td><td>{on(s["peak_day"])}</td><td>{inches(s["water"])}</td></tr>'
    body += ''.join(f'<tr><th scope="row">{name(y)}</th><td>{inches(peaks[y][0])}</td><td>{on(peaks[y][1])}</td><td>{inches(at(c, day) or 0)}</td></tr>' for y, c in reversed(past.items()))
    return (f'{lists}\n<details class="all"><summary>See every winter as a table</summary><div class="scroll" tabindex="0" role="region" aria-label="Every winter in numbers">'
            f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></details>')


def regions(done, day):
    rows = [d[0] for d in done if d[0]['id'] not in ('utah', 'park-city')]
    if all(p['pct'] is None for p in rows):
        return f'<p class="sub">There’s too little snow on {on(day)} to compare regions.</p>'
    rows.sort(key=lambda p: -(p['pct'] if p['pct'] is not None else -1))
    far = max(50, *(abs(p['pct'] - 100) for p in rows if p['pct'] is not None))      # the bars start at normal, in the middle
    tone = lambda v: 'hi' if v > 110 else 'lo' if v < 90 else 'mid'
    li = ''.join(f'<li><a href="#chart" data-p="{p["id"]}">{esc(p["name"])}</a>'
                 + (f'<i class="{tone(p["pct"])}" style="--a:{50 + min(p["pct"] - 100, 0) / far * 50:.1f}%;--w:{abs(p["pct"] - 100) / far * 50:.1f}%"></i><b>{p["pct"]}%</b>' if p['pct'] is not None else '<i></i><b>–</b>')
                 + f'<small>{inches(p["water"])}</small></li>' for p in rows)
    return (f'<p class="sub">Snowpack as a percent of normal for {on(day)}, with inches of water. Choose a region to see all its winters.</p>\n'
            f'<ul class="bars">{li}</ul>')


if __name__ == '__main__':
    main()
