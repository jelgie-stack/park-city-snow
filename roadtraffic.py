"""Build park-city-traffic/: how many cars pass each way on the main road into Park City, hour by hour, in ski season.

Writes park-city-traffic/data.json and the text between the "answer", "hours" and "snow" comments in
park-city-traffic/index.html. Nothing here changes day to day, so the forecast refresh doesn't run it. Run it once a
year, after UDOT's new sheet is in besttime.py's SHEETS:  python roadtraffic.py

Sources: the Utah Department of Transportation's counter 605 on SR-224, by lane and hour, and the USDA NRCS SNOTEL
station at Parleys Summit (684), where I-80 crosses into Summit County, for which days brought snow.
"""
import collections, csv, datetime as dt, json, os, statistics, sys
from concurrent.futures import ThreadPoolExecutor

from besttime import PANDEMIC, SHEET, SHEETS
from elnino import get, name, save, winter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'park-city-traffic')
SNOW = ('https://wcc.sc.egov.usda.gov/reportGenerator/view_csv/customSingleStationReport/daily/start_of_period/'
        '684:UT:SNTL%7Cid=%22%22%7Cname/{},{}/SNWD::value,WTEQ::value')
MONTHS = (12, 1, 2, 3)
HOURS = range(5, 23)             # 5 am to 11 pm
INTO, OUT = 'N', 'P'             # lanes are named for the way the mileposts run: N is south, toward town
STEPS = [400, 800, 1200, 1600]   # where the colors change, in cars an hour
BIG, WATER = 6, .3               # a big snow day: inches deeper, and inches more water so it isn't wind or a bad reading
DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
DAY = dt.timedelta(1)


def mark(k): return f'<!-- {k}:start (written by roadtraffic.py, do not edit) -->', f'<!-- {k}:end -->'
def near(v, n=50): return int(v / n + .5) * n
def clock(h): return f'{(h - 1) % 12 + 1} {"am" if h % 24 < 12 else "pm"}'
def mid(rows): return [statistics.median(c) for c in zip(*rows)]
def mean(rows): return [statistics.mean(c) for c in zip(*rows)]
def band(v): return sum(near(v) >= s for s in STEPS)     # from the number shown, so equal numbers match


def counts():
    """{day: {way: 24 hourly counts}} for complete ski season days in normal winters"""
    day, lanes = {}, collections.Counter()
    with ThreadPoolExecutor(4) as pool: sheets = list(pool.map(lambda s: get(SHEET.format(s)), SHEETS))
    for s, text in zip(SHEETS, sheets):
        for r in csv.DictReader(text.splitlines()):
            # Google answers with the file's first sheet when the one asked for is missing
            if r['STATION'] != '-0605': sys.exit(f'sheet {s} has no station 605; nothing written')
            d = dt.datetime.strptime(r['DATE'], '%m/%d/%Y').date()
            if d.month not in MONTHS or winter(d) in PANDEMIC: continue
            way, lanes[d] = r['LANE'][0], lanes[d] + 1
            v = [int((r[f'H{h:02}00'] or '0').replace(',', '')) for h in range(24)]
            old = day.setdefault(d, {INTO: [0] * 24, OUT: [0] * 24}); old[way] = [a + b for a, b in zip(old[way], v)]
    # five lanes, and no dead hours in the daytime
    day = {d: v for d, v in day.items() if lanes[d] == 5 and all(v[w][h] for w in v for h in range(6, 22))}
    for y in sorted({winter(d) for d in day}):
        mine = [d for d in day if winter(d) == y]
        share = sum(sum(day[d][INTO]) for d in mine) / sum(sum(day[d][INTO]) + sum(day[d][OUT]) for d in mine)
        # everyone who drives in drives out, so a lopsided winter has its lanes labeled the wrong way
        if len(mine) < 60 or not .46 < share < .54:
            print(f'left out {name(y)}: {len(mine)} days, {share:.0%} of cars going in')
            for d in mine: del day[d]
    return day


