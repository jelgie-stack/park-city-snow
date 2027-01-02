"""Build 30-day-forecast/: the next four weeks from the forecast model against what past winters got in the same weeks.

build.py calls typical(), verdict() and lead() for the weekly outlook in data.json, so the home page and this page agree.
Run on its own, after build.py, it writes 30-day-forecast/data.json (the chart) and the parts between comments in
30-day-forecast/index.html:  python nextweeks.py [--all]

It downloads nothing in a normal run. Past winters' daily precipitation is kept in history.json and fetched once, when a
winter has ended (or with --all). Source: USDA NRCS SNOTEL station 814, Thaynes Canyon.
"""
import csv, datetime as dt, html, json, os, statistics, sys
from zoneinfo import ZoneInfo
from elnino import get, name, save, winter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '30-day-forecast')
HISTORY = os.path.join(ROOT, 'history.json')
PRECIP = ('https://wcc.sc.egov.usda.gov/reportGenerator/view_csv/customSingleStationReport/daily/start_of_period/'
          '814:UT:SNTL%7Cid=%22%22%7Cname/{},{}/PREC::value')
FIRST, DAY = 1989, dt.timedelta(days=1)
NEAR = 7              # a typical week is the middle of every 7-day total starting within a week of the date, in every winter
SNOW = 12             # inches of snow per inch of water, as on the home page
TRUST = 2             # weeks with a verdict; past that the forecast has little skill
SEASONS = ['Jan–Mar', 'Feb–Apr', 'Mar–May', 'Apr–Jun', 'May–Jul', 'Jun–Aug', 'Jul–Sep', 'Aug–Oct', 'Sep–Nov', 'Oct–Dec', 'Nov–Jan', 'Dec–Feb']
LEANS = [(80, 'looks wetter than usual'), (65, 'leans wetter than usual'), (36, 'could go either way'), (21, 'leans drier than usual'), (0, 'looks drier than usual')]
esc = html.escape
_past = None


# ---------- what past winters got ----------
def past():
    """{winter: {date: that day's precipitation, inches}}"""
    global _past
    if _past is None:
        with open(HISTORY, encoding='utf-8') as f: d = json.load(f)
        _past = {int(y): {dt.date(int(y) - 1, 10, 1) + k * DAY: v / 10 for k, v in enumerate(days) if v is not None} for y, days in d.items()}
    return _past


def fetch_history(last):
    rows = csv.reader(l for l in get(PRECIP.format(f'{FIRST - 1}-10-01', f'{last}-10-01')).splitlines() if l and not l.startswith('#'))
    next(rows)
    total = {dt.date.fromisoformat(r[0]): float(r[1]) for r in rows if r[1]}
    out = {}
    for y in range(FIRST, last + 1):
        days, d = [], dt.date(y - 1, 10, 1)
        while d < dt.date(y, 10, 1):           # the gauge's running total starts again on Oct 1, so Sep 30 has no gain to read
            a, b = total.get(d), total.get(d + DAY)
            days.append(None if a is None or b is None or d + DAY == dt.date(y, 10, 1) else round((b - a) * 10)); d += DAY
        if sum(v is None for v in days) > 30: sys.exit(f'the gauge record for {name(y)} has gaps; history kept')
        out[y] = days
    save(HISTORY, json.dumps(out, separators=(',', ':')))


def same_week(y, start, shift=0):
    """What fell in the winter of y over the same seven days, or None"""
    year = y - (start.month >= 10)
    a = dt.date(year, start.month, 28 if (start.month, start.day) == (2, 29) else start.day) + shift * DAY
    got = [past().get(winter(d), {}).get(d) for d in (a + k * DAY for k in range(7))]
    return round(sum(v or 0 for v in got), 1) if sum(v is not None for v in got) >= 6 else None


def typical(start):
    v = [x for y in past() for s in range(-NEAR, NEAR + 1) if (x := same_week(y, start, s)) is not None]
    return round(statistics.median(v), 2) if v else None


# ---------- in words ----------
def verdict(week, p_above):
    if p_above is None: return None
    if week > TRUST: return 'is too early to call'
    s = next(s for least, s in LEANS if p_above >= least)
    return s if week == 1 else s.replace('looks', 'leans')      # a week out is the most a forecast can be sure about


def dates(w):
    a = dt.date.fromisoformat(w['start']); b = a + 6 * DAY
    return f'{a:%b} {a.day}–{"" if a.month == b.month else f"{b:%b} "}{b.day}'


def lead(weeks):
    """The next two weeks in one line"""
    w = [x for x in weeks if x['week'] <= TRUST and x.get('says')]
    if not w: return None
    a, b = w[0]['says'], w[-1]['says']
    if len(w) == 2 and a == b: return 'The next two weeks ' + a.replace('leans ', 'lean ')
    if len(w) == 2 and a.replace('looks', 'leans') == b: return f'{dates(w[0])} {a}, and {dates(w[1])} leans the same way'
    return ', then '.join(f'{dates(x)} {x["says"]}' for x in w)


def count(w):
    n, of = sum(v > w['typical'] for v in w['runs']), len(w['runs'])
    return f'{n} of {of}'


def inch(v): return f'{v:.1f}″'
def up(s): return s[0].upper() + s[1:]


def snowy(w): return 10 <= (m := dt.date.fromisoformat(w['start']).month) or m <= 4


