"""Build snow-melt/: the day the snow was gone each spring, low and high above Park City, since 1989.

Writes snow-melt/data.json and the text between the "answer", "odds" and "springs" comments in snow-melt/index.html.
The refresh runs it, but it stops before downloading anything unless a new spring has finished (August 1), or with --all:
    python snowmelt.py [--all]

Source: USDA NRCS SNOTEL, the water in the snow at the start of each day. Melt-out is the first day after the winter's
peak when that reads zero and stays there for a week, so a thaw followed by another storm doesn't count.
"""
import csv, datetime as dt, json, os, statistics, sys
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

from elnino import get, nice, save

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'snow-melt')
URL = ('https://wcc.sc.egov.usda.gov/reportGenerator/view_csv/customSingleStationReport/daily/start_of_period/'
       '{}:UT:SNTL%7Cid=%22%22%7Cname/{}-10-01,{}-08-10/WTEQ::value')
STATIONS = [(684, 'Parleys Summit', 7590), (366, 'Brighton', 8790), (628, 'Mill D North', 8940), (814, 'Thaynes Canyon', 9260)]   # low to high
LOW, HIGH = 0, 3                 # the two on the Park City side, drawn in the chart
FIRST, STAY = 1989, 7
DATES = [(4, 15), (5, 1), (5, 15), (6, 1), (6, 15), (7, 1)]
BEGIN, END = 74, 186             # the chart runs from Mar 15 to Jul 5, as days of the year


def mark(k): return f'<!-- {k}:start (written by snowmelt.py, do not edit) -->', f'<!-- {k}:end -->'
def num(d): return dt.date(2025, d.month, d.day).timetuple().tm_yday      # the same number for a date in every year
def date(n): return nice(dt.date(2025, 1, 1) + dt.timedelta(round(n) - 1))
def feet(f): return f'{f:,} ft'


def melts(station, last):
    """{year: day of the year the snow was gone}"""
    rows = csv.reader(l for l in get(URL.format(station, FIRST - 1, last)).splitlines() if l and not l.startswith('#'))
    next(rows)
    r = {dt.date.fromisoformat(x[0]): float(x[1]) for x in rows if x[1]}
    out = {}
    for y in range(FIRST, last + 1):
        days = [dt.date(y - 1, 10, 1) + dt.timedelta(k) for k in range(310)]
        v = [r.get(d) for d in days]
        if sum(x is None for x in v) > 8: continue
        peak = max(range(310), key=lambda k: v[k] or 0)
        k = next((k for k in range(peak, 310 - STAY) if all(x == 0 for x in v[k:k + STAY])), None)
        if k: out[y] = num(days[k])
    return out


def odds(all_):
    head = ''.join(f'<th scope="col">{feet(f)}<small>{n}</small></th>' for _, n, f in STATIONS)
    body = ''
    for m, d in DATES:
        n = num(dt.date(2025, m, d)); cells = ''
        for a in all_:
            p = sum(v <= n for v in a.values()) / len(a)
            cells += f'<td class="c{min(4, int(p * 5))}">{100 * p:.0f}%</td>'
        body += f'<tr><th scope="row">{date(n)}</th>{cells}</tr>'
    return f'<table class="heat"><thead><tr><th scope="col">Gone by</th>{head}</tr></thead><tbody>{body}</tbody></table>'


