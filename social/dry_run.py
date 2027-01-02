"""Phase 1 dry run: replay the posting rules over every saved forecast this season and write a page showing what would have gone out.

Publishes nothing. Run:  uv run --with pillow social/dry_run.py   then open social/preview/index.html
"""
import base64, datetime as dt, html, json, os, re, shutil, subprocess
import posts, render
from dry_run_example import EXAMPLE

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'preview'); esc = html.escape
NAMES = dict(storm='Storm coming', change='Forecast changed', powder='Powder morning', dry='Dry spell')
BANKS = dict(storm='Storm coming', down='Forecast went down', up='Forecast went up', powder='Powder morning', dry='Dry spell')


def history():
    git = lambda *a: subprocess.run(['git', *a], cwd=HERE, capture_output=True, text=True, check=True).stdout
    for h in git('log', '--reverse', '--format=%h', '--', ':/data.json').split():
        try: d = json.loads(git('show', f'{h}:data.json')); d['forecast']['summit']['days']
        except (ValueError, KeyError): continue
        yield d
    with open(os.path.join(HERE, '..', 'data.json'), encoding='utf-8') as f: yield json.load(f)


def replay(snaps):
    """Each forecast is judged as if it had just come out, knowing only what came before it."""
    last = snaps[-1]['season']['series']; full = last['depth']['this']; log, out, said = [], [], {}
    lines = posts.load_lines()
    for d in snaps:
        now = dt.datetime.fromisoformat(d['updated'])
        ser = d['season']['series']
        # data.json has held the daily depths only since Jan 1; the station's own record fills in the earlier days
        ser.setdefault('start', last['start'])
        if 'depth' not in ser: ser['depth'] = dict(this=full[:(now.date() - posts.date(ser['start'])).days])
        p, _ = posts.decide(d, now, log, said.get(str(now.date() - dt.timedelta(days=1))), lines)
        if p: log.append(posts.log_entry(p)); out.append(p)
        x = d['forecast']['summit']['days'][0]
        if x['iso'] > str(now.date()): said[x['iso']] = x['p50']   # the last word before that day began
    return out


CSS = '''
@font-face{font-family:Barlow;font-weight:400;src:url(../../fonts/barlow-400.woff2)}
@font-face{font-family:Barlow;font-weight:600;src:url(../../fonts/barlow-600.woff2)}
@font-face{font-family:"Barlow Condensed";font-weight:800;src:url(../../fonts/barlow-condensed-800.woff2)}
*{box-sizing:border-box}body{margin:0;background:#f8fafe;color:#0a0d12;font:17px/1.5 Barlow,sans-serif}
main{max-width:1180px;margin:auto;padding:28px 20px 120px}h1,h2,h3{font-family:"Barlow Condensed",sans-serif;font-weight:800;line-height:1.05;margin:0}
h1{font-size:46px}h2{font-size:34px;border-top:5px solid;padding-top:10px;margin:52px 0 16px}h3{font-size:24px;margin:26px 0 6px}p{margin:8px 0;max-width:68ch}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:36px 28px}.g img{width:100%;display:block;border:1px solid #d4d8de}
.k{font-weight:600;margin:0 0 8px}.m{color:#585e67}.c{white-space:pre-line}label{display:flex;gap:12px;padding:9px 0;border-bottom:1px solid #d4d8de;cursor:pointer;max-width:80ch}
input{width:20px;height:20px;margin:3px 0 0;flex:none;accent-color:#1f50f5}label:has(:checked) span{text-decoration:line-through;color:#585e67}
.bar{position:fixed;left:0;right:0;bottom:0;background:#0a0d12;color:#fff;padding:12px 20px;display:flex;gap:16px;align-items:center;justify-content:center;flex-wrap:wrap}
button{font:600 17px Barlow,sans-serif;background:#1f50f5;color:#fff;border:0;padding:10px 18px;cursor:pointer}'''
JS = '''
var KEY='pcp-cuts',boxes=[].slice.call(document.querySelectorAll('input')),saved=[];try{saved=JSON.parse(localStorage.getItem(KEY))||[]}catch(e){}
function cuts(){return boxes.filter(function(b){return b.checked}).map(function(b){return b.value})}
function show(){var c=cuts();document.getElementById('n').textContent=c.length?c.length+' marked to cut':'Tick the lines you want cut';try{localStorage.setItem(KEY,JSON.stringify(c))}catch(e){}}
boxes.forEach(function(b){b.checked=saved.indexOf(b.value)>=0;b.addEventListener('change',show)});show();
document.getElementById('copy').addEventListener('click',function(){var t='Cut these lines: '+(cuts().join(', ')||'none'),b=this;
function ok(){b.textContent='Copied';setTimeout(function(){b.textContent='Copy my cuts'},2000)}
navigator.clipboard?navigator.clipboard.writeText(t).then(ok,function(){prompt('Copy this:',t)}):prompt('Copy this:',t)});'''


def embed(path, kind):   # everything inside the one file, so it opens anywhere, including on a phone
    with open(os.path.join(OUT, path), 'rb') as f: return f'data:{kind};base64,' + base64.b64encode(f.read()).decode()


def page(done, n, first, last):
    cards = ''
    for i, p in enumerate(done):
        when = dt.datetime.fromisoformat(p['at']).astimezone(posts.MT)
        pic = embed(f'{i:02d}.jpg', 'image/jpeg')
        cards += (f'<article><p class="k">{NAMES[p["kind"]]}<br><span class="m">{when:%a %b} {when.day}, {when.hour % 12 or 12}:{when:%M %p} · line {p["line"]}</span></p>'
                  f'<img src="{pic}" alt="{esc(p["alt"])}" loading="lazy"><p class="c">{esc(p["captions"]["instagram"])}</p></article>')
    bank = ''
    for k, ls in posts.load_lines().items():
        bank += f'<h3>{BANKS[k]} ({len(ls)})</h3>' + ''.join(
            f'<label><input type="checkbox" value="{l["id"]}"><span>{esc(l["text"].format(**EXAMPLE[k]))}</span></label>' for l in ls)
    css = re.sub(r'url[(](.+?)[)]', lambda m: 'url(' + embed(m[1], 'font/woff2') + ')', CSS)
    total = sum(map(len, posts.load_lines().values()))
    return (f'<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Park City Pow: social dry run</title><style>{css}</style>'
            f'<main><h1>Social dry run</h1><p>What would have gone out between {first} and {last}: {len(done)} posts from {n} saved forecasts. Nothing was posted.</p>'
            f'<p class="m">The caption shown is for Instagram and Facebook. X gets the same without the last line.</p><h2>The posts</h2><div class="g">{cards}</div>'
            f'<h2>All {total} lines</h2><p>Tick anything that isn’t funny, then copy your cuts and paste them to Claude. The numbers here are examples.</p>{bank}</main>'
            f'<div class="bar"><span id="n"></span><button id="copy">Copy my cuts</button></div><script>{JS}</script></html>')


def main():
    snaps = list(history()); done = replay(snaps)
    shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
    for i, p in enumerate(done):
        render.render(p, os.path.join(OUT, f'{i:02d}.jpg')); print(p['at'], p['kind'], p['line'], '|', p['text'], '|', p['fact'])
    f = lambda d: posts.short(d['updated'][:10])
    with open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8') as out: out.write(page(done, len(snaps), f(snaps[0]), f(snaps[-1])))
    print(len(done), 'posts from', len(snaps), 'forecasts')


if __name__ == '__main__': main()
