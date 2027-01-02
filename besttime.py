"""Build best-time-to-ski/: which weeks of the ski season are deep, cold, snowy and busy, from past winters.

Writes best-time-to-ski/data.json (the chart) and the text between the "answer" and "facts" comments in
best-time-to-ski/index.html. Past winters are kept from the last run and only this winter is downloaded, until a new
winter starts (or with --all):  python besttime.py [--all]

Sources: USDA NRCS SNOTEL station 814 (depth and water since 1997-98, temperature since 2003-04), and the Utah
Department of Transportation's counter 605 on SR-224, the main road into Park City. The road counts are in
traffic.json and are not downloaded here. UDOT puts each year in a new Google Sheet, so once a year add its id to
SHEETS (from the CCS Hourly Volumes folder on UDOT's Traffic Statistics page) and run:  python besttime.py --traffic
"""
import csv, datetime as dt, json, os, re, statistics, sys
from zoneinfo import ZoneInfo

from elnino import get, name, save, winter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'best-time-to-ski')
URL = ('https://wcc.sc.egov.usda.gov/reportGenerator/view_csv/customSingleStationReport/daily/start_of_period/'
       '814:UT:SNTL%7Cid=%22%22%7Cname/{},{}/SNWD::value,WTEQ::value,TMAX::value,TMIN::value')
SHEET = 'https://docs.google.com/spreadsheets/d/{}/gviz/tq?tqx=out:csv&sheet=0605'
SHEETS = ['1uJrkkmtuF1iwhbDiCP31X4pGbTiv8yJ1Q7prXyTxya4', '1fY2-2js4qjY2PuEdy48xi5Pv9sR9_thzBXk8y3HYINM',   # 2015, 2016, ...
          '1q6dK6EqzCtTqrWmneyKjZmfOeHyLXZFY_olM8gq-Srg', '1nsqvbu_O9r8ftZOKRHckLjBEmoZzHxf890m7szDupoE',
          '1nqEocTXrGbkxIsdL-B6wywoFrz0EGKpwYXMzDElqbvI', '1S1htmJhdyRR2bC8F4tDVs5Q-uUePWPy8iZa_Q8VxmAc',
          '1S3Ah2Qj7nObAQ3B5IT2Vi49CQDJkfj1jwO8-fBU3a2Y', '1SHGRaOZfBJmCjOMnbp0r2PaTxkwBo7iyUj3a1y9j7OM',
          '1YGtU_NlKSPI5jOl8kSIeQiqb5lh5xr6431xXVYk2fSI', '19SCDgp7Sh4boJbSSh4ONVqS9Zff8TVXjXxcgmYpLlhA',
          '1EWZkg9pg7Xrw9Cz1CyuWyNPbyruvNxuiLhiDYnITLU8', '15I8iy2_koM96rxy4ZZe5cRVUm8qgaOg39esyKvRpBtE']
# the buttons above the chart, in season order, as week numbers. The best weeks go in before Spring break.
BUTTONS = [['Thanksgiving', 1, 1], ['Early Dec', 2, 3], ['Christmas', 5, 6], ['MLK Day', 9, 9], ['Late Jan', 10, 10],
           ['Presidents’ Day', 13, 13], ['Spring break', 16, 17], ['Mid-April', 21, 21]]
PANDEMIC = (2020, 2021)          # road counts from these winters say nothing about a normal one
FIRST, WEEKS = 1998, 23          # first winter with depth; weeks run from Nov 15 to Apr 24
DEEP, BIG, MILD = 40, 6, 35      # inches on the ground; inches deeper in a day; a typical high (F) that keeps snow wintry
SURE = .9                        # how often a week must be DEEP to count as a safe bet
DAY = dt.timedelta(1)
# the trips people ask about, as week numbers
TRIPS = [('Early December', (2, 3)), ('Christmas and New Year', (5, 6)), ('Mid to late January', (9, 10)),
         ('Around Presidents’ Day', (13,)), ('Early March', (15,)), ('Mid-March', (16, 17)), ('Late March', (18, 19)), ('Mid-April', (21,))]


