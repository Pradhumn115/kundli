"""Kundli calculation engine: birth details -> one structured dict.

Built on PyJHora (Swiss Ephemeris) with the corrections in fixes.py so the
numbers match jagannathahora.com (Lahiri, mean node, equal-house dig bala...).
"""
from __future__ import annotations

import copy
import datetime as _dt
import importlib
import inspect
import re
import traceback
from dataclasses import dataclass, field

from kundli import fixes  # noqa: F401  -- must be first: config + patches

import swisseph as swe
from jhora import const, utils
from jhora.panchanga import drik
from jhora.horoscope.chart import arudhas, ashtakavarga, charts, dosha, house, raja_yoga, strength, yoga

SIGNS = ['Aries', 'Taurus', 'Gemini', 'Cancer', 'Leo', 'Virgo',
         'Libra', 'Scorpio', 'Sagittarius', 'Capricorn', 'Aquarius', 'Pisces']
SIGN_SHORT = ['Ar', 'Ta', 'Ge', 'Cn', 'Le', 'Vi', 'Li', 'Sc', 'Sg', 'Cp', 'Aq', 'Pi']
PLANETS = ['Sun', 'Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn', 'Rahu', 'Ketu']
PLANET_SHORT = ['Su', 'Mo', 'Ma', 'Me', 'Ju', 'Ve', 'Sa', 'Ra', 'Ke']
OUTER = [('Uranus', 'Ur', swe.URANUS), ('Neptune', 'Ne', swe.NEPTUNE), ('Pluto', 'Pl', swe.PLUTO)]
NAKSHATRAS = ['Ashwini', 'Bharani', 'Krittika', 'Rohini', 'Mrigashira', 'Ardra', 'Punarvasu', 'Pushya',
              'Ashlesha', 'Magha', 'Purva Phalguni', 'Uttara Phalguni', 'Hasta', 'Chitra', 'Swati',
              'Vishakha', 'Anuradha', 'Jyeshtha', 'Mula', 'Purva Ashadha', 'Uttara Ashadha', 'Shravana',
              'Dhanishta', 'Shatabhisha', 'Purva Bhadrapada', 'Uttara Bhadrapada', 'Revati']
KARAKAS = [('AK', 'Atma Karaka', 'Soul'), ('AmK', 'Amatya Karaka', 'Career'), ('BK', 'Bhratri Karaka', 'Siblings'),
           ('MK', 'Matri Karaka', 'Mother'), ('PiK', 'Pitri Karaka', 'Father'), ('PK', 'Putra Karaka', 'Children'),
           ('GK', 'Jnaati Karaka', 'Relatives'), ('DK', 'Dara Karaka', 'Spouse')]
DIGNITY = {5: 'Own sign', 4: 'Exalted', 3: 'Friend', 2: 'Neutral', 1: 'Enemy', 0: 'Debilitated'}
VARGA_NAMES = {1: 'Rasi', 2: 'Hora', 3: 'Drekkana', 4: 'Chaturthamsa', 5: 'Panchamsa', 6: 'Shashthamsa',
               7: 'Saptamsa', 8: 'Ashtamsa', 9: 'Navamsa', 10: 'Dasamsa', 11: 'Rudramsa', 12: 'Dwadasamsa',
               16: 'Shodasamsa', 20: 'Vimsamsa', 24: 'Chaturvimsamsa', 27: 'Nakshatramsa', 30: 'Trimsamsa',
               40: 'Khavedamsa', 45: 'Akshavedamsa', 60: 'Shashtiamsa', 81: 'Nava-Navamsa',
               108: 'Ashtottaramsa', 144: 'Dwadas-Dwadasamsa'}
UPAGRAHA_NAMES = {'Dm': 'Dhuma', 'Vp': 'Vyatipata', 'Pv': 'Parivesha', 'Ic': 'Indra Chapa', 'Uk': 'Upaketu',
                  'Kl': 'Kaala', 'Mr': 'Mrityu', 'Ap': 'Artha Prahara', 'Yg': 'Yama Ghantaka',
                  'Gk': 'Gulika', 'Md': 'Maandi'}
