"""Draws documents on a fake desk with the installed game's own images, then reads them back.

Skipped when the game is not installed. Nothing from the game is stored in this repository.
"""
import csv
import io
import os
import random
import sys
import unittest
import zipfile

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from checks import Session, inspect, verdict                                               # noqa: E402
from gamedata import LOC, GameData, encode, find_install, rule_name                         # noqa: E402
from layout import (BUBBLE, BUBBLE_TEXT, DESK, DOCUMENTS, ISSUING_CITIES, NATIVE_H, NATIVE_W,  # noqa: E402
                    SEAL_SIZE, SEALS, VALID_SEALS)
from reader import BOOTH_FONT, FONT, Reader, decode, stain, to_native                      # noqa: E402

FOLDER = find_install()
GLYPHS = {c: np.array([[p == '#' for p in row] for row in k.split('/')]) for k, c in FONT.items()}
BOOTH = {c: np.array([[p == '#' for p in row] for row in k.split('/')]) for k, c in BOOTH_FONT.items()}
INK = 0x6A5A82
VALUES = {'number': 'MAQ67-P6KWP', 'birth': '01.11.1939', 'sex': 'F', 'city': 'Shingleton',
          'expires': '25.10.1983', 'valid_on': '06.12.1982', 'purpose': 'TRANSIT', 'duration': '14 DAYS',
          'weight': '91kg', 'height': '178cm', 'nation': 'OBRISTAN', 'field': 'FISHING', 'district': 'ALTAN DISTRICT',
          'alias': 'Max Rex', 'date1': '01.05.1980', 'shot1': 'POLIO', 'date3': '11.11.1981', 'shot3': 'HPV'}
COUNTRIES = ('REPUBLIA, ARSTOTZKA,', 'IMPOR')


def line(text, glyphs=GLYPHS):
    height = next(iter(glyphs.values())).shape[0]
    parts = []
    for c in text:
        parts += [np.zeros((height, 3 if c == ' ' else 0), bool)] if c == ' ' else [glyphs[c], np.zeros((height, 1), bool)]
    return np.hstack(parts)[:, :-1]                      # no blank column after the last letter


class Font(unittest.TestCase):
    def test_every_character_reads_back(self):
        for char in FONT.values():
            self.assertEqual(decode(line(char)), char)
        self.assertEqual(decode(line('Virtanen, Simo')), 'Virtanen, Simo')

    def test_booth_digits(self):
        self.assertEqual(decode(line('0123456789', BOOTH), BOOTH_FONT, 99), '0123456789')