def mark(k): return f'<!-- {k}:start (written by besttime.py, do not edit) -->', f'<!-- {k}:end -->'
def num(x): return float(x) if x else None
def half(x): return int(x + .5)
def days(y): return [d for d in (dt.date(y - 1, 11, 15) + k * DAY for k in range(WEEKS * 7 + 1)) if (d.month, d.day) != (2, 29)][:WEEKS * 7]
CAL = days(2027)
def nice(d): return f'{d:%b} {d.day}'
def span(a, b): x, y = CAL[a * 7], CAL[b * 7 + 6]; return f'{nice(x)}–{y.day if x.month == y.month else nice(y)}'


def readings(a, b):
    """{day: (depth, water, high, low)}. Depth and water are read at midnight as the day starts."""
    rows = csv.reader(l for l in get(URL.format(a, b)).splitlines() if l and not l.startswith('#'))
    next(rows)
    return {dt.date.fromisoformat(r[0]): tuple(num(x) for x in r[1:5]) for r in rows}


def season(y, r):
    """One winter, day by day: depth, whether the snow got BIG deeper, high and low"""
    none = (None,) * 4; depth, big, gap, hi, lo = [], [], [], [], []      # gap: days with a missing reading, so no way to tell
    for k, d in enumerate(days(y)):
        a, b = r.get(d, none), r.get(d + DAY, none)
        depth.append(None if a[0] is None else int(a[0]))
        # the water must rise too, or it is wind or a bad reading
        if None in (a[0], a[1], b[0], b[1]): gap.append(k)
        elif b[0] - a[0] >= BIG and b[1] - a[1] >= .15: big.append(k)
        hi.append(a[2]); lo.append(a[3])
    return dict(y=y, name=name(y), depth=depth, big=big, gap=gap, hi=hi, lo=lo)


def history(rows, a, b):
    """Weeks a to b as one stretch of dates, winter by winter: how many winters had a powder day in it, and how deep the
    snow averaged in the middle, leanest and deepest winter. A winter with a gap in those dates is left out of the powder count."""
    i, j = a * 7, b * 7 + 7; inside = lambda v: any(i <= k < j for k in v)
    known = [p for p in rows if not inside(p['gap'])]
    cut = [[v for v in p['depth'][i:j] if v is not None] for p in rows]
    deep = [statistics.mean(v) for v in cut if len(v) > (j - i) / 2]
    return dict(depth=half(statistics.median(deep)), lean=half(min(deep)), most=half(max(deep)), pow=sum(inside(p['big']) for p in known), of=len(known))


def week(rows, w, traffic):
    """What one week has been like across the past winters"""
    cut = lambda p, k: [v for v in p[k][w * 7:w * 7 + 7] if v is not None]
    deep = [statistics.mean(cut(p, 'depth')) for p in rows if len(cut(p, 'depth')) > 3]
    med = lambda k: statistics.median(v for p in rows for v in cut(p, k))
    h = history(rows, w, w)
    return dict(depth=h['depth'], sure=round(sum(v >= DEEP for v in deep) / len(deep), 3),
                big=round(h['pow'] / h['of'], 3),
                hi=half(med('hi')), lo=half(med('lo')), cars=traffic['weeks'][w])


def traffic():
    day = {}
    for s in SHEETS:
        for r in csv.DictReader(get(SHEET.format(s)).splitlines()):
            if r['STATION'] != '-0605': sys.exit(f'sheet {s} has no station 605; nothing written')
            d = dt.datetime.strptime(r['DATE'], '%m/%d/%Y').date()
            day.setdefault(d, []).append(int(r['TOTAL'].replace(',', '') or 0))
    day = {d: sum(v) for d, v in day.items() if len(v) == 5}      # five lanes, or the day is incomplete
    years = [y for y in range(2016, max(day).year + 1) if y not in PANDEMIC and max(day) >= days(y)[-1]]
    out = []
    for w in range(WEEKS):
        v = [[day[d] for d in days(y)[w * 7:w * 7 + 7] if d in day] for y in years]
        v = [statistics.mean(x) for x in v if len(x) > 5]
        if len(v) < 5: sys.exit(f'only {len(v)} winters of road counts for week {w}; nothing written')
        out.append(int(round(statistics.median(v), -2)))
    save(os.path.join(ROOT, 'traffic.json'), json.dumps(dict(winters=[name(y) for y in years], weeks=out), ensure_ascii=False))
    print('traffic:', len(years), 'winters', out)


def window(weeks):
    """The longest run of weeks that are reliably deep and not yet warm"""
    best = run = []
    for w, x in enumerate(weeks):
        run = run + [w] if x['sure'] >= SURE and x['hi'] <= MILD else []
        if len(run) > len(best): best = run
    if not best: sys.exit('no week passes; nothing written')
    return best[0], best[-1]