def now_text(weeks, since):
    old = f'<p class="old">The forecast model couldn’t be reached, so these weeks are from {esc(since)}.</p>\n' if since else ''
    line = lead(weeks)
    if not line: return '<p class="lede">The four-week outlook isn’t available right now. Past winters are the best guide until it’s back.</p>'
    w = weeks[0]; lo, hi = w['p10'], w['p90']
    snow = f', or roughly {round(lo * SNOW)}″ to {round(hi * SNOW)}″ of snow' if snowy(w) else ''
    late = ' After that it’s too early to call.' if len(weeks) > TRUST else ''
    return f'{old}<p class="lede">{line}.{late} Most runs of the model put {dates(w)} between {inch(lo)} and {inch(hi)} of water{snow}.</p>'


def rows(weeks):
    out = ''
    for w in weeks:
        far = ' class="far"' if w['week'] > TRUST else ''
        out += (f'<li{far}><h3>Week {w["week"]} <small>{dates(w)}</small></h3>'
                f'<p><b>{up(w["says"].replace("is too", "too"))}</b> <span>{count(w)} model runs are above a typical {inch(w["typical"])}</span></p><div class="plot"></div></li>')
    return f'<ol class="weeks" id="weeks">{out}</ol>' if out else ''


def table(weeks):
    body = ''
    for w in weeks:
        old = sorted(v for v in w['past'] if v is not None)
        body += (f'<tr><th scope="row">{dates(w)}</th><td>{inch(w["p10"])}</td><td>{inch(w["p50"])}</td><td>{inch(w["p90"])}</td><td>{count(w)}</td>'
                 f'<td>{inch(w["typical"])}</td><td>{inch(old[0])}</td><td>{inch(old[-1])}</td></tr>')
    if not body: return ''
    return ('<details class="all"><summary>See the four weeks as a table</summary><div class="scroll" tabindex="0" role="region" aria-label="The four weeks in numbers"><table><thead><tr>'
            '<th scope="col">Inches of water</th><th scope="col">Model low</th><th scope="col">Model middle</th><th scope="col">Model high</th><th scope="col">Runs above typical</th>'
            f'<th scope="col">Typical week</th><th scope="col">Driest past</th><th scope="col">Wettest past</th></tr></thead><tbody>{body}</tbody></table></div></details>')


def period(o):
    """NOAA's "JFM 2027" as Jan–Mar 2027"""
    code, _, year = o['period'].partition(' ')
    i = 'JFMAMJJASONDJF'.find(code) if len(code) == 3 and code.isupper() else -1
    return o['period'] if i < 0 else f'{SEASONS[i]} {year}'


def tilt(x):
    if not x or x['cat'] == 'EC' or x['prob'] is None: return 'No lean'
    steps = [33, 40, 50, 60, 70, 80, 90, 100]
    lo = max((s for s in steps if s <= x['prob']), default=33); hi = next((s for s in steps if s > lo), 100)
    return f'<b>{esc(x["text"].replace(" than normal", ""))}</b> {lo}–{hi}%'


def noaa(cpc, since):
    if not cpc: return ''
    body = ''.join(f'<tr><th scope="row">{esc(period(o))}</th><td>{tilt(o["precip"])}</td><td>{tilt(o["temp"])}</td></tr>' for o in cpc)
    old = f' NOAA couldn’t be reached, so these are from {esc(since)}.' if since else ''
    return ('<section>\n<h2>What does NOAA say?</h2>\n<p class="sub">NOAA’s Climate Prediction Center gives the odds that a period lands in the wettest or warmest third of past years. '
            f'With no lean, each third has a 33% chance.{old}</p>\n<div class="scroll" tabindex="0" role="region" aria-label="NOAA’s outlooks"><table class="noaa"><thead><tr><th scope="col">Period</th>'
            f'<th scope="col">Rain and snow</th><th scope="col">Temperature</th></tr></thead><tbody>{body}</tbody></table></div>\n</section>')


def mark(k): return f'<!-- {k}:start (written by nextweeks.py, do not edit) -->', f'<!-- {k}:end -->'


def main():
    global _past
    last = winter(dt.datetime.now(ZoneInfo('America/Denver')).date()) - 1
    if '--all' in sys.argv or not os.path.exists(HISTORY) or max(past()) < last:
        try: fetch_history(last); _past = None
        except OSError as e:
            if not os.path.exists(HISTORY): raise
            print('history kept as it was:', e)
    with open(os.path.join(os.path.dirname(ROOT), 'data.json'), encoding='utf-8') as f: d = json.load(f)
    L, stale = d.get('longrange') or {}, d.get('stale') or {}
    weeks = [dict(w) for w in L.get('weeks') or [] if w.get('runs') and w.get('typical') is not None][:4]
    if L.get('weeks') and not weeks: sys.exit('data.json has the old weekly outlook; nothing written')
    for w in weeks: w['past'] = [same_week(y, dt.date.fromisoformat(w['start'])) for y in sorted(past())]
    blocks = dict(now=now_text(weeks, stale.get('weeks')), weeks=rows(weeks), table=table(weeks), noaa=noaa(L.get('cpc'), stale.get('cpc')),
                  updated=f'<p>Updated {esc(d["updated_label"])}.</p>')
    path = os.path.join(ROOT, 'index.html')
    with open(path, encoding='utf-8') as f: page = f.read()
    for k, body in blocks.items():           # build everything first, so an error leaves both files as they were
        a, b = mark(k)
        if page.count(a) != 1 or page.count(b) != 1: sys.exit(f'30-day-forecast/index.html has lost its {k} comments; nothing written')
        page = page[:page.index(a)] + a + '\n' + body + '\n' + page[page.index(b):]
    save(os.path.join(ROOT, 'data.json'), json.dumps(dict(winters=[name(y) for y in sorted(past())], snow=SNOW, trust=TRUST, weeks=weeks), ensure_ascii=False, separators=(',', ':')))
    save(path, page)
    print('30-day-forecast:', len(weeks), 'weeks;', lead(weeks))


if __name__ == '__main__':
    main()
