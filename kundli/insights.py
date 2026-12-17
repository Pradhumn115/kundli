"""Rule-based chart highlights.

Every highlight is derived from the computed tables by a fixed rule and carries its "basis" (the facts used),
so a reader or an AI can check it. These are classical indications, not predictions.
"""
from __future__ import annotations

from kundli.ai_md import HOUSE_MEANING, SIGN_LORD, lagna_sensitivity, nak_lord
from kundli.engine import PLANETS, SIGNS, Result, jd_to_date, lord_name

ORD = ['1st', '2nd', '3rd', '4th', '5th', '6th', '7th', '8th', '9th', '10th', '11th', '12th']
GOOD_YOGAS = ['Raja', 'Gaja Kesari', 'Ruchaka', 'Bhadra', 'Hamsa', 'Maalavya', 'Malavya', 'Sasa', 'Lakshmi',
              'Saraswathi', 'Dhana', 'Kalpadruma', 'Amala', 'Neecha Bhanga', 'Budha Aaditya', 'Chandra Mangala',
              'Adhi', 'Vasumathi', 'Parvata', 'Kahala', 'Chaamara', 'Sreenatha', 'Vipareetha']
TRIK = {6, 8, 12}


def _houses_ruled(planet: str, lagna: int) -> list[int]:
    return [h + 1 for h in range(12) if SIGN_LORD[(lagna + h) % 12] == planet]


def _themes(houses) -> str:
    return '; '.join(f'{ORD[h - 1]}: {HOUSE_MEANING[h - 1]}' for h in sorted(set(houses)))


def _months(jd_a, jd_b) -> str:
    return f'{jd_to_date(jd_a)} to {jd_to_date(jd_b)}'


