"""Build park-city-vs-salt-lake-city-weather/: how much colder Park City is than Salt Lake City, and the winter days it isn't.

Writes data.json and the text between the "answer", "year", "table" and "days" comments in that folder's index.html. The
forecast refresh runs it, but it downloads nothing until a new winter is over, in mid-March. Run it by hand with --all to
redo everything:  python temps.py --all

Source: NOAA. Monthly averages for 1991-2020 at the Salt Lake City airport, in Park City and at Alta, and each winter day's
high at the airport and Alta. Alta stands in for the top of Park City's mountains: it's close by, at the same height, and has
been read the same way since 1992. Don't swap in two nearer stations without care. The one in town writes down most highs a
day late, and the SNOTEL at Thaynes Canyon jumped about 4 degrees colder in 2024.
"""
import csv, datetime as dt, json, os, statistics, sys
from zoneinfo import ZoneInfo

from elnino import get, name, save, winter

SLUG = 'park-city-vs-salt-lake-city-weather'
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), SLUG)
API = 'https://www.ncei.noaa.gov/access/services/data/v1?format=csv&units=standard&stations='
AIR, TOWN, HIGH = 'USW00024127', 'USC00426644', 'USC00420072'
PLACES = [(AIR, 'Salt Lake City', 'airport', 4230), (TOWN, 'Park City', 'in town', 6900), (HIGH, 'On the mountain', 'Alta', 8710)]
FIRST = 1993
DAY = dt.timedelta(1)
BIG = 10                         # degrees warmer on the mountain
MONTH = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']


def mark(k): return f'<!-- {k}:start (written by temps.py, do not edit) -->', f'<!-- {k}:end -->'
def rnd(v): return int(v + .5)


def normals():
    """{station: [(high, low) for each month]}, rounded, so the differences on the page match the numbers shown"""
    out = {s: {} for s, *_ in PLACES}
    for r in csv.DictReader(get(f'{API}{AIR},{TOWN},{HIGH}&dataset=normals-monthly-1991-2020&dataTypes=MLY-TMAX-NORMAL,MLY-TMIN-NORMAL').splitlines()):
        out[r['STATION']][int(r['DATE'])] = rnd(float(r['MLY-TMAX-NORMAL'])), rnd(float(r['MLY-TMIN-NORMAL']))
    if any(len(v) != 12 for v in out.values()): sys.exit('a month is missing from the averages; nothing written')
    return {s: [v[m] for m in range(1, 13)] for s, v in out.items()}


def highs(s, last):
    t = get(f'{API}{s}&dataset=daily-summaries&dataTypes=TMAX&startDate={FIRST - 1}-12-01&endDate={last}-02-28')
    return {dt.date.fromisoformat(r['DATE']): float(r['TMAX']) for r in csv.DictReader(t.splitlines()) if (r['TMAX'] or '').strip()}


def season(y): return [dt.date(y - 1, 12, 1) + i * DAY for i in range(90)]      # December 1 to February 28


def chart(avg, k, title):
    W, H, L, R, B = 520, 300, 50, 10, 28; lo, hi = (20, 100) if k == 0 else (10, 75)
    x = lambda m: L + 10 + m / 11 * (W - L - R - 20); y = lambda v: H - B - (v - lo) / (hi - lo) * (H - B - 12)
    g = ''.join(f'<path class="gl" d="M{L} {y(v):.1f}H{W - R}"/><text x="{L - 6}" y="{y(v) + 5:.1f}" text-anchor="end">{v}°</text>' for v in range(lo, hi + 1, 20))
    g += ''.join(f'<text x="{x(m):.1f}" y="{H - 6}" text-anchor="middle">{MONTH[m][:3]}</text>' for m in range(0, 12, 2))
    for c, (s, *_) in zip('atm', PLACES): g += f'<path class="l {c}" d="M{"L".join(f"{x(m):.1f} {y(avg[s][m][k]):.1f}" for m in range(12))}"/>'
    a, t, m = (avg[s] for s, *_ in PLACES)
    return (f'<figure><figcaption>{title}</figcaption><svg viewBox="0 0 {W} {H}" role="img" aria-label="{title} by month. Salt Lake City goes from {a[0][k]}° in January to {a[6][k]}° in July, '
            f'Park City from {t[0][k]}° to {t[6][k]}°, and the mountain from {m[0][k]}° to {m[6][k]}°.">{g}</svg></figure>')


def table(avg):
    head = ''.join(f'<th scope="col">{n}<small>{w}</small></th>' for _, n, w, _ in PLACES)
    body = ''.join(f'<tr><th scope="row"><abbr title="{MONTH[m]}">{MONTH[m][:3]}</abbr></th>' + ''.join(f'<td>{avg[s][m][0]}° / {avg[s][m][1]}°</td>' for s, *_ in PLACES) + '</tr>' for m in range(12))
    return f'<table class="avg"><caption>Average high / low, in °F</caption><thead><tr><th scope="col">Month</th>{head}</tr></thead><tbody>{body}</tbody></table>'


