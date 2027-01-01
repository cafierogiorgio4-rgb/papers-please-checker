"""Loads blank papers, seals, names and sentences from the player's own copy of the game."""
import csv
import io
import os
import re
import zipfile

import numpy as np
from PIL import Image

from layout import (DISTRICTS, DOCUMENTS, FOLLOWS, ISSUING_CITIES, SEAL_COUNT, SEAL_SIZE,
                    SEALS)

LOC = os.path.join('PapersPlease_Data', 'StreamingAssets', 'loc')
MARK, OUTSIDE = -1, -2                  # special pixels of a blank paper: position mark, no paper
ASIAN = '\u2e80'                        # from here on letters have gaps inside, so shapes do not work

# What the entrants' answers mean, in the order in which the game lists the sentences.
ANSWERS = {
    'speech:state-purpose': ['visit'] * 7 + ['transit'] * 7 + ['work'] * 4 + ['immigrate'] * 5
    + ['diplomat'] * 3 + ['asylum'] * 3,
    'speech:state-duration': ['FOREVER'] * 3 + ['2 DAYS'] * 2 + ['14 DAYS'] * 3 + ['1 MONTH'] * 3
    + ['2 MONTHS'] * 4 + ['3 MONTHS'] * 4 + ['6 MONTHS'] * 2 + ['1 YEAR'] * 3,
    'speech:wrong-purpose': ['visit', 'transit', 'work', 'immigrate'],
}
RULES = (('must have a passport', 'passport'), ('documents must be current', 'current'),
         ('weapons', 'contraband'), ('diplomats require', 'diplomatic'),
         ('asylum seekers must', 'asylum'), ('must have polio', 'vaccine'),
         ('kolechians must be searched', 'search Kolechia'), ('citizens only', 'citizens only'))