SPECIAL_LAGNA_NAMES = {'PL': 'Pranapada Lagna', 'IL': 'Indu Lagna', 'BBL': 'Bhrigu Bindhu Lagna', 'SL': 'Sree Lagna',
                       'KL': 'Kunda Lagna', 'BL': 'Bhava Lagna', 'HL': 'Hora Lagna', 'GL': 'Ghati Lagna',
                       'VL': 'Vighati Lagna'}
VARNADA_MEANING = ['Self', 'Wealth', 'Siblings', 'Property', 'Children', 'Health', 'Spouse', 'Longevity',
                   'Fortune', 'Career', 'Gains', 'Moksha']
SAHAM_MEANING = {
    'punya': 'Fortune & good deeds', 'vidya': 'Education', 'yasas': 'Fame', 'mitra': 'Friends',
    'mahatmaya': 'Greatness', 'asha': 'Hopes & desires', 'samartha': 'Capability', 'bhratri': 'Siblings',
    'gaurava': 'Respect', 'pithri': 'Father', 'rajya': 'Power/authority', 'maathri': 'Mother',
    'puthra': 'Children', 'jeeva': 'Life & vitality', 'karma': 'Career', 'roga': 'Disease',
    'kali': 'Discord', 'sastra': 'Weapons/danger', 'bandhu': 'Relatives', 'mrithyu': 'Death',
    'paradesa': 'Foreign lands', 'artha': 'Wealth', 'paradara': 'Extramarital affairs', 'vanika': 'Trade',
    'karyasiddhi': 'Success', 'vivaha': 'Marriage', 'santapa': 'Sorrow', 'sraddha': 'Faith',
    'preethi': 'Love', 'jadya': 'Lethargy', 'vyaapaara': 'Business', 'sathru': 'Enemies',
    'jalapatna': 'Water dangers', 'bandhana': 'Confinement', 'apamrithyu': 'Untimely death',
    'laabha': 'Gains'}
SPHUTA_NAMES = {'tri': 'Tri Sphuta', 'chatur': 'Chatur Sphuta', 'pancha': 'Pancha Sphuta',
                'prana': 'Prana Sphuta', 'deha': 'Deha Sphuta', 'mrityu': 'Mrityu Sphuta',
                'sookshma_tri': 'Sookshma Tri Sphuta', 'beeja': 'Beeja Sphuta', 'kshetra': 'Kshetra Sphuta',
                'tithi': 'Tithi Sphuta', 'yoga': 'Yoga Sphuta', 'rahu_tithi': 'Rahu Tithi Sphuta',
                'yogi': 'Yogi Sphuta', 'avayogi': 'Avayogi Sphuta'}

GRAHA_DASHAS = [  # (module, display name, what the lords are)
    ('vimsottari', 'Vimshottari', 'planet'), ('ashtottari', 'Ashtottari', 'planet'), ('yogini', 'Yogini', 'planet'),
    ('shodasottari', 'Shodasottari', 'planet'), ('dwadasottari', 'Dwadasottari', 'planet'),
    ('panchottari', 'Panchottari', 'planet'), ('sataatbika', 'Satabdika', 'planet'),
    ('chathuraaseethi_sama', 'Chaturaaseeti Sama', 'planet'), ('shastihayani', 'Shashtisama', 'planet'),
    ('shattrimsa_sama', 'Shattrimsa Sama', 'planet'), ('dwisatpathi', 'Dwisatpathi', 'planet'),
    ('kaala', 'Kaala', 'planet'), ('buddhi_gathi', 'Buddhi Gathi', 'planet'), ('naisargika', 'Naisargika', 'planet'),
    ('aayu', 'Aayu', 'planet'), ('tara', 'Tara', 'planet'), ('karaka', 'Karaka', 'planet'),
    ('tithi_ashtottari', 'Tithi Ashtottari', 'planet'), ('tithi_yogini', 'Tithi Yogini', 'planet'),
    ('karana_chathuraaseethi_sama', 'Karana Chaturaaseeti Sama', 'planet'),
    ('saptharishi_nakshathra', 'Saptharishi Nakshatra', 'nakshatra'),
    ('yoga_vimsottari', 'Yoga Vimshottari', 'planet'), ('moola', 'Moola Graha', 'planet'),
    ('rashmi', 'Rashmi', 'planet'),
]
RASI_DASHAS = [
    ('narayana', 'Narayana'), ('chara', 'Chara (Jaimini)'), ('kendradhi_rasi', 'Kendradhi Rasi'),
    ('sudasa', 'Sudasa'), ('drig', 'Drig'), ('nirayana', 'Niryana Shoola'), ('shoola', 'Shoola'),
    ('sthira', 'Sthira'), ('mandooka', 'Mandooka'), ('lagnamsaka', 'Lagnamsaka'),
    ('padhanadhamsa', 'Padhanadhamsa'), ('tara_lagna', 'Tara Lagna'), ('chakra', 'Chakra'),
    ('trikona', 'Trikona'), ('paryaaya', 'Paryaaya'), ('varnada', 'Varnada'), ('brahma', 'Brahma'),
]


