"""AI-ready Markdown: the whole chart as plain, unambiguous tables plus reading rules for a language model.

Design rules for this format:
- one fact per cell, decimal degrees (no ° ' " to mis-parse), full sign names;
- every table has a stable heading number so the AI can cite it ("Table 2, house 10");
- nothing interpretive except the clearly labelled highlights section.
"""
from __future__ import annotations

import datetime as dt

from kundli.engine import NAKSHATRAS, PLANETS, SIGNS, Result, jd_to_date, lord_name
from kundli.prompts import BASE_PROMPT

SIGN_LORD = ['Mars', 'Venus', 'Mercury', 'Moon', 'Sun', 'Mercury', 'Venus', 'Mars', 'Jupiter', 'Saturn', 'Saturn', 'Jupiter']
CO_LORD = {7: 'Ketu', 10: 'Rahu'}  # Scorpio, Aquarius
NAK_LORDS = ['Ketu', 'Venus', 'Sun', 'Moon', 'Mars', 'Rahu', 'Jupiter', 'Saturn', 'Mercury']
ASPECTS = {'Mars': [4, 7, 8], 'Jupiter': [5, 7, 9], 'Saturn': [3, 7, 10]}  # others: 7th only
HOUSE_MEANING = ['self, body, temperament', 'wealth, family, speech', 'courage, siblings, effort',
                 'home, mother, comforts, property', 'children, intelligence, creativity',
                 'health, debts, rivals, service', 'spouse, partnerships', 'longevity, sudden change, research',
                 'fortune, father, dharma, teachers', 'career, status, actions', 'gains, network, ambitions',
                 'losses, foreign lands, spirituality, sleep']
VARGA_ORDER = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 16, 20, 24, 27, 30, 40, 45, 60, 81, 108, 144]


def _t(headers, rows):
    out = ['| ' + ' | '.join(headers) + ' |', '|' + '---|' * len(headers)]
    out += ['| ' + ' | '.join('' if c is None else str(c) for c in r) + ' |' for r in rows]
    return '\n'.join(out)


def _d(x, n=2):
    return f'{x:.{n}f}'


def nak_lord(nakshatra: str) -> str:
    return NAK_LORDS[NAKSHATRAS.index(nakshatra) % 9] if nakshatra in NAKSHATRAS else ''


def lagna_sensitivity(deg_in_sign: float):
    """Approximate minutes of clock time before the Lagna changes sign (Lagna ~1° per 4 minutes)."""
    to_edge = min(deg_in_sign, 30 - deg_in_sign)
    return to_edge, round(to_edge * 4)


