"""Decide whether the latest forecast deserves a social post, and write it. Nothing here publishes anything.

decide() looks at one data.json and the log of past posts and returns a post, or (None, reason) to stay quiet.
The jokes come from lines.json; every number is filled in from data.json with the site's own rounding.
"""
import datetime as dt, hashlib, json, os
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
MT = ZoneInfo('America/Denver')
DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

# the posting rules, all in one place
MAX_AGE_H = 3          # never post from a forecast older than this
DAYTIME = (7, 21)      # Mountain hours for everything except a powder morning
POWDER_IN, POWDER_BEFORE_H = 6, 12
STORM_IN, STORM_P6, STORM_LEAD = 6, 60, 3
CHANGE_IN, CHANGE_PCT, CHANGE_GAP_D = 6, 25, 4
DRY_DAYS, DRY_P3, DRY_GAP_D = 5, 10, 7   # days in a row with under a 10% chance of 3″
DRY_AFTER_SNOW_D = 3   # no "nothing is happening" jokes while people are still enjoying the last storm


def inches(v):   # the page's own rounding
    if v < 0.05: return '0″'
    if v < 0.95: return f'{v:.1f}″'
    if v < 10: return f'{int(v * 2 + 0.5) / 2:g}″'
    return f'{int(v + 0.5)}″'


def span(lo, hi): return f'{inches(lo)[:-1]}–{inches(hi)}'
def date(iso): return dt.date.fromisoformat(iso)
def weekday(iso): return DAYS[date(iso).weekday()]
def short(iso): return f'{date(iso):%b} {date(iso).day}'


def load_lines():
    with open(os.path.join(HERE, 'lines.json'), encoding='utf-8') as f: return json.load(f)


def timing(f, iso):
    """When most of the snow falls, if one part of the day clearly has it. Only the biggest day has 3-hour detail."""
    storm = f.get('storm') or {}
    if storm.get('day') != iso: return None, None
    d, parts = date(iso), {}
    for b in storm.get('blocks') or []:
        t = dt.datetime.fromisoformat(b['start'])
        night = t.hour >= 18 or t.hour < 6
        on = t.date() - dt.timedelta(days=1) if t.hour < 6 else t.date()
        k = (on, 'night' if night else 'morning' if t.hour < 12 else 'afternoon')
        parts[k] = parts.get(k, 0) + (b.get('mean') or 0)
    total = sum(parts.values())
    if not total: return None, None
    k = max(parts, key=parts.get)
    if parts[k] < 0.5 * total: return None, None
    return f'{DAYS[k[0].weekday()]} {k[1]}', k[1]


def find_powder(d, now, log, said):
    s = d.get('season') or {}; t = s.get('today') or {}; series = s.get('series') or {}
    if now.hour >= POWDER_BEFORE_H or 'season' in (d.get('stale') or {}): return None
    if t.get('date') != str(now.date()) or t.get('depth') is None: return None
    i = (now.date() - date(series['start'])).days
    col = lambda k: ((series.get(k) or {}).get('this') or [])
    depth, water = col('depth'), col('swe')
    if i < 1 or len(depth) < i or len(water) <= i or depth[i - 1] is None or None in (water[i - 1], water[i]): return None
    before, gain = depth[i - 1], t['depth'] - depth[i - 1]
    # the water has to rise too, so a stuck or jumpy depth sensor can't announce a powder day
    if gain < POWDER_IN or water[i] - water[i - 1] < 0.2: return None
    fell = str(now.date() - dt.timedelta(days=1)); today = weekday(t['date'])
    f = dict(gain=f'{gain:g}″', depth=f'{t["depth"]:g}″', before=f'{before:g}″', today=today, big=gain >= 12,
             weekend=today in DAYS[5:], weekday=today in DAYS[:5])
    if said is not None:
        off = gain - said
        f.update(said=inches(said), off=inches(abs(off)), beat=off >= 3, short=off <= -3, close=abs(off) <= 1.5)
    bars = [dict(v=v, text=f'{v:g}', label=str((date(series['start']) + dt.timedelta(days=k)).day), on=k == i)
            for k, v in enumerate(depth[:i] + [t['depth']]) if k > i - 14 and v is not None]
    return dict(kind='powder', bank='powder', event=fell, facts=f,
                fact=f'Snow station at {s["elev_ft"]:,} ft: {before:g}″ on the ground yesterday, {t["depth"]:g}″ today.',
                stats=[dict(big='+' + f['gain'], label='since yesterday', sub=f'at {s["elev_ft"]:,} ft', blue=True),
                       dict(big=f['depth'], label='on the ground', sub=f'was {f["before"]}')],
                chart=dict(title='Snow on the ground each day, inches', bars=bars))


