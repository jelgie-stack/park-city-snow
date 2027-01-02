"""Park City Pow: refresh data.json.

Pulls (1) the latest 10-day ensemble forecasts (ECMWF, ECMWF AI, GFS ensemble, Canada GEM; 154 members)
from the Open-Meteo Ensemble API and (2) Thaynes Canyon SNOTEL snowpack (this season, 1991-2020 median,
2022-23) from NRCS, then writes data.json next to this script.  Usage:  python3 build.py [out_dir]
Needs: requests, numpy, pandas, pyshp, shapely.
"""
import json, os, re, sys, io, datetime as dt
import numpy as np, pandas as pd, requests
import nextweeks

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
TZ = 'America/Denver'
SITES = {
    'summit': dict(label='Park City Mountain summit', elev_ft=9715, lat=40.612, lon=-111.554, elev_m=2960),
    'town': dict(label='Town (near resort base)', elev_ft=7000, lat=40.654, lon=-111.513, elev_m=2134),
}
MODELS = {'ecmwf_ifs025_ensemble': 'ECMWF', 'ecmwf_aifs025_ensemble': 'ECMWF AI', 'ncep_gefs025': 'GFS ensemble', 'gem_global_ensemble': 'Canada GEM'}
API_MODELS = 'ecmwf_ifs025,ecmwf_aifs025,gfs025,gfs05,gem_global'  # gfs05 extends the GFS ensemble past day 10
# Water bias correction for the summit, from the 2025-26 backtest at Thaynes Canyon SNOTEL (forecast/observed ratio)
BIAS = {'summit': {'ecmwf_ifs025_ensemble': 1 / 0.76, 'ecmwf_aifs025_ensemble': 1 / 0.79, 'ncep_gefs025': 1 / 0.91, 'gem_global_ensemble': 1.25},
        'town': {m: 1.0 for m in MODELS}}
TH = [1, 3, 6, 12]
S = requests.Session()


DOWN = set()   # optional sources that stopped answering during this run


def get(url, optional=False, **kw):
    """Fetch with retries. optional: a source we can do without, so give up within about two minutes, and at once after that.
    GitHub stops the whole refresh at 20 minutes, which once cost us the forecast while we waited for the snow station's site."""
    import time
    host = url.split('/')[2]
    if host in DOWN: raise RuntimeError(f'{host} is not answering')
    tries, wait = (2, (10, 45)) if optional else (5, 120)
    for i in range(tries):
        silent = False
        try:
            r = S.get(url, timeout=wait, **kw)
            if r.ok: return r
            print(f'fetch {url} -> HTTP {r.status_code}: {r.text[:200]}', file=sys.stderr)
        except Exception as e:
            silent = True
            print(f'fetch {url} -> {e}', file=sys.stderr)
        if i < tries - 1: time.sleep(5 * 2 ** i)  # back off: 5, 10, 20, 40 s
    if optional and silent: DOWN.add(host)
    raise RuntimeError('fetch failed: ' + url)


def slr(t):  # snow inches per inch of water by 2 m temperature (C); 0 = rain
    return np.select([t > 1.5, t > 0.5, t > -2, t > -6], [0, 5, 8, 11], 13)


def wquant(arrs, p):
    vals = np.concatenate(arrs); w = np.concatenate([np.full(len(a), 1 / len(a)) for a in arrs])
    o = np.argsort(vals); cw = np.cumsum(w[o]) / w.sum()
    return float(vals[o][min(np.searchsorted(cw, p), len(vals) - 1)])


def fmt_hour(t):
    h = t.hour % 12 or 12
    return f"{h}{'am' if t.hour < 12 else 'pm'}"