def springs(years, low, high, mid):
    x = lambda n: f'{100 * (n - BEGIN) / (END - BEGIN):.2f}%'
    months = ''.join(f'<i class="m" style="left:{x(num(dt.date(2025, m, 1)))}"><span>{dt.date(2025, m, 1):%b}</span></i>' for m in (4, 5, 6, 7))
    lines = ''.join(f'<i class="t {c}" style="left:{x(v)}"></i>' for c, v in zip(('lo', 'hi'), mid))
    rows = ''.join(f'<li><b>{y}</b><span class="track"><i class="bar" style="left:{x(low[y])};right:calc(100% - {x(high[y])})"></i>'
                   f'<i class="dot lo" style="left:{x(low[y])}"></i><i class="dot hi" style="left:{x(high[y])}"></i></span></li>' for y in years)
    table = ''.join(f'<tr><th scope="row">{y}</th><td>{date(low[y])}</td><td>{date(high[y])}</td><td>{high[y] - low[y]}</td></tr>' for y in reversed(years))
    return (f'<div class="springs" role="img" aria-label="The day the snow was gone each spring at {feet(STATIONS[LOW][2])} and {feet(STATIONS[HIGH][2])}. Every date is in the table below."><div class="lines">{months}{lines}</div><ol>{rows}</ol></div>\n'
            f'<details class="all"><summary>See every spring as a table</summary><table><thead><tr><th scope="col">Spring</th><th scope="col">{feet(STATIONS[LOW][2])}</th><th scope="col">{feet(STATIONS[HIGH][2])}</th><th scope="col">Days between</th></tr></thead><tbody>{table}</tbody></table></details>')


def main():
    today = dt.datetime.now(ZoneInfo('America/Denver')).date()
    last = today.year - (today < dt.date(today.year, 8, 15))
    path = os.path.join(ROOT, 'data.json')
    if '--all' not in sys.argv and os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            if json.load(f)['last'] == last: return print('snow melt: no new spring yet')
    with ThreadPoolExecutor(4) as pool: all_ = list(pool.map(lambda s: melts(s[0], last), STATIONS))
    for s, a in zip(STATIONS, all_):
        if len(a) < 30 or last not in a: sys.exit(f'{s[1]}: {len(a)} springs, or none for {last}; nothing written')
    low, high = all_[LOW], all_[HIGH]
    years = sorted(set(low) & set(high))
    mid = [statistics.median(low[y] for y in years), statistics.median(high[y] for y in years)]
    early, late = min(years, key=high.get), max(years, key=high.get)
    soon = min(years, key=low.get)
    tenth = lambda a: sorted(a[y] for y in years)[round(.9 * len(years)) - 1]
    gone = sum(high[y] <= num(dt.date(2025, 6, 1)) for y in years)
    tile = lambda h, n, v, t: f'<li><h2>{h}</h2><small>{n}</small><b>{v}</b><span>{t}</span></li>'
    blocks = dict(
        answer=(f'<p class="lede"><strong>Around {date(mid[0])} low down, and {date(mid[1])} up high.</strong> That’s the typical day the snow is gone at {feet(STATIONS[LOW][2])} and at {feet(STATIONS[HIGH][2])}. '
                f'For high trails, June 1 is close to a coin flip: the snow up there was gone by then in {gone} of the past {len(years)} springs.</p>\n<ul class="tiles">'
                + tile('Typical, low', feet(STATIONS[LOW][2]), date(mid[0]), f'gone by {date(tenth(low))} in 9 of 10 springs')
                + tile('Typical, high', feet(STATIONS[HIGH][2]), date(mid[1]), f'gone by {date(tenth(high))} in 9 of 10 springs')
                + tile('Earliest, high', str(early), date(high[early]), f'the low station’s earliest was {date(low[soon])}, {soon}')
                + tile('Latest, high', str(late), date(high[late]), f'after one of the deepest winters' if late == 2011 else 'the slowest melt on record') + '</ul>'),
        odds=odds(all_), springs=springs(years, low, high, mid))
    page_path = os.path.join(ROOT, 'index.html')
    with open(page_path, encoding='utf-8') as f: page = f.read()
    for k, body in blocks.items():
        a, b = mark(k)
        if page.count(a) != 1 or page.count(b) != 1: sys.exit(f'snow-melt/index.html has lost its {k} comments; nothing written')
        page = page[:page.index(a)] + a + '\n' + body + '\n' + page[page.index(b):]
    save(path, json.dumps(dict(last=last, years=years, median=mid, low=[low[y] for y in years], high=[high[y] for y in years]), separators=(',', ':')))
    save(page_path, page)
    print('snow melt:', len(years), 'springs', [date(v) for v in mid], 'by Jun 1:', gone, [len(a) for a in all_])


if __name__ == '__main__':
    main()
