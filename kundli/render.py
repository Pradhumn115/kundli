"""Render an engine.Result as a detailed Markdown kundli report."""
from __future__ import annotations

from kundli.engine import (KARAKAS, NAKSHATRAS, PLANET_SHORT, PLANETS, SIGN_SHORT, SIGNS, Result, dms,
                           jd_to_date, lord_name)

# Systems whose current period did not match jagannathahora.com for the reference chart.
UNVERIFIED_DASHAS = {'Shashtisama', 'Kaala', 'Aayu', 'Tara', 'Karaka', 'Saptharishi Nakshatra', 'Moola Graha',
                     'Rashmi'}


def _t(headers, rows):
    out = ['| ' + ' | '.join(headers) + ' |', '|' + '---|' * len(headers)]
    for r in rows:
        out.append('| ' + ' | '.join('' if c is None else str(c) for c in r) + ' |')
    return '\n'.join(out)


def _sign(s, short=False):
    return (SIGN_SHORT if short else SIGNS)[s] if isinstance(s, int) else str(s)


def _dur(years):
    y = int(years)
    rem = (years - y) * 12
    m = int(rem)
    d = int(round((rem - m) * 30.4375))
    return ' '.join(p for p in [f'{y}y' if y else '', f'{m}m' if m else '', f'{d}d' if d else ''] if p) or '0d'


def _lords(lords, kind):
    return ' – '.join(lord_name(x, kind) for x in lords)