def forecast(site, today):
    c = SITES[site]
    h = get('https://ensemble-api.open-meteo.com/v1/ensemble', params=dict(
        latitude=c['lat'], longitude=c['lon'], elevation=c['elev_m'], hourly='precipitation,temperature_2m',
        models=API_MODELS, forecast_days=17, timezone=TZ)).json()['hourly']
    t = pd.to_datetime(h['time'])
    snow, water, temp = {}, {}, {}

    def frame(var, m):
        cols = sorted(k for k in h if re.fullmatch(rf'{var}(_member\d+)?_{m}', k))
        df = pd.DataFrame({re.sub(rf'^{var}|_{m}$', '', k) or 'ctl': h[k] for k in cols}, index=t).astype(float)
        if m == 'ncep_gefs025':  # continue the 0.25-degree GFS ensemble with its 0.5-degree run past day 10
            ext = frame(var, 'ncep_gefs05')
            df = df.combine_first(ext) if len(ext.columns) else df
        return df

    for m in MODELS:
        p = frame('precipitation', m) / 25.4
        T = frame('temperature_2m', m).reindex(columns=p.columns)
        water[m], temp[m] = p, T
        pb = p * BIAS[site][m]
        snow[m] = pd.DataFrame(pb.values * slr(T.values), index=t, columns=p.columns).where(pb.notna())
    days = pd.date_range(today + dt.timedelta(days=1), periods=15)
    out = dict(site=site, label=c['label'], elev_ft=c['elev_ft'], days=[])
    for day in days:
        sl = slice(day, day + pd.Timedelta(hours=23))
        arrs, byM, probs, used = [], {}, {k: [] for k in TH}, []
        for m in MODELS:
            s = snow[m].loc[sl]
            if len(s) < 24 or s.notna().all(axis=1).sum() < 24: continue
            v = s.sum().values
            arrs.append(v); byM[MODELS[m]] = round(float(v.mean()), 1); used.append(MODELS[m])
            for k in TH: probs[k].append((v >= k).mean())
        if not arrs: continue
        out['days'].append(dict(iso=str(day.date()), label=day.strftime('%a %b %-d'), dow=day.strftime('%a'), dom=day.day,
                                p={str(k): round(100 * float(np.mean(probs[k]))) for k in TH},
                                p10=round(wquant(arrs, .1), 1), p50=round(wquant(arrs, .5), 1), p90=round(wquant(arrs, .9), 1),
                                mean=round(float(np.mean([a.mean() for a in arrs])), 1), by_model=byM, models=used))
    # days 1-10 stay in 'days'; days 11-15 go to 'ext' (lower confidence)
    out['ext'] = [d for d in out['days'] if d['iso'] > str(days[9].date())]
    out['days'] = [d for d in out['days'] if d['iso'] <= str(days[9].date())]

    def period_total(first, lastday):
        last = lastday + pd.Timedelta(hours=23)
        arrs, byM = [], {}
        for m in MODELS:
            s = snow[m].loc[first:last]
            v = s.sum(min_count=int(0.85 * len(s))).dropna().values
            if len(v): arrs.append(v); byM[MODELS[m]] = round(float(v.mean()), 1)
        return dict(start=str(first.date()), end=str(lastday.date()),
                    p10=round(wquant(arrs, .1)), p50=round(wquant(arrs, .5)), p90=round(wquant(arrs, .9)),
                    p={str(k): round(100 * float(np.mean([(a >= k).mean() for a in arrs]))) for k in [3, 6, 12, 18, 24]},
                    by_model=byM)
    out['total'] = period_total(days[0], days[9])
    if out['ext']:
        out['total15'] = period_total(days[0], pd.Timestamp(out['ext'][-1]['iso']))
    return out, snow, water, temp


def storm_blocks(snow, water, temp, day):
    d0 = pd.Timestamp(day) - pd.Timedelta(hours=6)
    blocks = []
    for b in range(12):
        a = d0 + pd.Timedelta(hours=3 * b); sl = slice(a, a + pd.Timedelta(hours=2))
        ps, ms, rain = [], [], []
        for m in MODELS:
            s = snow[m].loc[sl]
            if len(s) < 3 or s.notna().all(axis=1).sum() < 3: continue
            v = s.sum(); ps.append((v >= 0.25).mean()); ms.append(v.mean())
            p = water[m].loc[sl].sum(); T = temp[m].loc[sl].mean(); wet = p >= 0.01
            rain.append(((T > 1.5) & wet).sum() / max(wet.sum(), 1))
        if not ps: continue
        e = a + pd.Timedelta(hours=3)
        blocks.append(dict(start=a.isoformat(), label=f"{a.strftime('%a')} {fmt_hour(a)}–{fmt_hour(e)}",
                           p=round(100 * float(np.mean(ps))), mean=round(float(np.mean(ms)), 2), rain=round(100 * float(np.mean(rain)))))
    return blocks


def snotel(start, end, elems):
    u = ('https://wcc.sc.egov.usda.gov/reportGenerator/view_csv/customSingleStationReport/daily/start_of_period/'
         f'814:UT:SNTL%7Cid=%22%22%7Cname/{start},{end}/{elems}')
    txt = '\n'.join(l for l in get(u, optional=True).text.splitlines() if not l.startswith('#'))
    return pd.read_csv(io.StringIO(txt), parse_dates=['Date'])


STATION = dict(lat=40.6235, lon=-111.5332, elev_m=2822)  # Thaynes Canyon SNOTEL


