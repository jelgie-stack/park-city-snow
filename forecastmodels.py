"""Build snow-forecast-models/: what each forecast model says for the next 10 days, and how far off each has been this season.

Run after build.py:  python forecastmodels.py
It reads data.json and writes the parts between comments in snow-forecast-models/index.html. It downloads nothing. The
season's scores come from model_accuracy() in build.py. The home page links here from Behind the forecast.
"""
import datetime as dt, html, json, os, sys
from elnino import save
from prerender import inches

ROOT = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(ROOT, 'snow-forecast-models', 'index.html')
SHORT = {'GFS ensemble': 'GFS', 'Canada GEM': 'Canada'}
PLACES = {'summit': 'the summit', 'town': 'town'}
NUMBERS = ['no', 'one', 'two', 'three', 'four', 'five', 'six']
esc = html.escape
bare = lambda v: '–' if v is None else inches(v).replace('″', '')
word = lambda n: NUMBERS[n] if n < len(NUMBERS) else str(n)
date = lambda d: d['label'].replace(' ', '\u00a0')   # Sat Jan 2, kept on one line


# ---------- the next 10 days ----------
def biggest(f, m):
    """The day a model has the most snow, or None if it has next to none"""
    v = [d['by_model'].get(m) or 0 for d in f['days']]
    return v.index(max(v)) if max(v) >= .05 else None


def summary(f):
    """When the models expect the most snow, and how far apart their totals are"""
    t, days = f['total']['by_model'], f['days']
    lo, hi = min(t.values()), max(t.values())
    if hi < .5: return f'None of the {word(len(t))} models expects more than a trace of snow.'
    peaks = [p for p in (biggest(f, m) for m in t) if p is not None]
    top = max(peaks, key=peaks.count); n = peaks.count(top)
    if n == len(t) > 1: when = f'All {word(n)} models put the biggest day on {date(days[top])}.'
    elif n > len(t) / 2: when = f'{word(n).capitalize()} of the {word(len(t))} models put the biggest day on {date(days[top])}.'
    elif max(peaks) - min(peaks) <= 1: when = 'The models put the biggest day within a day of each other.'
    else: when = 'The models disagree on the biggest day.'
    a, b = inches(lo), inches(hi)
    return when + (f' Their 10-day totals are all about {a}.' if a == b else f' Their 10-day totals run from {a} to {b}.')


def chart(f, runs):
    days = f['days']; top = max([d['by_model'].get(m) or 0 for d in days for m in f['total']['by_model']] + [1])
    out = ''
    for m, total in f['total']['by_model'].items():
        big = biggest(f, m)
        bars = ''.join(f'<span{" class=big" if i == big else ""}><b>{bare(v)}</b><i style="height:calc((100% - 20px)*{(v or 0) / top:.3f})"></i></span>'
                       for i, v in enumerate(d['by_model'].get(m) for d in days))
        names = ''.join(f'<span>{esc(d["dow"])} <br>{d["dom"]}</span>' for d in days)
        out += (f'<li><h3>{esc(m)}{f" <small>{runs[m]} forecasts</small>" if runs.get(m) else ""}</h3><p><b>{inches(total)}</b> <small>in {len(days)} days</small></p>'
                f'<div aria-hidden="true"><div class="bars">{bars}</div><div class="dd">{names}</div></div></li>')
    return f'<ol class="models">{out}</ol>'


def numbers(f):
    ms = list(f['total']['by_model'])
    head = ''.join(f'<th scope="col">{esc(m)}</th>' for m in ms)
    rows = ''.join(f'<tr><th scope="row">{esc(d["label"])}</th>' + ''.join(f'<td>{inches(d["by_model"].get(m))}</td>' for m in ms) + f'<td>{inches(d["p50"])}</td></tr>' for d in f['days'])
    rows += f'<tr><th scope="row">{len(f["days"])} days</th>' + ''.join(f'<td>{inches(f["total"]["by_model"][m])}</td>' for m in ms) + f'<td>{inches(f["total"]["p50"])}</td></tr>'
    return ('<details class="all"><summary>See the numbers as a table</summary><div class="scroll" tabindex="0" role="region" aria-label="Each model’s snow by day"><table class="num"><thead><tr>'
            f'<th scope="col">Snow</th>{head}<th scope="col">Our forecast</th></tr></thead><tbody>{rows}</tbody></table></div></details>')


def ten_days(d):
    runs = (d.get('method') or {}).get('members') or {}
    return '\n'.join(f'<div id="{k}"{"" if k == "summit" else " hidden"}>\n<h3 class="place">{"Summit, 9,715 ft" if k == "summit" else "Town, 7,000 ft"}</h3>\n'
                     f'<p class="sub">{summary(d["forecast"][k])}</p>\n{chart(d["forecast"][k], runs)}\n{numbers(d["forecast"][k])}\n</div>' for k in PLACES)