def pool(rows, weeks, a, b):
    """Several weeks as one: depth is for the whole stretch, the rest is the average week"""
    s = weeks[a:b + 1]; n = len(s); mean = lambda k: sum(x[k] for x in s) / n
    return dict(depth=history(rows, a, b)['depth'], sure=mean('sure'), big=mean('big'), hi=half(mean('hi')), lo=half(mean('lo')), cars=mean('cars'))


def main():
    if '--traffic' in sys.argv: return traffic()
    path = os.path.join(ROOT, 'data.json')
    today = dt.datetime.now(ZoneInfo('America/Denver')).date()
    this = winter(today)
    road = json.load(open(os.path.join(ROOT, 'traffic.json'), encoding='utf-8'))
    old = json.load(open(path, encoding='utf-8')) if os.path.exists(path) and '--all' not in sys.argv else {}
    full = old.get('this') != this or 'gap' not in old['winters'][0]      # a new winter, or a file from before gaps were kept
    r = readings(f'{FIRST - 1}-11-01' if full else f'{this - 1}-10-01', today)
    if full:
        past = [season(y, r) for y in range(FIRST, this)]
        short = [p['name'] for p in past if sum(v is None for v in p['depth']) > 10]
        if short: sys.exit(f'winters with missing days: {short}; nothing written')
        weeks = [week(past, w, road) for w in range(WEEKS)]
        rows = [dict(name=p['name'], depth=p['depth'], big=p['big'], gap=p['gap']) for p in past]
    else:
        rows = old['winters']; weeks = [dict(x, cars=c) for x, c in zip(old['weeks'], road['weeks'])]
    now = season(this, r)
    a, b = window(weeks)
    picks = BUTTONS[:6] + [['Best weeks', a, b]] + BUTTONS[6:]
    past = {f'{x}-{y}': history(rows, x, y) for x, y in [(w, w) for w in range(WEEKS)] + [p[1:] for p in picks]}      # the summary above the chart
    d = dict(this=this, window=[a, b], deep=DEEP, picks=picks, past=past, weeks=weeks, winters=rows, now=dict(name=now['name'], depth=now['depth'], big=now['big']))

    page_path = os.path.join(ROOT, 'index.html')
    page = open(page_path, encoding='utf-8').read()
    for k, body in dict(answer=answer(rows, weeks, a, b), facts=facts(rows, weeks, road, a, b)).items():
        x, y = mark(k)
        if page.count(x) != 1 or page.count(y) != 1: sys.exit(f'best-time-to-ski/index.html has lost its {k} comments; nothing written')
        page = page[:page.index(x)] + x + '\n' + body + '\n' + page[page.index(y):]
    top, rest = page.split('</head>', 1)                        # the count in the title and descriptions
    page = re.sub(r'\d+ ([Ww])inters', rf'{len(rows)} \1inters', top) + '</head>' + rest
    save(path, json.dumps(d, ensure_ascii=False, separators=(',', ':')))
    save(page_path, page)
    print('best-time:', len(rows), 'winters, best', span(a, b))


def part(d): return ('early ' if d.day <= 10 else 'mid-' if d.day <= 20 else 'late ') + f'{d:%B}'


def answer(rows, weeks, a, b):
    w = pool(rows, weeks, a, b); x = part(CAL[a * 7]); y = part(CAL[b * 7 + 6]); pct = 100 * w['sure']
    held = [statistics.mean(v for v in p['depth'][a * 7:b * 7 + 7] if v is not None) >= DEEP for p in rows]
    tile = lambda h, s, v, t: f'<li><h2>{h}</h2><small>{s}</small><b>{v}</b><span>{t}</span></li>'
    xm = weeks[5]
    return (f'<p class="lede"><strong>{x[0].upper() + x[1:]} to {y}.</strong> From {nice(CAL[a * 7])} to {nice(CAL[b * 7 + 6])}, the snow above Park City averaged at least {DEEP}″ deep in {"each" if all(held) else sum(held)} of the past {len(rows)} winters. '
            f'The typical high is {w["hi"]}°, so it’s still cold.</p>\n<ul class="tiles">'
            + tile('Snow depth', 'typical', f'{w["depth"]}″', f'vs. {xm["depth"]}″ in Christmas week')
            + tile('Deep snow', f'{DEEP}″ or more', f'{pct:.0f}%', 'of those weeks')
            + tile('High', 'typical', f'{w["hi"]}°', f'low of {w["lo"]}°')
            + tile('Powder', f'a day with {BIG}″ or more', f'{100 * w["big"]:.0f}%', 'in any one week') + '</ul>')