def station_projection(today, swe0, prec0):
    """10-day projection of snowpack (SWE) and season precipitation at the SNOTEL site.
    SWE grows by water that falls as snow (2 m temp <= 1.5C); melt is ignored. Summit bias correction applied."""
    h = get('https://ensemble-api.open-meteo.com/v1/ensemble', params=dict(
        latitude=STATION['lat'], longitude=STATION['lon'], elevation=STATION['elev_m'], hourly='precipitation,temperature_2m',
        models=API_MODELS, forecast_days=12, past_days=2, timezone=TZ)).json()['hourly']
    # past_days: before SNOTEL posts today's reading (early morning), the projection starts
    # from yesterday, and the forecast must cover yesterday's hours too or every day comes out empty
    t = pd.to_datetime(h['time'])
    t0 = pd.Timestamp(today)
    bounds = [t0 + pd.Timedelta(days=k) for k in range(1, 11)]
    out = {'swe': {'p10': [swe0], 'p50': [swe0], 'p90': [swe0]}, 'prec': {'p10': [prec0], 'p50': [prec0], 'p90': [prec0]}}
    cum = {}
    for m in MODELS:
        pc = sorted(k for k in h if re.fullmatch(rf'precipitation(_member\d+)?_{m}', k))
        tc = sorted(k for k in h if re.fullmatch(rf'temperature_2m(_member\d+)?_{m}', k))
        p = pd.DataFrame({k: h[k] for k in pc}, index=t).astype(float) / 25.4 * BIAS['summit'][m]
        T = pd.DataFrame({k: h[k] for k in tc}, index=t).astype(float); T.columns = p.columns
        p = p[p.index >= t0]; T = T[T.index >= t0]
        snoww = p.where(T <= 1.5, 0.0).where(p.notna())
        cum[m] = (p, snoww)
    for b in bounds:
        for var, idx in (('swe', 1), ('prec', 0)):
            arrs = []
            for m in MODELS:
                x = cum[m][idx]; x = x[x.index < b]
                if x.notna().all(axis=1).sum() < len(x) or len(x) < 24 * ((b - t0).days): continue
                arrs.append(x.sum().values)
            base = swe0 if var == 'swe' else prec0
            for q, p_ in (('p10', .1), ('p50', .5), ('p90', .9)):
                out[var][q].append(None if not arrs else round(base + wquant(arrs, p_), 1))
    return out


def find_storms(swe):
    """Storms in a daily snowpack-water series, as (first, last) reading indexes: reading last - reading first is what it added.
    Readings are taken at midnight, so snow that fell on day k first shows in reading k + 1.
    A storm is a run of days adding 0.3"+ of water each (one quieter day in between is allowed), stretched over
    neighbouring days that added 0.2"+, and it has to add 1" or more in all."""
    gain = [round(b - a, 1) for a, b in zip(swe, swe[1:])]
    runs = []
    for k, g in enumerate(gain):
        if g < 0.3: continue
        if runs and k - runs[-1][1] <= 2: runs[-1][1] = k
        else: runs.append([k, k])
    out = []
    for a, b in runs:
        while a > 0 and gain[a - 1] >= 0.2: a -= 1
        while b < len(gain) - 1 and gain[b + 1] >= 0.2: b += 1
        if out and a <= out[-1][1]: a = out.pop()[0]
        out.append((a, b + 1))
    return [(a, b) for a, b in out if swe[b] - swe[a] >= 0.95]


def snowpack_parts(cur, top=4):
    """What the snowpack is made of: its water split between the biggest storms and the days around them.
    Once the pack has clearly started to melt (10% below its peak) this describes the peak instead."""
    c = cur.dropna(subset=['swe']).reset_index(drop=True)
    swe = [float(x) for x in c.swe]
    end = len(swe) - 1
    peak = max(range(len(swe)), key=lambda k: (swe[k], k))
    melting = swe[end] < 0.9 * swe[peak]
    if melting: end = peak
    if swe[end] <= 0: return None
    start = max([k for k in range(end) if swe[k] <= 0], default=0)  # the last bare-ground day before this pack
    day = lambda k: c.date[k]
    lbl = lambda d: d.strftime('%b %-d')

    def span(a, b):  # dates the snow fell, for readings a..b
        x, y = day(a), day(b - 1)
        return lbl(x) if x == y else f"{lbl(x)}–{y.day if x.month == y.month else lbl(y)}"
    storms = [(a, b) for a, b in find_storms(swe[:end + 1]) if a >= start]
    storms = sorted(sorted(storms, key=lambda r: swe[r[0]] - swe[r[1]])[:top])
    parts, at = [], start
    for a, b in storms + [(end, end)]:
        if a > at:
            parts.append(dict(label=('Before ' + lbl(day(a))) if at == start and storms else span(at, a), water=round(swe[a] - swe[at], 1), storm=False))
        if b > a:
            d0, d1 = c.depth[a], c.depth[b]
            parts.append(dict(label=span(a, b), water=round(swe[b] - swe[a], 1), storm=True, start=str(day(a).date()), end=str(day(b).date()),
                              depth=None if pd.isna(d0) or pd.isna(d1) else int(d1 - d0)))
        at = b
    return dict(label=lbl(day(end)), total=round(swe[end], 1), melting=melting, parts=[p for p in parts if p['water'] > 0])