@unittest.skipUnless(FOLDER, 'Papers, Please is not installed')
class Desk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = GameData(FOLDER)
        cls.reader = Reader(cls.data)
        cls.blank = {}
        cls.languages = sorted({l for v in cls.data.templates.values() for l in v})
        for language in cls.languages:
            with zipfile.ZipFile(os.path.join(FOLDER, LOC, language + '.zip')) as z:
                for kind, (image, _) in DOCUMENTS.items():
                    with Image.open(io.BytesIO(z.read('/papers/%s.png' % image))) as im:
                        a = np.array(im.convert('RGBA'))
                    pixels = encode(a)
                    values, counts = np.unique(pixels[a[..., 3] == 255], return_counts=True)
                    pixels[pixels == 0] = values[counts.argmax()]      # the game hides the position dots
                    cls.blank[language, kind] = pixels, a[..., 3] == 255

    def setUp(self):
        self.reader.votes.clear()

    def document(self, kind, language='en', name='Virtanen, Simo', seal=0, at=(20, 12), seal_last=False, **other):
        pixels, solid = self.blank[language, kind]
        pixels, expected, values = pixels.copy(), {}, dict(VALUES, **other)
        if kind in SEALS:
            expected['seal'] = 'missing' if seal is None else 'valid' if seal in VALID_SEALS else 'forged'
            if seal is not None:
                drawings, colour = self.data.seals[SEALS[kind]][language]
                area = pixels[at[1]:at[1] + SEAL_SIZE, at[0]:at[0] + SEAL_SIZE]
                if not seal_last:
                    area[drawings[seal]] = stain(area, colour)[drawings[seal]]
        for field, (x0, x1, y) in self.data.templates[kind][language][1].items():
            text = name if field == 'name' else values.get(field)
            if text is None:
                expected[field] = ''
                continue
            mask = line(text)
            self.assertLess(mask.shape[1], x1 - x0 + 1, (kind, field))
            left = kind in ISSUING_CITIES or kind == 'id_card' or field == 'number' and kind != 'entry_permit'
            x = x0 + 1 if left else x0 + (x1 - x0 - mask.shape[1]) // 2
            pixels[y - 5:y + 3, x:x + mask.shape[1]][mask] = INK
            expected[field] = text
        if kind in SEALS and seal is not None and seal_last:        # a seal on top of the text
            area[drawings[seal]] = stain(area, colour)[drawings[seal]]
        expected.pop('name2', None)
        if kind == 'vaccine':
            rows = [(expected.pop('date%d' % i), expected.pop('shot%d' % i)) for i in (1, 2, 3)]
            expected['shots'] = (rows[0], rows[2])
        if kind == 'diplomatic':
            for i, text in enumerate(COUNTRIES):
                mask = line(text)
                pixels[152 + 9 * i:160 + 9 * i, 21:21 + mask.shape[1]][mask] = INK
            expected['access'] = ' '.join(COUNTRIES)
        return pixels, solid, expected

    @staticmethod
    def screen():
        return np.full((NATIVE_H, NATIVE_W), 0x191212)

    @staticmethod
    def put(screen, pixels, solid, x, y):
        x, y = x + DESK[0], y + DESK[1]
        x0, y0 = max(x, DESK[0]), max(y, DESK[1])
        x1, y1 = min(x + pixels.shape[1], DESK[2]), min(y + pixels.shape[0], DESK[3])
        part, ok = pixels[y0 - y:y1 - y, x0 - x:x1 - x], solid[y0 - y:y1 - y, x0 - x:x1 - x]
        screen[y0:y1, x0:x1][ok] = part[ok]

    def test_all_languages_are_usable(self):
        self.assertGreaterEqual(len(self.languages), 10)
        for kind, versions in self.data.templates.items():
            # one pack draws its own Cobrastan passport; it is recognised by the others' drawing
            self.assertGreaterEqual(len(versions), len(self.languages) - (kind == 'cobrastan'), kind)

    def test_every_document_in_every_language(self):
        for language, kind in self.blank:
            if kind in ('rules', 'cobrastan'):
                continue
            self.reader.votes.clear()
            screen = self.screen()
            pixels, solid, expected = self.document(kind, language)
            self.put(screen, pixels, solid, 90, 8)
            documents = self.reader.read(screen)['documents']
            self.assertEqual(len(documents), 1, (language, kind))
            self.assertEqual(documents[0]['fields'], expected, (language, kind))
            self.assertEqual(documents[0].get('nation', kind), kind)
            self.assertEqual(self.reader.language, language, kind)

    def clutter(self, screen, rng):
        """The mouse pointer, and corners of other things peeping out."""
        pointer = np.full((16, 11), 0xFFFFFF)
        pointer[2:12, 2:7] = 0
        specks = [np.full((rng.randint(1, 9), rng.randint(1, 9)), rng.choice((0xFFFFFF, 0x322525, 0xB0A090)))
                  for _ in range(rng.randint(0, 20))]
        for thing in [pointer] + specks:
            self.put(screen, thing, np.ones(thing.shape, bool), rng.randint(0, 380), rng.randint(0, 200))

    def test_honest_entrants_on_a_messy_desk(self):
        """From papers to verdict: never a false DENY on the way, LOOKS OK once everything was visible."""
        rng = random.Random(3)
        for _ in range(12):
            language, nation = rng.choice(self.languages), rng.choice([n for n in ISSUING_CITIES if n != 'Arstotzka'])
            country = next(n for n, key in self.data.nations.items() if key == nation and len(n) < 12
                           and all(c in GLYPHS or c == ' ' for c in n))
            papers = [self.document(kind, language, seal=rng.choice((0, 1)), at=(rng.randint(5, 80), rng.randint(5, 30)),
                                    seal_last=rng.random() < 0.5, city=rng.choice(ISSUING_CITIES[nation]), nation=country)[:2]
                      for kind in (nation, 'access_permit', 'work_pass', 'vaccine', 'id_supplement')]
            self.reader.votes.clear()
            session = Session()

            def look(screen):
                for _ in range(2):
                    session.update(dict(self.reader.read(screen), date='23.12.82', weight=91))
                return inspect(session.date, session.weight, session.documents(), self.data, session.page,
                               session.said, self.reader.language, session.order)
            for _ in range(10):
                screen = self.screen()
                for paper in rng.sample(papers, rng.randint(1, 5)):
                    self.put(screen, *paper, rng.randint(-40, 300), rng.randint(-60, 120))
                self.clutter(screen, rng)
                self.assertEqual([r for r in look(screen) if r[0] == 'bad'], [], (language, nation))
            for paper in papers:
                screen = self.screen()
                self.put(screen, *paper, 90, 8)
                results = look(screen)
            self.assertEqual(verdict(results), 'LOOKS OK', (language, nation, [r for r in results if r[0] != 'ok']))

    def test_one_forged_detail_is_enough(self):
        """Every kind of forgery, from the pixels to the verdict."""
        good = dict(city='Vedor', nation='KOLECHIA')
        for kind, change, title in (
                (None, {}, None),
                ('entry_permit', {'name': 'Virtanen, Sima'}, 'Different name on the entry permit'),
                ('entry_permit', {'number': 'MAQ67-P6KWF'}, 'Different passport number on the entry permit'),
                ('entry_permit', {'expires': '05.12.1982'}, 'Entry permit expired'),
                ('entry_permit', {'seal': 4}, 'Forged seal on the entry permit'),
                ('entry_permit', {'seal': None}, 'No seal on the entry permit'),
                ('id_supplement', {'weight': '97kg'}, 'Weight does not match the ID supplement'),
                ('Kolechia', {'city': 'Skal'}, 'Wrong issuing city'),
                ('Kolechia', {'expires': '05.12.1982'}, 'Passport expired'),
                ('work_pass', {'expires': '10.12.1982'}, 'Work pass ends before the stay does'),
                ('work_pass', {'seal': 7}, 'Forged seal on the work pass')):
            self.reader.votes.clear()
            session = Session()
            for paper in ('Kolechia', 'entry_permit', 'id_supplement', 'work_pass'):
                screen = self.screen()
                pixels, solid, _ = self.document(paper, 'it', **dict(good, **change if paper == kind else {}))
                self.put(screen, pixels, solid, 90, 8)
                for _ in range(2):
                    session.update(dict(self.reader.read(screen), date='06.12.82', weight=91))
            results = inspect(session.date, session.weight, session.documents(), self.data)
            self.assertEqual([t for level, t, _ in results if level == 'bad'], [title] if title else [])
            self.assertEqual(verdict(results), 'DENY' if title else 'LOOKS OK', results)

    def test_clutter_never_causes_a_wrong_reading(self):
        rng, right, covered = random.Random(1), 0, 0
        kinds = [k for k in DOCUMENTS if k not in ('rules', 'cobrastan')]
        for round_ in range(120):
            language = rng.choice(self.languages)
            self.reader.votes.clear()
            self.reader.votes[language] = 5
            screen, truth = self.screen(), {}
            for kind in rng.sample(kinds, 4):
                pixels, solid, expected = self.document(kind, language, seal=rng.choice([None, 0, 0, 1, 1, *range(2, 9)]),
                                                        at=(rng.randint(5, 80), rng.randint(5, 30)),
                                                        seal_last=rng.random() < 0.5)
                self.put(screen, pixels, solid, rng.randint(-40, 300), rng.randint(-60, 120))
                truth[kind] = expected
            self.clutter(screen, rng)
            for d in self.reader.read(screen)['documents']:
                kind = d.get('nation', d['kind'])
                self.assertIn(kind, truth)
                for field, value in d['fields'].items():
                    if not value or '?' in value:       # unread or unclear: never called a mismatch
                        covered += 1
                    else:
                        self.assertEqual(value, truth[kind][field], (round_, kind, field))
                        right += 1
        self.assertGreater(right, 500)
        self.assertGreater(covered, 100)

    def test_every_seal(self):
        for kind, sheet in SEALS.items():
            for language in ('en', 'it', 'ru'):
                for seal in [None, *range(9)]:
                    for at in ((3, 4), (70, 9)):
                        self.reader.votes.clear()
                        screen = self.screen()
                        pixels, solid, expected = self.document(kind, language, seal=seal, at=at)
                        self.put(screen, pixels, solid, 120, 5)
                        fields = self.reader.read(screen)['documents'][0]['fields']
                        self.assertEqual(fields['seal'], expected['seal'], (kind, language, seal, at))

    def test_partly_covered_seal(self):
        """The corner of a seal may be enough, but half a seal must never be judged wrongly."""
        seen = set()
        for seal in range(9):
            pixels, solid, expected = self.document('entry_permit', 'it', seal=seal)
            for dx, dy in ((-30, 0), (30, 0), (0, -30), (0, 30), (-12, -12), (25, 25)):
                screen = self.screen()
                self.put(screen, pixels, solid, 120, 5)
                self.put(screen, np.full((SEAL_SIZE, SEAL_SIZE), 0x322525), np.ones((SEAL_SIZE,) * 2, bool), 140 + dx, 17 + dy)
                found = self.reader.read(screen)['documents'][0]['fields']['seal']
                self.assertIn(found, (None, expected['seal']), (seal, dx, dy))
                seen.add(found)
        self.assertEqual(seen, {None, 'valid', 'forged'})

    def test_cobrastan(self):
        screen = self.screen()
        self.put(screen, *self.blank['it', 'cobrastan'], 90, 8)
        self.assertEqual([d['kind'] for d in self.reader.read(screen)['documents']], ['cobrastan'])

    def test_rulebook_page(self):
        for language in self.languages:
            with zipfile.ZipFile(os.path.join(FOLDER, LOC, language + '.zip')) as z, \
                    io.TextIOWrapper(z.open('/data/Loc.csv'), encoding='utf-8') as f:
                texts = {rule_name(r[1]): r[2] for r in csv.reader(f, skipinitialspace=True)
                         if len(r) > 2 and r[0] == 'facts' and rule_name(r[1])}
            if any(c not in GLYPHS and c != ' ' for text in texts.values() for c in text):
                continue                                # cannot draw this alphabet
            never = {'ban ' + n for n in ISSUING_CITIES} - {'ban Impor', 'ban UnitedFed'}   # not in the story
            names = ['passport'] + sorted(set(texts) - {'passport'} - never)
            for chosen in (names[:3], names[:10], names[:1] + names[-9:]):
                self.reader.votes.clear()
                self.reader.votes[language] = 1
                pixels, solid = self.blank[language, 'rules']
                pixels = pixels.copy()
                boxes = self.data.templates['rules'][language][1]
                for i, rule in enumerate(chosen):
                    whole = texts[rule]                 # break the line at the last space or hyphen that fits
                    cut = max(n for n in range(1, len(whole) + 1) if line(whole[:n]).shape[1] <= 92
                              and (n == len(whole) or whole[n] == ' ' or whole[n - 1] == '-'))
                    rows = whole[:cut], whole[cut:].strip()
                    for text, part in zip(rows, 'ab'):
                        x0, x1, y = boxes['rule%d%s' % (i, part)]
                        if text:
                            mask = line(text)
                            self.assertLess(mask.shape[1], x1 - x0, text)
                            pixels[y - 5:y + 3, x0 + 1:x0 + 1 + mask.shape[1]][mask] = 0x574848
                screen = self.screen()
                self.put(screen, pixels, solid, 90, 8)
                self.assertEqual(self.reader.read(screen)['page'], tuple(sorted(chosen)), language)
                self.put(screen, np.full((9, 30), 0xFFFFFF), np.ones((9, 30), bool), 120, 60)
                self.assertIsNone(self.reader.read(screen)['page'])

    def bubble(self, screen, y, text, entrant=True):
        """A speech bubble. Any font will do: sentences are recognised by their shape."""
        mask = line(text)
        width = mask.shape[1] + 10
        x = 178 - width if entrant else 0
        screen[y:y + 16, x:x + width] = BUBBLE
        screen[y + 4:y + 12, x + 5:x + 5 + mask.shape[1]][mask] = BUBBLE_TEXT

    def test_speech(self):
        letters = 'abcdefghijklmnopqrstuvwxyzABCDEFG'
        write = lambda shape: ' '.join(''.join(c if c == '.' else letters[c] for c in word) for word in shape)   # noqa: E731
        self.reader.votes['it'] = 1
        visit = next(s for s, (q, m) in self.data.spoken['it'].items() if (q, set(m)) == ('purpose', {'visit'}) and len(s) == 2)
        work = next(s for s, (q, m) in self.data.spoken['it'].items() if (q, set(m)) == ('purpose', {'work'}) and len(s) == 3)
        stop = {'.': np.array([[p == '#' for p in row] for row in './././././#/#/.'.split('/')])}
        saved = GLYPHS['.']
        GLYPHS.update(stop)
        try:
            screen = self.screen()
            self.bubble(screen, 110, write(visit))
            self.assertEqual(self.reader.read(screen)['said'], {'purpose': {'visit'}})
            self.bubble(screen, 130, write(work), entrant=False)          # the inspector's words do not count
            self.assertEqual(self.reader.read(screen)['said'], {'purpose': {'visit'}})
            self.bubble(screen, 150, write(work))                         # the last answer wins
            self.assertEqual(self.reader.read(screen)['said'], {'purpose': {'work'}})
            self.bubble(screen, 170, 'abcd efg')
            self.assertEqual(self.reader.read(screen)['said'], {'purpose': {'work'}})
        finally:
            GLYPHS['.'] = saved

    def test_booth(self):
        for date, weight in (('06.12.82', 91), ('23.11.82', 104), ('82.12.03', 57)):
            screen = self.screen()
            screen[288:320, 0:178] = 0x6A522F
            for text, x, y in ((date, 4, 312), (('%dkg' % weight).replace('g', ''), 153, 298)):
                mask = line(text, BOOTH)
                screen[y:y + 5, x:x + mask.shape[1]][mask] = 0x422A1C
            read = self.reader.read(screen)
            self.assertEqual((read['date'], read['weight']), (date, weight))
        screen[288:320, 0:178] = 0x6A522F
        self.assertEqual(self.reader.read(screen)['weight'], 0)

    def test_window_sizes(self):
        rgb = np.random.default_rng(0).integers(0, 255, (NATIVE_H, NATIVE_W, 3), dtype=np.uint8)
        native = encode(rgb)
        for w, h, s in ((570, 320, 1), (1280, 720, 2), (1920, 1080, 3), (2560, 1440, 4)):
            window = Image.new('RGB', (w, h))
            window.paste(Image.fromarray(rgb).resize((570 * s, 320 * s), Image.NEAREST),
                         ((w - 570 * s) // 2, (h - 320 * s) // 2))
            self.assertTrue((to_native(window) == native).all(), (w, h))
        self.assertIsNone(to_native(Image.new('RGB', (500, 300))))


if __name__ == '__main__':
    unittest.main()