@dataclass
class Birth:
    name: str
    date: _dt.date
    time: tuple  # (h, m, s) local clock time
    latitude: float
    longitude: float
    tz_hours: float  # e.g. 5.5 for IST
    place: str = ''
    gender: str = ''


@dataclass
class Result:
    birth: Birth
    data: dict = field(default_factory=dict)
    errors: dict = field(default_factory=dict)


# ----------------------------------------------------------------------------- helpers
def dms(deg_in_sign: float, seconds=True) -> str:
    """Truncated D°MM'SS" (truncation matches the site's display)."""
    total = int(deg_in_sign * 3600 + 1e-6)
    d, m, s = total // 3600, (total % 3600) // 60, total % 60
    return f"{d}°{m:02d}'{s:02d}\"" if seconds else f"{d}°{m:02d}'"


def nak_info(abs_long: float):
    n, pada, _ = drik.nakshatra_pada(abs_long % 360)
    return NAKSHATRAS[n - 1], pada


def jd_to_date(jd_local: float) -> str:
    y, m, d, fh = drik.jd_to_gregorian(jd_local)
    return f"{y:04d}-{m:02d}-{d:02d}"


def lord_name(x, kind):
    if isinstance(x, (tuple, list)) and len(x) == 2 and isinstance(x[0], str):  # karaka dasha: ('atma_karaka', 7)
        return f"{lord_name(x[1], 'planet')} ({x[0].replace('_', ' ').title()})"
    if isinstance(x, int):
        if kind == 'sign':
            return SIGNS[x % 12]
        if kind == 'nakshatra':
            return NAKSHATRAS[x % 27]
        if 0 <= x < len(PLANETS):
            return PLANETS[x]
        if x == const._ascendant_symbol:
            return 'Lagna'
        return str(x)
    if x == const._ascendant_symbol:
        return 'Lagna'
    return str(x)


def _call(func, *args, **kwargs):
    params = inspect.signature(func).parameters
    if not any(p.kind == p.VAR_KEYWORD for p in params.values()):
        kwargs = {k: v for k, v in kwargs.items() if k in params}
    return func(*args, **kwargs)


def _norm_dasha_rows(rows, start_jd_hint=None):
    """Return [(lords_tuple, start_jd, end_jd_or_None, duration_years)]."""
    out = []
    for r in rows:
        lords = r[0] if isinstance(r[0], (tuple, list)) else (r[0],)
        if isinstance(r[1], (int, float)) and len(r) >= 4:
            out.append((tuple(lords), float(r[1]), float(r[2]), float(r[3])))
        else:
            y, m, d, fh = r[1]
            sj = swe.julday(int(y), int(m), int(d), float(fh))
            out.append((tuple(lords), sj, None, float(r[-1])))
    for i in range(len(out) - 1):
        if out[i][2] is None:
            out[i] = (out[i][0], out[i][1], out[i + 1][1], out[i][3])
    if out and out[-1][2] is None:
        lj, sj, _, dur = out[-1]
        out[-1] = (lj, sj, sj + dur * const.average_gregorian_year, dur)
    return out