def season(today):
    wy = today.year + 1 if today.month >= 10 else today.year
    s0 = dt.date(wy - 1, 10, 1)
    cur = snotel(s0, today, 'WTEQ::value,WTEQ::median_1991,PREC::value,PREC::median_1991,SNWD::value')
    cur.columns = ['date', 'swe', 'swe_med', 'prec', 'prec_med', 'depth']
    med = snotel(s0, dt.date(wy, 7, 31), 'WTEQ::median_1991,PREC::median_1991')
    med.columns = ['date', 'swe_med', 'prec_med']
    y23 = snotel(dt.date(2022, 10, 1), dt.date(2023, 7, 31), 'WTEQ::value,PREC::value,SNWD::value')
    y23.columns = ['date', 'swe', 'prec', 'depth']
    n = len(med)
    clean = lambda s: [None if pd.isna(x) else round(float(x), 1) for x in s]
    last = cur.dropna(subset=['swe']).iloc[-1]
    i = len(cur.dropna(subset=['swe'])) - 1
    lbl = lambda d: d.strftime('%b %-d')
    peak_med = med.swe_med.max(); peak23 = y23.swe.max()
    proj = station_projection(last.date.date(), float(last.swe), float(last.prec))
    try:
        weeks = weekly_outlook(today)
    except Exception as e:
        print('weekly outlook failed', e); weeks = []
    try:
        pack = snowpack_parts(cur)
    except Exception as e:
        print('snowpack parts failed', e); pack = None
    return dict(
        weeks=weeks, pack=pack,
        forecast=dict(start_index=i, note='10-day ensemble projection from today; melt ignored', **proj),
        station='Thaynes Canyon SNOTEL', elev_ft=9260, water_year=f'{wy - 1}–{str(wy)[2:]}',
        day_index=i,
        today=dict(date=str(last.date.date()), label=lbl(last.date), swe=float(last.swe), swe_med=float(last.swe_med),
                   swe_pct=round(100 * last.swe / last.swe_med) if last.swe_med else None,
                   prec=float(last.prec), prec_med=float(last.prec_med),
                   prec_pct=round(100 * last.prec / last.prec_med) if last.prec_med else None,
                   depth=None if pd.isna(last.depth) else int(last.depth),
                   swe_2223=float(y23.swe.iloc[i]), prec_2223=float(y23.prec.iloc[i]), depth_2223=None if pd.isna(y23.depth.iloc[i]) else int(y23.depth.iloc[i])),
        peaks=dict(median=dict(swe=float(peak_med), label=lbl(med.date[med.swe_med.idxmax()])),
                   y2223=dict(swe=float(peak23), label=lbl(y23.date[y23.swe.idxmax()]))),
        series=dict(labels=[lbl(d) for d in med.date], start=str(s0),
                    depth=dict(this=[None if pd.isna(x) else int(x) for x in cur.depth]),
                    swe=dict(this=clean(cur.swe), median=clean(med.swe_med), y2223=clean(y23.swe[:n])),
                    prec=dict(this=clean(cur.prec), median=clean(med.prec_med), y2223=clean(y23.prec[:n]))))


CPC = 'https://ftp.cpc.ncep.noaa.gov/GIS/us_tempprcpfcst/'


def cpc_outlooks():
    """NOAA CPC official outlooks (probability of above/near/below normal) at Thaynes Canyon."""
    import zipfile, tempfile, glob, shapefile
    from shapely.geometry import shape, Point
    pt = Point(STATION['lon'], STATION['lat'])
    tmp = tempfile.mkdtemp()

    def grab(name):
        d = os.path.join(tmp, name)
        if not os.path.isdir(d):
            zp = os.path.join(tmp, name + '.zip')
            with open(zp, 'wb') as f: f.write(get(CPC + name + '_latest.zip', optional=True).content)
            zipfile.ZipFile(zp).extractall(d)
        return d

    def at(shp):
        r = shapefile.Reader(shp)
        flds = [x[0] for x in r.fields[1:]]
        for sr in r.iterShapeRecords():
            if shape(sr.shape.__geo_interface__).contains(pt):
                return dict(zip(flds, sr.record))
        return {}

    def lean(rec, kind):
        cat, prob = rec.get('Cat', 'EC'), rec.get('Prob')
        words = {'prcp': {'Above': 'Wetter than normal', 'Below': 'Drier than normal', 'Normal': 'Near normal', 'EC': 'No tilt (equal chances)'},
                 'temp': {'Above': 'Warmer than normal', 'Below': 'Colder than normal', 'Normal': 'Near normal', 'EC': 'No tilt (equal chances)'}}[kind]
        return dict(cat=cat if cat in ('Above', 'Below', 'Normal') else 'EC', prob=None if cat == 'EC' or prob is None else int(prob), text=words.get(cat, words['EC']))

    def dlabel(a, b): return f"{a.strftime('%b %-d')}–{b.strftime('%b %-d')}" if a.month != b.month else f"{a.strftime('%b %-d')}–{b.day}"
    out = []
    for key, nm in (('814', '8–14 day outlook'), ('wk34', 'Weeks 3–4 outlook')):
        try:
            p = at(os.path.join(grab(key + 'prcp'), key + 'prcp_latest.shp')); t = at(os.path.join(grab(key + 'temp'), key + 'temp_latest.shp'))
            rec = p or t
            out.append(dict(name=nm, period=dlabel(rec['Start_Date'], rec['End_Date']) if rec else '', issued=str(rec.get('Fcst_Date', '')),
                            precip=lean(p, 'prcp'), temp=lean(t, 'temp')))
        except Exception as e:
            print('cpc', key, e)
    try:
        dp = grab('seasprcp'); dt_ = grab('seastemp')
        mon = sorted(glob.glob(os.path.join(dp, 'lead14_*_prcp.shp')))
        try:
            mp = grab('monthupd_prcp'); mt = grab('monthupd_temp')
            mon_u = sorted(glob.glob(os.path.join(mp, 'lead14_*_prcp.shp')))
            if mon_u: mon = mon_u; dt_m = mt
            else: dt_m = dt_
        except Exception:
            dt_m = dt_
        for f in mon[:1]:
            p = at(f); t = at(f.replace(os.path.dirname(f), dt_m).replace('_prcp', '_temp'))
            rec = p or t
            out.append(dict(name='Monthly outlook', period=rec.get('Valid_Seas', os.path.basename(f).split('_')[1]), issued=str(rec.get('Fcst_Date', '')),
                            precip=lean(p, 'prcp'), temp=lean(t, 'temp')))
        for lead in ('lead1', 'lead2'):
            fs = glob.glob(os.path.join(dp, lead + '_*_prcp.shp'))
            if not fs: continue
            f = fs[0]; p = at(f); t = at(f.replace(dp, dt_).replace('_prcp', '_temp'))
            rec = p or t
            out.append(dict(name='3-month outlook', period=rec.get('Valid_Seas', os.path.basename(f).split('_')[1]), issued=str(rec.get('Fcst_Date', '')),
                            precip=lean(p, 'prcp'), temp=lean(t, 'temp')))
    except Exception as e:
        print('cpc seasonal', e)
    return out


