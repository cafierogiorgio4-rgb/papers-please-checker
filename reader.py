"""Finds the documents on the desk and reads their fields, pixel by pixel.

There is no OCR: the game draws the same blank document and the same pixel font every
time, so a field is simply what differs from the blank document. If anything else is
in the way (another paper, the cursor, a stamp) more than one extra colour shows up
and the field is reported as covered instead of being guessed.
"""
import json
import os
from collections import Counter

import numpy as np
from PIL import Image

from gamedata import encode
from layout import (BOOTH_DATE, BOOTH_WEIGHT, DESK, DOCUMENTS, ISSUING_CITIES,
                    NATIVE_H, NATIVE_W)

HERE = os.path.dirname(os.path.abspath(__file__))
PATCH = 8                               # side of the squares used to recognise a document
ROWS_UP, ROWS_DOWN = 5, 3               # rows of a text line around its baseline
WIDEST = 7                              # no character is wider

with open(os.path.join(HERE, 'patches.json'), encoding='utf-8') as _f:
    PATCHES = json.load(_f)
with open(os.path.join(HERE, 'font.json'), encoding='utf-8') as _f:
    FONT = {'/'.join(rows): char for char, rows in json.load(_f).items()}

BOOTH_FONT = {
    '###/#.#/#.#/#.#/###': '0', '##./.#./.#./.#./###': '1', '###/..#/###/#../###': '2',
    '###/..#/###/..#/###': '3', '#.#/#.#/###/..#/..#': '4', '###/#../###/..#/###': '5',
    '###/#../###/#.#/###': '6', '###/..#/..#/..#/..#': '7', '###/#.#/###/#.#/###': '8',
    '###/#.#/###/..#/###': '9', '././././#': '.', '#../#.#/##./#.#/#.#': 'k',
}