def render_ai(res: Result, include_prompt: bool = True, highlights: list | None = None) -> str:
    b, d = res.birth, res.data
    P = {p['name']: p for p in d['planets']}
    lagna = P['Lagna']['sign']
    L = []
    w = L.append
    meta = d['meta']
    w('---')
    w('schema: kundli-ai/1')
    w(f'name: {b.name}')
    if b.gender:
        w(f'gender: {b.gender}')
    w(f'birth_date: {b.date.isoformat()}')
    w('birth_time: %02d:%02d:%02d' % tuple(b.time))
    w(f'utc_offset_hours: {b.tz_hours:+.2f}')
    w(f'place: {b.place or "unknown"}')
    w(f'latitude: {b.latitude:.5f}')
    w(f'longitude: {b.longitude:.5f}')
    w(f'method: Lahiri ayanamsa ({meta["ayanamsa_value"]:.4f} deg), mean lunar node, whole-sign houses, Swiss Ephemeris')
    w(f'as_of: {meta["as_of"]}')
    w('generated_by: kundli (PyJHora engine, checked against Jagannatha Hora)')
    w('---')
    w('')
    w(f'# Vedic kundli of {b.name} — AI-ready data file')
    w('')
    w('## READ ME FIRST — rules for the AI reading this file')
    w('1. This file is the complete chart. Use only the values in it. Never invent a placement, degree, aspect or date.')
    w('2. Cite the table and row behind every statement, for example "Table 2, house 10" or "Table 6, Venus antardasha".')
    w('3. Signs are sidereal. "deg" is degrees inside the sign (0 to 30); "abs" is the absolute longitude (0 to 360).')
    w('4. Houses are whole-sign houses counted from the Lagna sign (house 1 = Lagna sign).')
    w('5. Rows and periods marked "now" are true on the as_of date in the header.')
    w('6. Highlights in Table 12 are rule-based summaries, not predictions; weigh them with the raw tables.')
    w('7. Give classical indications with care. Do not give medical, legal or financial instructions.')
    to_edge, mins = lagna_sensitivity(P['Lagna']['deg'])
    if mins <= 8:
        w(f'8. WARNING: the Lagna is {to_edge:.2f} deg from a sign boundary, so a birth-time error of about {mins} '
          f'minutes would change the Lagna sign. Mention this and, if relevant, read the neighbouring Lagna as well.')
    w('')
    if include_prompt:
        w('## How to use this file (base prompt)')
        w('')
        w('```text')
        w(BASE_PROMPT)
        w('```')
        w('')

    # ---------------------------------------------------------------- 1 placements
    w('## Table 1. Planets and Lagna (D-1)')
    rows = []
    for p in d['planets']:
        flags = []
        if p['retro'] and p['name'] not in ('Rahu', 'Ketu', 'Lagna'):
            flags.append('retrograde')
        if p['combust']:
            flags.append('combust')
        rows.append([p['name'], SIGNS[p['sign']], _d(p['deg']), _d(p['abs']), p['nakshatra'], p['pada'],
                     nak_lord(p['nakshatra']), SIGNS[p['navamsa']], p['house'], p['dignity'] or '-',
                     ', '.join(flags) or '-', p['karaka'] or '-'])
    w(_t(['body', 'sign', 'deg', 'abs', 'nakshatra', 'pada', 'nakshatra_lord', 'navamsa_sign', 'house',
          'dignity', 'flags', 'chara_karaka'], rows))
    w('')
    w('Karaka codes: AK soul, AmK career, BK siblings, MK mother, PiK father, PK children, GK relatives/rivals, '
      'DK spouse.')
    w('')

    # ---------------------------------------------------------------- 2 houses
    occupants = {i: [] for i in range(12)}
    for p in d['planets']:
        if p['name'] != 'Lagna':
            occupants[p['sign']].append(p['name'])
    sav = d.get('ashtakavarga', {}).get('sav')
    w('## Table 2. Houses (whole sign from the Lagna)')
    rows = []
    for h in range(12):
        s = (lagna + h) % 12
        lord = SIGN_LORD[s]
        lord_house = P[lord]['house']
        lord_txt = lord + (f' (co-lord {CO_LORD[s]})' if s in CO_LORD else '')
        aspected = []
        for p in d['planets']:
            if p['name'] in ('Lagna', 'Rahu', 'Ketu', 'Uranus', 'Neptune', 'Pluto'):
                continue
            for a in ASPECTS.get(p['name'], [7]):
                if (p['sign'] + a - 1) % 12 == s:
                    aspected.append(p['name'] + ('' if a == 7 else f' ({a}th aspect)'))
        rows.append([h + 1, SIGNS[s], HOUSE_MEANING[h], lord_txt, lord_house, ', '.join(occupants[s]) or '-',
                     ', '.join(aspected) or '-', sav[s] if sav else '-'])
    w(_t(['house', 'sign', 'signifies', 'lord', 'lord_in_house', 'occupants', 'aspected_by', 'sav_bindus'], rows))
    w('')
    w('Aspects: every planet aspects the 7th sign from itself; Mars also the 4th and 8th, Jupiter the 5th and 9th, '
      'Saturn the 3rd and 10th. Rahu and Ketu aspects are not listed.')
    w('')

    # ---------------------------------------------------------------- 3 panchanga
    if d.get('panchanga'):
        w('## Table 3. Panchanga at birth')
        w(_t(['item', 'value'], [[k, v] for k, v in d['panchanga'].items()]))
        w('')

    # ---------------------------------------------------------------- 4 special points
    w('## Table 4. Special points')
    rows = []
    for sec, label in (('upagrahas', 'upagraha'), ('special_lagnas', 'special lagna'), ('sphutas', 'sphuta')):
        for r in d.get(sec, []):
            rows.append([r['name'], label, SIGNS[r['sign']], _d(r['deg']), r['nakshatra'], r['pada'],
                         (r['sign'] - lagna) % 12 + 1])
    for i, r in enumerate(d.get('varnadas', [])):
        rows.append([f"Varnada V{i + 1} ({r.get('meaning', '')})", 'varnada lagna', SIGNS[r['sign']], _d(r['deg']),
                     r['nakshatra'], r['pada'], (r['sign'] - lagna) % 12 + 1])
    w(_t(['point', 'type', 'sign', 'deg', 'nakshatra', 'pada', 'house'], rows))
    w('')
    if d.get('arudhas'):
        a = d['arudhas']
        w('### Table 4a. Arudha padas')
        w(_t(['pada', 'sign', 'house'], [[x['pada'], SIGNS[x['sign']], (x['sign'] - lagna) % 12 + 1] for x in a['bhava']]))
        w('')
        w('### Table 4b. Graha arudhas')
        w(_t(['arudha_of', 'sign'], [[x['of'], SIGNS[x['sign']]] for x in a['graha'] if x['of'] != 'Lagna']))
        w('')
    if d.get('sahams'):
        w('### Table 4c. Sahams')
        w(_t(['saham', 'signifies', 'sign', 'deg', 'house'],
             [[r['name'], r.get('meaning', ''), SIGNS[r['sign']], _d(r['deg']), (r['sign'] - lagna) % 12 + 1]
              for r in d['sahams']]))
        w('')

    # ---------------------------------------------------------------- 5 vargas
    if d.get('vargas'):
        V = d['vargas']
        keys = ['As', 'Su', 'Mo', 'Ma', 'Me', 'Ju', 'Ve', 'Sa', 'Ra', 'Ke']
        names = ['Lagna'] + PLANETS
        w('## Table 5. Divisional charts — sign of each body in each varga')
        w('Read a column for one chart. In each varga, houses are counted from that varga\'s Lagna (first row).')
        for chunk in (VARGA_ORDER[:12], VARGA_ORDER[12:]):
            hdr = ['body'] + [f'D-{f}' for f in chunk if f in V]
            rows = []
            for k, n in zip(keys, names):
                rows.append([n] + [SIGNS[V[f]['positions'][k][0]] if k in V[f]['positions'] else '-'
                                   for f in chunk if f in V])
            w('')
            w(_t(hdr, rows))
        w('')
        w('Main uses: D-2 wealth, D-3 siblings, D-4 property, D-7 children, D-9 marriage and inner strength, '
          'D-10 career, D-12 parents, D-16 vehicles and comforts, D-20 spiritual practice, D-24 learning, '
          'D-27 strengths and weaknesses, D-30 misfortunes and health, D-40 maternal legacy, D-45 paternal legacy, '
          'D-60 past karma.')
        w('')

    # ---------------------------------------------------------------- 6 dashas
    v = d.get('vimshottari')
    if v:
        md, ad, pd = v['current']
        w('## Table 6. Vimshottari dasha')
        w('### Table 6a. Mahadashas')
        w(_t(['mahadasha', 'start', 'end', 'years', 'now'],
             [[lord_name(r[0][0], 'planet'), jd_to_date(r[1]), jd_to_date(r[2]), _d(r[3], 1),
               'now' if md and r[1] == md[1] else ''] for r in v['mahadashas']]))
        w('The first row begins before birth: only the part after the birth date applies.')
        w('')
        if v.get('all_antardashas') and md:
            idx = [r[1] for r in v['mahadashas']].index(md[1])
            show = [r[0][0] for r in v['mahadashas'][idx:idx + 2]]
            w('### Table 6b. Antardashas of the current and next mahadasha')
            rows = [[lord_name(r[0][0], 'planet'), lord_name(r[0][1], 'planet'), jd_to_date(r[1]), jd_to_date(r[2]),
                     'now' if ad and r[1] == ad[1] else '']
                    for r in v['all_antardashas'] if r[0][0] in show and r[2] > md[1] - 1]
            w(_t(['mahadasha', 'antardasha', 'start', 'end', 'now'], rows))
            w('')
        if v.get('pratyantars_current_ad'):
            w('### Table 6c. Pratyantardashas of the current antardasha')
            w(_t(['mahadasha', 'antardasha', 'pratyantar', 'start', 'end', 'now'],
                 [[lord_name(r[0][0], 'planet'), lord_name(r[0][1], 'planet'), lord_name(r[0][2], 'planet'),
                   jd_to_date(r[1]), jd_to_date(r[2]), 'now' if pd and r[1] == pd[1] else '']
                  for r in v['pratyantars_current_ad']]))
            w('')
    if d.get('other_dashas'):
        w('### Table 6d. Other dasha systems — period running on as_of')
        rows = []
        for o in d['other_dashas']:
            if o['error'] or not o['current'][0]:
                continue
            c1, c2 = o['current']
            rows.append([o['name'], ' – '.join(lord_name(x, o['kind']) for x in c1[0]), jd_to_date(c1[1]),
                         jd_to_date(c1[2]),
                         (' – '.join(lord_name(x, o['kind']) for x in c2[0]) + f' ({jd_to_date(c2[1])} to {jd_to_date(c2[2])})') if c2 else '-'])
        w(_t(['system', 'period', 'start', 'end', 'sub_period'], rows))
        w('Prefer Vimshottari for timing. Use these to confirm, not to override it.')
        w('')

    # ---------------------------------------------------------------- 7 strength
    s = d.get('strength')
    if s:
        sb = s['shadbala']
        w('## Table 7. Shadbala (planet strength, virupas)')
        w(_t(['planet', 'sthana', 'dig', 'kaala', 'cheshta', 'naisargika', 'drik', 'total_rupas', 'required_rupas',
              'ratio', 'verdict'],
             [[PLANETS[i], sb['sthana'][i], sb['dig'][i], sb['kaala'][i], sb['cheshta'][i], sb['naisargika'][i],
               sb['drik'][i], sb['rupas'][i], sb['required_rupas'][i], sb['ratio'][i],
               'strong' if sb['ratio'][i] >= 1 else 'weak'] for i in range(7)]))
        w('Ratio = actual / required. Below 1.00 the planet struggles to deliver its results.')
        w('')
        bb = s['bhava_bala']
        order = sorted(range(12), key=lambda i: -bb['virupas'][i])
        w('### Table 7a. Bhava bala (house strength)')
        w(_t(['house', 'rupas', 'rank'], [[h + 1, bb['rupas'][h], order.index(h) + 1] for h in range(12)]))
        w('')
        g = s['varga_groups']['shodhasavarga']['vimsopaka']
        w('### Table 7b. Vimsopaka bala (0 to 20, sixteen vargas)')
        w(_t(['planet', 'vimsopaka'], [[PLANETS[i], _d(g[i][2], 1)] for i in range(9) if i in g]))
        w('')

    # ---------------------------------------------------------------- 8 ashtakavarga
    av = d.get('ashtakavarga')
    if av:
        w('## Table 8. Ashtakavarga (bindus per sign)')
        hdr = ['chart'] + SIGNS + ['total']
        rows = [[n] + list(av['bav'][i]) + [sum(av['bav'][i])] for i, n in enumerate(PLANETS[:7] + ['Lagna'])]
        rows.append(['SAV (all)'] + list(av['sav']) + [sum(av['sav'])])
        w(_t(hdr, rows))
        w('SAV above 28 in a sign is favourable for transits through it; below 25 is weak. BAV 4+ is good for that planet.')
        w('')

    # ---------------------------------------------------------------- 9 yogas
    y = d.get('yogas')
    if y:
        w('## Table 9. Yogas found by the classical rules')
        seen, rows = set(), []
        for r in y['raja_yogas'] + y['yogas']:
            if (r['name'], r['condition']) in seen:
                continue
            seen.add((r['name'], r['condition']))
            rows.append([r['name'], r['chart'], r['condition']])
        w(_t(['yoga', 'chart', 'condition_met'], rows))
        w('Yogas modify the chart; they are not verdicts on their own. Many are weakened or cancelled by other factors.')
        w('')
    if d.get('doshas'):
        w('## Table 10. Doshas')
        w(_t(['dosha', 'status'], [[r['name'], 'present' if r['present'] is True else 'not present'
                                    if r['present'] is False else (r['present'] or 'unknown')] for r in d['doshas']]))
        w('')

    # ---------------------------------------------------------------- 11 transits
    if d.get('saturn'):
        sa = d['saturn']
        w('## Table 11. Saturn transits (sign-based)')
        rows = []
        for key, label in (('sade_sati', 'Sade Sati (12th, 1st, 2nd from Moon)'), ('4th_from_moon', '4th from Moon'),
                           ('8th_from_moon', '8th from Moon'), ('4th_from_lagna', '4th from Lagna'),
                           ('8th_from_lagna', '8th from Lagna')):
            for a, z in sa[key]:
                rows.append([label, jd_to_date(a), jd_to_date(z)])
        w(_t(['transit', 'start', 'end'], rows))
        w('')
    if d.get('transit'):
        t = d['transit']
        w(f'### Table 11a. Planets in transit on {t["date"]} (noon at the birth place)')
        w(_t(['planet', 'sign', 'deg', 'nakshatra', 'house_from_moon', 'house_from_lagna', 'sav_of_sign'],
             [[r['name'], SIGNS[r['sign']], _d(r['deg']), f"{r['nakshatra'][0]} {r['nakshatra'][1]}",
               r['from_moon'], r['from_lagna'], r['sav']] for r in t['rows']]))
        w('')

    # ---------------------------------------------------------------- 12 highlights
    if highlights:
        w('## Table 12. Rule-based highlights (summaries of the tables above)')
        for h in highlights:
            w(f"- **{h['title']}** — {h['text']} _(basis: {h['basis']})_")
        w('')

    w('## Notes on accuracy')
    w('- Planets, Lagna, all vargas, upagrahas, special lagnas, sphutas, arudhas, Ashtakavarga and Vimshottari '
      'dates match Jagannatha Hora on test charts.')
    w('- Kaala and Drik bala (so Shadbala totals), Bhava bala, Rasi pinda, some night-birth sahams and the Aayu, Tara, '
      'Karaka and Rashmi dashas use formulas that may differ from Jagannatha Hora. Give them less weight.')
    w('')
    return '\n'.join(L)
