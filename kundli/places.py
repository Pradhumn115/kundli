"""Offline place search and historical time-zone lookup.

Place data: the GeoNames extract shipped inside PyJHora (places with 500+ people, ~744k rows).
It is indexed once into a local SQLite file, so no birth place ever leaves this server.
Time zone: timezonefinder gives the IANA zone for the coordinates; zoneinfo then gives the
UTC offset that was in force at the birth moment (daylight saving and historical changes included).
"""
from __future__ import annotations

import csv
import datetime as dt
import sqlite3
import threading
import unicodedata
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import jhora

DATA_DIR = Path(__file__).resolve().parent.parent / 'data'
DB_PATH = DATA_DIR / 'places.sqlite'
SOURCE = Path(jhora.__file__).parent / 'data' / 'geonames_places_500_IN.csv'
BIG = Path(jhora.__file__).parent / 'data' / 'geonames_places_5k.csv'  # places with 5,000+ people
_lock = threading.Lock()


def _fold(s: str) -> str:
    s = unicodedata.normalize('NFKD', s or '')
    return ''.join(c for c in s if not unicodedata.combining(c)).lower().strip()


def build_index(force: bool = False) -> Path:
    with _lock:
        if DB_PATH.exists() and not force:
            return DB_PATH
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = DB_PATH.with_suffix('.tmp')
        tmp.unlink(missing_ok=True)
        con = sqlite3.connect(tmp)
        con.execute('CREATE TABLE places(id INTEGER PRIMARY KEY, name TEXT, key TEXT, state TEXT, '
                    'country TEXT, lat REAL, lon REAL, big INTEGER)')
        with open(BIG, newline='', encoding='utf-8-sig') as f:
            big = {(r['place_name'].strip(), r['country'].strip()) for r in csv.DictReader(f)}
        con.execute('CREATE TABLE alt(key TEXT, place_id INTEGER)')
        rows, alts = [], []
        with open(SOURCE, newline='', encoding='utf-8-sig') as f:
            for i, r in enumerate(csv.DictReader(f)):
                name = r['place_name'].strip()
                rows.append((i, name, _fold(name), r['state'].strip(), r['country'].strip(),
                             float(r['latitude']), float(r['longitude']),
                             1 if (name, r['country'].strip()) in big else 0))
                for a in {_fold(a) for a in (r.get('alternate_names') or '').split('|')}:
                    if a and a != _fold(name) and a.isascii() and len(a) < 60:
                        alts.append((a, i))
        con.executemany('INSERT INTO places VALUES (?,?,?,?,?,?,?,?)', rows)
        con.executemany('INSERT INTO alt VALUES (?,?)', alts)
        con.execute('CREATE INDEX ix_key ON places(key)')
        con.execute('CREATE INDEX ix_alt ON alt(key)')
        con.commit()
        con.close()
        tmp.replace(DB_PATH)
        return DB_PATH


@lru_cache(maxsize=1)
def _con() -> sqlite3.Connection:
    build_index()
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def search(q: str, limit: int = 8) -> list[dict]:
    """Prefix search on the place name (and its alternate spellings). India listed first."""
    key = _fold(q)
    if len(key) < 2:
        return []
    like = key.replace('%', '').replace('_', '') + '%'
    # match: 0 exact name, 1 name prefix, 2 exact alternate spelling, 3 alternate prefix
    sql = """
      SELECT p.*, CASE WHEN p.key = :k THEN 0 ELSE 1 END AS m FROM places p WHERE p.key LIKE :like
      UNION ALL
      SELECT p.*, CASE WHEN a.key = :k THEN 2 ELSE 3 END AS m FROM alt a JOIN places p ON p.id = a.place_id
      WHERE a.key LIKE :like AND (a.key = :k OR p.big = 1)
    """
    rows = _con().execute(
        f'SELECT * FROM ({sql}) ORDER BY (m = 0) DESC, big DESC, (country = "India") DESC, m, length(name), name '
        f'LIMIT :n', {'k': key, 'like': like, 'n': limit * 4}).fetchall()
    out, seen = [], set()
    for r in rows:
        ident = (r['name'], r['state'], r['country'])
        if ident in seen:
            continue
        seen.add(ident)
        out.append({'name': r['name'], 'state': r['state'], 'country': r['country'],
                    'lat': round(r['lat'], 5), 'lon': round(r['lon'], 5),
                    'label': ', '.join(x for x in (r['name'], r['state'], r['country']) if x)})
        if len(out) >= limit:
            break
    return out


@lru_cache(maxsize=1)
def _tzfinder():
    from timezonefinder import TimezoneFinder
    return TimezoneFinder()


def timezone_at(lat: float, lon: float, date: dt.date, time: tuple) -> dict:
    """IANA zone and the UTC offset (hours) in force at that local date and time."""
    name = _tzfinder().timezone_at(lat=lat, lng=lon) or 'UTC'
    local = dt.datetime(date.year, date.month, date.day, *[int(x) for x in time][:3], tzinfo=ZoneInfo(name))
    off = local.utcoffset().total_seconds() / 3600.0
    return {'zone': name, 'offset_hours': off, 'dst': bool(local.dst())}