def to_native(image):
    """Window capture -> the game's own 570x320 pixels (integer scale, centred)."""
    w, h = image.size
    scale = min(w // NATIVE_W, h // NATIVE_H)
    if scale < 1:
        return None
    x, y = (w - NATIVE_W * scale) // 2, (h - NATIVE_H * scale) // 2
    box = (x, y, x + NATIVE_W * scale, y + NATIVE_H * scale)
    return encode(image.convert('RGB').crop(box).resize((NATIVE_W, NATIVE_H), Image.NEAREST))


def split_glyphs(mask):
    """Boolean text line -> [(x start, x end, 'rows/of/pixels')], split at empty columns."""
    filled = np.concatenate(([False], mask.any(0), [False])).astype(np.int8)
    edges = np.flatnonzero(np.diff(filled))
    return [(a, b, '/'.join(''.join('#' if p else '.' for p in row) for row in mask[:, a:b]))
            for a, b in zip(edges[::2].tolist(), edges[1::2].tolist())]


def decode(mask, font=FONT, space=3):
    """Text of one line; unknown characters become '?'."""
    text, end = '', None
    for a, b, key in split_glyphs(mask):
        if end is not None and a - end >= space:
            text += ' '
        text += font.get(key, '?')
        end = b
    return text


def _matches(screen, patch):
    """Top-left corners where `patch` appears exactly."""
    flat = patch.ravel()
    values, counts = np.unique(flat, return_counts=True)
    order = np.argsort(counts[np.searchsorted(values, flat)], kind='stable')   # rarest colour first
    ys, xs = np.nonzero(screen == flat[order[0]])
    ys, xs = ys - order[0] // PATCH, xs - order[0] % PATCH
    ok = (ys >= 0) & (xs >= 0) & (ys + PATCH <= screen.shape[0]) & (xs + PATCH <= screen.shape[1])
    ys, xs = ys[ok], xs[ok]
    for i in order[1:]:
        if not len(ys):
            break
        ok = screen[ys + i // PATCH, xs + i % PATCH] == flat[i]
        ys, xs = ys[ok], xs[ok]
    return zip(xs.tolist(), ys.tolist())


class Reader:
    def __init__(self, data):
        self.data = data
        self.patches = {
            kind: [(x, y, data.templates[kind]['en'][0][y:y + PATCH, x:x + PATCH]) for x, y in spots]
            for kind, spots in PATCHES.items()}
        self.paper = {}
        self.language = 'en'
        for kind, versions in data.templates.items():
            template = versions['en'][0]
            values, counts = np.unique(template[template != 0], return_counts=True)
            self.paper[kind] = values[counts.argmax()]

    def locate(self, desk):
        """[(kind, x, y)] of the documents visible on the desk."""
        colours = set(np.unique(desk).tolist())
        found = []
        for kind, patches in self.patches.items():
            votes = Counter()
            for px, py, patch in patches:
                if set(np.unique(patch).tolist()) <= colours:
                    for x, y in _matches(desk, patch):
                        votes[x - px, y - py] += 1
            kept = []
            for (x, y), n in votes.most_common():
                # two agreeing spots; fewer votes on top of a better match are coincidences
                if n >= 2 and not any(abs(x - a) < 60 and abs(y - b) < 60 for a, b in kept):
                    kept.append((x, y))
            found += [(kind, x, y) for x, y in kept]
        return found

    def version(self, desk, kind, x, y):
        """(blank document, boxes) in the game's language: the one that differs least."""
        versions = self.data.templates[kind]
        h, w = versions['en'][0].shape
        top, left = max(0, -y), max(0, -x)
        bottom, right = min(h, desk.shape[0] - y), min(w, desk.shape[1] - x)
        area = desk[y + top:y + bottom, x + left:x + right]
        equal = {language: int((area == template[top:bottom, left:right]).sum())
                 for language, (template, _) in versions.items()}
        most = max(equal.values())
        best = [language for language, n in equal.items() if n == most]
        if len(best) == 1:
            self.language = best[0]
        elif self.language not in best:     # the printed words are covered
            if any(versions[language][1] != versions[best[0]][1] for language in best):
                return None
            return versions[best[0]]
        return versions[self.language]

    def field(self, desk, blank, x, y, box):
        """Text of a field, '' if blank, None if it is (even partly) covered."""
        x0, x1, base = box
        template = blank[base - ROWS_UP:base + ROWS_DOWN, x0:x1]
        top, left = y + base - ROWS_UP, x + x0
        if top < 0 or left < 0 or top + template.shape[0] > desk.shape[0] or left + template.shape[1] > desk.shape[1]:
            return None
        area = desk[top:top + template.shape[0], left:left + template.shape[1]]
        # black dots mark the field origin on the blank document; the game does not draw them
        dots = template == 0
        mask = (area != template) & ~dots
        ink = np.unique(area[mask])
        if len(ink) == 0:
            return ''
        if len(ink) > 1:
            return None
        mask |= dots & (area == ink[0])
        if any(b - a > WIDEST and '?' == FONT.get(key, '?') for a, b, key in split_glyphs(mask)):
            return None                 # a plain shape lies on top, not a letter
        return decode(mask).strip()

    def hidden_by_twin(self, kind, x, y, box, others):
        """A paper of the same colour could hide half a field without leaving a trace."""
        x0, x1, base = box
        for other, ox, oy in others:
            if self.paper[other] == self.paper[kind]:
                h, w = self.data.templates[other]['en'][0].shape
                if x + x0 < ox + w and ox < x + x1 and y + base - ROWS_UP < oy + h and oy < y + base + ROWS_DOWN:
                    return True
        return False

    def read(self, screen):
        """Everything visible: booth date and weight, and the documents on the desk."""
        x0, y0, x1, y1 = DESK
        desk = screen[y0:y1, x0:x1]
        documents = []
        located = self.locate(desk)
        for here in located:
            kind, x, y = here
            others = [o for o in located if o != here]
            version = self.version(desk, kind, x, y)
            if version is None:
                fields = dict.fromkeys(DOCUMENTS[kind][1])
            else:
                blank, boxes = version
                fields = {name: None if self.hidden_by_twin(kind, x, y, box, others)
                          else self.field(desk, blank, x, y, box) for name, box in boxes.items()}
            for name in ('number', 'birth', 'expires', 'valid_on', 'sex', 'weight', 'height'):
                if fields.get(name):            # '11' can leave a gap that looks like a space
                    fields[name] = fields[name].replace(' ', '')
            document = {'kind': kind, 'fields': fields}
            if kind in ISSUING_CITIES:
                document.update(kind='passport', nation=kind)
            if 'name2' in fields:               # the ID card may wrap the name
                second = fields.pop('name2')
                if second is None or fields['name'] is None:
                    fields['name'] = None
                elif second:
                    fields['name'] += ' ' + second
            documents.append(document)
        return {'date': self.booth(screen, BOOTH_DATE), 'weight': self.weight(screen),
                'documents': documents}

    @staticmethod
    def booth(screen, box):
        x0, y0, x1, y1 = box
        area = screen[y0:y1, x0:x1]
        values, counts = np.unique(area, return_counts=True)
        dark = values[np.argmin(((values >> 16) & 255) + ((values >> 8) & 255) + (values & 255))]
        if len(values) == 1:
            return ''
        return decode(area == dark, BOOTH_FONT, space=99) if counts.max() < area.size else ''

    def weight(self, screen):
        """Kilograms on the scale, 0 when it is empty, None if unreadable."""
        text = self.booth(screen, BOOTH_WEIGHT)
        if text == '':
            return 0
        digits = text.split('k')[0]
        return int(digits) if digits.isdigit() and 'k' in text else None