def weekly_outlook(today):
    """Weeks 1-4 water totals at the SNOTEL site from the 31-member GFS ensemble (35-day runs), vs a typical week in past
    winters. Not the station's 1991-2020 medians: the gain in a median running total is not the middle week's gain."""
    h = get('https://ensemble-api.open-meteo.com/v1/ensemble', params=dict(
        latitude=STATION['lat'], longitude=STATION['lon'], elevation=STATION['elev_m'], hourly='precipitation',
        models='gfs05', forecast_days=35, timezone=TZ)).json()['hourly']
    t = pd.to_datetime(h['time'])
    p = pd.DataFrame({k: h[k] for k in h if k.startswith('precipitation')}, index=t).astype(float) / 25.4 * BIAS['summit']['ncep_gefs025']
    weeks = []
    for w in range(4):
        a = pd.Timestamp(today) + pd.Timedelta(days=1 + 7 * w); b = a + pd.Timedelta(days=7)
        x = p[(p.index >= a) & (p.index < b)]
        if len(x) < 24 * 7 or not x.notna().all(axis=1).all(): break
        v = x.sum().values
        typical = nextweeks.typical(a.date())
        above = None if typical is None else round(100 * float((v.round(2) > typical).mean()))
        weeks.append(dict(label=f"{a.strftime('%b %-d')}–{(b - pd.Timedelta(days=1)).strftime('%b %-d')}", week=w + 1, start=str(a.date()),
                          p10=round(float(np.percentile(v, 10)), 2), p50=round(float(np.median(v)), 2), p90=round(float(np.percentile(v, 90)), 2),
                          runs=[round(float(x), 2) for x in v], typical=typical, p_above=above, says=nextweeks.verdict(w + 1, above)))
    return weeks


def previous_snapshot(now, min_hours=18, fallback_hours=6):
    """Earlier data.json from git history: the newest one at least min_hours old,
    else the oldest one at least fallback_hours old. Returns (data, hours_old) or (None, None)."""
    import subprocess
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        shas = subprocess.run(['git', '-C', here, 'log', '--format=%H', '-n', '60', '--', 'data.json'],
                              capture_output=True, text=True, timeout=30).stdout.split()
    except Exception:
        return None, None
    snaps = []
    for sha in shas:
        try:
            txt = subprocess.run(['git', '-C', here, 'show', f'{sha}:data.json'], capture_output=True, text=True, timeout=30).stdout
            d = json.loads(txt)
            age = (now - pd.Timestamp(d['updated'])).total_seconds() / 3600
            snaps.append((age, d))
        except Exception:
            continue
    old = [x for x in snaps if x[0] >= min_hours]
    if old:
        return min(old, key=lambda x: x[0])[1], min(old, key=lambda x: x[0])[0]
    fb = [x for x in snaps if x[0] >= fallback_hours]
    if fb:
        return max(fb, key=lambda x: x[0])[1], max(fb, key=lambda x: x[0])[0]
    return None, None


LOG = 'model_log.json'   # each day's last 1-3 day summit forecast from every model, kept for the season


def log_forecast(log, data):
    """Save today's forecasts for the next 3 days, replacing any from earlier today."""
    made = dt.date.fromisoformat(data['updated'][:10])
    rows = {}
    for d in data['forecast']['summit']['days']:
        if 1 <= (dt.date.fromisoformat(d['iso']) - made).days <= 3:
            rows[d['iso']] = [d['by_model'].get(m) for m in MODELS.values()]
    log.setdefault('days', {})[str(made)] = rows
    log['models'] = list(MODELS.values())