# Dasha year length.  Candidates checked against jagannathahora.com: MEAN_TROPICAL_YEAR matches all
# antardashas but drifts 2 days by 2100; MEAN_SIDEREAL_YEAR is tested in tests/validate_against_site.py.
# (PyJHora silently ignores GREGORIAN_YEAR and falls back to TRUE_TROPICAL_YEAR.)
DASHA_YEAR = const.DHASA_YEAR_DURATION.MEAN_SIDEREAL_YEAR


def _get_dasha(mod_path, dob, tob, place, level):
    mod = importlib.import_module(mod_path)
    func = getattr(mod, 'get_dhasa_antardhasa')
    year = DASHA_YEAR
    attempts = [
        dict(dhasa_level_index=level, return_exact_bounds=True, dhasa_duration_type=year),
        dict(dhasa_level_index=level, dhasa_duration_type=year),
        dict(dhasa_level_index=level),
    ]
    params = inspect.signature(func).parameters
    last = None
    for kw in attempts:
        kw = {k: v for k, v in kw.items() if k in params}
        try:
            res = func(dob, tob, place, **kw)
            break
        except TypeError as e:
            last = e
    else:
        raise last
    rows = res[1] if isinstance(res, tuple) and len(res) == 2 and isinstance(res[1], list) else res
    return _norm_dasha_rows(rows)


def _section(result: Result, key: str, fn):
    try:
        result.data[key] = fn()
    except Exception as e:  # keep going: one failing section must not kill a batch run
        result.errors[key] = f"{type(e).__name__}: {e}"
        result.errors[key + '_trace'] = traceback.format_exc(limit=3)


