"""After a forecast refresh: put a post in Buffer as drafts, one per network, for a person to approve. Never publishes.

  python3 social/draft.py --dry-run     show what it would draft and draw the picture; needs no key
  python3 social/draft.py               make the drafts (needs BUFFER_API_KEY)

log.json remembers past posts. Each entry's status is draft (waiting), approved, or rejected (you deleted it in Buffer).
"""
import argparse, datetime as dt, json, os, subprocess, sys, tempfile
import buffer, posts

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
LOG = os.path.join(HERE, 'log.json')
WAIT = ('hours old', 'outside posting hours')   # these say nothing about whether a waiting draft is still right


def load_log():
    if not os.path.exists(LOG): return []
    with open(LOG, encoding='utf-8') as f: return json.load(f)


def save_log(log):
    with open(LOG + '.tmp', 'w', encoding='utf-8') as f: json.dump(log, f, ensure_ascii=False, indent=1); f.write('\n')
    os.replace(LOG + '.tmp', LOG)


def said_for(day):
    """What the last forecast made before `day` said for it, from the saved copies of data.json in git."""
    git = lambda *a: subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    for h in git('log', '-60', '--format=%h', '--', 'data.json').split():
        try: d = json.loads(git('show', f'{h}:data.json')); made = posts.date(d['updated'][:10]); x = d['forecast']['summit']['days'][0]
        except (ValueError, KeyError, IndexError, subprocess.CalledProcessError): continue
        if made < day: return x['p50'] if x['iso'] == str(day) else None


def review(d, now, log, said):
    """Look at the drafts that are still waiting. Returns what happened, or None if there is room for a new draft."""
    e = log[-1]; today = e['at'][:10] == str(now.date())
    live = {n: buffer.get(i) for n, i in e['posts'].items()}
    mine = [n for n, p in live.items() if p and p['status'] == 'draft' and p['text'] == e['text'][n]]   # untouched by a person
    edited = [n for n, p in live.items() if p and p['status'] == 'draft' and n not in mine]
    sent = [n for n, p in live.items() if p and p['status'] != 'draft']

    def clear():
        for n in mine: buffer.delete(e['posts'][n])
    if sent or edited or len(mine) < len(live):   # a person has dealt with it
        if not mine and not edited: e['status'] = 'approved' if sent else 'rejected'; return e['status'] if today else None
        if today: return 'you are working on it, so the rest is left alone'
        clear(); e['status'] = 'approved' if sent or edited else 'rejected'
        return None
    if today:
        if e['kind'] == 'powder': return 'the powder draft is waiting for you'   # a measurement: it stays true all day
        new, why = posts.decide(d, now, log[:-1], said)
        if not new and any(w in why for w in WAIT): return 'a draft is waiting for you'
        if new and (new['kind'], new['event'], new['fact']) == (e['kind'], e['event'], e['fact']): return 'the waiting draft is still right'
    clear(); log.pop()   # out of date, so it does not count as a post
    return None


def make(p, log, render):
    chans, notes = buffer.channels()
    for n in notes: print('::warning::' + n)
    if not chans: raise buffer.BufferError('no Park City Pow account is connected in Buffer')
    done, image = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        pic = os.path.join(tmp, 'park-city-pow.jpg'); render(p, pic)
        try:
            for n, c in chans.items():
                if c['org'] not in image: image[c['org']] = buffer.upload(pic, c['org'])
                done[n] = buffer.create_draft(n, c, p['captions'][n], image[c['org']], p['alt'])
        except Exception:   # all or nothing, so the next refresh can simply try again
            for x in done.values():
                try: buffer.delete(x['id'])
                except buffer.BufferError as e: print(f'::warning::a leftover draft is still in Buffer: {e}')
            raise
    log.append(posts.log_entry(p) | dict(fact=p['fact'], status='draft', posts={n: x['id'] for n, x in done.items()}, text={n: x['text'] for n, x in done.items()}))
    return ', '.join(done)


def run(d, now, log, said, render, save=save_log):
    now = now.astimezone(posts.MT)
    if log and log[-1].get('status') == 'draft':
        note = review(d, now, log, said); save(log)
        if note: return note
    p, why = posts.decide(d, now, log, said)
    if not p: return 'no draft: ' + why
    made = make(p, log, render); save(log)
    return f'drafted for {made}: {p["text"]}'


def main():
    a = argparse.ArgumentParser(); a.add_argument('--dry-run', action='store_true'); a.add_argument('--out', default=os.path.join(HERE, 'preview', 'draft.jpg'))
    a.add_argument('--fresh', type=int, metavar='MIN', help='do nothing unless the forecast is newer than this'); a = a.parse_args()
    with open(os.path.join(ROOT, 'data.json'), encoding='utf-8') as f: d = json.load(f)
    now = dt.datetime.now(posts.MT); age = (now - dt.datetime.fromisoformat(d['updated'])).total_seconds() / 60
    if a.fresh and age > a.fresh: return print(f'no new forecast ({age:.0f} minutes old)')
    import render
    said = said_for(now.date() - dt.timedelta(days=1)); log = load_log()
    if a.dry_run:
        p, why = posts.decide(d, now, log, said)
        if not p: return print('no draft: ' + why)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True); render.render(p, a.out)
        return print(f'{p["kind"]} {p["line"]}: {p["text"]}\n\n{p["captions"]["x"]}\n\npicture: {a.out}')
    if not os.environ.get('BUFFER_API_KEY', '').strip(): sys.exit('BUFFER_API_KEY is not set')
    try: print(run(d, now, log, said, render.render))
    except buffer.BufferError as e: sys.exit(f'::error::{e}')


if __name__ == '__main__': main()
