#!/usr/bin/env python3
"""Generate detailed Vedic kundli reports (Markdown) — one person or a CSV batch.

Single person:
  .venv/bin/python kundli_cli.py --name "Aarav Sharma" --date 1990-08-15 --time 14:30 \
      --lat 28.6139 --lon 77.2090 --tz 5.5 --place "New Delhi"

Batch (CSV with header: name,gender,date,time,lat,lon,tz,place):
  .venv/bin/python kundli_cli.py --csv people.csv --out reports/

Options: --as-of YYYY-MM-DD (date used for "running dasha"/transits; default today),
         --json (also write the raw computed data as .json), --pdf (also write a PDF; needs Google Chrome)
Convert existing reports:  .venv/bin/python kundli_cli.py --to-pdf reports/*.md
"""
import argparse
import contextlib
import csv
import datetime as dt
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

with contextlib.redirect_stdout(io.StringIO()):  # PyJHora prints sys.path noise on import
    from kundli.engine import Birth, compute
    from kundli.render import render


def parse_time(s: str):
    s = s.strip().upper()
    pm, am = s.endswith('PM'), s.endswith('AM')
    s = s.replace('AM', '').replace('PM', '').strip()
    parts = [int(x) for x in s.split(':')]
    while len(parts) < 3:
        parts.append(0)
    h, m, sec = parts[:3]
    if pm and h < 12:
        h += 12
    if am and h == 12:
        h = 0
    return (h, m, sec)


def parse_date(s: str) -> dt.date:
    s = s.strip()
    for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%d.%m.%Y'):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Unrecognised date '{s}'. Use YYYY-MM-DD or DD/MM/YYYY.")


def slug(s: str) -> str:
    return re.sub(r'[^A-Za-z0-9]+', '_', s).strip('_') or 'kundli'


def _default(o):
    if isinstance(o, (dt.date, dt.datetime)):
        return o.isoformat()
    if isinstance(o, (set, tuple)):
        return list(o)
    return str(o)


def run_one(birth: Birth, out_dir: Path, as_of: dt.date, want_json: bool, want_pdf: bool = False) -> Path:
    with contextlib.redirect_stdout(io.StringIO()):
        res = compute(birth, as_of=as_of)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = f"{slug(birth.name)}_{birth.date.isoformat()}"
    md_path = out_dir / f"{base}.md"
    md_path.write_text(render(res), encoding='utf-8')
    if want_json:
        data = {k: v for k, v in res.data.items()}
        data['vargas'] = {str(k): v for k, v in data.get('vargas', {}).items()}
        (out_dir / f"{base}.json").write_text(json.dumps(data, default=_default, indent=1), encoding='utf-8')
    if want_pdf:
        from kundli.pdf import md_file_to_pdf
        md_file_to_pdf(md_path)
    errs = [k for k in res.errors if not k.endswith('_trace')]
    print(f"✓ {birth.name}: {md_path}" + (f"  (sections failed: {', '.join(errs)})" if errs else ''))
    return md_path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--csv', help='CSV file: name,gender,date,time,lat,lon,tz,place')
    ap.add_argument('--name'); ap.add_argument('--gender', default='')
    ap.add_argument('--date', help='YYYY-MM-DD or DD/MM/YYYY')
    ap.add_argument('--time', help='HH:MM[:SS] (24h) or 4:45 AM')
    ap.add_argument('--lat', type=float); ap.add_argument('--lon', type=float)
    ap.add_argument('--tz', type=float, help='UTC offset in hours at birth, e.g. 5.5 for IST')
    ap.add_argument('--place', default='')
    ap.add_argument('--out', default='reports', help='output folder (default: reports/)')
    ap.add_argument('--as-of', help='reference date for running periods (default: today)')
    ap.add_argument('--json', action='store_true', help='also write raw data as JSON')
    ap.add_argument('--pdf', action='store_true', help='also write a PDF of each report (needs Google Chrome)')
    ap.add_argument('--to-pdf', nargs='+', metavar='REPORT.md', help='only convert existing .md reports to PDF')
    a = ap.parse_args(argv)
    if a.to_pdf:
        from kundli.pdf import md_file_to_pdf
        for f in a.to_pdf:
            print(f"✓ {md_file_to_pdf(Path(f))}")
        return 0
    as_of = parse_date(a.as_of) if a.as_of else dt.date.today()
    out = Path(a.out)

    births = []
    if a.csv:
        with open(a.csv, newline='', encoding='utf-8-sig') as f:
            for i, row in enumerate(csv.DictReader(f), start=2):
                row = {k.strip().lower(): (v or '').strip() for k, v in row.items() if k}
                try:
                    births.append(Birth(name=row['name'], gender=row.get('gender', ''),
                                        date=parse_date(row['date']), time=parse_time(row['time']),
                                        latitude=float(row['lat']), longitude=float(row['lon']),
                                        tz_hours=float(row['tz']), place=row.get('place', '')))
                except (KeyError, ValueError) as e:
                    print(f"✗ CSV line {i}: {e}", file=sys.stderr)
    else:
        missing = [n for n in ('name', 'date', 'time', 'lat', 'lon', 'tz') if getattr(a, n) is None]
        if missing:
            ap.error('missing --' + ', --'.join(missing) + ' (or use --csv)')
        births.append(Birth(name=a.name, gender=a.gender, date=parse_date(a.date), time=parse_time(a.time),
                            latitude=a.lat, longitude=a.lon, tz_hours=a.tz, place=a.place))

    failures = 0
    for b in births:
        try:
            run_one(b, out, as_of, a.json, a.pdf)
        except Exception as e:
            failures += 1
            print(f"✗ {b.name}: {type(e).__name__}: {e}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