def snowfall(a, b):
    """{day: (inches deeper, inches more water)}; the station is read at midnight as each day starts"""
    rows = csv.reader(l for l in get(SNOW.format(a, b + DAY)).splitlines() if l and not l.startswith('#'))
    next(rows)
    r = {dt.date.fromisoformat(x[0]): (float(x[1]), float(x[2])) for x in rows if x[1] and x[2]}
    return {d: (r[d + DAY][0] - v[0], r[d + DAY][1] - v[1]) for d, v in r.items() if d + DAY in r}


def storms(day, snow):
    """Big snow days, each against the middle dry day on the same weekday of the same winter"""
    dry = collections.defaultdict(list)
    for d in day:
        if d in snow and snow[d][0] <= 0 and snow[d][1] <= .05: dry[winter(d), d.weekday()].append(d)
    big = [d for d in day if d in snow and snow[d][0] >= BIG and snow[d][1] >= WATER and len(dry[winter(d), d.weekday()]) >= 3]
    usual = {d: {w: mid([day[x][w] for x in dry[winter(d), d.weekday()]]) for w in (INTO, OUT)} for d in big}
    total = lambda v: sum(v[INTO]) + sum(v[OUT])
    return dict(days=len(big), less=round(1 - statistics.median(total(day[d]) / total(usual[d]) for d in big), 3),
                fewer=sum(total(day[d]) < total(usual[d]) for d in big),
                snow={w: [round(v) for v in mean([day[d][w] for d in big])] for w in (INTO, OUT)},
                dry={w: [round(v) for v in mean([usual[d][w] for d in big])] for w in (INTO, OUT)})


def grid(week, title, note):
    head = ''.join(f'<th scope="col"><abbr title="{d}">{d[:3]}</abbr></th>' for d in DAYS)
    body = ''.join(f'<tr><th scope="row">{clock(h)}</th>' + ''.join(f'<td class="c{band(week[w][h])}">{near(week[w][h]):,}</td>' for w in range(7)) + '</tr>' for h in HOURS)
    return f'<div class="way"><h3>{title}</h3><p>{note}</p><table class="heat"><thead><tr><th scope="col"><span class="vh">Hour starting</span></th>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def peak(week, days):
    """(first hour, cars) of the busiest hour on the middle one of these days"""
    v = mid([week[w] for w in days]); h = max(HOURS, key=lambda h: v[h]); return h, v[h]


def curves(s):
    """Two small charts: cars an hour on big snow days and on the dry days they're compared with"""
    W, H, L, B = 520, 250, 56, 28; top = 2000
    x = lambda h: L + (h - HOURS[0]) / (len(HOURS) - 1) * (W - L - 10)
    y = lambda v: H - B - v / top * (H - B - 14)
    out = ''
    for way, title in ((INTO, 'Into town'), (OUT, 'Out of town')):
        line = lambda v: 'M' + 'L'.join(f'{x(h):.1f} {y(v[h]):.1f}' for h in HOURS)
        g = ''.join(f'<path class="gl" d="M{L} {y(v):.1f}H{W - 10}"/><text x="{L - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{v:,}</text>' for v in (0, 1000, 2000))
        g += ''.join(f'<text x="{x(h):.1f}" y="{H - 6}" text-anchor="middle">{clock(h)}</text>' for h in (6, 9, 12, 15, 18, 21))
        out += (f'<figure><figcaption>{title}</figcaption><svg viewBox="0 0 {W} {H}" role="img" aria-label="{title}: cars an hour from 5 am to 10 pm. The snow day line sits just under the dry day line and peaks at the same time.">{g}'
                f'<path class="dry" d="{line(s["dry"][way])}"/><path class="snow" d="{line(s["snow"][way])}"/></svg></figure>')
    return out


