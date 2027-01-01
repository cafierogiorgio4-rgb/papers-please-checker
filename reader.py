"""Finds the papers on the desk and reads them, pixel by pixel.

There is no OCR: the game draws the same blank paper and the same pixel font every
time, so a field is simply what differs from the blank paper. If anything else is in
the way (another paper, the cursor, a stamp) more than one extra colour shows up and
the field is reported as covered instead of being guessed.
"""
import json
import os
from collections import Counter

import numpy as np
from PIL import Image

from gamedata import encode, sentence_shape
from layout import (ACCESS_LIST, BOOTH, BOOTH_DATE, BOOTH_WEIGHT, BUBBLE, BUBBLE_TEXT, DESK,
                    DOCUMENTS, ISSUING_CITIES, NATIVE_H, NATIVE_W, SEAL_SIZE, SEALS, VALID_SEALS)

HERE = os.path.dirname(os.path.abspath(__file__))
PATCH = 8                               # side of the squares used to recognise a paper
ROWS_UP, ROWS_DOWN = 5, 3               # rows of a text line around its baseline
WIDEST = 7                              # no character is wider
SEAL_PIXELS = 150                       # with less of a seal in view, do not judge it
ACROSS, DOWN = (np.array([pow(base, i, 1 << 64) for i in range(1, PATCH + 1)], np.uint64)
                for base in (6364136223846793005, 1181783497276652981))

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
SPOKEN_FULL_STOP = './././././#/#/./.'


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


def spoken_words(mask, space=3):
    """One line of speech as words of raw glyphs, to compare by sentence_shape."""
    words, end = [], None
    for a, b, key in split_glyphs(mask):
        if end is None or a - end >= space:
            words.append([])
        words[-1].append('.' if key == SPOKEN_FULL_STOP else key)
        end = b
    return words


def stain(pixels, colour):
    """Colours of a paper under a seal: the game draws seals half transparent."""
    return (pixels | colour) - (((pixels ^ colour) & 0xFEFEFE) >> 1)


def fingerprints(image):
    """A number for every square of PATCH x PATCH pixels. Equal squares have equal numbers."""
    image = image.astype(np.uint64)
    h, w = image.shape
    rows = sum(image[:, i:w - PATCH + 1 + i] * ACROSS[i] for i in range(PATCH))
    return sum(rows[i:h - PATCH + 1 + i] * DOWN[i] for i in range(PATCH))


