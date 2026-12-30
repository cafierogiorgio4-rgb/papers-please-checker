"""Draws documents on a fake desk with the installed game's own images, then reads them back.

Skipped when the game is not installed. Nothing from the game is stored in this repository.
"""
import io
import json
import os
import random
import sys
import unittest
import zipfile

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from gamedata import LOC, GameData, encode, find_install                                  # noqa: E402
from layout import DESK, DOCUMENTS, ISSUING_CITIES, NATIVE_H, NATIVE_W                     # noqa: E402
from reader import BOOTH_FONT, FONT, Reader, decode, to_native                             # noqa: E402

FOLDER = find_install()
GLYPHS = {c: np.array([[p == '#' for p in row] for row in k.split('/')]) for k, c in FONT.items()}
BOOTH = {c: np.array([[p == '#' for p in row] for row in k.split('/')]) for k, c in BOOTH_FONT.items()}
INK = 0x6A5A82
VALUES = {'number': 'MAQ67-P6KWP', 'birth': '01.11.1939', 'sex': 'F', 'city': 'Shingleton',
          'expires': '25.10.1983', 'valid_on': '06.12.1982', 'purpose': 'TRANSIT', 'duration': '14 DAYS',
          'weight': '91kg', 'height': '178cm', 'nation': 'OBRISTAN', 'field': 'FISHING', 'district': 'ALTAN DISTRICT'}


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

    def document(self, kind, language='en', name='Virtanen, Simo'):
        pixels, solid = self.blank[language, kind]
        pixels, expected = pixels.copy(), {}
        for field, (x0, x1, y) in self.data.templates[kind][language][1].items():
            text = name if field == 'name' else VALUES.get(field)
            if text is None:
                expected[field] = ''
                continue
            mask = line(text)
            self.assertLess(mask.shape[1], x1 - x0 + 1, (kind, field))
            left = kind in ISSUING_CITIES or kind == 'id_card' or field == 'number' and kind != 'entry_permit'
            x = x0 + 1 if left else x0 + (x1 - x0 - mask.shape[1]) // 2
            pixels[y - 5:y + 3, x:x + mask.shape[1]][mask] = INK
            expected[field] = text
        expected.pop('name2', None)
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
            self.assertEqual(sorted(versions), self.languages, kind)

    def test_every_document_in_every_language(self):
        for language, kind in self.blank:
            screen = self.screen()
            pixels, solid, expected = self.document(kind, language)
            self.put(screen, pixels, solid, 90, 8)
            documents = self.reader.read(screen)['documents']
            self.assertEqual(len(documents), 1, (language, kind))
            self.assertEqual(documents[0]['fields'], expected, (language, kind))
            self.assertEqual(documents[0].get('nation', kind), kind)
            self.assertEqual(self.reader.language, language, kind)

    def test_clutter_never_causes_a_wrong_reading(self):
        rng, right, covered = random.Random(1), 0, 0
        cursor = np.full((16, 11), 0xFFFFFF)
        cursor[2:12, 2:7] = 0
        kinds = list(DOCUMENTS)
        for round_ in range(120):
            language = rng.choice(self.languages)
            screen, truth = self.screen(), {}
            for kind in rng.sample(kinds, 4):
                pixels, solid, expected = self.document(kind, language)
                self.put(screen, pixels, solid, rng.randint(-40, 300), rng.randint(-60, 120))
                truth[kind] = expected
            for _ in range(2):
                self.put(screen, cursor, np.ones(cursor.shape, bool), rng.randint(0, 380), rng.randint(0, 200))
            for d in self.reader.read(screen)['documents']:
                kind = d.get('nation', d['kind'])
                self.assertIn(kind, truth)
                for field, value in d['fields'].items():
                    if value is None:
                        covered += 1
                    else:
                        self.assertEqual(value, truth[kind][field], (round_, kind, field))
                        right += 1
        self.assertGreater(right, 500)
        self.assertGreater(covered, 100)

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