# ---------- this season's scores ----------
def verdict(a):
    if not a: return 'There aren’t enough forecasts to score yet this season.'
    return f'{a["leader"]} has been the closest so far this season.' if a.get('leader') else 'It’s too close to call so far this season.'


def half(v): return int(abs(v) + .5) * (1 if v > 0 else -1)   # whole inches, halves away from zero


def scores(a):
    if not a: return '<h2>Which model has been closest?</h2>\n<p class="sub">Scores start once there are two weeks of forecasts to check.</p>'
    out = (f'<h2>{esc(a["leader"]) + " has been closest so far" if a.get("leader") else "No clear winner so far this season"}</h2>\n'
           f'<p class="sub">How far off each model was per day on average, over {a["days"]} days, from forecasts made 1–3 days ahead.</p>\n<ul class="avg">'
           + ''.join(f'<li><h3>{esc(m)}</h3><b>{v:.1f}″</b><i style="width:{v / max(a["avg"] + [.1]) * 100:.0f}%"></i></li>' for m, v in zip(a['models'], a['avg'])) + '</ul>')
    if not a.get('storms'): return out
    body = ''
    for s in a['storms']:
        off = [half(v) for v in s['off']]; near = min(map(abs, off)); day = dt.date.fromisoformat(s['iso']); row = ''
        for v in off:
            n = abs(v); kind = ('hi' if v > 0 else 'lo') + str(1 if n <= 2 else 2 if n <= 4 else 3) if n else 'eq'
            row += f'<td class="{kind}{" best" if n == near else ""}">{("+" if v > 0 else "−") + str(n) if n else 0}{"<span class=vh> closest</span>" if n == near else ""}</td>'
        body += f'<tr><th scope="row">{day:%b} {day.day}</th><td>~{half(s["fell"])}″</td>{row}</tr>'
    some = f'The latest {len(a["storms"])} of {a["big"]} big snow days. ' if a['big'] > len(a['storms']) else ''
    return (out + f'\n<h3 class="t">Big snow days</h3>\n<p class="sub">{some}Each number is how many inches a model’s forecast was over or under what fell.</p>\n'
            '<ul class="key" aria-hidden="true"><li><i class="hi3"></i>Forecast too much</li><li><i class="lo3"></i>Too little</li><li><i class="best"></i>Closest that day</li></ul>\n'
            '<table class="sc"><caption class="vh">Inches each model was off on big snow days, from forecasts made 1 to 3 days ahead</caption><thead><tr><th scope="col">Day</th><th scope="col">Fell</th>'
            + ''.join(f'<th scope="col">{esc(SHORT.get(m, m))}</th>' for m in a['models']) + f'</tr></thead><tbody>{body}</tbody></table>')


def lede(d):
    f, a = d['forecast']['summit'], d.get('accuracy'); t = f['total']['by_model'].values()
    lo, hi = inches(min(t)), inches(max(t))
    spread = 'no model expects more than a trace' if max(t) < .5 else f'all {word(len(t))} models call for about {lo}' if lo == hi else f'the {word(len(t))} models run from {lo} to {hi}'
    miss = ''
    if a: x, y = f'{min(a["avg"]):.1f}″', f'{max(a["avg"]):.1f}″'; miss = f' Each has missed by about {x if x == y else x + " to " + y} a day.'
    return f'<p class="lede">{esc(verdict(a))}{miss} For the next {len(f["days"])} days at Park City’s summit, {spread} of snow.</p>'


def mark(k): return f'<!-- {k}:start (written by forecastmodels.py, do not edit) -->', f'<!-- {k}:end -->'


def main():
    with open(os.path.join(ROOT, 'data.json'), encoding='utf-8') as f: d = json.load(f)
    blocks = dict(now=lede(d), days=ten_days(d), scores=scores(d.get('accuracy')), updated=f'<p>Updated {esc(d["updated_label"])}.</p>')
    with open(PAGE, encoding='utf-8') as f: page = f.read()
    for k, body in blocks.items():           # build everything first, so an error leaves the file as it was
        a, b = mark(k)
        if page.count(a) != 1 or page.count(b) != 1: sys.exit(f'snow-forecast-models/index.html has lost its {k} comments; nothing written')
        page = page[:page.index(a)] + a + '\n' + body + '\n' + page[page.index(b):]
    save(PAGE, page)
    print('snow-forecast-models:', verdict(d.get('accuracy')))


if __name__ == '__main__':
    main()
