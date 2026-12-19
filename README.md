# Kundli generator (offline, Jagannatha-Hora compatible)

**Live website: https://kundli.pradhumngupta.com**

Generates a detailed Vedic birth-chart report (Markdown, optional JSON) for one person or a whole CSV
of people. It runs locally in about 0.4 s per chart with no API calls, and also as the website above.
Engine fixes for PyJHora: https://github.com/Pradhumn115/pyjhora-fixes

It uses [PyJHora](https://github.com/naturalstupid/PyJHora), an open-source Python port of the
Jagannatha Hora desktop software on the Swiss Ephemeris. jagannathahora.com appears to run the same
library on its server: its data fields (`arudha_padhas`, `chara_karakas`, `house_varnadas`, …) are
PyJHora's. `kundli/fixes.py` adds the configuration and bug fixes needed to reproduce the site's numbers.

## Setup

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Use

One person:

```bash
.venv/bin/python kundli_cli.py --name "Aarav Sharma" --date 1990-08-15 --time "2:30 PM" \
    --lat 28.6139 --lon 77.2090 --tz 5.5 --place "New Delhi"
```

Many people: a CSV with header `name,gender,date,time,lat,lon,tz,place` (see `examples_people.csv`):

```bash
.venv/bin/python kundli_cli.py --csv examples_people.csv --out reports/
```

Options: `--as-of YYYY-MM-DD` sets the date used for "running dasha" and transits (default today).
`--json` also saves the raw computed data. `--pdf` also writes a styled A4-landscape PDF (printed by
headless Google Chrome). To convert reports you already have: `.venv/bin/python kundli_cli.py --to-pdf reports/*.md`.

`tz` is the UTC offset **at the birth moment** (5.5 for India; for places with daylight saving, use the
offset that was in force on that date). Dates accept `YYYY-MM-DD` or `DD/MM/YYYY`; times accept `16:30`,
`4:30 PM` or `16:30:15`.

## Website

```bash
.venv/bin/uvicorn web.app:app --port 8000        # then open http://localhost:8000
```

Pages: home with the birth form (`/`), the report (`/report`) and the AI prompt library (`/prompts`).
The report has rule-based **chart highlights** (`kundli/insights.py`), each showing the chart facts it is
based on, plus downloads: PDF, full report text, the **AI-ready Markdown** (`kundli/ai_md.py`, with reading
rules and the base prompt) and the **prompt pack** (`kundli/prompts.py`: base prompt, 5 lenses, 11 topics,
40 questions).

Place search runs offline on the GeoNames data shipped with PyJHora (`kundli/places.py`). The time zone comes
from the coordinates and the birth date, so daylight saving and India's 1942–45 wartime +6:30 are handled.
Birth details stay in the browser tab (sessionStorage) and in server memory for the request; nothing is stored.

API: `GET /api/places?q=`, `POST /api/chart`, `POST /api/download?format=pdf|md|ai|prompts`, `GET /api/prompts`.

SEO: each page has a description, canonical URL, Open Graph and Twitter card tags (image: `web/static/og.png`), and the home page has schema.org JSON-LD. `/robots.txt` and `/sitemap.xml` are generated; set `SITE_URL` if the site moves to another domain. The report page is `noindex`.

Hosting: `docker build -t kundli . && docker run -p 8000:8000 kundli` (the image includes Chromium for PDFs).
Settings: `WEB_WORKERS` (processes, default 1), `PDF_CONCURRENCY` (Chrome renders per process, default 2),
`SITE_URL`, and `KUNDLI_CHROME_NO_SANDBOX=1` for hosts that block Chrome's sandbox.

The live site runs on a VPS behind Cloudflare. Every push to `main` runs `.github/workflows/deploy.yml`,
which calls `kundli-deploy` on the server: pull, build, start the new container next to the old one,
and switch only after it answers a real chart request.
Because PyJHora is AGPL-3.0, a public site must offer its full source code to users.

## What's in a report

Panchanga · planets with nakshatra/pada/navamsa/house/dignity/karaka · chara karakas · upagrahas
(Gulika, Maandi, Kaala…) · special lagnas · varnada lagnas · 14 sphutas · 36 sahams · **all 23 divisional
charts D-1…D-144** · bhava/graha/Surya/Chandra arudhas · argala · Vimshottari (MD/AD/PD) · 23 other graha
dashas + 17 rasi dashas · Shadbala, Bhava bala, Harsha/Pancha/Dwadasa-vargeeya, Vimsopaka/Vaiseshikamsa ·
Ashtakavarga (BAV, SAV, reduced BAV, pindas) · yogas, raja yogas, doshas · Sade Sati and Saturn 4th/8th
transits · a transit snapshot.

## Accuracy

The engine was checked against values captured from jagannathahora.com (the comparison script is kept out of this repository because it uses a real person's chart).

| Matches the site exactly | Differs (PyJHora's own formulas) |
|---|---|
| Planets, Lagna, nakshatra/pada · all 23 vargas (276/276 cells) · 11 upagrahas · 9 special lagnas · 14 sphutas · 12 varnadas · karakas · all arudhas · BAV/SAV · graha pinda · Vimshottari MD/AD/PD (27/27) · Sade Sati · Sthana/Dig/Cheshta/Naisargika bala · Harsha · Vimsopaka | Kaala and Drik bala (so Shadbala totals) · Bhava bala · Rasi pinda · 10 of 36 sahams (night births) · Aayu, Tara, Karaka, Rashmi dashas (and start dates of Kaala, Moola, Shashtisama) |

A second, independent chart (post-sunset birth, Mumbai) matched 47/47 positions.

## Fixes applied on top of PyJHora 5.0.6 (`kundli/fixes.py`)

1. **Night-birth upagrahas (bug).** Gulika, Maandi, Kaala, Mrityu, Artha-praharaka and Yama-ghantaka
   for births before sunrise or after sunset counted the night from today's sunrise and used the wrong
   night length.
2. **Pre-sunrise special lagnas (bug).** Bhava, Hora, Ghati and Vighati lagnas must count from the
   previous sunrise, which is the start of the Vedic day.
3. Pranapada uses the Sun at birth together with the Vedic-day vighatis (the site's convention).
4. Dig bala uses equal-house cardinal points from the Lagna.
5. **`sodhaya_pindas()` changes its input BAV in place (bug).** The engine passes it a copy.
6. Configuration: Lahiri ayanamsa (the library default TRUE_PUSHYA also crashes on the true node),
   mean node, and a mean-sidereal dasha year (`GREGORIAN_YEAR` is silently ignored, which is a bug).

Also found: `jhora.horoscope.main.Horoscope` crashes in 5.0.6 (`drik.vaara()` is called without
`place`). The engine uses `jhora.horoscope.info.Horoscope`.

## Layout

```
kundli_cli.py          command line (single / CSV batch)
kundli/fixes.py        configuration + PyJHora corrections (import first)
kundli/engine.py       birth -> structured dict
kundli/render.py       dict -> Markdown report
tests/validate_against_site.py + site_reference_vargas_sahams.json
```