def snow_that_fell(series):
    """Estimated new snow per day (inches) at the SNOTEL station, which reports depth and water but not new snow.
    Fresh snow settles, so take the larger of the depth gain and 10x the water. Water counts only if the
    snowpack grew too, so rain isn't scored as snow. Readings are at midnight: a day's snow shows up in the next one."""
    s0 = dt.date.fromisoformat(series['start'])
    depth, swe, prec = series['depth']['this'], series['swe']['this'], series['prec']['this']
    out = {}
    for i in range(min(len(depth), len(swe), len(prec)) - 1):
        if None in (depth[i], depth[i + 1], swe[i], swe[i + 1], prec[i], prec[i + 1]): continue
        dd, ds, dp = depth[i + 1] - depth[i], swe[i + 1] - swe[i], prec[i + 1] - prec[i]
        out[str(s0 + dt.timedelta(days=i))] = round(max(dd, 10 * dp if dd > 0 or ds > 0.05 else 0, 0), 1)
    return out


def model_accuracy(log, series, min_days=14, big=3, rows=8):
    """How far off each model's 1-3 day forecasts were this season. None until there is enough to say."""
    fell, by_day = snow_that_fell(series), {}
    for made in log['days'].values():
        for iso, v in made.items():
            if iso in fell and len(v) == len(log['models']) and None not in v:   # score every model on the same forecasts
                by_day.setdefault(iso, []).append(v)
    isos = sorted(by_day)
    if len(isos) < min_days: return None
    fc = np.array([np.mean(by_day[i], axis=0) for i in isos])
    obs = np.array([fell[i] for i in isos])
    miss = np.array([np.abs(np.array(by_day[i]) - fell[i]).mean(axis=0) for i in isos])
    # Name a leader only if it isn't luck: first in 90% of resampled seasons, and still first without any single day
    avg = miss.mean(axis=0); lead = int(avg.argmin()); n = len(isos)
    rng = np.random.default_rng(0)
    wins = np.mean([miss[rng.integers(0, n, n)].mean(axis=0).argmin() == lead for _ in range(2000)])
    steady = all(np.delete(miss, k, axis=0).mean(axis=0).argmin() == lead for k in range(n))
    idx = [k for k in range(n) if obs[k] >= big or fc[k].mean() >= big]   # false alarms count too
    return dict(models=log['models'], days=n, since=isos[0], avg=[round(float(x), 2) for x in avg],
                leader=log['models'][lead] if wins >= 0.9 and steady else None, big=len(idx),
                storms=[dict(iso=isos[k], fell=float(obs[k]), off=[round(float(x), 1) for x in fc[k] - obs[k]]) for k in idx[::-1][:rows]])


def add_accuracy(data):
    path = os.path.join(OUT, LOG)
    log = json.load(open(path)) if os.path.exists(path) else {}
    start = data['season']['series']['start']
    log['days'] = {k: v for k, v in log.get('days', {}).items() if k >= start}   # a new season starts fresh
    log_forecast(log, data)
    with open(path, 'w') as f:
        json.dump(log, f, separators=(',', ':'))
    data['accuracy'] = model_accuracy(log, data['season']['series'])


def direction(now_v, then_v, abs_th, rel_th=0.15):
    d = now_v - then_v
    if abs(d) < max(abs_th, rel_th * max(abs(then_v), 1e-9)):
        return 'steady'
    return 'up' if d > 0 else 'down'


def add_trends(data, now):
    prev, hours = previous_snapshot(now)
    if not prev:
        return
    since = dict(label=prev.get('updated_label', ''), hours=round(hours))
    for site, f in data['forecast'].items():
        pf = prev.get('forecast', {}).get(site)
        if not pf: continue
        pd_ = {d['iso']: d for d in pf.get('days', [])}
        days, tn, tt = {}, 0.0, 0.0
        for d in f['days']:
            o = pd_.get(d['iso'])
            if not o: continue
            days[d['iso']] = dict(dp1=d['p']['1'] - o['p']['1'], dmean=round(d['mean'] - o['mean'], 1))
            tn += d['mean']; tt += o['mean']
        if not days: continue
        sd = f.get('storm', {}).get('day')
        storm = None
        if sd in pd_:
            nd = next(x for x in f['days'] if x['iso'] == sd)
            storm = dict(day=sd, p1_now=nd['p']['1'], p1_then=pd_[sd]['p']['1'])
        f['trend'] = dict(since, days=days, n_days=len(days), total_now=round(tn, 1), total_then=round(tt, 1),
                          dir=direction(tn, tt, 1.0), storm=storm)


# ---------- where the snow falls (National Weather Service 2.5 km forecast grid) ----------
NWS = 'https://api.weather.gov/gridpoints/SLC/'
# row: (first, last) column. The squares that fill the page's map frame (111.625-111.415 W, 40.585-40.745 N)
NWS_ROWS = {165: (115, 116), 166: (109, 116), 167: (109, 116), 168: (109, 116), 169: (109, 116), 170: (109, 116),
            171: (109, 116), 172: (109, 117), 173: (109, 117), 174: (109, 110)}
