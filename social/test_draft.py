"""python3 -m unittest discover social"""
import contextlib, copy, datetime as dt, io, json, unittest
from unittest import mock
import buffer, draft
from test_posts import NOW, dry, quiet, snowed, storm


class Fake:
    """Stands in for Buffer: keeps posts in memory and answers send() the way the docs describe."""
    def __init__(self):
        ch = lambda i, s, n, t='business', **k: dict(dict(id=i, service=s, name=n, displayName=n, type=t, isLocked=False, isDisconnected=False), **k)
        self.channels = [ch('ig', 'instagram', 'park_city_pow'), ch('fb', 'facebook', 'Park City Pow', 'page'), ch('x', 'twitter', 'ParkCityPow', 'profile'), ch('me', 'twitter', 'jelgie', 'profile')]
        self.posts, self.uploads, self.made, self.fail_on, self.status = {}, 0, [], None, 'draft'

    def send(self, url, data, headers):
        if url == buffer.UPLOADS: self.uploads += 1; return dict(id='asset', status='ready')
        r = json.loads(data); q, v = r['query'], r['variables']
        if q == buffer.ORGS: return dict(data=dict(account=dict(organizations=[dict(id='org')])))
        if q == buffer.CHANNELS: return dict(data=dict(channels=self.channels))
        if q == buffer.POST:
            if v['id'] not in self.posts: return dict(data=None, errors=[dict(message='Post not found', extensions=dict(code='NOT_FOUND'))])
            return dict(data=dict(post=self.posts[v['id']]))
        if q == buffer.CREATE:
            i = v['input']; self.made.append(i)
            if i['channelId'] == self.fail_on: return dict(data=dict(createPost=dict(message='no')))
            p = dict(id=f'p{len(self.made)}', status=self.status, text=i['text'].strip()); self.posts[p['id']] = p
            return dict(data=dict(createPost=dict(post=p)))
        if q == buffer.DELETE: del self.posts[v['id']]; return dict(data=dict(deletePost=dict(id=v['id'])))
        raise AssertionError(q)


