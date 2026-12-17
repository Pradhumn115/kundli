"""Prompts that teach a general-purpose AI how to read a kundli file produced by this tool."""

BASE_PROMPT = """You are an experienced Vedic (Jyotish) astrologer and a careful analyst. My kundli is attached as a Markdown file computed with Jagannatha Hora methods (Lahiri ayanamsa, mean node, whole-sign houses).

Rules
1. Use only the data in the file. If something is not there, say so. Never invent a placement, degree or date.
2. Cite the table and row behind every claim, e.g. "D-10, 10th house: Sun".
3. Before answering, list the houses, lords, karakas, divisional charts and dasha periods that matter for my question.

Method, in this order
a. Promise: is the matter shown in D-1? The house, its lord, planets in it and aspecting it, the natural karaka.
b. Confirm in the matching varga: D-9 marriage, D-10 career, D-7 children, D-4 property, D-24 education, D-6 and D-30 health.
c. Strength: Shadbala ratio, dignity, combustion, Ashtakavarga bindus of the house.
d. Jaimini check: chara karakas, Arudha Lagna, Upapada, Chara dasha.
e. Timing: Vimshottari mahadasha, antardasha and pratyantar of the lords involved, then Saturn and Jupiter transits over the house and its lord (SAV above 28 helps).
f. Yogas and doshas only as modifiers, never on their own.

Answer format
- Short answer first, in three or four lines.
- Evidence table: factor · where in the file · effect.
- Timing windows with exact start and end dates.
- Confidence (high, medium or low) and what would change it.
- Practical guidance. No fear or fatalism; no medical, legal or financial instructions.

My question:"""

LENSES = [
    ('Parashari', 'Lens: Parashari',
     'Houses, lords, aspects, yogas and Vimshottari. The default; right for most questions.'),
    ('Jaimini', 'Lens: Jaimini',
     'Chara karakas, arudhas, sign aspects, Chara and Narayana dasha. Good for status and public image.'),
    ('Timing', 'Lens: Timing',
     'Dashas to pratyantar, transits, Sade Sati and the annual chart. For "when" questions.'),
    ('Strength audit', 'Lens: Strength',
     'Shadbala, Bhava bala, Vimsopaka and Ashtakavarga: which planets can actually deliver.'),
    ('Whole life', 'Lens: Overview',
     'All twelve houses in turn, then the five most important periods ahead.'),
]

