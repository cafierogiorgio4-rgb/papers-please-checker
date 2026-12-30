"""Loads the blank documents and place names from the player's own copy of the game."""
import csv
import io
import os
import re
import zipfile

import numpy as np
from PIL import Image

from layout import DISTRICTS, DOCUMENTS, ISSUING_CITIES

LOC = os.path.join('PapersPlease_Data', 'StreamingAssets', 'loc')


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


def position_dots(pixels, solid):
    """Black dots on the blank documents: the game's own marks for where fields start."""
    return [(int(x), int(y)) for y, x in np.argwhere((pixels == 0) & solid)]


def move_boxes(kind, fields, dots, english_dots, width):
    """The field boxes of layout.py (English) moved to where another language has them."""
    if len(dots) != len(english_dots):
        return None
    moved = {}
    for name, (x0, x1, y) in fields.items():
        base = 24 if name == 'name2' else y         # second line of the ID card name
        near = [i for i, (dx, dy) in enumerate(english_dots) if dy == base and x0 <= dx <= x1]
        if len(near) != 1:
            return None
        (ex, ey), (nx, ny) = english_dots[near[0]], dots[near[0]]
        shift = 0 if kind == 'entry_permit' else nx - ex     # its label grows, the box does not move
        # centred fields move as a whole; the others always end at the edge of the paper
        end = min(x1 + shift, width) if ex - x0 > 5 else x1
        moved[name] = (x0 + shift, end, y + ny - ey)
    return moved


class GameData:
    """templates[kind][language] = (blank document, {field: (x0, x1, baseline y)})"""

    def __init__(self, folder):
        loc = os.path.join(folder, LOC)
        self.templates = {kind: {} for kind in DOCUMENTS}
        self.cities, self.nations, self.purposes, self.durations = {}, {}, {}, {}
        self.districts = {d.upper(): d for d in DISTRICTS}
        # every language is loaded, so the game's language does not have to be configured
        english = {}
        for file in sorted(os.listdir(loc), key=lambda f: (f != 'en.zip', f)):
            if file.endswith('.zip'):
                try:
                    self._read_documents(os.path.join(loc, file), file[:-4], english)
                    self._read_names(os.path.join(loc, file))
                except (OSError, KeyError, zipfile.BadZipFile, UnicodeDecodeError, csv.Error):
                    continue                    # one broken language pack must not stop the rest

    def _read_documents(self, path, language, english):
        with zipfile.ZipFile(path) as z:
            for kind, (image, fields) in DOCUMENTS.items():
                with Image.open(io.BytesIO(z.read('/papers/%s.png' % image))) as im:
                    a = np.array(im.convert('RGBA'))
                pixels = encode(a)
                dots = position_dots(pixels, a[..., 3] == 255)
                if language == 'en':
                    english[kind] = dots, pixels.shape
                boxes = move_boxes(kind, fields, dots, english[kind][0], pixels.shape[1])
                if boxes and pixels.shape == english[kind][1]:
                    self.templates[kind][language] = pixels, boxes

    def _read_names(self, path):
        cities = {c for group in ISSUING_CITIES.values() for c in group}
        with zipfile.ZipFile(path) as z, io.TextIOWrapper(z.open('/data/Loc.csv'), encoding='utf-8') as f:
            for row in csv.reader(f, skipinitialspace=True):
                if len(row) < 3:
                    continue
                context, key = row[0], row[1]
                text = re.sub(r'<[^>]*>', '', row[2]).strip().upper()
                if context == 'facts':
                    if key in cities:
                        self.cities.setdefault(text, key)
                    elif key in ISSUING_CITIES:
                        self.nations.setdefault(text, key)
                    elif key in DISTRICTS:
                        self.districts.setdefault(text, key)
                    elif key in ('visit', 'transit', 'work', 'immigrate'):
                        self.purposes.setdefault(text, key)
                    elif re.fullmatch(r'\d+ (DAYS?|MONTHS?|YEARS?)|FOREVER', key):
                        self.durations.setdefault(text, key)
                elif context.startswith('PassportInner') and context[13:] in ISSUING_CITIES:
                    if key == key.upper() and '.' not in key and key not in ('SEX', 'ENTRY VISA'):
                        self.nations.setdefault(text, context[13:])