def days_chart(f, mark):
    return dict(title='Snow each day at the summit, inches', key=True,
                bars=[dict(v=x['p50'], hi=x['p90'], text=inches(x['p50'])[:-1], label=x['dow'], sub=str(x['dom']), on=x['iso'] in mark) for x in f['days']])


def find_storm(d, now, log):
    f = d['forecast']['summit']
    near = [x for x in f['days'][:STORM_LEAD] if date(x['iso']) > now.date() and (x['p50'] >= STORM_IN or x['p']['6'] >= STORM_P6)]
    told = [date(p['event']) for p in log if p['kind'] == 'storm']
    near = [x for x in near if not any(abs((date(x['iso']) - t).days) <= 1 for t in told)]
    if not near: return None
    x = max(near, key=lambda x: x['p50']); day = weekday(x['iso']); when, part = timing(f, x['iso'])
    m = sorted(x['by_model'].items(), key=lambda kv: kv[1])
    facts = dict(day=day, amt=inches(x['p50']), lo=inches(x['p10']), hi=inches(x['p90']), p6=x['p']['6'],
                 sure=x['p']['1'] == 100, wide=x['p90'] - x['p10'] >= 8, big=x['p50'] >= 10,
                 weekend=day in DAYS[5:], weekday=day in DAYS[:5],
                 timing=when, timing_night=part == 'night', timing_day=bool(part) and part != 'night',
                 mlo_name=m[0][0], mlo=inches(m[0][1]), mhi_name=m[-1][0], mhi=inches(m[-1][1]), split=m[-1][1] - m[0][1] >= 3)
    t = f['total']
    return dict(kind='storm', bank='storm', event=x['iso'], facts=facts,
                fact=f'Summit, {day} {short(x["iso"])}: about {facts["amt"]} (likely {span(x["p10"], x["p90"])}).',
                stats=[dict(big=facts['amt'], label=f'{day} at the summit', sub=f'likely {span(x["p10"], x["p90"])}', blue=True),
                       dict(big=f'{t["p50"]}″', label='next 10 days', sub=f'likely {t["p10"]}–{t["p90"]}″')],
                chart=days_chart(f, [x['iso']]))


def find_change(d, now, log):
    f = d['forecast']['summit']; t = f.get('trend') or {}
    a, b = t.get('total_then'), t.get('total_now')
    if a is None or b is None or not 12 <= t.get('hours', 0) <= 36: return None
    if abs(b - a) < CHANGE_IN or abs(b - a) * 100 < CHANGE_PCT * a: return None
    if any(p['kind'] == 'change' and (now.date() - date(p['at'][:10])).days < CHANGE_GAP_D for p in log): return None
    then, cur, isos = int(a + .5), int(b + .5), sorted(t['days'])
    facts = dict(then=f'{then}″', now=f'{cur}″', diff=f'{abs(cur - then)}″', ndays=len(isos))
    rng = f'{short(isos[0])} to {short(isos[-1])}'
    return dict(kind='change', bank='up' if b > a else 'down', event=str(now.date()), facts=facts,
                fact=f'Summit total, {rng}: about {cur}″ now, {then}″ a day ago.',
                stats=[dict(big=f'{cur}″', label='today’s forecast', sub=rng, blue=True), dict(big=f'{then}″', label='yesterday’s', sub='same days')],
                chart=days_chart(f, []))


def snowed_lately(d, now):
    s = (d.get('season') or {}).get('series') or {}; depth = (s.get('depth') or {}).get('this') or []
    if 'start' not in s: return False
    i = (now.date() - date(s['start'])).days; v = [x for x in depth[max(0, i - DRY_AFTER_SNOW_D):i + 1] if x is not None]
    t = (d['season'].get('today') or {})
    if t.get('date') == str(now.date()) and t.get('depth') is not None: v.append(t['depth'])
    return any(b - a >= 3 for a, b in zip(v, v[1:]))