class Sheet:
    """A paper on the desk, next to the same paper when it is blank: what differs was written on it."""

    def __init__(self, desk, x, y, blank, seal_colour=None, twins=()):
        self.desk, self.x, self.y, self.blank = desk, x, y, blank
        self.seal_colour = seal_colour          # a seal may reach into the text; it is see-through
        self.twins = twins                      # (x, y, width, height) of papers of the same colour

    def hidden(self, area):
        """A paper of the same colour could hide something here without leaving a trace."""
        x0, x1, y0, y1 = area
        return any(self.x + x0 < x + w and x < self.x + x1 and self.y + y0 < y + h and y < self.y + y1
                   for x, y, w, h in self.twins)

    def ink(self, area):
        """Mask of what is written in an area, None if anything else lies there."""
        x0, x1, y0, y1 = area
        blank = self.blank[y0:y1, x0:x1]
        top, left = self.y + y0, self.x + x0
        if top < 0 or left < 0 or self.hidden(area):
            return None
        shown = self.desk[top:top + blank.shape[0], left:left + blank.shape[1]]
        if shown.shape != blank.shape:
            return None
        marks = blank < 0                       # the game does not draw the position marks
        mask = (shown != blank) & ~marks
        if self.seal_colour is not None:
            mask &= shown != stain(blank, self.seal_colour)
        colours = np.unique(shown[mask])
        if len(colours) == 2 and self.seal_colour is not None:
            if set(stain(colours, self.seal_colour).tolist()).isdisjoint(colours.tolist()):
                return None                     # not the same ink with and without the seal on it
        elif len(colours) > 1:
            return None
        return mask | marks & np.isin(shown, colours)

    def line(self, box):
        """Mask of a field with one line of text, None if it is (even partly) covered."""
        x0, x1, base = box
        mask = self.ink((x0, x1, base - ROWS_UP, base + ROWS_DOWN))
        if mask is None or any(b - a > WIDEST and key not in FONT for a, b, key in split_glyphs(mask)):
            return None                         # a plain shape lies on top, not letters
        return mask

    def text(self, box):
        """Text of a field, '' if blank, None if it is (even partly) covered."""
        mask = self.line(box)
        return None if mask is None else decode(mask).strip()

    def one_ink(self, boxes):
        """Nothing else lies on these lines, not even on the empty ones."""
        bases = [base for _, _, base in boxes]
        return self.ink((min(b[0] for b in boxes), max(b[1] for b in boxes),
                         min(bases) - ROWS_UP, max(bases) + ROWS_DOWN)) is not None

    def paragraph(self, area):
        """Text of an area with several lines, None if something in it is not text."""
        mask = self.ink(area)
        if mask is None:
            return None
        lines, base, left = [], ROWS_UP, mask.copy()
        while base + ROWS_DOWN <= mask.shape[0]:
            rows = slice(base - ROWS_UP, base + ROWS_DOWN)
            line = decode(mask[rows])
            if line and '?' not in line:
                lines.append(line)
                left[rows] = False
                base += ROWS_UP
            base += 1
        return None if left.any() else ' '.join(lines)

    def seal(self, drawings, top):
        """'valid', 'forged', 'missing', or None if it cannot be told. Seals lie above row `top`."""
        h, w = self.blank.shape
        if self.hidden((0, w, 0, top + SEAL_SIZE)):
            return None
        shown = np.full((h, w), -9)             # the part of the paper that is on the desk
        up, back = max(0, -self.y), max(0, -self.x)
        part = self.desk[self.y + up:self.y + h, self.x + back:self.x + w]
        shown[up:up + part.shape[0], back:back + part.shape[1]] = part
        marks = self.blank < 0
        clean = shown == self.blank
        sealed = (shown == stain(self.blank, self.seal_colour)) & ~marks
        ys, xs = np.nonzero(sealed)
        if not len(ys):
            return 'missing' if (clean | marks)[:top].all() else None
        if len(ys) < SEAL_PIXELS:
            return None
        fits = set()
        for dy in range(ys.max() - SEAL_SIZE + 1, ys.min() + 1):
            for dx in range(xs.max() - SEAL_SIZE + 1, xs.min() + 1):
                y0, x0 = max(0, dy), max(0, dx)
                rows, columns = slice(y0, dy + SEAL_SIZE), slice(x0, dx + SEAL_SIZE)
                here = drawings[:, y0 - dy:h - dy, x0 - dx:w - dx]
                wrong = here & clean[rows, columns] | ~here & sealed[rows, columns]
                fits.update(np.flatnonzero(~wrong.any((1, 2))).tolist())
        if fits and fits <= VALID_SEALS:
            return 'valid'
        return 'forged' if fits and not fits & VALID_SEALS else None