def main():
    day = counts(); years = sorted({winter(d) for d in day})
    if len(years) < 8: sys.exit(f'only {len(years)} usable winters; nothing written')
    week = {w: [[round(v) for v in mid([day[d][w] for d in day if d.weekday() == k])] for k in range(7)] for w in (INTO, OUT)}
    s = storms(day, snowfall(min(day), max(day)))
    (a, am), (b, pm), (c, sat) = peak(week[INTO], range(5)), peak(week[OUT], range(7)), peak(week[INTO], [5])
    all_in = mid(week[INTO]); all_out = mid(week[OUT])
    noon = statistics.mean(all_in[h] for h in range(11, 17))
    late = next(h for h in range(15, 24) if all(all_in[k] < 1000 for k in range(h, 24)))
    early = max(h for h in range(5, 13) if all(all_out[k] < 1000 for k in range(5, h)))      # outbound stays under 1,000 until this hour
    tile = lambda h, n, v, t: f'<li><h2>{h}</h2><small>{n}</small><b>{v}</b><span>{t}</span></li>'
    hour = lambda h: f'{clock(h)[:-3]}–{clock(h + 1)}'
    d = dict(winters=[name(y) for y in years], days=len(day), hours=[HOURS[0], HOURS[-1]], steps=STEPS, into=week[INTO], out=week[OUT],
             storms=dict(days=s['days'], less=s['less'], fewer=s['fewer'], snow=dict(into=s['snow'][INTO], out=s['snow'][OUT]), dry=dict(into=s['dry'][INTO], out=s['dry'][OUT])))
    blocks = dict(
        answer=(f'<p class="lede"><strong>Drive in after {clock(late)}, and out before {clock(early)}.</strong> In ski season, traffic into Park City peaks at {clock(a)} and traffic out peaks at {clock(b)}. '
                f'The middle of the day is steady, with no quiet gap to aim for.</p>\n<ul class="tiles">'
                + tile('Busiest into town', 'weekdays', hour(a), f'{near(am):,} cars an hour')
                + tile('Busiest into town', 'Saturdays', hour(c), f'{near(sat):,} cars an hour')
                + tile('Busiest out of town', 'every day', hour(b), f'{near(pm):,} cars an hour')
                + tile('Big snow days', f'{BIG}″ or more', f'−{100 * s["less"]:.0f}%', 'fewer cars, at the same hours') + '</ul>'),
        hours=('<div class="ways">' + grid(week[INTO], 'Into town', f'From 11 am to 5 pm it holds near {near(noon):,} an hour, about {100 * noon / am:.0f}% of the weekday peak.')
               + grid(week[OUT], 'Out of town', 'It builds all day, then drops after 6 pm. Weekends peak at the same time as weekdays.') + '</div>'),
        snow=(f'<p class="sub">We compared {s["days"]} days when at least {BIG}″ of snow piled up at Parleys Summit with dry days on the same weekday that winter. The snow days had fewer cars {s["fewer"]} times out of {s["days"]}. Rush hour didn’t move.</p>\n'
              f'<ul class="key"><li><i class="k-snow"></i>Big snow day</li><li><i class="k-dry"></i>Dry day</li></ul>\n<div class="ways">{curves(s)}</div>'))
    path = os.path.join(ROOT, 'index.html')
    with open(path, encoding='utf-8') as f: page = f.read()
    for k, body in blocks.items():
        x, y = mark(k)
        if page.count(x) != 1 or page.count(y) != 1: sys.exit(f'park-city-traffic/index.html has lost its {k} comments; nothing written')
        page = page[:page.index(x)] + x + '\n' + body + '\n' + page[page.index(y):]
    save(os.path.join(ROOT, 'data.json'), json.dumps(d, ensure_ascii=False, separators=(',', ':')))
    save(path, page)
    print('traffic:', len(day), 'days in', d['winters'], '| after', late, 'before', early, '| storms', s['days'], s['less'], s['fewer'])


if __name__ == '__main__':
    main()
