"""Developer tool: rebuild patches.json from the installed game.

Picks small squares of each blank paper that look the same in every language, appear
only once on that paper, and appear on no other paper (other rulebook pages included).
"""
import io
import json
import os
import sys
import zipfile

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from gamedata import LOC, encode, find_install     # noqa: E402
from layout import ACCESS_LIST, DOCUMENTS          # noqa: E402

SIZE, LIMIT, SPACING = 8, 40, 6
PHOTOS = {'Antegria': (83, 88, 40, 48), 'Arstotzka': (8, 98, 40, 48), 'Impor': (9, 96, 40, 48),
          'Kolechia': (8, 107, 40, 48), 'Obristan': (84, 107, 40, 48), 'Republia': (85, 96, 40, 48),
          'UnitedFed': (8, 106, 40, 48), 'id_card': (8, 23, 32, 40), 'asylum': (10, 50, 60, 72),
          'diplomatic': (ACCESS_LIST[0], ACCESS_LIST[2], 121, 31), 'cobrastan': (0, 0, 130, 86)}


def occurrences(image, patch):
    values, counts = np.unique(patch, return_counts=True)
    dy, dx = np.argwhere(patch == values[counts.argmin()])[0]
    ys, xs = np.nonzero(image == values[counts.argmin()])
    ys, xs = ys - dy, xs - dx
    ok = (ys >= 0) & (xs >= 0) & (ys + SIZE <= image.shape[0]) & (xs + SIZE <= image.shape[1])
    windows = np.lib.stride_tricks.sliding_window_view(image, patch.shape)
    return int((windows[ys[ok], xs[ok]] == patch).all((1, 2)).sum())


def main():
    loc = os.path.join(find_install(), LOC)
    packs = [zipfile.ZipFile(os.path.join(loc, f)) for f in sorted(os.listdir(loc)) if f.endswith('.zip')]
    english = zipfile.ZipFile(os.path.join(loc, 'en.zip'))
    blank, static = {}, {}
    for kind, (image, fields) in DOCUMENTS.items():
        def load(z):
            a = np.array(Image.open(io.BytesIO(z.read('/papers/%s.png' % image))).convert('RGBA'))
            return encode(a), a[..., 3]
        base, alpha = load(english)
        same = (alpha == 255) & (base != 0) & (base != 0xFF0000)
        for z in packs:
            try:
                other = load(z)[0]
            except KeyError:
                continue
            # a pack that redraws the whole paper (Brazilian Cobrastan) would leave nothing in common
            if other.shape == base.shape and (other != base).mean() < 0.5:
                same &= other == base
        for x0, x1, y in fields.values():
            if kind != 'id_card':               # too small a card: its emblem is behind the fields
                same[y - 5:y + 3, x0:x1] = False
            else:
                same[y - 5:y + 3, x0:92] = False
        if kind in PHOTOS:
            x, y, w, h = PHOTOS[kind]
            same[y:y + h, x:x + w] = False
        blank[kind], static[kind] = base, same
    others = list(blank.values()) + [
        encode(np.array(Image.open(io.BytesIO(english.read(n))).convert('RGBA'))) for n in english.namelist()
        if n.startswith('/papers/RulesInner') and n != '/papers/RulesInnerBasic.png']
    result = {}
    for kind, image in blank.items():
        options = []
        usable = np.lib.stride_tricks.sliding_window_view(static[kind], (SIZE, SIZE)).all((2, 3))
        for y, x in zip(*np.nonzero(usable)):
            _, counts = np.unique(image[y:y + SIZE, x:x + SIZE], return_counts=True)
            if len(counts) > 1 and counts.max() <= 54:
                options.append((int(counts.max()), int(y), int(x)))
        chosen = []
        for _, y, x in sorted(options):
            if len(chosen) == LIMIT:
                break
            if any(abs(x - a) < SPACING and abs(y - b) < SPACING for a, b in chosen):
                continue
            patch = image[y:y + SIZE, x:x + SIZE]
            if occurrences(image, patch) == 1 and not any(
                    occurrences(o, patch) for o in others if o is not image):
                chosen.append((x, y))
        result[kind] = chosen
        print('%-14s %d patches' % (kind, len(chosen)))
    with open(os.path.join(ROOT, 'patches.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('{\n' + ',\n'.join('"%s": %s' % (k, json.dumps(v)) for k, v in result.items()) + '\n}\n')


if __name__ == '__main__':
    main()