# topic, houses, karakas, charts, timing, questions
TOPICS = [
    ('Career', '10, 6, 2, 11', 'Sun, Saturn, Mercury, AmK', 'D-1, D-10, D-9', 'Vimshottari, Chara dasha, Saturn transit',
     ['Which kind of work suits me best, and why?', 'When is the best window to change jobs in the next three years?',
      'Am I better suited to a job or to my own business?', 'Will I rise to a senior position, and when?']),
    ('Marriage and relationships', '7, 2, 8, 12', 'Venus, Jupiter, DK', 'D-1, D-9, Upapada (UL)',
     'Dashas of the 7th lord and Venus, Jupiter transit',
     ['What does my chart say about my future partner?', 'Which periods are favourable for marriage?',
      'What should I keep in mind for a lasting relationship?', 'Is there any dosha affecting marriage, and how strong is it?']),
    ('Money and wealth', '2, 11, 5, 9', 'Jupiter, Venus', 'D-1, D-2, D-4, Indu Lagna, Arudha Lagna',
     'Dashas of the 2nd and 11th lords',
     ['What are my main sources of income?', 'When should I be careful with money?',
      'Which periods are best for savings and investments?', 'Do I have strong wealth yogas?']),
    ('Health and energy', '1, 6, 8, 12', 'Sun, Moon, Lagna lord', 'D-1, D-6, D-30', 'Dashas of the 6th and 8th lords',
     ['Which areas of wellbeing should I look after?', 'Which periods need more rest and care?',
      'How strong is my overall vitality?']),
    ('Education and learning', '4, 5, 9', 'Mercury, Jupiter', 'D-1, D-24', 'Dasha of the 5th lord',
     ['Which subjects come naturally to me?', 'Is higher study or study abroad indicated, and when?',
      'How can I make the most of my learning style?']),
    ('Children', '5, 9', 'Jupiter, PK', 'D-1, D-7, Beeja and Kshetra sphuta', 'Dashas of the 5th lord and Jupiter',
     ['What does the chart show about children?', 'Which periods are favourable for children?']),
    ('Home, property, vehicles', '4, 11', 'Mars, Moon, Venus, MK', 'D-1, D-4, D-16', 'Dasha of the 4th lord, Saturn transit',
     ['When is a good time to buy a home?', 'Is property a good source of wealth for me?']),
    ('Travel and living abroad', '12, 9, 3, 7', 'Rahu, Moon', 'D-1, D-4, D-12', 'Dashas of Rahu and the 12th lord',
     ['Do I have a strong chance of settling abroad?', 'Which periods favour foreign travel or relocation?']),
    ('Parents and family', '4, 9, 10, 2', 'Moon, Sun, MK, PiK', 'D-1, D-12', 'Dashas of the 4th and 9th lords',
     ['What does the chart show about my relationship with my parents?', 'Which periods need extra care for family?']),
    ('Spiritual path', '12, 9, 5, 8', 'Ketu, Jupiter, AK', 'D-1, D-9, D-20, Karakamsa', 'Dashas of Ketu and the 12th lord',
     ['What kind of spiritual practice suits me?', 'What is my Atma Karaka teaching me?']),
    ('This year and right now', 'All, from Moon and Lagna', 'Running dasha lords', 'D-1, transits',
     'Pratyantar, Sade Sati, SAV of transit signs',
     ['Give me a month-by-month outlook for the next 12 months.', 'What is my current dasha period about?',
      'What should I focus on in the next six months?', 'Which dates in the next year are most important?']),
]

GENERAL_QUESTIONS = [
    'Give me an overview of my chart: strengths, challenges and the main themes of my life.',
    'Read all twelve houses one by one, briefly.',
    'Which planets are strongest and weakest in my chart, and what does that mean in practice?',
    'What are my five most important periods in the next 20 years?',
    'Read my chart with the Jaimini lens: Atma Karaka, Arudha Lagna and Chara dasha.',
    'Which remedies or habits does the chart suggest, without fear or superstition?',
    'If my birth time could be wrong by ten minutes, what would change?',
    'Explain my running dasha and antardasha in simple words, with dates.',
]


def prompt_pack_md(name: str | None = None) -> str:
    who = f" for {name}" if name else ''
    out = [f"# Kundli prompt pack{who}", '',
           'Use with the AI-ready kundli file. Open a new chat in ChatGPT, Claude or Gemini, attach the file, paste the '
           'base prompt, then ask one question at a time. Follow up with "show the evidence" or "which dates exactly?".', '',
           '## 1. Base prompt (paste first)', '', '```text', BASE_PROMPT, '```', '',
           '## 2. Ways to read (add one line to the prompt)', '',
           '| Lens | Add this line | What it does |', '|---|---|---|']
    out += [f'| {n} | `{line}` | {d} |' for n, line, d in LENSES]
    out += ['', '## 3. What to read for each topic', '',
            '| Topic | Houses | Karakas | Charts | Timing |', '|---|---|---|---|---|']
    out += [f'| {t} | {h} | {k} | {c} | {tm} |' for t, h, k, c, tm, _ in TOPICS]
    out += ['', '## 4. Ready questions', '', '### General']
    out += [f'- {q}' for q in GENERAL_QUESTIONS]
    for t, *_, qs in TOPICS:
        out += ['', f'### {t}'] + [f'- {q}' for q in qs]
    out += ['', '## 5. Notes', '',
            '- If the Lagna is within about 1° of a sign boundary, ask the AI to read both possible Lagnas.',
            '- The AI explains classical indications; it is not a substitute for medical, legal or financial advice.', '']
    return '\n'.join(out)


def question_count() -> int:
    return len(GENERAL_QUESTIONS) + sum(len(t[5]) for t in TOPICS)