# ----------------------------------------------------------------------------- main
def compute(b: Birth, as_of: _dt.date | None = None, full_dasha_list=False) -> Result:
    as_of = as_of or _dt.date.today()
    R = Result(b)
    dob = drik.Date(b.date.year, b.date.month, b.date.day)
    tob = tuple(int(x) for x in b.time) + (0,) * (3 - len(b.time))
    place = drik.Place(b.place or 'Birth place', b.latitude, b.longitude, b.tz_hours)
    jd = utils.julian_day_number(dob, tob)  # LOCAL Julian day, as PyJHora expects
    jd_utc = jd - b.tz_hours / 24.0
    as_of_jd = swe.julday(as_of.year, as_of.month, as_of.day, 12.0)
    R.data['meta'] = {'jd_local': jd, 'ayanamsa': 'Lahiri', 'ayanamsa_value': drik.get_ayanamsa_value(jd_utc),
                      'nodes': 'Mean', 'as_of': as_of.isoformat(), 'fixes': fixes.APPLIED_FIXES}

    d1_all = dict(charts.divisional_chart(jd, place, 1, exclude_non_planets=False))
    d9_all = dict(charts.divisional_chart(jd, place, 9, exclude_non_planets=False))
    pp = charts.divisional_chart(jd, place, 1)  # Lagna + 9 grahas
    lagna_sign = pp[0][1][0]
    outer_rasi = []
    for nm, sh, pid in OUTER:
        lon = drik.sidereal_longitude(jd_utc, pid)
        outer_rasi.append([sh, (int(lon // 30), lon % 30)])

    # ---------------------------------------------------------------- panchanga
    def _panchanga():
        from jhora.horoscope.info import Horoscope
        h = Horoscope(latitude=b.latitude, longitude=b.longitude, timezone_offset=b.tz_hours,
                      date_in=dob, birth_time=f"{tob[0]}:{tob[1]}:{tob[2]}", language='en')
        keep = {}
        for k, v in h.calendar_info.items():
            k2 = k.rstrip(':').strip()
            if k2 in ('Place', 'Latitude', 'Longitude', 'Timezone Offset', 'Report Date', 'Calcuation Type'):
                continue
            keep[k2] = re.sub(r'[☀-⟿\U0001F300-\U0001FAFF♈-♓︎]', '', str(v)).replace('  ', ' ').strip()
        return keep
    _section(R, 'panchanga', _panchanga)

    # ---------------------------------------------------------------- planets
    def _planets():
        retro = set(charts.planets_in_retrograde(pp))
        combust = set(charts.planets_in_combustion(pp))
        karaka_order = house.chara_karakas(pp)
        karaka_of = {p: KARAKAS[i][0] for i, p in enumerate(karaka_order)}
        rows = []
        for key, (s, l) in pp:
            absl = s * 30 + l
            nak, pada = nak_info(absl)
            if key == const._ascendant_symbol:
                name, short, dig = 'Lagna', 'As', ''
            else:
                name, short = PLANETS[key], PLANET_SHORT[key]
                dig = DIGNITY.get(const.house_strengths_of_planets[key][s], '') if key < 7 else ''
            rows.append({
                'key': key, 'name': name, 'short': short, 'sign': s, 'deg': l, 'abs': absl,
                'nakshatra': nak, 'pada': pada, 'navamsa': d9_all[key][0],
                'house': (s - lagna_sign) % 12 + 1,
                'retro': key in retro or key in (7, 8), 'combust': key in combust,
                'karaka': karaka_of.get(key, ''), 'dignity': dig,
            })
        for (nm, sh, _), (_, (s, l)) in zip(OUTER, outer_rasi):
            nak, pada = nak_info(s * 30 + l)
            d9 = charts.divisional_positions_from_rasi_positions([[sh, (s, l)]], 9)[0][1][0]
            rows.append({'key': sh, 'name': nm, 'short': sh, 'sign': s, 'deg': l, 'abs': s * 30 + l,
                         'nakshatra': nak, 'pada': pada, 'navamsa': d9, 'house': (s - lagna_sign) % 12 + 1,
                         'retro': False, 'combust': False, 'karaka': '', 'dignity': ''})
        return rows
    _section(R, 'planets', _planets)

    def _karakas():
        order = house.chara_karakas(pp)
        return [{'code': KARAKAS[i][0], 'name': KARAKAS[i][1], 'meaning': KARAKAS[i][2], 'planet': PLANETS[p]}
                for i, p in enumerate(order)]
    _section(R, 'karakas', _karakas)

    # ---------------------------------------------------------------- other chart points
    def _points(keys_names):
        rows = []
        for k, nm in keys_names:
            if k not in d1_all:
                continue
            s, l = d1_all[k]
            nak, pada = nak_info(s * 30 + l)
            rows.append({'key': k, 'name': nm, 'sign': s, 'deg': l, 'nakshatra': nak, 'pada': pada,
                         'navamsa': d9_all[k][0] if k in d9_all else None})
        return rows
    _section(R, 'upagrahas', lambda: _points(list(UPAGRAHA_NAMES.items())))
    _section(R, 'special_lagnas', lambda: _points(list(SPECIAL_LAGNA_NAMES.items())))
    _section(R, 'varnadas', lambda: [dict(r, meaning=VARNADA_MEANING[i]) for i, r in
                                     enumerate(_points([(f'V{i}', f'V{i}') for i in range(1, 13)]))])
    _section(R, 'sphutas', lambda: _points([(k, SPHUTA_NAMES.get(v, v)) for k, v in utils._sphutas.items()]))
    _section(R, 'sahams', lambda: [dict(r, meaning=SAHAM_MEANING.get(utils._sahams[r['key']], '')) for r in
                                   _points([(k, v.capitalize() + ' Saham') for k, v in utils._sahams.items()])])

    # ---------------------------------------------------------------- divisional charts
    def _vargas():
        out = {}
        for f in [x for x in const.division_chart_factors if x in VARGA_NAMES]:
            vp = charts.divisional_chart(jd, place, f)
            vo = charts.divisional_positions_from_rasi_positions(outer_rasi, f)
            signs = {i: [] for i in range(12)}
            for key, (s, l) in vp:
                short = 'As' if key == const._ascendant_symbol else PLANET_SHORT[key]
                if key == 6 and 6 in charts.planets_in_retrograde(pp):
                    short = '(Sa)'
                signs[s].append(f"{short}{int(l)}")
            for key, (s, l) in vo:
                signs[s].append(f"{key}{int(l)}")
            try:
                ba = arudhas.bhava_arudhas_from_planet_positions(vp)
                for i, s in enumerate(ba):
                    signs[s].append('AL' if i == 0 else 'UL' if i == 11 else f'A{i + 1}')
            except Exception:
                pass
            out[f] = {'name': VARGA_NAMES[f], 'lagna_sign': vp[0][1][0], 'signs': signs,
                      'positions': {('As' if k == const._ascendant_symbol else PLANET_SHORT[k]): (s, l)
                                    for k, (s, l) in vp}}
        return out
    _section(R, 'vargas', _vargas)

    # ---------------------------------------------------------------- arudhas / argala
    def _arudhas():
        ba = arudhas.bhava_arudhas_from_planet_positions(pp)
        ga = arudhas.graha_arudhas_from_planet_positions(pp)
        return {
            'bhava': [{'pada': 'AL (A1)' if i == 0 else 'UL (A12)' if i == 11 else f'A{i + 1}', 'sign': s}
                      for i, s in enumerate(ba)],
            'graha': [{'of': ('Lagna' if i == 0 else PLANETS[i - 1]), 'sign': s[0] if isinstance(s, (tuple, list)) else s}
                      for i, s in enumerate(ga)],
            'surya': arudhas.surya_arudhas_from_planet_positions(pp),
            'chandra': arudhas.chandra_arudhas_from_planet_positions(pp),
        }
    _section(R, 'arudhas', _arudhas)

    def _argala():
        h2p = utils.get_house_planet_list_from_planet_positions(pp)
        arg, vir = house.get_argala(h2p)

        def names(cell):
            return ', '.join(PLANETS[int(x)] for x in cell.split('/') if x.strip().isdigit()) or '—'
        rows = []
        for r in range(12):
            rows.append({'house': r + 1, 'sign': (lagna_sign + r) % 12,
                         'argala': [names(c) for c in arg[r]], 'virodhargala': [names(c) for c in vir[r]]})
        return rows
    _section(R, 'argala', _argala)

    # ---------------------------------------------------------------- dashas
    def _vimshottari():
        base = 'jhora.horoscope.dhasa.graha.vimsottari'
        md = _get_dasha(base, dob, tob, place, 1)
        ad = _get_dasha(base, dob, tob, place, 2)
        pd = _get_dasha(base, dob, tob, place, 3)
        cur_md = next((r for r in md if r[1] <= as_of_jd < r[2]), None)
        cur_ad = next((r for r in ad if r[1] <= as_of_jd < r[2]), None)
        return {
            'balance_at_birth': md[0],
            'mahadashas': md,
            'antardashas_current_md': [r for r in ad if cur_md and r[0][0] == cur_md[0][0] and cur_md[1] - 1 <= r[1] < cur_md[2]],
            'pratyantars_current_ad': [r for r in pd if cur_ad and r[0][:2] == cur_ad[0][:2] and cur_ad[1] - 1 <= r[1] < cur_ad[2]],
            'all_antardashas': ad,
            'current': (cur_md, cur_ad, next((r for r in pd if r[1] <= as_of_jd < r[2]), None)),
        }
    _section(R, 'vimshottari', _vimshottari)

    def _other_dashas():
        out = []
        for mod, title, kind in GRAHA_DASHAS[1:]:
            try:
                l1 = _get_dasha('jhora.horoscope.dhasa.graha.' + mod, dob, tob, place, 1)
                l2 = _get_dasha('jhora.horoscope.dhasa.graha.' + mod, dob, tob, place, 2)
                cur1 = next((r for r in l1 if r[1] <= as_of_jd < r[2]), None)
                cur2 = next((r for r in l2 if r[1] <= as_of_jd < r[2]), None)
                out.append({'name': title, 'kind': kind, 'l1': l1, 'current': (cur1, cur2), 'error': None})
            except Exception as e:
                out.append({'name': title, 'kind': kind, 'l1': [], 'current': (None, None), 'error': str(e)[:120]})
        for mod, title in RASI_DASHAS:
            try:
                l1 = _get_dasha('jhora.horoscope.dhasa.raasi.' + mod, dob, tob, place, 1)
                l2 = _get_dasha('jhora.horoscope.dhasa.raasi.' + mod, dob, tob, place, 2)
                cur1 = next((r for r in l1 if r[1] <= as_of_jd < r[2]), None)
                cur2 = next((r for r in l2 if r[1] <= as_of_jd < r[2]), None)
                out.append({'name': title + ' (rasi)', 'kind': 'sign', 'l1': l1, 'current': (cur1, cur2), 'error': None})
            except Exception as e:
                out.append({'name': title + ' (rasi)', 'kind': 'sign', 'l1': [], 'current': (None, None), 'error': str(e)[:120]})
        return out
    _section(R, 'other_dashas', _other_dashas)

    # ---------------------------------------------------------------- strength
    def _strength():
        sb = strength.shad_bala(jd, place)
        bb = strength.bhava_bala(jd, place)
        groups = {}
        for g in ('shadvarga', 'sapthavarga', 'dhasavarga', 'shodhasavarga'):
            groups[g] = {'vimsopaka': getattr(charts, f'vimsopaka_{g}_of_planets')(jd, place),
                         'vaiseshikamsa': getattr(charts, f'vaiseshikamsa_{g}_of_planets')(jd, place)}
        return {
            'shadbala': {'sthana': sb[0], 'kaala': sb[1], 'dig': sb[2], 'cheshta': sb[3], 'naisargika': sb[4],
                         'drik': sb[5], 'total': sb[6], 'rupas': sb[7], 'ratio': sb[8],
                         'required_rupas': list(const.shad_bala_factors)},
            'bhava_bala': {'virupas': bb[0], 'rupas': bb[1], 'ratio': bb[2]},
            'harsha': strength.harsha_bala(dob, tob, place),
            'pancha_vargeeya': strength.pancha_vargeeya_bala(jd, place),
            'dwadasa_vargeeya': strength.dwadhasa_vargeeya_bala(jd, place),
            'ishta_phala': strength._ishta_phala(jd, place),
            'varga_groups': groups,
        }
    _section(R, 'strength', _strength)

    def _ashtakavarga():
        h2p = utils.get_house_planet_list_from_planet_positions(pp)
        bav, sav, prastara = ashtakavarga.get_ashtaka_varga(h2p)
        reduced = copy.deepcopy(bav)  # sodhaya_pindas() reduces its input IN PLACE (PyJHora side-effect bug)
        rasi_p, graha_p, sodhya_p = ashtakavarga.sodhaya_pindas(reduced, h2p)
        return {'bav': bav, 'sav': sav, 'prastara': prastara, 'reduced_bav': reduced,
                'pindas': {'rasi': rasi_p, 'graha': graha_p, 'sodhya': sodhya_p}}
    _section(R, 'ashtakavarga', _ashtakavarga)

    # ---------------------------------------------------------------- yogas / doshas
    def _yogas():
        ydict = yoga.get_yoga_details(jd, place, 1, 'en')[0]
        rdict = raja_yoga.get_raja_yoga_details(jd, place, 1, 'en')[0]
        clean = lambda s: re.sub(r'<[^>]+>', ' ', str(s)).replace('  ', ' ').strip()
        return {'yogas': [{'name': clean(v[1]), 'chart': clean(v[0]), 'condition': clean(v[2]), 'effect': clean(v[3])}
                          for v in ydict.values()],
                'raja_yogas': [{'name': clean(v[1]), 'chart': clean(v[0]), 'condition': clean(v[2]), 'effect': clean(v[3])}
                               for v in rdict.values()]}
    _section(R, 'yogas', _yogas)

    def _doshas():
        dd = dosha.get_dosha_details(jd, place, 'en')
        h2p = utils.get_house_planet_list_from_planet_positions(pp)
        moon_star = drik.nakshatra_pada(pp[2][1][0] * 30 + pp[2][1][1])[0]
        first = lambda v: bool(v[0]) if isinstance(v, (list, tuple)) else bool(v)
        pitru_rules = ['Sun, Moon or Rahu in the 9th house', 'Ketu in the 4th house',
                       'Sun, Moon, Rahu or Ketu associated with Mars or Saturn',
                       'Two of Mercury, Venus, Rahu together in the 2nd, 5th, 9th or 12th',
                       'Sun or Moon conjunct Rahu or Ketu']

        def _pitru():
            # Classical rule (BPHS-style, used by jagannathahora.com): Sun, 9th house AND 9th lord all
            # influenced by Mars/Saturn/Rahu/Ketu.  PyJHora only has the broad popular rule set.
            met = dosha.pitru_dosha(pp)[1]
            return 'Not present (classical rule); broad popular indicators met: ' + \
                   ('; '.join(pitru_rules[i - 1] for i in met) if met else 'none')
        checks = {  # boolean verdicts straight from the rule functions (not from the prose)
            'Kala Sarpa Dosha': lambda: first(dosha.kala_sarpa(h2p)),
            'Manglik Dosha': lambda: first(dosha.manglik(pp)),
            'Pitru Dosha': lambda: _pitru(),
            'Guru Chandala Dosha': lambda: first(dosha.guru_chandala_dosha(pp)),
            'Ganda Moola Dosha': lambda: first(dosha.ganda_moola(moon_star)),
            'Kalathra Dosha': lambda: first(dosha.kalathra(pp)),
            'Ghata Dosha': lambda: first(dosha.ghata(pp)),
            'Shrapit Dosha': lambda: first(dosha.shrapit(pp)),
        }
        out = []
        for k, v in dd.items():
            txt = re.sub(r'<[^>]+>', ' ', str(v)).replace('&nbsp;', ' ')
            txt = re.sub(r'\s+', ' ', txt).strip()
            try:
                present = checks[k]() if k in checks else None
            except Exception:
                present = None
            out.append({'name': k, 'present': present, 'text': txt})
        return out
    _section(R, 'doshas', _doshas)

    # ---------------------------------------------------------------- Saturn transits (Sade Sati etc.)
    def _saturn():
        moon_sign = pp[2][1][0]
        start = jd_utc - 366 * 3
        end = jd_utc + 365.25 * 100
        step = 2.0
        samples = []
        t = start
        while t < end:
            samples.append((t, int(drik.sidereal_longitude(t, const._SATURN) // 30)))
            t += step

        def ranges(sign_set, merge_gap_days=400):
            res, cur = [], None
            for t, s in samples:
                if s in sign_set:
                    if cur is None:
                        cur = [t, t]
                    elif t - cur[1] > merge_gap_days:
                        res.append(cur); cur = [t, t]
                    else:
                        cur[1] = t
            if cur:
                res.append(cur)

            def edge(t_in, t_out):  # bisect the exact sign-change moment between two samples
                inside = lambda t: int(drik.sidereal_longitude(t, const._SATURN) // 30) in sign_set
                for _ in range(30):
                    mid = (t_in + t_out) / 2
                    if inside(mid):
                        t_in = mid
                    else:
                        t_out = mid
                return t_in
            refined = []
            for a, c in res:
                a2 = edge(a, a - step) if a - step > start else a
                c2 = edge(c, c + step) if c + step < end else c
                refined.append((a2 + b.tz_hours / 24, c2 + b.tz_hours / 24))
            return refined
        sade = {(moon_sign - 1) % 12, moon_sign, (moon_sign + 1) % 12}
        return {
            'moon_sign': moon_sign, 'lagna_sign': lagna_sign,
            'sade_sati': ranges(sade),
            '4th_from_moon': ranges({(moon_sign + 3) % 12}), '8th_from_moon': ranges({(moon_sign + 7) % 12}),
            '4th_from_lagna': ranges({(lagna_sign + 3) % 12}), '8th_from_lagna': ranges({(lagna_sign + 7) % 12}),
        }
    _section(R, 'saturn', _saturn)

    # ---------------------------------------------------------------- transit snapshot
    def _transit():
        tj = as_of_jd  # local noon
        tpp = charts.divisional_chart(tj, place, 1)
        moon_sign = pp[2][1][0]
        h2p = utils.get_house_planet_list_from_planet_positions(pp)
        sav = ashtakavarga.get_ashtaka_varga(h2p)[1]
        rows = []
        for key, (s, l) in tpp[1:]:
            rows.append({'name': PLANETS[key], 'sign': s, 'deg': l, 'nakshatra': nak_info(s * 30 + l),
                         'from_moon': (s - moon_sign) % 12 + 1, 'from_lagna': (s - lagna_sign) % 12 + 1,
                         'sav': sav[s]})
        return {'date': as_of.isoformat(), 'rows': rows}
    _section(R, 'transit', _transit)

    return R
