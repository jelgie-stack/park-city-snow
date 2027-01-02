/* Live numbers for the Plan your trip section: UDOT's road sign travel times and the FAA's status for SLC.
   Runs on Cloudflare at live.parkcitypow.com, because the site itself is only rebuilt a few times a day.
   Set-up steps are in live/README.md. Tests: node --test live/*.test.mjs

   Answers {at, drive:{in, out}, airport:{state, text}}. Anything missing, odd or out of date is null, and the page
   leaves it out. A wrong number is worse than none. */

const UDOT = 'https://www.udottraffic.utah.gov/api/v2/get/messagesigns?format=json&key=';
const FAA = 'https://nasstatus.faa.gov/api/airport-status-information';
const KEEP = 300;            // seconds an answer is shared; UDOT allows 10 calls a minute
const OLD = 30 * 60e3;       // the FAA stamps its feed every minute or so

const words = s => s.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const minutes = (text, pattern) => { const m = text.match(pattern), n = m ? +m[1] : 0; return n >= 5 && n <= 240 ? n : null; };

/* in: from the mouth of Parleys Canyon toward Park City. out: from Jeremy Ranch to the airport. */
export function drive(signs) {
  const read = (place, way, pattern) => {
    for (const s of signs) {
      if (!place.test(s.Name || '') || !way.test(s.DirectionOfTravel || '')) continue;
      // signs take turns with other messages, and "PARK CITY EXIT 145 CLOSED" isn't a time
      for (const m of s.Messages || []) { const t = words(m), n = /\b(TIME|MINUTES) TO\b/i.test(t) ? minutes(t, pattern) : null; if (n) return n; }
    }
    return null;
  };
  const into = read(/mouth of parleys/i, /east/i, /\bPARK CITY\W{0,3}(\d+)/i);
  const out = read(/jeremy ranch/i, /west/i, /\bAIRPORT\W{0,3}(\d+)/i);
  return into || out ? { in: into, out } : null;
}

const tag = (xml, name) => { const m = xml.match(new RegExp(`<${name}>([\\s\\S]*?)</${name}>`)); return m ? words(m[1]) : ''; };
const short = s => s.replace(/(\d+) hours?/, '$1 hr').replace(/(\d+) minutes?/, '$1 min').replace(' and ', ' ');

/* The feed lists only airports with a problem, so no mention of SLC means no FAA delays. */
export function airport(xml, now = Date.now()) {
  const stamp = Date.parse(tag(xml, 'Update_Time'));
  if (!/<\/AIRPORT_STATUS_INFORMATION>\s*$/.test(xml) || !(Math.abs(now - stamp) < OLD)) return null;
  const found = [];
  for (const [, body] of xml.matchAll(/<Delay_type>([\s\S]*?)<\/Delay_type>/g)) {
    const name = tag(body, 'Name');
    for (const [item] of body.matchAll(/<(Ground_Delay|Program|Delay|Airport)>[\s\S]*?<\/\1>/g)) {
      if (tag(item, 'ARPT') !== 'SLC') continue;
      const why = tag(item, 'Reason');
      if (/clos/i.test(name)) {
        // most "closures" only shut out some private aircraft: "AD AP CLSD TO NON SKED TRANSIENT GA ACFT"
        if (!/CLSD (TO|EXC)\b/i.test(why)) found.push([4, 'closed', 'SLC is closed']);
      } else if (/ground stop/i.test(name)) found.push([3, 'stop', 'Flights to SLC are being held']);
      else if (/ground delay/i.test(name)) found.push([2, 'delay', `Flights to SLC are running ${short(tag(item, 'Avg')) || 'late'}${tag(item, 'Avg') ? ' late on average' : ''}`]);
      else {
        const way = (item.match(/Type="(\w+)"/) || [])[1], min = short(tag(item, 'Min')), max = short(tag(item, 'Max'));
        const who = way === 'Arrival' ? 'Arrivals' : way === 'Departure' ? 'Departures' : 'Flights';
        found.push([1, 'delay', min && max ? `${who} delayed ${min} to ${max}` : `${who} are delayed`]);
      }
    }
    if (!found.length && body.includes('<ARPT>SLC</ARPT>') && !/clos/i.test(name)) found.push([0, 'delay', 'The FAA reports delays']);   // a kind not seen before
  }
  if (!found.length) return { state: 'clear', text: 'No FAA delays' };
  found.sort((a, b) => b[0] - a[0]);
  return { state: found[0][1], text: found[0][2] };
}

async function ask(url, read) {
  try {
    const r = await fetch(url, { signal: AbortSignal.timeout(8000), headers: { 'User-Agent': 'live-status' } });
    return r.ok ? read(r) : null;
  } catch { return null; }
}

export default {
  async fetch(request, env, ctx) {
    if (request.method !== 'GET') return new Response('GET only', { status: 405 });
    const key = new Request(new URL('/', request.url)), cache = caches.default, hit = await cache.match(key);
    if (hit) return hit;
    const [d, a] = await Promise.all([
      env.UDOT_KEY ? ask(UDOT + encodeURIComponent(env.UDOT_KEY), async r => drive(await r.json())) : null,
      ask(FAA, async r => airport(await r.text())),
    ]);
    const res = new Response(JSON.stringify({ at: new Date().toISOString(), drive: d, airport: a }), {
      headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*', 'Cache-Control': `public, max-age=${d && a ? KEEP : 60}` },
    });
    ctx.waitUntil(cache.put(key, res.clone()));
    return res;
  },
};
