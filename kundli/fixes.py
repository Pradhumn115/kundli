"""
Configuration + corrections applied on top of PyJHora 5.0.6.

Import this module BEFORE anything else from `jhora`:

    from kundli import fixes  # noqa: F401  (side effects: config + patches)

Each FIX below is a real defect (or an undocumented default) found while
matching jagannathahora.com output for a 4:45 AM (pre-sunrise) birth.
They are candidates for an upstream pull request to PyJHora.
"""
import swisseph as swe

from jhora import const

# ---------------------------------------------------------------------------
# CONFIG 1: Rahu/Ketu = MEAN node (jagannathahora.com uses mean node).
#           Must be set before jhora.panchanga.drik is imported, because some
#           functions (e.g. Bhrigu Bindu) read const._RAHU at import time.
# ---------------------------------------------------------------------------
const.set_node_mode(False)

from jhora import utils  # noqa: E402
from jhora.panchanga import drik  # noqa: E402

# ---------------------------------------------------------------------------
# CONFIG 2: Lahiri ayanamsa.  PyJHora's shipped default is TRUE_PUSHYA, which
#           (a) is not what most Indian software uses and (b) makes Swiss
#           Ephemeris fail on the TRUE node ("jd -0.001010 outside Moshier
#           planet range") — the crash you get with default settings.
# ---------------------------------------------------------------------------
drik.set_ayanamsa_mode("LAHIRI")
drik.set_planet_list(set_rahu_ketu_as_true_nodes=False, include_western_planets=False)

# ---------------------------------------------------------------------------
# CONFIG 3: Dasha year = mean tropical year 365.2422 d (matches the site to the day). NOTE: GREGORIAN_YEAR is silently ignored by PyJHora.
#           PyJHora's default TRUE_TROPICAL_YEAR follows the Sun's real motion
#           and shifts antardasha boundaries by 1-3 days.
# ---------------------------------------------------------------------------
const.dhasa_year_duration_default = const.DHASA_YEAR_DURATION.MEAN_TROPICAL_YEAR


def _vedic_day_sunrise(dob, tob, place):
    """Sunrise that starts the Vedic day containing the birth moment.

    Returns (sunrise_hours_relative_to_dob_midnight, sunrise_jd_local).
    For a birth before local sunrise this is the PREVIOUS day's sunrise,
    expressed as a negative hour count (e.g. -16.85 = 07:09 of the day before).
    """
    jd0 = utils.gregorian_to_jd(drik.Date(dob.year, dob.month, dob.day))
    rise = drik.sunrise(jd0, place)
    tob_h = tob[0] + tob[1] / 60.0 + tob[2] / 3600.0
    if tob_h < rise[0]:
        prev = drik.sunrise(jd0 - 1, place)
        return prev[0] - 24.0, prev[2]
    return rise[0], rise[2]


# ---------------------------------------------------------------------------
# FIX 1 (bug): Kaala / Mrityu / Artha-praharaka / Yama-ghantaka / Gulika /
#   Maandi for NIGHT births.  PyJHora's _upagraha_longitude_full starts the
#   night portions at *today's sunrise* and measures the night as
#   |sunset_prev - sunrise_today| (~10h instead of ~14h).  Correct: the night
#   runs from the previous sunset to sunrise (pre-sunrise birth) or from
#   sunset to the next sunrise (post-sunset birth), split into 8 portions.
# ---------------------------------------------------------------------------
def _upagraha_longitude_full_fixed(dob, tob, place, planet_index, upagraha_part='middle',
                                   dhasa_progression_correction=0.0):
    jd0 = utils.gregorian_to_jd(drik.Date(dob.year, dob.month, dob.day))
    srise = drik.sunrise(jd0, place)[0]
    sset = drik.sunset(jd0, place)[0]
    tob_h = tob[0] + tob[1] / 60.0 + tob[2] / 3600.0
    weekday = drik.vaara(utils.julian_day_number(dob, tob), place)  # sunrise-to-sunrise weekday
    if tob_h < srise:
        start, end = drik.sunset(jd0 - 1, place)[0] - 24.0, srise
        rulers = const.night_rulers[weekday]
    elif tob_h > sset:
        start, end = sset, drik.sunrise(jd0 + 1, place)[0] + 24.0
        rulers = const.night_rulers[weekday]
    else:
        start, end = srise, sset
        rulers = const.day_rulers[weekday]
    one_part = (end - start) / 8.0
    t = start + rulers.index(planet_index) * one_part
    if upagraha_part.lower() == 'middle':
        t += 0.5 * one_part
    jd_local = swe.julday(dob.year, dob.month, dob.day, 0.0) + t / 24.0
    rasi, long_in_rasi = drik.ascendant(jd_local, place)[:2]
    return utils.norm360(rasi * 30 + long_in_rasi + dhasa_progression_correction)


