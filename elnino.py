"""Build el-nino/: every winter's snowpack at Thaynes Canyon against NOAA's El Nino index.

Writes el-nino/data.json (the charts) and the text and table between the "facts" comments in el-nino/index.html.
Past winters are kept from the last run and only this winter is downloaded, until a new winter starts
(or with --all):  python elnino.py [--all]

Sources: USDA NRCS SNOTEL station 814, and NOAA CPC's Relative Oceanic Nino Index (RONI), its official index since 2026.
"""
import csv, datetime as dt, html, json, os, statistics, sys, time, urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'el-nino')
START, END = '<!-- facts:start (written by elnino.py, do not edit) -->', '<!-- facts:end -->'
SNOTEL = ('https://wcc.sc.egov.usda.gov/reportGenerator/view_csv/customSingleStationReport/daily/start_of_period/'
          '814:UT:SNTL%7Cid=%22%22%7Cname/{},{}/WTEQ::value')
RONI = 'https://www.cpc.ncep.noaa.gov/data/indices/RONI.ascii.txt'
FIRST, LAST_DAY = 1989, 288      # first full winter; the curves run from Oct 1 to mid-July
SEASONS = {'DJF': 'Dec–Feb', 'JFM': 'Jan–Mar', 'FMA': 'Feb–Apr', 'MAM': 'Mar–May', 'AMJ': 'Apr–Jun', 'MJJ': 'May–Jul',
           'JJA': 'Jun–Aug', 'JAS': 'Jul–Sep', 'ASO': 'Aug–Oct', 'SON': 'Sep–Nov', 'OND': 'Oct–Dec', 'NDJ': 'Nov–Jan'}


def get(url):
    for n in range(2):      # give up quickly: a slow site must not use up the refresh's 20 minutes
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'snow-page'}), timeout=20) as r:
                return r.read().decode('utf-8')
        except OSError:
            if n == 1: raise
            time.sleep(5)


def winter(d): return d.year + (d.month >= 10)          # the winter of 1997-98 is 1998
def name(y): return f'{y - 1}–{y % 100:02d}'
def nice(d): return f'{d:%b} {d.day}'
def kind(v): return 'nino' if v >= .5 else 'nina' if v <= -.5 else 'neutral'


def water(a, b):
    rows = csv.reader(l for l in get(SNOTEL.format(a, b)).splitlines() if l and not l.startswith('#'))
    next(rows)
    return {dt.date.fromisoformat(r[0]): float(r[1]) for r in rows if r[1]}


def index():
    rows = [l.split() for l in get(RONI).splitlines()[1:] if l.strip()]
    rows = [(s, int(y), float(v)) for s, y, v in rows if float(v) > -90]
    return {y: v for s, y, v in rows if s == 'DJF'}, rows[-1]


def main():
    path = os.path.join(ROOT, 'data.json')
    today = dt.datetime.now(ZoneInfo('America/Denver')).date()
    this = winter(today)
    old = json.load(open(path, encoding='utf-8')) if os.path.exists(path) and '--all' not in sys.argv else {}
    full = old.get('this') != this
    djf, last = index()
    w = water(f'{FIRST - 1}-10-01' if full else f'{this - 1}-10-01', today)
    if full:
        by = {}
        for d, v in w.items(): by.setdefault(winter(d), {})[d] = v
        past = []
        for y in range(FIRST, this):
            s = by.get(y, {})
            if len(s) < 350 or y not in djf: sys.exit(f'winter {name(y)} is incomplete; nothing written')
            peak = max(s.values()); on = min(d for d in s if s[d] == peak)
            o = dt.date(y - 1, 10, 1)
            past.append(dict(y=y, name=name(y), peak=peak, on=nice(on),
                             curve=[s.get(o + dt.timedelta(k)) for k in range(LAST_DAY + 1)]))
    else:
        past = old['winters']
    for p in past:                          # NOAA revises the index, so refresh it every time
        p['index'] = djf[p['y']]; p['kind'] = kind(p['index'])
    o = dt.date(this - 1, 10, 1)
    days = sorted(d for d in w if winter(d) == this)
    if not days: sys.exit('no readings yet this winter; nothing written')
    n = (days[-1] - o).days
    now = dict(name=name(this), on=nice(days[-1]), day=n, water=w[days[-1]], index=last[2], season=SEASONS[last[0]],
               curve=[w.get(o + dt.timedelta(k)) for k in range(min(n, LAST_DAY) + 1)])
    at = lambda p: p['curve'][min(n, LAST_DAY)]
    now['beats'] = sum(1 for p in past if (at(p) or 0) < now['water'])
    med = round(statistics.median(p['peak'] for p in past), 1)
    block = facts(past, now, med)
    page_path = os.path.join(ROOT, 'index.html')
    page = open(page_path, encoding='utf-8').read()
    if page.count(START) != 1 or page.count(END) != 1: sys.exit('el-nino/index.html has lost its facts comments; nothing written')
    save(path, json.dumps(dict(this=this, median=med, now=now, winters=past), ensure_ascii=False, separators=(',', ':')))
    save(page_path, page[:page.index(START)] + START + '\n' + block + '\n' + page[page.index(END):])
    print('el-nino:', len(past), 'winters, this winter', now['water'], 'on', now['on'])


def save(path, body):
    with open(path + '.tmp', 'w', encoding='utf-8') as f: f.write(body)
    os.replace(path + '.tmp', path)


def facts(past, now, med):
    label = {'nino': 'El Niño', 'nina': 'La Niña', 'neutral': 'Neither'}
    g = {k: [p for p in past if p['kind'] == k] for k in label}
    up = lambda k: sum(p['peak'] > med for p in g[k])
    rows = ''.join(f'<tr><th scope="row">{p["name"]}</th><td>{label[p["kind"]]}</td><td>{p["index"]:+.1f}</td><td>{p["peak"]:.1f}″</td><td>{p["on"]}</td></tr>'
                   for p in reversed(past)).replace('-', '−')
    tally = ''.join(f'<li class="{k}"><b>{up(k)} of {len(g[k])}</b><span>{t} winters beat the typical snowpack</span></li>'
                    for k, t in (('nino', 'El Niño'), ('nina', 'La Niña'), ('neutral', 'in-between')))
    strong = [p for p in past if p['index'] >= 1.5]
    su = sum(p['peak'] > med for p in strong)
    words = ['none', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine']
    say = lambda k: words[k] if k < len(words) else str(k)
    return f'''<ul class="tally">{tally}</ul>
<p class="note" id="strong">Strong El Niños are rare. Since {past[0]["name"]} there have been {say(len(strong))} ({html.escape(", ".join(p["name"] for p in strong))}), and {say(su)} beat the typical peak of {med}″ of water.</p>
<p class="note" id="season">This winter’s El Niño measured {now["index"]:.2f} on NOAA’s index for {now["season"]}. On {now["on"]} the snowpack held {now["water"]}″ of water, more than {now["beats"]} of the past {len(past)} winters on that date.</p>
<details class="all"><summary>See every winter as a table</summary><div class="scroll"><table><thead><tr><th scope="col">Winter</th><th scope="col">Pattern</th><th scope="col">Index</th><th scope="col">Peak water</th><th scope="col">Peak date</th></tr></thead><tbody>{rows}</tbody></table></div></details>'''


if __name__ == '__main__':
    main()
