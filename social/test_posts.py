"""python3 -m unittest discover social"""
import datetime as dt, unittest
import dry_run_example as ex, posts

NEVER = r'avalanche|slide|death|dead|\bdie|kill|injur|hurt|rescue|patrol|\broads?\b|driv|canyon|clos(ed|ure)|crash|\blifts?\b|terrain|vail|deer valley|park city mountain|resort|victim|emergency'


def quiet():
    """A forecast with nothing going on, made Wed Jan 6 2027 at 8:15 AM."""
    day = lambda i: dt.date(2027, 1, 7) + dt.timedelta(days=i)
    days = [dict(iso=str(day(i)), dow=f'{day(i):%a}', dom=day(i).day, p={'1': 60, '3': 30, '6': 5, '12': 0}, p10=0.2, p50=1.5, p90=4.0, by_model={'A': 1.0, 'B': 2.0}) for i in range(10)]
    return dict(updated='2027-01-06T08:15-07:00', updated_label='Wed Jan 6, 8:15 AM MT', stale={}, method=dict(members=dict(A=100, B=54)),
                forecast=dict(summit=dict(days=days, total=dict(p10=8, p50=15, p90=25), storm=dict(day=str(day(0)), blocks=[]),
                                          trend=dict(hours=20, total_then=15.0, total_now=15.2, days={str(day(i)): {} for i in range(9)}))),
                season=dict(elev_ft=9260, today=dict(date='2027-01-06', depth=42),
                            series=dict(start='2027-01-01', depth=dict(this=[42, 42, 42, 42, 42]), swe=dict(this=[9.0, 9.0, 9.0, 9.0, 9.0, 9.0]))))


NOW = dt.datetime.fromisoformat('2027-01-06T08:20-07:00')
def storm(d, i=1, p50=8.0): d['forecast']['summit']['days'][i].update(p50=p50, p10=4.0, p90=14.0, p={'1': 100, '3': 95, '6': 70, '12': 15}); return d
def snowed(d, depth=52, water=10.0): d['season']['today']['depth'] = depth; d['season']['series']['swe']['this'][-1] = water; return d
def dry(d, n=5):
    for x in d['forecast']['summit']['days'][:n]: x.update(p50=0.0, p90=0.2, p={'1': 1, '3': 0, '6': 0, '12': 0})
    return d


class Rules(unittest.TestCase):
    def kind(self, d, now=NOW, log=(), **k): p, why = posts.decide(d, now, list(log), **k); return p['kind'] if p else why

    def test_quiet_day_stays_quiet(self): self.assertEqual(self.kind(quiet()), 'nothing worth a post')
    def test_each_trigger(self):
        self.assertEqual(self.kind(storm(quiet())), 'storm'); self.assertEqual(self.kind(snowed(quiet())), 'powder'); self.assertEqual(self.kind(dry(quiet())), 'dry')
        d = quiet(); d['forecast']['summit']['trend'].update(total_now=25.0); self.assertEqual(self.kind(d), 'change')
    def test_powder_outranks_all(self): self.assertEqual(self.kind(snowed(storm(quiet()))), 'powder')
    def test_old_forecast_never_posts(self): self.assertIn('hours old', self.kind(storm(quiet()), NOW + dt.timedelta(hours=4)))
    def test_stale_station_blocks_powder(self): d = snowed(quiet()); d['stale']['season'] = 'Tue'; self.assertNotEqual(self.kind(d), 'powder')
    def test_old_reading_blocks_powder(self): d = snowed(quiet()); d['season']['today']['date'] = '2027-01-05'; self.assertNotEqual(self.kind(d), 'powder')
    def test_depth_jump_without_water_is_a_sensor_fault(self): self.assertNotEqual(self.kind(snowed(quiet(), water=9.0)), 'powder')
    def test_one_post_a_day(self): self.assertEqual(self.kind(storm(quiet()), log=[dict(at='2027-01-06T04:15-07:00', kind='dry', event='x', line='n01')]), 'already posted today')
    def test_storm_told_once_even_if_it_shifts_a_day(self):
        log = [dict(at='2027-01-05T08:15-07:00', kind='storm', event='2027-01-07', line='s01')]
        self.assertEqual(self.kind(storm(quiet()), log=log), 'nothing worth a post')
    def test_dry_waits_a_week(self):
        e = lambda day: [dict(at=f'{day}T08:15-07:00', kind='dry', event='x', line='n01')]
        self.assertEqual(self.kind(dry(quiet()), log=e('2027-01-01')), 'nothing worth a post'); self.assertEqual(self.kind(dry(quiet()), log=e('2026-12-29')), 'dry')
    def test_no_dry_joke_right_after_snow(self): d = dry(quiet()); d['season']['series']['depth']['this'] = [30, 30, 30, 42, 42]; self.assertEqual(self.kind(d), 'nothing worth a post')
    def test_no_night_posts_except_powder(self):
        now = NOW.replace(hour=4); at = lambda d: d | dict(updated='2027-01-06T04:15-07:00')
        self.assertEqual(self.kind(at(storm(quiet())), now), 'outside posting hours'); self.assertEqual(self.kind(at(snowed(quiet())), now), 'powder')


class Lines(unittest.TestCase):
    def test_every_line_fills_in_and_stays_off_banned_topics(self):
        ids = []
        for k, ls in posts.load_lines().items():
            for l in ls:
                ids.append(l['id']); t = l['text'].format(**ex.EXAMPLE[k])
                self.assertNotRegex(t.lower(), NEVER); self.assertNotIn('None', t); self.assertLessEqual(len(t), 150, l['id'])
            self.assertGreaterEqual(sum('when' not in l for l in ls), 5, k)
        self.assertEqual(len(ids), len(set(ids)))
    def test_conditions_hold(self):
        ls = [dict(id='a', when=['sure'], text=''), dict(id='b', text='')]
        self.assertEqual(posts.pick_line(ls, dict(sure=False), 'e', [])['id'], 'b')
    def test_no_repeat_until_all_used(self):
        ls, log = posts.load_lines()['up'], []
        for i in range(len(ls)): log.append(dict(line=posts.pick_line(ls, {}, str(i), log)['id']))
        self.assertEqual(len({p['line'] for p in log}), len(ls))
    def test_x_caption_fits(self):
        for d in (storm(quiet()), snowed(quiet()), dry(quiet())): self.assertLessEqual(len(posts.decide(d, NOW, [])[0]['captions']['x']), 280)
    def test_rounding_matches_site(self): self.assertEqual([posts.inches(v) for v in (0.04, 0.2, 7.3, 9.9, 11.5)], ['0″', '0.2″', '7.5″', '10″', '12″'])


if __name__ == '__main__': unittest.main()