# lift tops for the high spots, village or base for the rest (OpenStreetMap positions)
PLACES = [('Jupiter', 40.6100, -111.5532), ('Empire', 40.6124, -111.5275), ('Ninety-Nine 90', 40.6581, -111.5940),
          ('Canyons Village', 40.6862, -111.5570), ('Old Town', 40.6461, -111.4980),
          ('Deer Valley East', 40.6201, -111.4432), ('Kimball Junction', 40.7272, -111.5441)]


def nws_square(xy):
    """One grid square: corners, elevation and {local date: [snow inches, hours covered]}. None if it can't be read."""
    import time
    for i in range(4):
        try:
            r = requests.get(f'{NWS}{xy[0]},{xy[1]}', timeout=30, headers={'User-Agent': 'snow-outlook/1.0', 'Accept': 'application/geo+json'})
            if r.ok:
                j = r.json(); p = j['properties']; days = {}
                for v in p['snowfallAmount']['values']:
                    if v['value'] is None: continue
                    a, dur = v['validTime'].split('/')
                    n = int(pd.Timedelta(dur) / pd.Timedelta(hours=1))
                    for h in range(n):  # amounts cover 6 h or more: spread evenly, then add up by local day
                        k = str((pd.Timestamp(a) + pd.Timedelta(hours=h)).tz_convert(TZ).date())
                        d = days.setdefault(k, [0.0, 0]); d[0] += v['value'] / 25.4 / n; d[1] += 1
                return dict(q=[[round(x, 4), round(y, 4)] for x, y in j['geometry']['coordinates'][0][:4]],
                            e=int(round(p['elevation']['value'] * 3.28084)), days=days, upd=p['updateTime'])
        except Exception as e:
            print(f'nws {xy} -> {e}', file=sys.stderr)
        time.sleep(2 * 2 ** i)
    return None


def where_it_falls(today):
    """Snow by local day (from tomorrow, about a week) for each NWS square around Park City."""
    from concurrent.futures import ThreadPoolExecutor
    from shapely.geometry import Point, Polygon
    want = [(x, y) for y, (a, b) in NWS_ROWS.items() for x in range(a, b + 1)]
    with ThreadPoolExecutor(8) as ex:
        sq = [s for s in ex.map(nws_square, want) if s]
    if len(sq) < len(want): raise RuntimeError(f'only {len(sq)} of {len(want)} NWS squares')  # no holes in the map
    # whole days that every square has; the last one may stop in the late afternoon
    days = []
    for k in range(1, 8):
        d = str(today + dt.timedelta(days=k))
        if not all(s['days'].get(d, [0, 0])[1] >= 16 for s in sq): break
        days.append(d)
    if len(days) < 3: raise RuntimeError(f'only {len(days)} NWS days')
    places = []
    for n, lat, lon in PLACES:
        c = next((i for i, s in enumerate(sq) if Polygon(s['q']).covers(Point(lon, lat))), None)
        if c is None: raise RuntimeError('no NWS square for ' + n)
        places.append(dict(n=n, at=[lon, lat], c=c))
    issued = pd.Timestamp(max(s['upd'] for s in sq)).tz_convert(TZ)
    return dict(days=days, issued=issued.strftime('%a %b %-d, %-I:%M %p MT'), places=places,
                squares=[dict(q=s['q'], e=s['e'], s=[round(s['days'][d][0], 1) for d in days]) for s in sq])


# ---------- snow on the ground (NOAA SNODAS, a daily 1 km model of the snowpack, corrected with station readings) ----------
SNODAS = 'https://noaadata.apps.nsidc.org/NOAA/G02158/masked/'
SN_SHAPE, SN_WEST, SN_NORTH, SN_PER_DEG = (3351, 6935), -124.7333333, 52.875, 120   # its grid: 120 squares to a degree
MAP_FRAME = (-111.625, -111.415, 40.585, 40.745)                                       # same as the page's map
THAYNES = (40.623, -111.533)


def snodas_depth(day):
    """The whole country's snow depth in mm for one day (about 11 PM Mountain the night before). None if it isn't out yet."""
    import gzip, tarfile, time
    url = f"{SNODAS}{day:%Y}/{day:%m_%b}/SNODAS_{day:%Y%m%d}.tar"
    for i in range(3):
        try:
            r = requests.get(url, timeout=(10, 60))
            if r.status_code == 404: return None
            if r.ok:
                with tarfile.open(fileobj=io.BytesIO(r.content)) as tar:
                    m = next(n for n in tar.getnames() if 'ssmv11036' in n and n.endswith('.dat.gz'))
                    return np.frombuffer(gzip.decompress(tar.extractfile(m).read()), '>i2').reshape(SN_SHAPE)
            print(f'fetch {url} -> HTTP {r.status_code}', file=sys.stderr)
        except requests.RequestException as e:
            print(f'fetch {url} -> {e}', file=sys.stderr)
        time.sleep(3 * (i + 1))
    raise RuntimeError('fetch failed: ' + url)


