import test from 'node:test';
import assert from 'node:assert/strict';
import worker, { airport, drive } from './worker.js';

const now = Date.parse('2027-01-02T06:55:00Z');
const feed = body => `<AIRPORT_STATUS_INFORMATION><Update_Time>Sat Jan 2 06:51:24 2027 GMT</Update_Time>${body}</AIRPORT_STATUS_INFORMATION>`;
const kind = (name, body) => `<Delay_type><Name>${name}</Name><L>${body}</L></Delay_type>`;
const sign = (Name, DirectionOfTravel, ...Messages) => ({ Name, DirectionOfTravel, Messages });
const MOUTH = sign('I-80 EB @ Mouth of Parleys', 'Eastbound', '<MSG>TIME TO<BR/>PARK CITY 13min<BR/>I-84 34min</MSG>');
const JEREMY = sign('I-80 WB @ Jeremy Ranch / MP 142.93, SU', 'Westbound', '<MSG>MINUTES TO<BR/>SLC 16<BR/>SLC AIRPORT 26</MSG>');

test('reads both signs, in either wording', () => {
  assert.deepEqual(drive([MOUTH, JEREMY]), { in: 13, out: 26 });
  assert.equal(drive([sign('I-80 WB @ Jeremy Ranch', 'Westbound', 'TIME TO SALT LAKE CITY. 15min AIRPORT. 26min')]).out, 26);
});
test('finds the time when the sign takes turns with a warning', () =>
  assert.equal(drive([sign(MOUTH.Name, 'Eastbound', '<MSG>SLICK ROADS<BR/>SLOW DOWN</MSG>', MOUTH.Messages[0])]).in, 13));
test('never guesses', () => {
  assert.equal(drive([]), null);
  assert.equal(drive([sign(MOUTH.Name, 'Eastbound', 'CRASH AHEAD PARK CITY EXIT 145 CLOSED')]), null);   // an exit number isn't a time
  assert.equal(drive([sign('I-80 WB @ Mouth of Parleys', 'Westbound', 'PARK CITY 13min')]), null);
  assert.equal(drive([sign(MOUTH.Name, 'Eastbound', 'PARK CITY 0min')]), null);
});
test('no mention of SLC is clear', () => assert.equal(airport(feed(''), now).state, 'clear'));
test('another airport’s delay is not ours', () =>
  assert.equal(airport(feed(kind('Ground Delay Programs', '<Ground_Delay><ARPT>SAN</ARPT><Reason>wind</Reason><Avg>2 hours and 41 minutes</Avg></Ground_Delay>')), now).state, 'clear'));
test('a closure to private aircraft is not a closure', () => {
  const c = why => airport(feed(kind('Airport Closures', `<Airport><ARPT>SLC</ARPT><Reason>${why}</Reason></Airport>`)), now).state;
  assert.equal(c('!SLC 05/277 SLC AD AP CLSD TO NON SKED TRANSIENT GA ACFT EXC 24HR PPR 2605271826-2705281600'), 'clear');
  assert.equal(c('!SLC 01/020 SLC AD AP CLSD 2701020600-2701021200'), 'closed');
});
test('delays and stops, worst first', () => {
  const gd = kind('Ground Delay Programs', '<Ground_Delay><ARPT>SLC</ARPT><Reason>snow</Reason><Avg>1 hour and 12 minutes</Avg><Max>3 hours</Max></Ground_Delay>');
  const gs = kind('Ground Stop Programs', '<Program><ARPT>SLC</ARPT><Reason>snow</Reason><End_Time>8:00 pm MST.</End_Time></Program>');
  const ad = kind('General Arrival/Departure Delay Info', '<Delay><ARPT>SLC</ARPT><Reason>WX</Reason><Arrival_Departure Type="Departure"><Min>16 minutes</Min><Max>30 minutes</Max><Trend>Increasing</Trend></Arrival_Departure></Delay>');
  assert.equal(airport(feed(gd), now).text, 'Flights to SLC are running 1 hr 12 min late on average');
  assert.equal(airport(feed(ad), now).text, 'Departures delayed 16 min to 30 min');
  assert.equal(airport(feed(ad + gs + gd), now).state, 'stop');
  assert.equal(airport(feed(kind('Deicing', '<X><ARPT>SLC</ARPT></X>')), now).state, 'delay');
});
test('an old, broken or wrong page is not "clear"', () => {
  assert.equal(airport(feed(''), now + 3600e3), null);
  assert.equal(airport('<html>Down for maintenance</html>', now), null);
  assert.equal(airport(feed('').slice(0, 90), now), null);
});
test('the whole answer, with one source down', async () => {
  const real = [globalThis.fetch, globalThis.caches];
  globalThis.caches = { default: { match: async () => undefined, put: async () => {} } };
  globalThis.fetch = async url => String(url).includes('udot') ? Response.json([MOUTH, JEREMY]) : new Response('', { status: 503 });
  const r = await worker.fetch(new Request('https://x.test/?a=1'), { UDOT_KEY: 'k' }, { waitUntil() {} });
  [globalThis.fetch, globalThis.caches] = real;
  const j = await r.json();
  assert.deepEqual([j.drive, j.airport], [{ in: 13, out: 26 }, null]);
  assert.match(r.headers.get('Cache-Control'), /max-age=60/);
  assert.ok(!JSON.stringify(j).includes('"k"'));
});