def rows(years, gap, have):
    """One row a winter: a mark for each day the mountain was warmer, and the count"""
    out = ''
    for y in reversed(years):
        cells = ''
        for i, d in enumerate(season(y)):
            g = gap.get(d); c = 'no' if g is None else 'w2' if g >= BIG else 'w1' if g > 0 else ''
            if c: cells += f'<rect class="{c}" x="{i}" width="1" height="1"/>'
        out += f'<tr><th scope="row">{name(y)}</th><td><svg viewBox="0 0 90 1" preserveAspectRatio="none" shape-rendering="crispEdges" aria-hidden="true">{cells}</svg></td><td>{sum(gap.get(d, 0) > 0 for d in season(y))}{"+" if have[y] < 75 else ""}</td></tr>'
    return ('<table class="days"><thead><tr><th scope="col">Winter</th><th scope="col"><span class="mo"><span>Dec</span><span>Jan</span><span>Feb</span></span></th><th scope="col">Days</th></tr></thead>'
            f'<tbody>{out}</tbody></table>')


def main():
    today = dt.datetime.now(ZoneInfo('America/Denver')).date()
    last = today.year - (today < dt.date(today.year, 3, 15))
    path = os.path.join(ROOT, 'data.json')
    if '--all' not in sys.argv and os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            if json.load(f)['last'] == last: return print('temperatures: no new winter yet')
    avg = normals(); a, h = highs(AIR, last), highs(HIGH, last)
    years = list(range(FIRST, last + 1))
    gap = {d: round(h[d] - a[d]) for y in years for d in season(y) if d in a and d in h}
    have = {y: sum(d in gap for d in season(y)) for y in years}
    if have[last] < 75 or sum(v >= 75 for v in have.values()) < len(years) - 2: sys.exit(f'too many days missing: {have}; nothing written')
    warm = {y: sum(gap.get(d, 0) > 0 for d in season(y)) for y in years}
    share = sum(v > 0 for v in gap.values()) / len(gap)
    top = max(gap, key=gap.get)
    run = best = 0; end = None
    for y in years:
        run = 0
        for d in season(y):
            run = run + 1 if gap.get(d, 0) > 0 else 0
            if run > best: best, end = run, d
    by = {m: sum(v > 0 for d, v in gap.items() if d.month == m) / sum(d.month == m for d in gap) for m in (12, 1, 2)}
    most = max(years, key=warm.get); mid = statistics.median(warm[y] for y in years if have[y] >= 75)
    diff = lambda m, k: avg[AIR][m][k] - avg[TOWN][m][k]
    if not (.05 < share < .25 and by[1] == max(by.values()) and by[2] == min(by.values()) and 3 <= mid <= 20): sys.exit('the findings have changed; rewrite the page’s words')
    quiet = next((n for n in range(len(years), 2, -1) if all(warm[y] <= 8 for y in years[-n:])), 0)
    tile = lambda h2, n, v, t: f'<li><h2>{h2}</h2><small>{n}</small><b>{v}</b><span>{t}</span></li>'
    hl = lambda s, m, k: f'{avg[s][m][k]}°'
    blocks = dict(
        answer=(f'<p class="lede"><strong>In January, Park City averages {diff(0, 0)}° colder than Salt Lake City by day and {diff(0, 1)}° colder at night.</strong> In July it’s {diff(6, 0)}° cooler by day. '
                f'But on about 1 winter day in {1 / share:.0f}, it’s warmer up on the mountain than down in the city.</p>\n<ul class="tiles">'
                + tile('January days', 'average high', hl(TOWN, 0, 0), f'{hl(AIR, 0, 0)} in Salt Lake City')
                + tile('January nights', 'average low', hl(TOWN, 0, 1), f'{hl(AIR, 0, 1)} in Salt Lake City')
                + tile('July days', 'average high', hl(TOWN, 6, 0), f'{hl(AIR, 6, 0)} in Salt Lake City')
                + tile('Warmer on the mountain', 'December to February', f'{mid:.0f} days', 'in a typical winter') + '</ul>'),
        year=f'<div class="ways">{chart(avg, 0, "Average daytime high")}{chart(avg, 1, "Average overnight low")}</div>',
        table=table(avg),
        days=(f'<p class="sub">It happens most in January, on {100 * by[1]:.0f}% of days, and least in February, on {100 * by[2]:.0f}%. The longest run was {best} days, ending {end:%B} {end.day}, {end.year}. '
              f'The biggest gap was {gap[top]}°, on {top:%B} {top.day}, {top.year}, when it reached {h[top]:.0f}° at Alta and {a[top]:.0f}° at the airport.'
              + (f' The past {quiet} winters have been quiet, with 8 days or fewer each.' if quiet >= 4 else '') + '</p>\n'
              f'<ul class="key"><li><i class="w1"></i>1–{BIG - 1}° warmer on the mountain</li><li><i class="w2"></i>{BIG}° or more</li><li><i class="no"></i>No reading</li></ul>\n' + rows(years, gap, have)))
    page_path = os.path.join(ROOT, 'index.html')
    with open(page_path, encoding='utf-8') as f: page = f.read()
    for k, body in blocks.items():
        x, y = mark(k)
        if page.count(x) != 1 or page.count(y) != 1: sys.exit(f'{SLUG}/index.html has lost its {k} comments; nothing written')
        page = page[:page.index(x)] + x + '\n' + body + '\n' + page[page.index(y):]
    save(path, json.dumps(dict(last=last, years=years, warmer=[warm[y] for y in years], normals={n: avg[s] for s, n, *_ in PLACES},
                               days=[[(lambda g: None if g is None else max(g, 0))(gap.get(d)) for d in season(y)] for y in years]), ensure_ascii=False, separators=(',', ':')))
    save(page_path, page)
    print('temperatures:', len(years), 'winters, share', round(share, 3), 'typical', mid, 'most', most, warm[most], 'run', best, end, 'gap', gap[top], top, 'quiet', quiet)


if __name__ == '__main__':
    main()