class Reader:
    def __init__(self, data):
        self.data = data
        self.squares = {}                   # fingerprint -> where on which paper, and its pixels
        for kind, corners in PATCHES.items():
            blank = data.templates[kind]['en'][0]
            for x, y in corners:
                square = blank[y:y + PATCH, x:x + PATCH]
                self.squares[int(fingerprints(square)[0, 0])] = kind, x, y, square
        self.known = np.sort(np.array(list(self.squares), np.uint64))
        self.paper = {}
        self.votes = Counter()
        self.desk = None                    # the desk as last read, with what was on it
        self.papers = [], None
        for kind, versions in data.templates.items():
            template = versions['en'][0]
            values, counts = np.unique(template[template >= 0], return_counts=True)
            self.paper[kind] = int(values[counts.argmax()])

    @property
    def language(self):
        """The game's language: the one most papers have agreed on so far."""
        return self.votes.most_common(1)[0][0] if self.votes else None

    def locate(self, desk):
        """[(kind, x, y)] of the papers visible on the desk."""
        prints = fingerprints(desk)
        nearest = self.known[np.searchsorted(self.known, prints).clip(max=len(self.known) - 1)]
        votes = {kind: Counter() for kind in PATCHES}
        for y, x in np.argwhere(nearest == prints).tolist():
            kind, px, py, square = self.squares[int(prints[y, x])]
            if (desk[y:y + PATCH, x:x + PATCH] == square).all():
                votes[kind][x - px, y - py] += 1
        found = []
        for kind, corners in votes.items():
            kept = []
            for (x, y), n in corners.most_common():
                # one square alone, or fewer squares on top of a better match, are a coincidence
                if n >= 2 and not any(abs(x - a) < 60 and abs(y - b) < 60 for a, b in kept):
                    kept.append((x, y))
                    found.append((kind, x, y))
        return found

    def vote(self, desk, located):
        """Let the printed words on the papers tell the language. -> languages that fit this desk best"""
        equal = Counter()
        for kind, x, y in located:
            up, back = max(0, -y), max(0, -x)
            for language, (blank, _) in self.data.templates[kind].items():
                blank = blank[up:desk.shape[0] - y, back:desk.shape[1] - x]
                shown = desk[y + up:, x + back:][:blank.shape[0], :blank.shape[1]]
                equal[language] += int((shown == blank).sum())
        ranking = equal.most_common()
        if len(ranking) > 1 and ranking[0][1] - ranking[1][1] >= 8:     # not just a coincidence under the cursor
            self.votes[ranking[0][0]] += 1
        return [language for language, n in ranking if n == ranking[0][1]]

    def version(self, kind, candidates):
        """(language, blank paper, boxes), or None while the printed words are covered."""
        versions = self.data.templates[kind]
        language = self.language or candidates[0]
        if language not in versions or not self.language and any(
                versions[c][1] != versions[language][1] for c in candidates if c in versions):
            return None
        return (language,) + versions[language]

    def rules_page(self, sheet, language, boxes):
        """Names of the rules on the open rulebook page, or None unless all of it can be read."""
        rules = set()
        for i in range(10):
            lines = [sheet.line(boxes['rule%d%s' % (i, row)]) for row in 'ab']
            if any(line is None for line in lines):
                return None
            glyphs = [key for line in lines for _, _, key in split_glyphs(line)]
            if glyphs:
                rule = self.data.rules[language].get(
                    sentence_shape([['.' if FONT.get(key) == '.' else key for key in glyphs]]))
                if rule is None:
                    return None
                rules.add(rule)
        return tuple(sorted(rules)) if 'passport' in rules else None

    def read_paper(self, desk, here, others, candidates):
        kind, x, y = here
        document = {'kind': kind, 'fields': dict.fromkeys(DOCUMENTS[kind][1])}
        if kind in ISSUING_CITIES:
            document.update(kind='passport', nation=kind)
        version = self.version(kind, candidates)
        if version is None:
            return document
        language, blank, boxes = version
        drawings, seal_colour = self.data.seals[SEALS[kind]][language] if kind in SEALS else (None, None)
        sizes = {other: self.data.templates[other]['en'][0].shape for other, _, _ in others}
        sheet = Sheet(desk, x, y, blank, seal_colour, [
            (ox, oy, sizes[other][1], sizes[other][0]) for other, ox, oy in others
            if self.paper[other] == self.paper[kind]])

        fields = document['fields'] = {name: sheet.text(box) for name, box in boxes.items()}
        for name in ('number', 'birth', 'expires', 'valid_on', 'sex', 'weight', 'height', 'date1', 'date2', 'date3'):
            if fields.get(name):                # '11' can leave a gap that looks like a space
                fields[name] = fields[name].replace(' ', '')
        if kind == 'id_card':                   # a long name takes two lines
            second = fields.pop('name2')
            if None in (second, fields['name']) or not sheet.one_ink([boxes['name'], boxes['name2']]):
                fields['name'] = None
            elif second:
                fields['name'] += ' ' + second
        elif kind == 'vaccine':
            rows = [(fields.pop('date%d' % i), fields.pop('shot%d' % i)) for i in (1, 2, 3)]
            table = [box for name, box in boxes.items() if name[:-1] in ('date', 'shot')]
            clear = not any(None in row for row in rows) and sheet.one_ink(table)
            fields['shots'] = tuple(row for row in rows if any(row)) if clear else None
        elif kind == 'diplomatic':
            fields['access'] = sheet.paragraph(ACCESS_LIST)
        if kind in SEALS:
            fields['seal'] = sheet.seal(drawings, min(base for _, _, base in boxes.values()) - ROWS_UP)
        return document

    def read_desk(self, desk):
        """(papers, rules of the open rulebook page or None)"""
        located = self.locate(desk)
        candidates = self.vote(desk, located) if located else []
        documents, page = [], None
        for here in located:
            if here[0] != 'rules':
                documents.append(self.read_paper(desk, here, [o for o in located if o != here], candidates))
            elif self.language:
                blank, boxes = self.data.templates['rules'][self.language]
                page = self.rules_page(Sheet(desk, here[1], here[2], blank), self.language, boxes)
        return documents, page

    def speech(self, screen):
        """{'purpose': meanings, 'duration': meanings} of the entrant's latest answers on display."""
        x0, y0, x1, y1 = BOOTH
        known = self.data.spoken.get(self.language)
        if not known:
            return {}
        booth = screen[y0:y1, x0:x1]
        paper = booth == BUBBLE
        edges = np.flatnonzero(np.diff(np.concatenate(([0], paper.sum(1) >= 14, [0]))))
        said = {}
        for top, bottom in zip(edges[::2].tolist(), edges[1::2].tolist()):      # oldest first
            columns = np.flatnonzero(paper[top:bottom].any(0))
            if bottom - top < 14 or columns[-1] != paper.shape[1] - 1:
                continue                        # the inspector's own bubbles are on the left
            text = booth[top:bottom, columns[0]:] == BUBBLE_TEXT
            height = bottom - top
            for pitch in (9, 10, 11, 8):
                lines = max(1, round((height - 16) / pitch) + 1)
                words = []
                for i in range(lines - 1, -1, -1):
                    base = height - 3 - i * pitch
                    words += spoken_words(text[max(0, base - 9):max(0, base)])
                question, meanings = known.get(sentence_shape(words), (None, None))
                if question:
                    said[question] = meanings
                    break
        return said

    def read(self, screen):
        """Everything visible: booth date, weight and speech, and the papers on the desk."""
        x0, y0, x1, y1 = DESK
        desk = screen[y0:y1, x0:x1]
        if self.desk is None or (desk != self.desk).any():
            self.papers, self.desk = self.read_desk(desk), desk.copy()
        documents, page = self.papers
        return {'date': self.booth(screen, BOOTH_DATE), 'weight': self.weight(screen), 'documents': documents,
                'page': page, 'said': self.speech(screen), 'language': self.language}

    @staticmethod
    def booth(screen, box):
        x0, y0, x1, y1 = box
        area = screen[y0:y1, x0:x1]
        values = np.unique(area)
        if len(values) == 1:
            return ''
        dark = values[np.argmin(((values >> 16) & 255) + ((values >> 8) & 255) + (values & 255))]
        return decode(area == dark, BOOTH_FONT, space=99)

    def weight(self, screen):
        """Kilograms on the scale, 0 when it is empty, None if unreadable."""
        text = self.booth(screen, BOOTH_WEIGHT)
        if text == '':
            return 0
        digits = text.split('k')[0]
        return int(digits) if digits.isdigit() and 'k' in text else None