class Drafts(unittest.TestCase):
    def setUp(self):
        self.b, self.log = Fake(), []
        p = mock.patch.object(buffer, 'send', self.b.send); p.start(); self.addCleanup(p.stop)

    def run_(self, d, now=NOW):
        d = copy.deepcopy(d); d['updated'] = now.isoformat(timespec='minutes')
        with contextlib.redirect_stdout(io.StringIO()): return draft.run(d, now, self.log, None, lambda p, out: open(out, 'wb').close(), save=lambda log: None)

    def test_makes_one_draft_per_network_and_only_on_our_accounts(self):
        self.run_(storm(quiet()))
        self.assertEqual([i['channelId'] for i in self.b.made], ['ig', 'fb', 'x']); self.assertEqual(self.b.uploads, 1)
        self.assertEqual(self.log[0]['status'], 'draft'); self.assertEqual(set(self.log[0]['posts']), {'instagram', 'facebook', 'x'})
    def test_everything_is_a_draft(self):
        self.run_(storm(quiet())); self.assertTrue(all(i['saveToDraft'] is True and i['mode'] == 'addToQueue' and 'dueAt' not in i for i in self.b.made))
    def test_deletes_anything_buffer_did_not_keep_as_a_draft(self):
        self.b.status = 'scheduled'
        with self.assertRaises(buffer.BufferError): self.run_(storm(quiet()))
        self.assertEqual((self.b.posts, self.log), ({}, []))
    def test_quiet_day_touches_nothing(self): self.assertIn('nothing worth', self.run_(quiet())); self.assertEqual(self.b.made, [])
    def test_one_failure_leaves_no_half_post(self):
        self.b.fail_on = 'x'
        with self.assertRaises(buffer.BufferError): self.run_(storm(quiet()))
        self.assertEqual((self.b.posts, self.log), ({}, []))
    def test_same_numbers_keep_the_draft(self):
        self.run_(storm(quiet())); ids = set(self.b.posts); self.run_(storm(quiet()), NOW + dt.timedelta(hours=3)); self.assertEqual(set(self.b.posts), ids)
    def test_new_numbers_replace_the_draft(self):
        self.run_(storm(quiet())); old = set(self.b.posts); self.run_(storm(quiet(), p50=11.0), NOW + dt.timedelta(hours=3))
        self.assertEqual(len(self.b.posts), 3); self.assertFalse(old & set(self.b.posts)); self.assertEqual(len(self.log), 1); self.assertIn('11″', self.log[0]['fact'])
    def test_storm_gone_removes_the_draft(self):
        self.run_(storm(quiet())); self.run_(quiet(), NOW + dt.timedelta(hours=3)); self.assertEqual((self.b.posts, self.log), ({}, []))
    def test_powder_replaces_a_waiting_storm_draft(self):
        self.run_(storm(quiet())); self.run_(snowed(storm(quiet())), NOW + dt.timedelta(hours=2)); self.assertEqual([e['kind'] for e in self.log], ['powder'])
    def test_powder_draft_stays_all_day_and_goes_the_next(self):
        self.run_(snowed(quiet())); self.run_(snowed(quiet()), NOW + dt.timedelta(hours=8)); self.assertEqual(len(self.b.posts), 3)
        self.run_(quiet(), NOW + dt.timedelta(hours=24)); self.assertEqual((self.b.posts, self.log), ({}, []))
    def test_evening_leaves_the_draft_waiting(self):
        self.run_(storm(quiet())); self.run_(storm(quiet()), NOW.replace(hour=22)); self.assertEqual(len(self.b.posts), 3)
    def test_approved_post_is_never_touched(self):
        self.run_(storm(quiet()))
        for p in self.b.posts.values(): p['status'] = 'sent'
        self.assertEqual(self.run_(storm(quiet(), p50=11.0), NOW + dt.timedelta(hours=3)), 'approved'); self.assertEqual(len(self.b.posts), 3)
    def test_partly_approved_clears_the_rest_the_next_day(self):
        self.run_(storm(quiet())); first = next(iter(self.b.posts)); self.b.posts[first]['status'] = 'scheduled'
        self.run_(quiet(), NOW + dt.timedelta(hours=3)); self.assertEqual(len(self.b.posts), 3)
        self.run_(quiet(), NOW + dt.timedelta(hours=24)); self.assertEqual(list(self.b.posts), [first]); self.assertEqual(self.log[0]['status'], 'approved')
    def test_yesterdays_approval_does_not_hold_up_a_powder_morning(self):
        self.run_(storm(quiet()))
        for p in self.b.posts.values(): p['status'] = 'sent'
        d = snowed(quiet()); s = d['season']; s['today']['date'] = '2027-01-07'; s['series']['depth']['this'].append(42); s['series']['swe']['this'][-1:] = [9.0, 10.0]
        self.run_(d, NOW + dt.timedelta(hours=22)); self.assertEqual([(e['kind'], e['status']) for e in self.log], [('storm', 'approved'), ('powder', 'draft')])
    def test_deleting_the_drafts_means_no(self):
        self.run_(storm(quiet())); self.b.posts.clear(); self.assertEqual(self.run_(storm(quiet()), NOW + dt.timedelta(hours=3)), 'rejected')
        self.assertIn('already posted', self.run_(storm(quiet()), NOW + dt.timedelta(hours=6))); self.assertEqual(self.b.posts, {})
    def test_edited_draft_is_never_deleted(self):
        self.run_(storm(quiet())); first = next(iter(self.b.posts)); self.b.posts[first]['text'] = 'mine now'
        self.run_(storm(quiet(), p50=11.0), NOW + dt.timedelta(hours=3)); self.assertEqual(len(self.b.posts), 3)
        self.run_(quiet(), NOW + dt.timedelta(hours=24)); self.assertEqual(list(self.b.posts), [first])
    def test_buffer_trouble_is_not_mistaken_for_a_deleted_draft(self):
        self.run_(storm(quiet()))
        with mock.patch.object(buffer, 'send', lambda *a: dict(errors=[dict(message='down', extensions=dict(code='UNEXPECTED'))])), self.assertRaises(buffer.BufferError): self.run_(storm(quiet()), NOW + dt.timedelta(hours=3))
        self.assertEqual(self.log[0]['status'], 'draft')
    def test_missing_network_is_skipped_with_a_note(self):
        self.b.channels = [c for c in self.b.channels if c['id'] != 'fb']; found, notes = buffer.channels()
        self.assertEqual(set(found), {'instagram', 'x'}); self.assertEqual(notes, ['facebook is not connected in Buffer'])
    def test_personal_instagram_gets_a_reminder(self):
        self.assertEqual(buffer.draft_input('instagram', dict(id='i', type='profile'), '', 'a', '')['schedulingType'], 'notification')


if __name__ == '__main__': unittest.main()
