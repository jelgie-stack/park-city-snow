"""Build slc-flight-delays/: how often winter flights at Salt Lake City are canceled or very late, by week, hour and snow.

Writes slc-flight-delays/data.json and the text between the "answer", "snow", "when" and "from" comments in
slc-flight-delays/index.html. It isn't part of the forecast refresh. Run it once a year, in June, when the government has
posted March:  python flights.py [folder]
It downloads about 1 GB. Give it a folder to keep the Salt Lake City flights in, so a second run is quick.

Sources: the Bureau of Transportation Statistics' record of every domestic flight by the larger US airlines, and NOAA's
daily snowfall at the Salt Lake City airport.
"""
import collections, csv, datetime as dt, io, json, os, sys, time, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor

from besttime import PANDEMIC
from elnino import get, name, save, winter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'slc-flight-delays')
BTS = 'https://transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{}_{}.zip'
NOAA = ('https://www.ncei.noaa.gov/access/services/data/v1?dataset=daily-summaries&stations=USW00024127'
        '&startDate={}-12-01&endDate={}-03-31&dataTypes=SNOW&units=standard&format=csv')
FIRST, MONTHS = 2016, (12, 1, 2, 3)
LATE = 60                        # minutes
HOURS = [5, 9, 11, 14, 17, 20, 22, 29]                       # the day in seven parts; flights after midnight go with the night before
SNOW = [('None', 0, 0), ('Under 1″', .01, 1), ('1–3″', 1, 3), ('3–6″', 3, 6), ('6″ or more', 6, 999)]
STEPS = [4, 6, 8, 11]            # where the colors change, in percent
FROM = {'ATL': 'Atlanta', 'BOS': 'Boston', 'DEN': 'Denver', 'DFW': 'Dallas–Fort Worth', 'DTW': 'Detroit', 'EWR': 'Newark', 'IAH': 'Houston (IAH)',
        'JFK': 'New York (JFK)', 'LAS': 'Las Vegas', 'LAX': 'Los Angeles (LAX)', 'MCO': 'Orlando', 'MSP': 'Minneapolis', 'ORD': 'Chicago (O’Hare)',
        'PDX': 'Portland, OR', 'PHX': 'Phoenix', 'SAN': 'San Diego', 'SEA': 'Seattle', 'SFO': 'San Francisco'}
Flight = collections.namedtuple('Flight', 'way day hour canceled bad other line')


def mark(k): return f'<!-- {k}:start (written by flights.py, do not edit) -->', f'<!-- {k}:end -->'
def clock(h): return f'{(h - 1) % 12 + 1} {"am" if h % 24 < 12 else "pm"}'
def pct(v): return int(v + .5)
def band(v): return sum(pct(v) >= s for s in STEPS)          # from the number shown, so equal numbers match
def part(h): h += 24 * (h < HOURS[0]); return sum(h >= x for x in HOURS[1:-1])
def rate(x, key='bad'): return 100 * sum(getattr(f, key) for f in x) / len(x)


def month(y, m, keep):
    """The month's file, cut down to flights to or from Salt Lake City"""
    path = keep and os.path.join(keep, f'slc_{y}_{m}.csv')
    if path and os.path.exists(path):
        with open(path, encoding='utf-8') as f: return f.read()
    for n in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(BTS.format(y, m), headers={'User-Agent': 'snow-page'}), timeout=120) as r: z = zipfile.ZipFile(io.BytesIO(r.read()))
            break
        except (OSError, zipfile.BadZipFile):
            if n == 2: raise
            time.sleep(5)
    with z.open(next(i for i in z.namelist() if i.endswith('.csv'))) as f:
        text = (next(f) + b''.join(l for l in f if b'"SLC"' in l)).decode('utf-8', 'replace')
    if path: save(path, text)
    return text


def flights(years, keep):
    out = []
    with ThreadPoolExecutor(4) as pool: files = list(pool.map(lambda a: month(*a, keep), [(y - (m == 12), m) for y in years for m in MONTHS]))
    for text in files:
        rows = list(csv.DictReader(text.splitlines()))
        if len(rows) < 12000: sys.exit(f'only {len(rows)} flights in a month; nothing written')
        for r in rows:
            if 'SLC' not in (r['Dest'], r['Origin']): continue       # only sent there when another airport was in trouble
            into = r['Dest'] == 'SLC'; late = r['ArrDelay' if into else 'DepDelay']
            gone = float(r['Cancelled']) > 0
            out.append(Flight('in' if into else 'out', dt.date.fromisoformat(r['FlightDate']), int(r['CRSArrTime' if into else 'CRSDepTime']) // 100 % 24, gone,
                              gone or float(r['Diverted']) > 0 or bool(late) and float(late) >= LATE, r['Origin' if into else 'Dest'], r['IATA_CODE_Reporting_Airline']))
    return out