def on_the_ground(today, prev, series):
    """Snow depth in inches for each SNODAS square in the map frame, by row from the northwest. The file is 18 MB and comes
    out once a day, so a day we already have is kept. None when nothing from the last three days can be had."""
    for back in range(3):
        day = today - dt.timedelta(days=back)
        if prev and prev.get('day') == str(day): return prev
        try: g = snodas_depth(day)
        except Exception as e:
            print('snow depth map:', e, file=sys.stderr)
            return prev if prev and prev['day'] >= str(today - dt.timedelta(days=3)) else None
        if g is None: continue
        w, e, s, n = MAP_FRAME
        col = lambda lon: int((lon - SN_WEST) * SN_PER_DEG)
        row = lambda lat: int((SN_NORTH - lat) * SN_PER_DEG)
        c0, r0 = col(w), row(n)
        cut = g[r0:row(s) + 1, c0:col(e) + 1]
        if (cut < 0).any() or (cut > 20000).any(): raise RuntimeError('snow depth map has gaps')
        out = dict(day=str(day), west=round(SN_WEST + c0 / SN_PER_DEG, 5), north=round(SN_NORTH - r0 / SN_PER_DEG, 5), per_deg=SN_PER_DEG,
                   cols=cut.shape[1], depth=[int(round(v / 25.4)) for v in cut.ravel()])
        # the same spot and night at the snow station, so the page can say how close the estimate is
        try: real = series['depth']['this'][(day - dt.date.fromisoformat(series['start'][:10])).days]
        except (KeyError, IndexError, TypeError): real = None
        if real is not None: out['station'] = dict(est=int(round(g[row(THAYNES[0]), col(THAYNES[1])] / 25.4)), real=int(round(real)))
        return out
    return None


def main():
    now = pd.Timestamp.now(tz=TZ)
    today = now.date()
    sites = {}
    for s in SITES:
        out, snow, water, temp = forecast(s, today)
        sites[s] = (out, snow, water, temp)
    sd = max(sites['summit'][0]['days'], key=lambda r: r['mean'])['iso']
    fc = {}
    for s, (out, snow, water, temp) in sites.items():
        out['storm'] = dict(day=sd, label=pd.Timestamp(sd).strftime('%A, %b %-d'), blocks=storm_blocks(snow, water, temp, sd))
        fc[s] = out
    data = dict(updated=now.isoformat(timespec='minutes'), updated_label=now.strftime('%a %b %-d, %-I:%M %p MT'),
                forecast=fc, method=dict(members={'ECMWF': 51, 'ECMWF AI': 51, 'GFS ensemble': 31, 'Canada GEM': 21}),
                stale={})
    # The forecast is required. The other sources are optional: if one is down, keep its last good copy
    # from the previous data.json (marked stale) so a flaky government server can't block the refresh.
    try:
        prev = json.load(open(os.path.join(OUT, 'data.json')))
    except Exception:
        prev = {}

    def keep_previous(section, err):
        print(f'{section} failed, keeping previous copy: {err}', file=sys.stderr)
        since = (prev.get('stale') or {}).get(section) or prev.get('updated_label')
        data['stale'][section] = since
        return since

    try:
        data['season'] = season(today)
        weeks = data['season'].pop('weeks')
    except Exception as e:
        if not prev.get('season'):
            raise
        keep_previous('season', e)
        data['season'] = prev['season']
        weeks = (prev.get('longrange') or {}).get('weeks', [])
        if weeks: data['stale']['weeks'] = data['stale']['season']
    try:
        cpc = cpc_outlooks()
        if not cpc: raise RuntimeError('no outlooks parsed')
    except Exception as e:
        cpc = (prev.get('longrange') or {}).get('cpc', [])
        if cpc: keep_previous('cpc', e)
    data['longrange'] = dict(weeks=weeks, cpc=cpc, lead=nextweeks.lead([w for w in weeks if 'start' in w]))
    try:
        data['where'] = where_it_falls(today)
    except Exception as e:
        if prev.get('where'):
            keep_previous('where', e)
            data['where'] = prev['where']
        else:
            print('where failed', e, file=sys.stderr)
    try:
        data['ground'] = on_the_ground(today, prev.get('ground'), data['season'].get('series') or {})
    except Exception as e:
        print('snow depth map failed', e, file=sys.stderr)
        data['ground'] = None
    try:
        add_trends(data, now)
    except Exception as e:
        print('trend failed', e)
    try:
        add_accuracy(data)
    except Exception as e:
        print('model accuracy failed', e, file=sys.stderr)
        data['accuracy'] = prev.get('accuracy')
    with open(os.path.join(OUT, 'data.json'), 'w') as f:
        json.dump(data, f, separators=(',', ':'))
    print('wrote', os.path.join(OUT, 'data.json'), 'storm day', sd, 'summit total', fc['summit']['total'])


if __name__ == '__main__':
    main()