def find_install(exe=None):
    """Folder of the installed game: next to the running exe, else in a Steam library."""
    candidates = [os.path.dirname(exe)] if exe else []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as key:
            steam = winreg.QueryValueEx(key, 'SteamPath')[0]
        libraries = [steam]
        with open(os.path.join(steam, 'steamapps', 'libraryfolders.vdf'), encoding='utf-8') as f:
            libraries += [p.replace('\\\\', '\\') for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
        candidates += [os.path.join(p, 'steamapps', 'common', 'PapersPlease') for p in libraries]
    except (ImportError, OSError):
        pass
    for folder in candidates:
        if os.path.isfile(os.path.join(folder, LOC, 'en.zip')):
            return folder
    return None


def encode(rgb):
    """RGB array -> one integer per pixel, so colours compare exactly."""
    a = np.asarray(rgb).astype(np.int32)
    return (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]


def sentence_shape(words):
    """Where each letter repeats. It identifies a known sentence in any alphabet, without a font."""
    seen = {}
    return tuple(tuple('.' if s == '.' else seen.setdefault(s, len(seen)) for s in word) for word in words)


def rule_name(text):
    """Our name for a rule of the rulebook, from the game's English identifier for it."""
    text = text.lower()
    paper = re.search(r'(?:require|must have) an? (entry permit|entry ticket|access permit|id supplement|id card|work pass)$', text)
    if paper:
        return paper.group(1).replace(' ', '_')
    banned = re.match(r'no entry from (\w+)', text)
    if banned:
        return 'ban ' + next((n for n in ISSUING_CITIES if n.lower().startswith(banned.group(1))), '?')
    return next((rule for words, rule in RULES if words in text), None)


def position_marks(pixels, solid, red):
    """Dots on the blank papers that tell the game where fields start; it does not draw them."""
    marks = (pixels == 0) | (red & (pixels == 0xFF0000))
    return [(int(x), int(y)) for y, x in np.argwhere(marks & solid)]


def move_boxes(kind, fields, marks, english_marks, width):
    """The field boxes of layout.py (English) moved to where another language has them."""
    if len(marks) != len(english_marks):
        return None
    moved = {}
    for name, (x0, x1, y) in fields.items():
        base = fields[FOLLOWS[name]][2] if name in FOLLOWS else y
        near = [i for i, (mx, my) in enumerate(english_marks) if my == base and x0 <= mx <= x1]
        if len(near) != 1:
            return None
        (ex, ey), (nx, ny) = english_marks[near[0]], marks[near[0]]
        shift = 0 if kind == 'entry_permit' else nx - ex     # its label grows, the box does not move
        # centred fields move as a whole; the others always end at the edge of the paper
        end = min(x1 + shift, width) if ex - x0 > 5 else x1
        moved[name] = (x0 + shift, end, y + ny - ey)
    return moved


def plain_text(text):
    return re.sub(r'<[^>]*>', '', text).strip()


def both_genders(text):
    """'[m]a[/m][f]b[/f]' -> ['a', 'b']"""
    if '[m]' not in text and '[f]' not in text:
        return [text]
    return [re.sub(r'\[/?%s\]' % mine, '', re.sub(r'\[%s\].*?\[/%s\]' % (other, other), '', text))
            for mine, other in ('mf', 'fm')]


class GameData:
    """templates[kind][language] = (blank paper, {field: (x0, x1, baseline y)})
    seals[sheet][language] = (drawings as masks, colour)
    names[language][key] = the word this language prints for a city, nation, purpose...
    spoken[language][shape] = ('purpose' or 'duration', possible meanings)
    rules[language][shape] = name of the rule
    """

    def __init__(self, folder):
        loc = os.path.join(folder, LOC)
        self.templates = {kind: {} for kind in DOCUMENTS}
        self.seals = {sheet: {} for sheet in SEALS.values()}
        self.cities, self.nations, self.purposes, self.durations = {}, {}, {}, {}
        self.districts = {d.upper(): d for d in DISTRICTS}
        self.polio = set()
        self.names, self.spoken, self.rules = {}, {}, {}
        # every language is loaded, so the game's language does not have to be configured
        english, meaning = {}, {}
        for file in sorted(os.listdir(loc), key=lambda f: (f != 'en.zip', f)):
            if file.endswith('.zip'):
                try:
                    with zipfile.ZipFile(os.path.join(loc, file)) as z:
                        self._read_papers(z, file[:-4], english)
                        self._read_seals(z, file[:-4])
                        self._read_words(z, file[:-4], meaning)
                except (OSError, KeyError, zipfile.BadZipFile, UnicodeDecodeError, csv.Error):
                    continue                    # one broken language pack must not stop the rest

    @staticmethod
    def _image(z, name):
        with Image.open(io.BytesIO(z.read('/%s.png' % name))) as im:
            a = np.array(im.convert('RGBA'))
        return encode(a), a[..., 3] == 255

    def _read_papers(self, z, language, english):
        for kind, (image, fields) in DOCUMENTS.items():
            pixels, solid = self._image(z, 'papers/' + image)
            marks = position_marks(pixels, solid, kind == 'rules')
            if language == 'en':
                english[kind] = marks, pixels.shape
            boxes = move_boxes(kind, fields, marks, english[kind][0], pixels.shape[1])
            if boxes is not None and pixels.shape == english[kind][1]:
                pixels[~solid] = OUTSIDE
                for x, y in marks:
                    pixels[y, x] = MARK
                self.templates[kind][language] = pixels, boxes

    def _read_seals(self, z, language):
        for sheet in self.seals:
            pixels, solid = self._image(z, sheet)
            drawings = [solid[y:y + SEAL_SIZE, x:x + SEAL_SIZE]
                        for i in range(SEAL_COUNT) for y, x in [(i // 4 * SEAL_SIZE, i % 4 * SEAL_SIZE)]]
            values, counts = np.unique(pixels[solid], return_counts=True)
            self.seals[sheet][language] = np.array(drawings), int(values[counts.argmax()])

    def _read_words(self, z, language, meaning):
        with io.TextIOWrapper(z.open('/data/Loc.csv'), encoding='utf-8') as f:
            rows = [(row[0], row[1], plain_text(row[2])) for row in csv.reader(f, skipinitialspace=True) if len(row) > 2]
        names, rules = self.names.setdefault(language, {}), self.rules.setdefault(language, {})
        cities = {c for group in ISSUING_CITIES.values() for c in group}
        sentences = {}
        for context, key, text in rows:
            sentences.setdefault(context, []).append((key, text))
            upper = text.upper()
            if context == 'facts':
                for known, table in ((cities, self.cities), (ISSUING_CITIES, self.nations),
                                     (DISTRICTS, self.districts),
                                     (('visit', 'transit', 'work', 'immigrate'), self.purposes)):
                    if key in known:
                        table.setdefault(upper, key)
                        names[key] = text
                if re.fullmatch(r'\d+ (DAYS?|MONTHS?|YEARS?)|FOREVER', key):
                    self.durations.setdefault(upper, key)
                    names[key] = text
                elif key == 'POLIO':
                    self.polio.add(upper)
                elif rule_name(key) and max(text) < ASIAN:
                    rules[sentence_shape([''.join(text.split())])] = rule_name(key)     # lines may break anywhere
            elif context == 'paper:Rules' and key.isupper():
                nation = next((n for n in ISSUING_CITIES if key.replace(' ', '').startswith(n.upper())), None)
                if nation:
                    self.nations.setdefault(upper, nation)
            elif context.startswith('PassportInner') and context[13:] in ISSUING_CITIES:
                if key == key.upper() and '.' not in key and key not in ('SEX', 'ENTRY VISA'):
                    self.nations.setdefault(upper, context[13:])
        if language == 'en':                    # the other packs list the same English identifiers
            for context, answers in ANSWERS.items():
                keys = [key for key, _ in sentences.get(context, [])]
                if len(keys) == len(answers):
                    meaning.update({(context, key): answer for key, answer in zip(keys, answers)})
        self.spoken[language] = self._answers(sentences, meaning)

    @staticmethod
    def _answers(sentences, meaning):
        """{shape: (question, meanings)} of everything an entrant may answer."""
        texts = lambda context: [text for _, text in sentences.get(context, [])]       # noqa: E731
        stays = [(text.replace('$random-stay', start), meaning.get(('speech:state-duration', key)))
                 for key, text in sentences.get('speech:state-duration', [])
                 for start in (texts('speech:random-stay') if '$random-stay' in text else [''])]
        answers = [('duration', text, what) for text, what in stays]
        answers += [('purpose', text, meaning.get(('speech:state-purpose', key)))
                    for key, text in sentences.get('speech:state-purpose', [])]
        for start in texts('speech:mistake-prefix'):           # "I was wrong, ..."
            answers += [('duration', start + ' ' + text, what) for text, what in stays]
            answers += [('purpose', text.replace('$mistake-prefix', start), meaning.get(('speech:wrong-purpose', key)))
                        for key, text in sentences.get('speech:wrong-purpose', [])]
        result = {}
        for question, text, what in answers:
            if what is None or max(text) >= ASIAN:
                continue
            for version in both_genders(text):
                # digits are not told apart: '30' and '60' have the same shape, so both are possible
                known = result.setdefault(sentence_shape(version.split()), (question, set()))
                if known[0] == question:
                    known[1].add(what)
        return {shape: (question, frozenset(whats)) for shape, (question, whats) in result.items()}