def snowfall(years):
    out = {}
    for y in years: out.update({dt.date.fromisoformat(r['DATE']): float(r['SNOW']) for r in csv.DictReader(get(NOAA.format(y - 1, y)).splitlines()) if r['SNOW'].strip()})
    return out


def week(d):
    """0 for the week of December 1, up to 16, which also takes the last two days of March; February 29 joins the 28th"""
    d = dt.date(2025 if d.month == 12 else 2026, d.month, min(d.day, 28) if d.month == 2 else d.day)
    return min(16, (d - dt.date(2025, 12, 1)).days // 7)


def bar(label, small, v, top, text):
    return f'<tr><th scope="row">{label}{f"<small>{small}</small>" if small else ""}</th><td><i style="width:{100 * v / top:.1f}%"></i></td><td>{text}</td></tr>'


def grid(rows, title, note):
    head = ''.join(f'<th scope="col">{clock(h)}</th>' for h in HOURS[:-1]); out = ''
    for i, r in enumerate(rows):
        d = dt.date(2025, 12, 1) + dt.timedelta(7 * i)
        out += f'<tr><th scope="row">{d:%b} {d.day}</th>' + ''.join(f'<td class="c{band(v)}">{pct(v)}%</td>' for v in r) + '</tr>'
    return f'<div class="way"><h3>{title}</h3><p>{note}</p><table class="heat"><thead><tr><th scope="col"><span class="vh">Week starting</span></th>{head}</tr></thead><tbody>{out}</tbody></table></div>'


def main():
    keep = sys.argv[1] if len(sys.argv) > 1 else None
    now = dt.date.today(); years = [y for y in range(FIRST, now.year + (now.month >= 6)) if y not in PANDEMIC]
    every = flights(years, keep); snow = snowfall(years)
    went = {w: [f for f in every if f.way == w] for w in ('in', 'out')}
    days = lambda x: len({f.day for f in x})
    fell = lambda f, a, b: f.day in snow and (snow[f.day] == 0 if b == 0 else a <= snow[f.day] < b)
    storm = [dict(name=n, days=days(x), bad=round(rate(x), 1), canceled=round(rate(x, 'canceled'), 1)) for n, a, b in SNOW for x in [[f for f in went['in'] if fell(f, a, b)]]]
    weeks = {}
    for w, x in went.items():
        cell = collections.defaultdict(list)
        for f in x: cell[week(f.day), part(f.hour)].append(f)
        if len(cell) != 17 * 7 or min(map(len, cell.values())) < 800: sys.exit('a week and time of day has too few flights; nothing written')
        weeks[w] = [[round(rate(cell[i, j]), 1) for j in range(7)] for i in range(17)]
    at = {w: [rate([f for f in x if part(f.hour) == j]) for j in range(7)] for w, x in went.items()}
    early = {w: rate([f for f in x if part(f.hour) < 2]) for w, x in went.items()}
    worst = max(range(7), key=lambda j: at['out'][j])
    off = [f for f in went['in'] if f.canceled and f.day in snow]; dry = 100 * sum(snow[f.day] < 1 for f in off) / len(off)
    xmas = [f for f in went['in'] if (f.day.month, f.day.day) >= (12, 20) or (f.day.month, f.day.day) <= (1, 3)]
    ids = {id(f) for f in xmas}; rest = [f for f in went['in'] if id(f) not in ids]
    calm = [f for f in xmas if not (f.line == 'WN' and dt.date(2022, 12, 21) <= f.day <= dt.date(2022, 12, 30))]
    towns = collections.defaultdict(list)
    for f in went['in']: towns[f.other].append(f)
    come = sorted(((rate(towns[k]), v, k, len(towns[k])) for k, v in FROM.items()), reverse=True)
    if min(c[3] for c in come) < 2000: sys.exit('a city has too few flights; nothing written')
    allin, gone = rate(went['in']), rate(went['in'], 'canceled')
    # the page says these in words, so stop if they're no longer so
    if not (storm[-1]['bad'] > 2 * storm[0]['bad'] and storm[-1]['canceled'] < 6 and dry > 60 and at['in'][6] == max(at['in']) and early['in'] < allin
            and rate(calm) > 1.3 * rate(rest) and early['out'] < at['out'][worst]): sys.exit('the findings have changed; rewrite the page’s words')
    tile = lambda h, n, v, t: f'<li><h2>{h}</h2><small>{n}</small><b>{v}</b><span>{t}</span></li>'
    top = max(s['bad'] for s in storm)
    blocks = dict(
        answer=(f'<p class="lede"><strong>About 1 winter flight in {round(10 / gone) * 10} to Salt Lake City is canceled, and 1 in {100 / allin:.0f} has serious trouble.</strong> '
                f'Heavy snow at the airport makes flights late far more often than it cancels them. Land before 11 am for the best odds.</p>\n<ul class="tiles">'
                + tile('Canceled', 'any winter day', f'{pct(gone)}%', 'of flights to Salt Lake City')
                + tile('Canceled', f'{SNOW[-1][0]} of snow there', f'{pct(storm[-1]["canceled"])}%', f'on {storm[-1]["days"]} days in {len(years)} winters')
                + tile('Serious trouble', 'landing before 11 am', f'{pct(early["in"])}%', 'an hour late or worse')
                + tile('Serious trouble', 'landing after 10 pm', f'{pct(at["in"][6])}%', 'an hour late or worse') + '</ul>'),
        snow=(f'<p class="sub">With {SNOW[-1][0].lower()} of snow at the airport, {pct(storm[-1]["bad"])}% of arriving flights were an hour late or worse, against {pct(storm[0]["bad"])}% on days with none. '
              f'But only {storm[-1]["canceled"]:.0f}% were canceled.</p>\n<table class="bars"><caption>Flights an hour late or worse, by that day’s snow at the airport</caption><thead class="vh"><tr><th scope="col">Snow</th><th></th><th scope="col">Share of flights</th></tr></thead><tbody>'
              + ''.join(bar(s['name'], f'{s["days"]:,} days', s['bad'], top, f'<b>{pct(s["bad"])}%</b><small>{s["canceled"]:.1f}% canceled</small>') for s in storm)
              + f'</tbody></table>\n<p class="sub">Most cancellations had little to do with snow in Salt Lake City. {pct(dry)}% of canceled flights were on days with less than an inch there. Weather in the city you’re leaving, and airline problems, count too.</p>'),
        when=('<div class="ways">' + grid(weeks['in'], 'Flying in', f'By scheduled landing time. {pct(early["in"])}% of flights due before 11 am had serious trouble, and {pct(at["in"][6])}% of those due after 10 pm.')
              + grid(weeks['out'], 'Flying home', f'By scheduled takeoff time. {pct(early["out"])}% of flights before 11 am had serious trouble, and {pct(at["out"][worst])}% of those from {clock(HOURS[worst])} to {clock(HOURS[worst + 1])}.') + '</div>\n'
              + f'<p class="sub">Christmas is the worst stretch. From December 20 to January 3, {pct(rate(xmas))}% of flights in had serious trouble, against {pct(rate(rest))}% the rest of the winter. Southwest’s breakdown in 2022 isn’t the reason. Leaving it out only moves the number from {rate(xmas):.1f}% to {rate(calm):.1f}%.</p>'),
        **{'from': '<table class="bars"><caption>Flights to Salt Lake City an hour late or worse</caption><thead class="vh"><tr><th scope="col">From</th><th></th><th scope="col">Share of flights</th></tr></thead><tbody>'
           + ''.join(bar(n, '', v, come[0][0], f'<b>{v:.1f}%</b>') for v, n, _, _ in come) + '</tbody></table>'})
    path = os.path.join(ROOT, 'index.html')
    with open(path, encoding='utf-8') as f: page = f.read()
    for k, body in blocks.items():
        x, y = mark(k)
        if page.count(x) != 1 or page.count(y) != 1: sys.exit(f'slc-flight-delays/index.html has lost its {k} comments; nothing written')
        page = page[:page.index(x)] + x + '\n' + body + '\n' + page[page.index(y):]
    d = dict(winters=[name(y) for y in years], flights={w: len(x) for w, x in went.items()}, bad=round(allin, 2), canceled=round(gone, 2), late=LATE, hours=HOURS, snow=storm, weeks=weeks,
             come=[dict(code=k, name=n, bad=round(v, 1), flights=c) for v, n, k, c in come])
    save(os.path.join(ROOT, 'data.json'), json.dumps(d, ensure_ascii=False, separators=(',', ':')))
    save(path, page)
    print('flights:', d['flights'], d['winters'], '| bad', d['bad'], 'canceled', d['canceled'], '| dry', round(dry), '| by time', [round(v, 1) for v in at['in']], [round(v, 1) for v in at['out']])


if __name__ == '__main__':
    main()