def build(res: Result) -> list[dict]:
    d = res.data
    P = {p['name']: p for p in d['planets']}
    lagna = P['Lagna']['sign']
    out = []

    def add(cat, title, text, basis, tone='neutral'):
        out.append({'category': cat, 'title': title, 'text': text, 'basis': basis, 'tone': tone})

    # --- core: Lagna and its lord
    ll = SIGN_LORD[lagna]
    lp = P[ll]
    dig = lp['dignity'] or 'neutral'
    tone = 'positive' if dig in ('Own sign', 'Exalted') else 'caution' if dig == 'Debilitated' or lp['house'] in TRIK else 'neutral'
    add('Core', f'{SIGNS[lagna]} Lagna, ruled by {ll}',
        f"The Lagna lord {ll} sits in the {ORD[lp['house'] - 1]} house ({HOUSE_MEANING[lp['house'] - 1]}), so life "
        f"energy flows strongly into that area. Its dignity there: {dig.lower()}.",
        f"Table 1: Lagna {SIGNS[lagna]} {P['Lagna']['deg']:.2f}; {ll} in {SIGNS[lp['sign']]}, house {lp['house']}, {dig}",
        tone)
    mo = P['Moon']
    add('Core', f"Moon in {SIGNS[mo['sign']]}, {mo['nakshatra']} nakshatra",
        f"The Moon (mind, emotions) is in the {ORD[mo['house'] - 1]} house. Its nakshatra lord is "
        f"{nak_lord(mo['nakshatra'])}, which also sets the order of the Vimshottari dasha.",
        f"Table 1: Moon {SIGNS[mo['sign']]} {mo['deg']:.2f}, {mo['nakshatra']} pada {mo['pada']}, house {mo['house']}")
    ak = next((p for p in d['planets'] if p['karaka'] == 'AK'), None)
    if ak:
        add('Core', f"Atma Karaka: {ak['name']}",
            f"The soul's significator is {ak['name']}. Jaimini astrology reads its Navamsa sign "
            f"({SIGNS[ak['navamsa']]}, the Karakamsa) for the deeper purpose of life.",
            f"Table 1: {ak['name']} chara karaka AK, navamsa {SIGNS[ak['navamsa']]}")

    # --- dignities
    strong = [p['name'] for p in d['planets'] if p['dignity'] in ('Exalted', 'Own sign')]
    weak = [p['name'] for p in d['planets'] if p['dignity'] == 'Debilitated']
    if strong:
        add('Strength', 'Planets in their best signs',
            ', '.join(f"{n} ({P[n]['dignity'].lower()}, {ORD[P[n]['house'] - 1]} house)" for n in strong) +
            '. These give their results easily.', 'Table 1: dignity column', 'positive')
    if weak:
        add('Strength', 'Debilitated planets',
            ', '.join(f"{n} in the {ORD[P[n]['house'] - 1]} house" for n in weak) +
            '. Check for cancellation (Neecha Bhanga) in the yogas before reading this as weakness.',
            'Table 1: dignity column', 'caution')
    comb = [p['name'] for p in d['planets'] if p['combust']]
    if comb:
        verb = 'is' if len(comb) == 1 else 'are'
        add('Strength', 'Combust: ' + ', '.join(comb), f"{' and '.join(comb)} {verb} close to the Sun and partly "
            'lose independent strength.', 'Table 1: flags column', 'caution')

    # --- shadbala strongest / weakest
    s = d.get('strength')
    if s:
        ratio = s['shadbala']['ratio']
        order = sorted(range(7), key=lambda i: -ratio[i])
        for i in order[:2]:
            n = PLANETS[i]
            hs = _houses_ruled(n, lagna)
            add('Strength', f'{n} is one of the strongest planets ({ratio[i]:.2f})',
                f"{n} rules your {', '.join(ORD[h - 1] for h in hs)} house{'s' if len(hs) > 1 else ''} — "
                f"{_themes(hs)}. These areas are well supported.",
                f'Table 7: Shadbala ratio {ratio[i]:.2f}', 'positive')
        i = order[-1]
        if ratio[i] < 1:
            n = PLANETS[i]
            hs = _houses_ruled(n, lagna)
            add('Strength', f'{n} is the weakest planet ({ratio[i]:.2f})',
                f"{n} rules your {', '.join(ORD[h - 1] for h in hs)} house{'s' if len(hs) > 1 else ''} — "
                f"{_themes(hs)}. Results here may need more effort or arrive later.",
                f'Table 7: Shadbala ratio {ratio[i]:.2f} (below 1.00)', 'caution')

    # --- running dasha
    v = d.get('vimshottari')
    if v and v['current'][0]:
        md, ad, pd = v['current']
        mdl = lord_name(md[0][0], 'planet')
        adl = lord_name(ad[0][-1], 'planet') if ad else None
        hs = set(_houses_ruled(mdl, lagna)) | {P[mdl]['house']}
        if adl:
            hs |= set(_houses_ruled(adl, lagna)) | {P[adl]['house']}
        add('Now', f"Running: {mdl} – {adl} ({_months(ad[1], ad[2])})" if ad else f'Running: {mdl} mahadasha',
            f"The {mdl} mahadasha runs until {jd_to_date(md[2])}. This period activates the houses these lords rule "
            f"and sit in — {_themes(hs)}.",
            f"Table 6b; {mdl} in house {P[mdl]['house']}" + (f", {adl} in house {P[adl]['house']}" if adl else ''))
        nxt = [r for r in v.get('all_antardashas') or [] if ad and r[1] >= ad[2] - 0.5][:2]
        for r in nxt:
            a2 = lord_name(r[0][-1], 'planet')
            hs2 = set(_houses_ruled(a2, lagna)) | {P[a2]['house']}
            add('Timing', f"Next: {lord_name(r[0][0], 'planet')} – {a2} ({_months(r[1], r[2])})",
                f"Brings forward {_themes(hs2)}.", f"Table 6b; {a2} in house {P[a2]['house']}")

    # --- Saturn
    sa = d.get('saturn')
    if sa:
        import datetime as _dt
        import swisseph as swe
        today = _dt.date.fromisoformat(d['meta']['as_of'])
        tj = swe.julday(today.year, today.month, today.day, 12)
        cur = [(a, z) for a, z in sa['sade_sati'] if a <= tj <= z]
        fut = [(a, z) for a, z in sa['sade_sati'] if a > tj]
        if cur:
            add('Timing', 'Sade Sati is running now', f'Saturn is passing over the Moon sign area until '
                f'{jd_to_date(cur[0][1])}: a period that asks for patience, discipline and steady work.',
                f'Table 11: Sade Sati {_months(*cur[0])}', 'caution')
        elif fut:
            add('Timing', f'Next Sade Sati: {_months(*fut[0])}', 'Saturn will move through the 12th, 1st and 2nd signs '
                'from your Moon. Plan big commitments with this in mind.', 'Table 11', 'neutral')
        ash = [(a, z) for a, z in sa['8th_from_moon'] if a <= tj <= z]
        if ash:
            add('Timing', 'Saturn in the 8th from the Moon now', f'Ashtama Shani until {jd_to_date(ash[0][1])}: '
                'a time for caution with health, debts and sudden changes.', 'Table 11: 8th from Moon', 'caution')

    # --- ashtakavarga houses
    av = d.get('ashtakavarga')
    if av:
        sav = av['sav']
        by_house = sorted(range(12), key=lambda h: -sav[(lagna + h) % 12])
        top, low = by_house[:3], by_house[-2:]
        add('Strength', 'Strongest houses by Ashtakavarga',
            '; '.join(f"{ORD[h]} ({HOUSE_MEANING[h]}): {sav[(lagna + h) % 12]} bindus" for h in top) +
            '. Transits through these signs tend to bring good results.', 'Table 8: SAV row', 'positive')
        add('Strength', 'Weakest houses by Ashtakavarga',
            '; '.join(f"{ORD[h]} ({HOUSE_MEANING[h]}): {sav[(lagna + h) % 12]} bindus" for h in low) +
            '. These areas need more conscious effort.', 'Table 8: SAV row', 'caution')

    # --- yogas and doshas
    y = d.get('yogas')
    if y:
        names = []
        for r in y['raja_yogas'] + y['yogas']:
            nm = r['name'].replace(' yoga', '').replace(' Yoga', '')
            words = nm.lower().replace('-', ' ')
            bad = any(x in words for x in ('bhrashta', 'daridra', 'dharidhra', 'kemadruma', 'shakata', 'paasa'))
            if not bad and any(words == g.lower() or words.startswith(g.lower() + ' ') or words.endswith(' ' + g.lower())
                               for g in GOOD_YOGAS) and nm not in names:
                names.append(nm)
        if names:
            add('Yogas', f"Notable yogas: {', '.join(names[:6])}",
                'Classical combinations that support the chart. Their strength depends on the planets involved '
                '(see the strength tables).', 'Table 9', 'positive')
    present = [r['name'] for r in d.get('doshas', []) if r['present'] is True]
    add('Yogas', 'Doshas: ' + (', '.join(present) if present else 'none of the main doshas'),
        'Doshas are modifiers; most are reduced by benefic aspects or strong lords.' if present else
        'Manglik, Kala Sarpa and the other checked doshas are not present by the classical rules.',
        'Table 10', 'caution' if present else 'positive')

    # --- birth-time sensitivity
    to_edge, mins = lagna_sensitivity(P['Lagna']['deg'])
    if mins <= 8:
        nb = SIGNS[(lagna - 1) % 12] if P['Lagna']['deg'] < 15 else SIGNS[(lagna + 1) % 12]
        add('Core', 'Check the birth time',
            f"The Lagna is {to_edge:.2f}° from the edge of its sign. A clock error of "
            f"{'under a minute' if mins < 1 else f'about {mins} minutes'} would make "
            f'it {nb}, which changes every house. Use the time on the birth certificate.',
            f"Table 1: Lagna {P['Lagna']['deg']:.2f}° in {SIGNS[lagna]}", 'caution')
        out.insert(0, out.pop())  # the most important caveat goes first
    return out