def render(res: Result) -> str:
    b, d = res.birth, res.data
    L = []
    w = L.append
    w(f"# Vedic Kundli — {b.name}\n")
    w("Generated locally with PyJHora + Swiss Ephemeris (see *Method* at the end). "
      "All degrees are sidereal (Lahiri), shown as degrees within the sign, truncated like Jagannatha Hora.\n")

    # ------------------------------------------------------------------ 0 birth
    w("## 0. Birth details\n")
    w(_t(['Field', 'Value'], [
        ['Name', b.name], ['Gender', b.gender or '—'],
        ['Date of birth', b.date.strftime('%d %B %Y')], ['Time of birth', '%02d:%02d:%02d' % tuple(b.time)],
        ['Place', b.place or '—'], ['Latitude / Longitude', f'{b.latitude:.5f} / {b.longitude:.5f}'],
        ['Time zone', f'UTC{b.tz_hours:+.2f}'],
        ['Ayanamsa', f"Lahiri ({dms(d['meta']['ayanamsa_value'])})"], ['Rahu/Ketu', 'Mean node'],
        ['Report "as of" date', d['meta']['as_of']],
    ]))
    w('')

    # ------------------------------------------------------------------ summary
    if 'planets' in d:
        P = {r['name']: r for r in d['planets']}
        lg, mo, su = P['Lagna'], P['Moon'], P['Sun']
        w("## 1. Summary\n")
        w(f"- **Lagna (Ascendant):** {SIGNS[lg['sign']]} {dms(lg['deg'], False)}, {lg['nakshatra']} pada {lg['pada']}")
        w(f"- **Moon sign (Rasi):** {SIGNS[mo['sign']]} {dms(mo['deg'], False)}, nakshatra **{mo['nakshatra']} pada {mo['pada']}**")
        w(f"- **Sun sign:** {SIGNS[su['sign']]} {dms(su['deg'], False)}, {su['nakshatra']} pada {su['pada']}")
        if 'vimshottari' in d:
            md, ad, pd = d['vimshottari']['current']
            cur = ' / '.join(lord_name(x[0][-1], 'planet') for x in (md, ad, pd) if x)
            w(f"- **Running Vimshottari (as of {d['meta']['as_of']}):** {cur}")
        w('')

    # ------------------------------------------------------------------ panchanga
    if 'panchanga' in d:
        w("## 2. Panchanga at birth\n")
        w(_t(['Item', 'Value'], [[k, v] for k, v in d['panchanga'].items()]))
        w('')

    # ------------------------------------------------------------------ planets
    if 'planets' in d:
        w("## 3. Planetary positions (D-1)\n")
        rows = []
        for r in d['planets']:
            flags = ', '.join(x for x in ['R' if r['retro'] and r['name'] not in ('Rahu', 'Ketu') else '',
                                          'Combust' if r['combust'] else ''] if x)
            rows.append([r['name'], SIGNS[r['sign']], dms(r['deg']), r['nakshatra'], r['pada'],
                         SIGNS[r['navamsa']], r['house'], r['karaka'], r['dignity'], flags])
        w(_t(['Body', 'Sign', 'Longitude', 'Nakshatra', 'Pada', 'Navamsa', 'House', 'Karaka', 'Dignity', 'Flags'], rows))
        w("\nHouse = whole-sign house from the Lagna. R = retrograde (Rahu/Ketu are always retrograde).\n")

    if 'karakas' in d:
        w("### Chara Karakas (Jaimini)\n")
        w(_t(['Karaka', 'Planet', 'Signifies'], [[f"{k['name']} ({k['code']})", k['planet'], k['meaning']]
                                                 for k in d['karakas']]))
        w('')

    def points(title, key, extra=None):
        if key not in d:
            return
        w(f"### {title}\n")
        hdr = ['Point', 'Sign', 'Longitude', 'Nakshatra', 'Pada', 'Navamsa'] + ([extra[0]] if extra else [])
        rows = [[r['name'], SIGNS[r['sign']], dms(r['deg']), r['nakshatra'], r['pada'],
                 SIGNS[r['navamsa']] if r['navamsa'] is not None else '—'] + ([r.get(extra[1], '')] if extra else [])
                for r in d[key]]
        w(_t(hdr, rows))
        w('')
    w("## 4. Other chart points\n")
    points('Upagrahas', 'upagrahas')
    points('Special Lagnas', 'special_lagnas')
    points('Varnada Lagnas', 'varnadas', ('Signifies', 'meaning'))
    points('Sphutas', 'sphutas')
    points('Sahams (36)', 'sahams', ('Signifies', 'meaning'))
    if 'sahams' in d:
        w("Sahams follow PyJHora's formulas. On the reference (night-birth) chart 26 of 36 matched "
          "jagannathahora.com; Mahatmaya, Asha, Samartha, Gaurava, Karma, Kali, Jadya, Vyaapaara, Sathru and "
          "Apamrithyu came out one sign apart (the site applies the '+30°' rule differently for night births).\n")

    # ------------------------------------------------------------------ vargas
    if 'vargas' in d:
        w("## 5. Divisional charts (D-1 … D-144)\n")
        w("Each line lists what sits in each sign: planets with degree-in-sign, then arudha padas "
          "(AL = Arudha Lagna, UL = Upapada). `(Sa)` = retrograde Saturn. Empty signs are omitted.\n")
        for f, v in d['vargas'].items():
            w(f"### D-{f} {v['name']} — Lagna in {SIGNS[v['lagna_sign']]}\n")
            rows = []
            for s in range(12):
                items = v['signs'][s]
                if items:
                    rows.append([f"{s + 1} {SIGNS[s]}", (s - v['lagna_sign']) % 12 + 1, ' '.join(items)])
            w(_t(['Sign', 'House', 'Contents'], rows))
            w('')

    # ------------------------------------------------------------------ arudhas / argala
    if 'arudhas' in d:
        a = d['arudhas']
        w("## 6. Arudhas (Jaimini padas)\n")
        w("### Bhava arudhas\n")
        w(_t(['Pada', 'Sign'], [[x['pada'], SIGNS[x['sign']]] for x in a['bhava']]))
        w("\n### Graha arudhas\n")
        w(_t(['Arudha of', 'Sign'], [[x['of'], SIGNS[x['sign']]] for x in a['graha'] if x['of'] != 'Lagna']))
        w("\n### Surya (from Sun) and Chandra (from Moon) arudhas\n")
        w(_t(['House'] + [str(i) for i in range(1, 13)],
             [['Surya'] + [_sign(s, True) for s in a['surya']], ['Chandra'] + [_sign(s, True) for s in a['chandra']]]))
        w('')
    if 'argala' in d:
        w("## 7. Argala and Virodhargala (D-1)\n")
        w("Argala = planets in the 2nd, 4th, 5th and 11th from a house (support); Virodhargala = planets in "
          "the 12th, 10th, 9th and 3rd (obstruction of the matching argala).\n")
        w(_t(['House', 'Sign', 'Argala 2nd | 4th | 5th | 11th', 'Virodhargala 12th | 10th | 9th | 3rd'],
             [[r['house'], SIGNS[r['sign']], ' | '.join(r['argala']), ' | '.join(r['virodhargala'])]
              for r in d['argala']]))
        w('')

    # ------------------------------------------------------------------ dashas
    if 'vimshottari' in d:
        v = d['vimshottari']
        w("## 8. Vimshottari dasha\n")
        md, ad, pd = v['current']
        w("### Mahadashas\n")
        w(_t(['Mahadasha', 'Start', 'End', 'Length'],
             [[('**%s (now)**' if md and r[1] == md[1] else '%s') % lord_name(r[0][0], 'planet'),
               jd_to_date(r[1]), jd_to_date(r[2]), _dur(r[3])] for r in v['mahadashas']]))
        w("\n(The first row starts before birth: it is the full period of the birth dasha; only the part after the "
          "birth date applies.)\n")
        if v['antardashas_current_md']:
            w(f"### Antardashas of the current mahadasha ({lord_name(md[0][0], 'planet')})\n")
            w(_t(['Antardasha', 'Start', 'End'],
                 [[('**%s (now)**' if ad and r[1] == ad[1] else '%s') % _lords(r[0], 'planet'),
                   jd_to_date(r[1]), jd_to_date(r[2])] for r in v['antardashas_current_md']]))
            w('')
        if v['pratyantars_current_ad']:
            w(f"### Pratyantardashas of the current antardasha ({_lords(ad[0], 'planet')})\n")
            w(_t(['Pratyantar', 'Start', 'End'],
                 [[('**%s (now)**' if pd and r[1] == pd[1] else '%s') % _lords(r[0], 'planet'),
                   jd_to_date(r[1]), jd_to_date(r[2])] for r in v['pratyantars_current_ad']]))
            w('')
    if 'other_dashas' in d:
        w("## 9. Other dasha systems\n")
        w("First-level periods plus the running sub-period. Systems marked † gave a different running period "
          "from jagannathahora.com on the reference chart, so treat them with caution.\n")
        for o in d['other_dashas']:
            mark = ' †' if o['name'] in UNVERIFIED_DASHAS else ''
            if o['error']:
                w(f"- **{o['name']}{mark}:** could not compute ({o['error']})")
                continue
            c1, c2 = o['current']
            seq = '; '.join(f"{_lords(r[0], o['kind'])} {jd_to_date(r[1])}" for r in o['l1'][:14])
            now = ''
            if c1:
                now = f" — **now: {_lords(c1[0], o['kind'])}** ({jd_to_date(c1[1])} → {jd_to_date(c1[2])})"
                if c2:
                    now += f", sub-period **{_lords(c2[0], o['kind'])}** ({jd_to_date(c2[1])} → {jd_to_date(c2[2])})"
            w(f"- **{o['name']}{mark}**{now}. Sequence: {seq}{' …' if len(o['l1']) > 14 else ''}")
        w('')

    # ------------------------------------------------------------------ strength
    if 'strength' in d:
        s = d['strength']
        sb = s['shadbala']
        w("## 10. Strength\n")
        w("### Shadbala (virupas)\n")
        names = PLANETS[:7]
        rows = []
        for i, p in enumerate(names):
            req = sb['required_rupas'][i]
            rows.append([p, sb['sthana'][i], sb['dig'][i], sb['kaala'][i], sb['cheshta'][i], sb['naisargika'][i],
                         sb['drik'][i], sb['total'][i], sb['rupas'][i], req, sb['ratio'][i],
                         'Strong' if sb['ratio'][i] >= 1 else 'Weak'])
        w(_t(['Planet', 'Sthana', 'Dig', 'Kaala', 'Cheshta', 'Naisargika', 'Drik', 'Total', 'Rupas',
              'Required', 'Ratio', 'Verdict'], rows))
        w("\nSthana, Dig, Cheshta and Naisargika match jagannathahora.com exactly; Kaala and Drik bala use "
          "PyJHora's formulas and can differ from the site (so do Total/Ratio).\n")
        bb = s['bhava_bala']
        order = sorted(range(12), key=lambda i: -bb['virupas'][i])
        rank = {h: i + 1 for i, h in enumerate(order)}
        w("### Bhava Bala (house strength)\n")
        w(_t(['House', 'Virupas', 'Rupas', 'Rank'], [[h + 1, bb['virupas'][h], bb['rupas'][h], rank[h]]
                                                    for h in range(12)]))
        w("\n(Bhava bala uses PyJHora's formula and differs from jagannathahora.com.)\n")
        w("### Other balas\n")
        w(_t(['Planet', 'Harsha', 'Pancha-vargeeya', 'Dwadasa-vargeeya', 'Ishta phala'],
             [[p, s['harsha'].get(i), s['pancha_vargeeya'].get(i), s['dwadasa_vargeeya'].get(i),
               s['ishta_phala'][i] if i < len(s['ishta_phala']) else ''] for i, p in enumerate(names)]))
        w("\nHarsha bala matches the site; the other three are PyJHora's values and may differ.\n")
        w("### Vimsopaka (0–20) and Vaiseshikamsa (count of good vargas)\n")
        g = s['varga_groups']
        rows = []
        for i, p in enumerate(PLANETS):
            row = [p]
            for grp in ('shadvarga', 'sapthavarga', 'dhasavarga', 'shodhasavarga'):
                vv = g[grp]['vimsopaka'].get(i)
                vs = g[grp]['vaiseshikamsa'].get(i)
                row.append(f"{vv[2]:.1f} / {vs[2]}" + (f" ({vv[1]})" if vv and vv[1] else '') if vv else '')
            rows.append(row)
        w(_t(['Planet', 'Shadvarga', 'Saptavarga', 'Dashavarga', 'Shodashavarga'], rows))
        w("\nEach cell: vimsopaka points / vaiseshikamsa count (vargas where the planet is well placed).\n")

    if 'ashtakavarga' in d:
        a = d['ashtakavarga']
        w("## 11. Ashtakavarga\n")
        hdr = ['Chart'] + SIGN_SHORT + ['Total']
        names = PLANETS[:7] + ['Lagna']
        rows = [[n] + list(a['bav'][i]) + [sum(a['bav'][i])] for i, n in enumerate(names)]
        rows.append(['**SAV**'] + list(a['sav']) + [sum(a['sav'])])
        w(_t(hdr, rows))
        if a.get('reduced_bav'):
            w("\n### Reduced BAV (after Trikona and Ekadhipatya shodhana)\n")
            w(_t(hdr, [[n] + list(a['reduced_bav'][i]) + [sum(a['reduced_bav'][i])] for i, n in enumerate(names[:7])]))
        w("\n### Pindas\n")
        p = a['pindas']
        w(_t(['Planet', 'Rasi pinda', 'Graha pinda', 'Sodhya pinda'],
             [[n, p['rasi'][i], p['graha'][i], p['sodhya'][i]] for i, n in enumerate(PLANETS[:7])]))
        w("\nBAV/SAV and Graha pinda match jagannathahora.com; Rasi pinda (and so Sodhya pinda) can differ.\n")

    # ------------------------------------------------------------------ yogas / doshas
    if 'yogas' in d:
        y = d['yogas']
        w("## 12. Yogas\n")
        w("Classical combinations found by PyJHora's rule set. They are reference points, not predictions; "
          "many are modified or cancelled by other factors.\n")
        if y['raja_yogas']:
            w("### Raja yogas\n")
            w(_t(['Yoga', 'Chart / pair', 'Condition', 'Classical effect'],
                 [[r['name'], r['chart'], r['condition'], r['effect']] for r in y['raja_yogas']]))
            w('')
        w("### Other yogas\n")
        seen = set()
        rows = []
        for r in y['yogas']:
            key = (r['name'], r['condition'])
            if key in seen:
                continue
            seen.add(key)
            rows.append([r['name'], r['chart'], r['condition'], r['effect']])
        w(_t(['Yoga', 'Chart', 'Condition', 'Classical effect'], rows))
        w('')
    if 'doshas' in d:
        w("## 13. Doshas\n")
        rows = []
        for r in d['doshas']:
            st = r['present']
            st = 'Present' if st is True else 'Not present' if st is False else (st or 'Unknown')
            rows.append([r['name'], st])
        w(_t(['Dosha', 'Status'], rows))
        w('')

    # ------------------------------------------------------------------ saturn / transit
    if 'saturn' in d:
        s = d['saturn']
        w("## 14. Saturn transits\n")
        w(f"Natal Moon sign: {SIGNS[s['moon_sign']]}; Lagna: {SIGNS[s['lagna_sign']]}. Sign-based periods.\n")
        def per(lst):
            return '; '.join(f"{jd_to_date(a)} → {jd_to_date(b_)}" for a, b_ in lst) or '—'
        w(_t(['Transit', 'Periods'], [
            ['Sade Sati (12th, 1st, 2nd from Moon)', per(s['sade_sati'])],
            ['4th from Moon (Kantaka)', per(s['4th_from_moon'])], ['8th from Moon (Ashtama)', per(s['8th_from_moon'])],
            ['4th from Lagna', per(s['4th_from_lagna'])], ['8th from Lagna', per(s['8th_from_lagna'])],
        ]))
        w('')
    if 'transit' in d:
        t = d['transit']
        w(f"## 15. Transit snapshot — {t['date']} 12:00 at the birth place\n")
        w(_t(['Planet', 'Sign', 'Degree', 'Nakshatra', 'From Moon', 'From Lagna', 'SAV bindus'],
             [[r['name'], SIGNS[r['sign']], dms(r['deg'], False), f"{r['nakshatra'][0]} P{r['nakshatra'][1]}",
               r['from_moon'], r['from_lagna'], r['sav']] for r in t['rows']]))
        w('')

    # ------------------------------------------------------------------ method
    w("## Method and accuracy\n")
    w("- Engine: [PyJHora](https://github.com/naturalstupid/PyJHora) 5.0.6 (Python port of Jagannatha Hora) "
      "on the Swiss Ephemeris, with these corrections/configuration:")
    for f in d['meta']['fixes']:
        w(f"  - {f}")
    w("- Checked against jagannathahora.com on a reference chart: planets, lagna, all 23 divisional charts, "
      "upagrahas, special and varnada lagnas, sphutas, sahams, karakas, arudhas, Ashtakavarga, Vimshottari "
      "dates (all levels), Sade Sati, Dig/Sthana/Cheshta/Naisargika bala, Vimsopaka and Harsha bala all match. "
      "Kaala/Drik/Bhava bala, Rasi pinda, Pancha/Dwadasa-vargeeya, Ishta phala, 10 of 36 sahams and the † dasha "
      "systems use PyJHora formulas that differ from the site.")
    w("- The birth time drives everything fast-moving (Lagna, D-60+, upagrahas, special lagnas). "
      "A few minutes' error can change these.")
    if res.errors:
        w("\n### Sections that failed\n")
        for k, v in res.errors.items():
            if not k.endswith('_trace'):
                w(f"- {k}: {v}")
    return '\n'.join(L) + '\n'
