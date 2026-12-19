"""Kundli web app: FastAPI backend + static frontend.

Run locally:  .venv/bin/uvicorn web.app:app --reload --port 8000   (from the kundli folder)
Birth details are only held in memory for the request; nothing is written to disk or logged.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import io
import os
import re
import sys
import tempfile
import threading
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
with contextlib.redirect_stdout(io.StringIO()):  # PyJHora prints sys.path noise on import
    from kundli import ai_md, insights, places, prompts
    from kundli.engine import (KARAKAS, PLANETS, PLANET_SHORT, SIGNS, Birth, compute, dms, jd_to_date, lord_name)
    from kundli.render import render

STATIC = Path(__file__).resolve().parent / 'static'
_engine_lock = threading.Lock()  # PyJHora keeps global state (ayanamsa, caches): one chart at a time

app = FastAPI(title='kundli', docs_url=None, redoc_url=None)


@app.middleware('http')
async def _redirect_old_host(request: Request, call_next):
    # One public address for search engines: send the Render default host to the custom domain.
    # The health check stays reachable on any host.
    host = request.headers.get('host', '').split(':')[0]
    if host.endswith('.onrender.com') and request.url.path != '/api/health':
        target = os.environ.get('SITE_URL', 'https://kundli.pradhumngupta.com').rstrip('/')
        query = f'?{request.url.query}' if request.url.query else ''
        return RedirectResponse(f'{target}{request.url.path}{query}', status_code=308)
    response = await call_next(request)
    if request.url.path.startswith('/static/'):
        response.headers['Cache-Control'] = 'public, max-age=604800'
    return response


class BirthIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    gender: str = Field(default='', max_length=20, pattern=r'^[A-Za-z \-]*$')
    date: dt.date
    time: str = Field(pattern=r'^\d{1,2}:\d{2}(:\d{2})?$')
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    place: str = Field(default='', max_length=120)
    tz: float | None = Field(default=None, ge=-14, le=14)

    @field_validator('date')
    @classmethod
    def _range(cls, v):
        if not dt.date(1800, 1, 1) <= v <= dt.date(2100, 12, 31):
            raise ValueError('date must be between 1800 and 2100')
        return v

    @field_validator('name', 'place', 'gender')
    @classmethod
    def _clean(cls, v):
        return re.sub(r'[\x00-\x1f<>\[\]()!`*_#|\\]', '', v).strip()

    def tob(self):
        h, m, *s = (int(x) for x in self.time.split(':'))
        if not (0 <= h < 24 and 0 <= m < 60):
            raise HTTPException(422, 'time must be HH:MM in 24-hour form')
        return (h, m, s[0] if s else 0)


def _key(b: BirthIn):
    return (b.name, b.gender, b.date.isoformat(), b.time, round(b.lat, 5), round(b.lon, 5), b.place, b.tz,
            dt.date.today().isoformat())


@lru_cache(maxsize=32)  # per worker; one chart is a few MB
def _compute_cached(key):
    name, gender, date, time, lat, lon, place, tz, today = key
    d = dt.date.fromisoformat(date)
    tob = tuple(int(x) for x in time.split(':')) + (0,) * (3 - len(time.split(':')))
    zone = places.timezone_at(lat, lon, d, tob)
    tz_hours = tz if tz is not None else zone['offset_hours']
    birth = Birth(name=name, gender=gender, date=d, time=tob, latitude=lat, longitude=lon, tz_hours=tz_hours, place=place)
    with _engine_lock, contextlib.redirect_stdout(io.StringIO()):
        res = compute(birth, as_of=dt.date.fromisoformat(today))
        hl = insights.build(res)
    return res, hl, zone


def _chart(b: BirthIn):
    b.tob()
    return _compute_cached(_key(b))


# ----------------------------------------------------------------------------- view model for the pages
def _rows_dates(rows, kind='planet'):
    return [{'lords': [lord_name(x, kind) for x in r[0]], 'start': jd_to_date(r[1]), 'end': jd_to_date(r[2]),
             'years': round(r[3], 2)} for r in rows]


def view_model(res, hl, zone) -> dict:
    d, b = res.data, res.birth
    P = {p['name']: p for p in d['planets']}
    v = d.get('vimshottari') or {}
    md, ad, pd = v.get('current', (None, None, None))
    vargas = {}
    for f, vg in (d.get('vargas') or {}).items():
        vargas[f'D-{f}'] = {'name': vg['name'], 'lagna_sign': vg['lagna_sign'],
                            'signs': {str(s): items for s, items in vg['signs'].items()}}
    sb = (d.get('strength') or {}).get('shadbala') or {}
    av = d.get('ashtakavarga') or {}
    sat = d.get('saturn') or {}
    yg = d.get('yogas') or {'yogas': [], 'raja_yogas': []}
    seen, yogas = set(), []
    for r in yg['raja_yogas'] + yg['yogas']:
        if (r['name'], r['condition']) not in seen:
            seen.add((r['name'], r['condition']))
            yogas.append({'name': r['name'], 'chart': r['chart'], 'condition': r['condition'], 'effect': r['effect']})
    return {
        'birth': {'name': b.name, 'gender': b.gender, 'date': b.date.isoformat(), 'time': '%02d:%02d' % b.time[:2],
                  'place': b.place, 'lat': b.latitude, 'lon': b.longitude, 'tz_hours': b.tz_hours,
                  'zone': zone['zone'], 'dst': zone['dst']},
        'summary': {
            'lagna': {'sign': SIGNS[P['Lagna']['sign']], 'deg': dms(P['Lagna']['deg'], False),
                      'nakshatra': P['Lagna']['nakshatra'], 'pada': P['Lagna']['pada']},
            'moon': {'sign': SIGNS[P['Moon']['sign']], 'deg': dms(P['Moon']['deg'], False),
                     'nakshatra': P['Moon']['nakshatra'], 'pada': P['Moon']['pada'], 'dignity': P['Moon']['dignity']},
            'sun': {'sign': SIGNS[P['Sun']['sign']], 'deg': dms(P['Sun']['deg'], False),
                    'nakshatra': P['Sun']['nakshatra'], 'pada': P['Sun']['pada']},
            'running': [lord_name(x[0][-1], 'planet') for x in (md, ad, pd) if x],
            'running_until': jd_to_date(ad[2]) if ad else None,
        },
        'planets': [{'name': p['name'], 'short': p['short'], 'sign': SIGNS[p['sign']], 'deg': dms(p['deg'], False),
                     'nakshatra': p['nakshatra'], 'pada': p['pada'], 'navamsa': SIGNS[p['navamsa']],
                     'house': p['house'], 'dignity': p['dignity'], 'karaka': p['karaka'],
                     'retro': bool(p['retro'] and p['name'] not in ('Rahu', 'Ketu')), 'combust': p['combust']}
                    for p in d['planets']],
        'vargas': vargas,
        'dasha': {'mahadashas': [dict(x, now=bool(md and r[1] == md[1])) for x, r in
                                 zip(_rows_dates(v.get('mahadashas', [])), v.get('mahadashas', []))],
                  'antardashas': [dict(x, now=bool(ad and r[1] == ad[1])) for x, r in
                                  zip(_rows_dates(v.get('antardashas_current_md', [])), v.get('antardashas_current_md', []))],
                  'pratyantars': [dict(x, now=bool(pd and r[1] == pd[1])) for x, r in
                                  zip(_rows_dates(v.get('pratyantars_current_ad', [])), v.get('pratyantars_current_ad', []))],
                  'others': [{'name': o['name'], 'now': [lord_name(x, o['kind']) for x in o['current'][0][0]],
                              'start': jd_to_date(o['current'][0][1]), 'end': jd_to_date(o['current'][0][2])}
                             for o in d.get('other_dashas', []) if not o['error'] and o['current'][0]]},
        'sade_sati': [{'start': jd_to_date(a), 'end': jd_to_date(z)} for a, z in sat.get('sade_sati', [])],
        'strength': [{'planet': PLANETS[i], 'ratio': sb['ratio'][i], 'rupas': sb['rupas'][i],
                      'required': sb['required_rupas'][i]} for i in range(7)] if sb else [],
        'sav': av.get('sav'), 'bav': av.get('bav'),
        'yogas': yogas,
        'doshas': [{'name': r['name'], 'present': r['present'] if isinstance(r['present'], bool) else None,
                    'note': r['present'] if isinstance(r['present'], str) else ''} for r in d.get('doshas', [])],
        'panchanga': d.get('panchanga') or {},
        'karakas': d.get('karakas') or [],
        'highlights': hl,
        'transit': d.get('transit'),
        'errors': [k for k in res.errors if not k.endswith('_trace')],
    }


# ----------------------------------------------------------------------------- API
@app.get('/api/places')
def api_places(q: str = Query(min_length=2, max_length=60)):
    return {'results': places.search(q, 8)}


@app.post('/api/chart')
def api_chart(b: BirthIn):
    res, hl, zone = _chart(b)
    return view_model(res, hl, zone)


def _slug(s):
    return re.sub(r'[^A-Za-z0-9]+', '-', s).strip('-').lower() or 'kundli'


# Each PDF starts a headless Chrome (~200-300 MB). Cap how many run at once so a burst of
# downloads cannot exhaust a small server's RAM; extra requests wait their turn.
_PDF_SLOTS = threading.BoundedSemaphore(int(os.environ.get('PDF_CONCURRENCY', '2')))


@app.post('/api/download')
def api_download(b: BirthIn, format: str = Query(pattern='^(pdf|md|ai|prompts)$'), prompt: bool = True):
    res, hl, _ = _chart(b)
    base = f"{_slug(b.name)}-{b.date.isoformat()}"
    if format == 'ai':
        body = ai_md.render_ai(res, include_prompt=prompt, highlights=hl)
        return Response(body, media_type='text/markdown; charset=utf-8',
                        headers={'Content-Disposition': f'attachment; filename="{base}.kundli.ai.md"'})
    if format == 'prompts':
        return Response(prompts.prompt_pack_md(b.name), media_type='text/markdown; charset=utf-8',
                        headers={'Content-Disposition': f'attachment; filename="{base}.prompts.md"'})
    md = render(res)
    if format == 'md':
        return Response(md, media_type='text/markdown; charset=utf-8',
                        headers={'Content-Disposition': f'attachment; filename="{base}.md"'})
    from kundli.pdf import md_file_to_pdf
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f'{base}.md'
        src.write_text(md, encoding='utf-8')
        try:
            with _PDF_SLOTS:
                pdf = md_file_to_pdf(src)
        except RuntimeError as e:
            raise HTTPException(503, f'PDF is not available on this server: {e}')
        data = pdf.read_bytes()
    return Response(data, media_type='application/pdf',
                    headers={'Content-Disposition': f'attachment; filename="{base}.pdf"'})


@app.get('/api/prompts')
def api_prompts():
    return {'base': prompts.BASE_PROMPT,
            'lenses': [{'name': n, 'line': line, 'text': t} for n, line, t in prompts.LENSES],
            'topics': [{'topic': t, 'houses': h, 'karakas': k, 'charts': c, 'timing': tm, 'questions': qs}
                       for t, h, k, c, tm, qs in prompts.TOPICS],
            'general': prompts.GENERAL_QUESTIONS, 'count': prompts.question_count()}


@app.get('/api/health')
def health():
    return {'ok': True}


# ----------------------------------------------------------------------------- pages
# Pages are revalidated on every visit so a deploy shows up at once; /static assets carry ?v= versions.
PAGE_CACHE = {'Cache-Control': 'no-cache'}

@app.get('/')
def page_home():
    return FileResponse(STATIC / 'index.html', headers=PAGE_CACHE)


@app.get('/report')
def page_report():
    return FileResponse(STATIC / 'report.html', headers=PAGE_CACHE)


@app.get('/prompts')
def page_prompts():
    return FileResponse(STATIC / 'prompts.html', headers=PAGE_CACHE)


@app.get('/prompts.md')
def prompts_md():
    return PlainTextResponse(prompts.prompt_pack_md(), media_type='text/markdown; charset=utf-8')


# ----------------------------------------------------------------------------- SEO
SITE_URL = os.environ.get('SITE_URL', 'https://kundli.pradhumngupta.com').rstrip('/')


@app.get('/robots.txt')
def robots_txt():
    return PlainTextResponse(f"User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /report\n\n"
                             f"Sitemap: {SITE_URL}/sitemap.xml\n")


@app.get('/sitemap.xml')
def sitemap_xml():
    urls = ''.join(f'<url><loc>{SITE_URL}{p}</loc><changefreq>monthly</changefreq><priority>{pr}</priority></url>'
                   for p, pr in (('/', '1.0'), ('/prompts', '0.8')))
    return Response('<?xml version="1.0" encoding="UTF-8"?>'
                    f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
                    media_type='application/xml')


@app.get('/favicon.ico', include_in_schema=False)
def favicon():
    return FileResponse(STATIC / 'favicon.svg', media_type='image/svg+xml')


app.mount('/static', StaticFiles(directory=STATIC), name='static')


@app.on_event('startup')
def _warm():
    places.build_index()  # one-off, ~4 s the first time

    # The first chart loads the ephemeris and the calculation modules (~15 s on a small
    # server). Do that in the background now so the first visitor does not wait for it.
    def first_chart():
        try:
            _chart(BirthIn(name='warm-up', date=dt.date(2000, 1, 1), time='12:00', lat=28.61, lon=77.21))
        except Exception as e:  # never let a warm-up failure stop the server
            print(f'warm-up chart failed: {e}', file=sys.stderr)
    threading.Thread(target=first_chart, daemon=True).start()