def facts(rows, weeks, road, a, b):
    top = max(x['cars'] for x in weeks); cars = lambda v: f'{100 * v / top:.0f}%'
    out = ''
    for label, (i, *j) in TRIPS:
        j = j[0] if j else i; t = pool(rows, weeks, i, j); best = ' class="best"' if i >= a and j <= b else ''
        out += (f'<tr{best}><th scope="row">{label}<small>{span(i, j)}</small></th><td>{t["depth"]}″</td><td>{100 * t["sure"]:.0f}%</td>'
                f'<td>{100 * t["big"]:.0f}%</td><td>{t["hi"]}°</td><td>{cars(t["cars"])}</td></tr>')
    trips = ('<div class="scroll" tabindex="0" role="region" aria-label="Popular trips compared"><table class="trips"><thead><tr><th scope="col">Trip</th><th scope="col">Depth</th>'
             f'<th scope="col">{DEEP}″ deep</th><th scope="col">{BIG}″ day in a week</th><th scope="col">High</th><th scope="col">Traffic</th></tr></thead><tbody>{out}</tbody></table></div>')

    ski = range(2, 22)                                         # December to mid-April, when lifts usually run
    deepest = max(ski, key=lambda w: weeks[w]['depth']); coldest = min(ski, key=lambda w: weeks[w]['hi'])
    odds = sorted(weeks[w]['big'] for w in ski)
    core = [weeks[w]['cars'] for w in range(7, 18)]            # Jan 3 to Mar 20
    quiet = weeks[20]['cars']
    picks = [('The deepest snow', f'Go {span(deepest, deepest)}. The snow is typically {weeks[deepest]["depth"]}″ deep, about as deep as it gets. Highs run about {weeks[deepest]["hi"]}°, so expect soft snow by afternoon.'),
             ('The coldest days', f'Go {span(coldest, coldest)}. The typical high is {weeks[coldest]["hi"]}°. The snow is usually thinner then. {round(weeks[coldest]["sure"] * len(rows))} of the past {len(rows)} winters had {DEEP}″ on the ground that week.'),
             ('A powder day', f'Don’t plan around it. In most weeks, {100 * odds[2]:.0f}% to {100 * odds[-3]:.0f}% of winters got a {BIG}″ day. No month stands out.'),
             ('A quieter town', f'Go in early April. Traffic runs about {100 - 100 * quiet / max(core):.0f}% below the winter peak. Check that the lifts are still running. From January to mid-March, traffic stays within {100 - 100 * min(core) / max(core):.0f}% of the busiest week.')]
    want = ''.join(f'<li><h3>{h}</h3><p>{t}</p></li>' for h, t in picks)
    full = ''.join(f'<tr{" class=best" if a <= w <= b else ""}><th scope="row">{span(w, w)}</th><td>{x["depth"]}″</td><td>{100 * x["sure"]:.0f}%</td><td>{100 * x["big"]:.0f}%</td>'
                   f'<td>{x["hi"]}°</td><td>{x["lo"]}°</td><td>{x["cars"]:,}</td></tr>' for w, x in enumerate(weeks))
    head = ''.join(f'<th scope="col">{h}</th>' for h in ['Week', 'Depth', f'{DEEP}″ deep', f'{BIG}″ day', 'High', 'Low', 'Vehicles a day'])
    return f'''<details class="all"><summary>See every week as a table</summary><div class="scroll" tabindex="0" role="region" aria-label="Every week in numbers"><table><thead><tr>{head}</tr></thead><tbody>{full}</tbody></table></div></details>
</section>
<section>
<h2>Compare popular trips</h2>
<p class="sub">“{DEEP}″ deep” is the share of winters with at least that much on the ground. “{BIG}″ day in a week” is the share that got a powder day in any one week, so a two-week trip has better odds. Traffic is compared with the busiest week on the main road into town.</p>
{trips}
</section>
<section>
<h2>Pick a week by what you want</h2>
<ul class="want">{want}</ul>
</section>'''


if __name__ == '__main__':
    main()