drik._upagraha_longitude_full = _upagraha_longitude_full_fixed


# ---------------------------------------------------------------------------
# FIX 2 (bug): Bhava / Hora / Ghati / Vighati lagna for births BEFORE sunrise.
#   The Vedic day begins at sunrise, so elapsed time must be counted from the
#   previous day's sunrise and the Sun's longitude taken at that sunrise.
#   PyJHora counts negative minutes from today's sunrise instead.
#   Extra arg `sun_at_birth` reproduces the Pranapada convention (FIX 3).
# ---------------------------------------------------------------------------
def special_ascendant_fixed(jd, place, lagna_rate_factor=1.0, dhasa_progression_correction=0.0,
                            special_lagna_continuity=None, sun_at_birth=False):
    y, m, d, fh = drik.jd_to_gregorian(jd)
    dob = drik.Date(y, m, d)
    tob = tuple(utils.to_dms(fh, as_string=False))
    rise_hours, rise_jd_utc = _vedic_day_sunrise(dob, tob, place)
    time_diff_mins = (fh - rise_hours) * 60.0
    # drik.sunrise()[2] is already a LOCAL Julian day, which is what dhasavarga expects.
    jd_sun = jd if sun_at_birth else rise_jd_utc
    pp = drik.dhasavarga(jd_sun, place)
    sun_long = pp[const.SUN_ID][1][0] * 30 + pp[const.SUN_ID][1][1]
    spl_long = utils.norm360(sun_long + time_diff_mins * lagna_rate_factor + dhasa_progression_correction)
    return drik.dasavarga_from_long(spl_long)


drik.special_ascendant = special_ascendant_fixed


# ---------------------------------------------------------------------------
# FIX 3 (convention): Pranapada = Vighati-type count from the Vedic-day
#   sunrise, but with the Sun's longitude AT BIRTH, plus 0/240/120 degrees for
#   movable/fixed/dual Sun sign.  (Matches jagannathahora.com: Ar 17°47'.)
# ---------------------------------------------------------------------------
def pranapada_lagna_fixed(jd, place, dhasa_progression_correction=0.0, special_lagna_continuity=None):
    vl = special_ascendant_fixed(jd, place, lagna_rate_factor=5.0,
                                 dhasa_progression_correction=dhasa_progression_correction,
                                 sun_at_birth=True)
    vl_long = vl[0] * 30 + vl[1]
    sun_sign, _ = drik.dasavarga_from_long(drik.solar_longitude(jd - place.timezone / 24.0, place))
    offset = 240.0 if sun_sign in const.fixed_signs else 120.0 if sun_sign in const.dual_signs else 0.0
    return drik.dasavarga_from_long(utils.norm360(vl_long + offset))


drik.pranapada_lagna = pranapada_lagna_fixed