def find_dry(d, now, log):
    f = d['forecast']['summit']; days = f['days']; k = 0
    while k < len(days) and days[k]['p50'] < 0.5 and days[k]['p']['3'] < DRY_P3: k += 1
    if k < DRY_DAYS or snowed_lately(d, now): return None
    if any(p['kind'] == 'dry' and (now.date() - date(p['at'][:10])).days < DRY_GAP_D for p in log): return None
    run = days[:k]
    # a weekday name alone is only clear for the coming week
    name = lambda i: weekday(days[i]['iso']) + (f', {short(days[i]["iso"])}' if i >= 6 else '')
    nxt = next((i for i in range(k, len(days)) if days[i]['p50'] >= 1 and days[i]['p']['1'] >= 50), None)
    amts = [inches(x['p50'])[:-1] for x in run]; top = max(run, key=lambda x: x['p50'])
    facts = dict(days=k, first=name(0), through=name(k - 1), list=', '.join(amts), zeros=set(amts) == {'0'},
                 crumb=sum(a != '0' for a in amts) == 1, crumb_amt=inches(top['p50']), next=nxt is not None, no_next=nxt is None and k == len(days))
    stats = [dict(big=str(k), label='dry days', sub=f'through {run[-1]["dow"]} {short(run[-1]["iso"])}', blue=True)]
    if nxt is not None:
        x = days[nxt]; facts.update(next_day=name(nxt), next_amt=inches(x['p50']))
        stats.append(dict(big=facts['next_amt'], label=f'then {x["dow"]} {short(x["iso"])}', sub=f'likely {span(x["p10"], x["p90"])}'))
    else:
        t = f['total']; stats.append(dict(big=f'{t["p50"]}″', label='next 10 days', sub=f'likely {t["p10"]}–{t["p90"]}″'))
    p3 = max(x['p']['3'] for x in run)
    return dict(kind='dry', bank='dry', event=run[0]['iso'], facts=facts,
                fact=f'Chance of 3″ or more at the summit on any one day through {facts["through"]}: ' + ('under 1%.' if p3 == 0 else f'{p3}% at most.'),
                stats=stats, chart=days_chart(f, []))


def pick_line(bank, facts, event, log):
    """A line whose conditions hold: never-used ones first, then the one used longest ago. Same inputs, same pick."""
    used = {p['line']: i for i, p in enumerate(log)}
    ok = [l for l in bank if all(facts.get(w) for w in l.get('when', []))]
    return min(ok, key=lambda l: (used.get(l['id'], -1), hashlib.sha256((event + l['id']).encode()).hexdigest()), default=None)


def decide(d, now, log, said=None, lines=None):
    """Returns (post, reason). `said` is what we forecast for yesterday, before it fell."""
    now = now.astimezone(MT); made = dt.datetime.fromisoformat(d['updated'])
    age = (now - made).total_seconds() / 3600
    if age > MAX_AGE_H: return None, f'forecast is {age:.1f} hours old'
    if log and log[-1]['at'][:10] == str(now.date()): return None, 'already posted today'
    found = find_powder(d, now, log, said)
    if not found:
        if not DAYTIME[0] <= now.hour < DAYTIME[1]: return None, 'outside posting hours'
        found = find_storm(d, now, log) or find_change(d, now, log) or find_dry(d, now, log)
    if not found: return None, 'nothing worth a post'
    found['facts']['n'] = sum(d['method']['members'].values())
    line = pick_line((lines or load_lines())[found['bank']], found['facts'], found['event'], log)
    if not line: return None, 'no line fits'
    asof = d['updated_label'].replace(' MT', '')
    caption = f'{found["fact"]} As of {asof}.'
    found.update(at=now.isoformat(timespec='minutes'), line=line['id'], text=line['text'].format(**found['facts']), asof=asof,
                 captions=dict(instagram=caption + '\n\nThe full forecast is at parkcitypow.com', facebook=caption + '\n\nThe full forecast is at parkcitypow.com', x=caption))
    found['alt'] = f'{found["text"]} {found["fact"]} Chart: {found["chart"]["title"]}: ' + ', '.join(f'{b["label"]} {b["text"]}' for b in found['chart']['bars']) + '.'
    return found, 'post'


def log_entry(p): return {k: p[k] for k in ('at', 'kind', 'event', 'line')}