# ---------------------------------------------------------------------------
# FIX 4 (method): Dig bala from the cardinal points of EQUAL houses counted
#   from the Lagna (10th = Lagna-90 etc.) instead of bhava-madhya cusps.
#   Verified against all 7 values on jagannathahora.com.
#   Strong point: Sun/Mars=MC, Moon/Venus=IC, Mercury/Jupiter=Asc, Saturn=Desc.
#   dig_bala = (180 - angular distance from strong point) / 3  (0..60 virupas)
# ---------------------------------------------------------------------------
from jhora.horoscope.chart import charts, strength  # noqa: E402


def _dig_bala_cardinal(jd, place, method=1):
    jd_utc = jd - place.timezone / 24.0
    flags = swe.FLG_SIDEREAL
    _, ascmc = swe.houses_ex(jd_utc, place.latitude, place.longitude, b'P', flags)
    asc = ascmc[0]
    # Equal houses from the Lagna (what jagannathahora.com uses): 10th = Lagna-90, 4th = Lagna+90.
    mc, ic, desc = (asc - 90) % 360, (asc + 90) % 360, (asc + 180) % 360
    strong = {0: mc, 1: ic, 2: mc, 3: asc, 4: asc, 5: ic, 6: desc}
    pp = charts.rasi_chart(jd, place)
    out = []
    for p in const.SUN_TO_SATURN:
        _, (rasi, long_in) = pp[p + 1]
        dist = abs(((rasi * 30 + long_in) - strong[p] + 180) % 360 - 180)
        out.append(round((180 - dist) / 3.0, 2))
    return out


strength._dig_bala = _dig_bala_cardinal


def _install_patches():
    """PyJHora ends up with two namespaces for drik (functions whose
    __globals__ is not drik.__dict__), so patching the module attribute alone
    is not enough.  Install the replacements in every namespace that any drik
    or strength function actually resolves names in."""
    import sys
    import types
    from jhora.horoscope.chart import arudhas, house, sphuta, yoga, dosha, raja_yoga, ashtakavarga  # noqa: F401
    from jhora.horoscope.transit import saham  # noqa: F401
    drik_patches = {
        '_upagraha_longitude_full': _upagraha_longitude_full_fixed,
        'special_ascendant': special_ascendant_fixed,
        'pranapada_lagna': pranapada_lagna_fixed,
    }
    namespaces = []
    for mod_name, mod in list(sys.modules.items()):
        if not mod_name.startswith('jhora'):
            continue
        for obj in list(vars(mod).values()):
            if isinstance(obj, types.FunctionType):
                ns = obj.__globals__
                if ns.get('__name__') == 'jhora.panchanga.drik' and all(ns is not n for n in namespaces):
                    namespaces.append(ns)
    for ns in namespaces:
        ns.update(drik_patches)
    for mod in list(sys.modules.values()):
        if getattr(mod, '__name__', '') == 'jhora.horoscope.chart.strength':
            mod._dig_bala = _dig_bala_cardinal
        if isinstance(getattr(mod, '__dict__', None), dict):
            for k, v in list(vars(mod).items()):
                if isinstance(v, types.FunctionType) and v.__name__ == '_dig_bala' and v is not _dig_bala_cardinal \
                        and v.__globals__.get('__name__') == 'jhora.horoscope.chart.strength':
                    v.__globals__['_dig_bala'] = _dig_bala_cardinal
    return len(namespaces)


PATCHED_NAMESPACES = _install_patches()

APPLIED_FIXES = [
    "Mean node for Rahu/Ketu (set before drik import)",
    "Lahiri ayanamsa (library default TRUE_PUSHYA crashes on true node)",
    "Dasha year = mean tropical year (365.2422 d)",
    "Night-birth Kaala/Mrityu/Artha/Yama/Gulika/Maandi portions (bug fix)",
    "Pre-sunrise Bhava/Hora/Ghati/Vighati lagna use previous sunrise (bug fix)",
    "Pranapada uses Sun at birth + Vedic-day vighatis",
    "Dig bala from true Asc/IC/Desc/MC",
]
