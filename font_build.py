"""Impara il font a pixel del gioco dalle schermate registrate.
L'OCR da solo sbaglia sempre le stesse lettere (K letta H, V letta U...), quindi una forma
viene associata a una lettera solo quando la parola letta corrisponde a una parola vera
del gioco (dal file di traduzione installato) con lo stesso numero di caratteri.
Uso: python font_build.py cartella_con_png [altre cartelle o png...]"""
import sys, os, glob, json, csv, io, zipfile, re, difflib, pickle
from collections import Counter, defaultdict
from PIL import Image
import reader
from ppcore import to_native, glyphs

def vocabulary():
    words = set()
    g = reader.find_game()
    for lang in ('it', 'en'):
        try:
            with zipfile.ZipFile(os.path.join(g, 'PapersPlease_Data', 'StreamingAssets', 'loc', lang + '.zip')) as zf:
                name = [n for n in zf.namelist() if n.endswith('data/Loc.csv')][0]
                for r in csv.reader(io.TextIOWrapper(zf.open(name), encoding='utf-8'), skipinitialspace=True):
                    for cell in r[1:]:
                        for w in re.split(r"[\s/]+", cell):
                            w = w.strip('"()[]{}<>!?;')
                            if len(w) >= 2 and not re.search(r'[\\{}<>=_]', w): words.update((w, w.upper()))
        except Exception as e: print('vocabolario', lang, e)
    return words

def words_of(gl):
    ws, cur = [], []
    for g in gl:
        if g is None:
            if cur: ws.append(cur); cur = []
        else: cur.append(g[1])
    if cur: ws.append(cur)
    return ws

if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__))
    vocab = vocabulary()
    bylen = defaultdict(list)
    for w in vocab: bylen[len(w)].append(w)
    print('parole del gioco:', len(vocab))
    files = []
    for a in sys.argv[1:]:
        files += sorted(glob.glob(os.path.join(a, '*.png'))) if os.path.isdir(a) else [a]
    pairs = []
    for i, f in enumerate(files):
        nat = to_native(Image.open(f))
        for k in reader.ocr_region(nat, *reader.DESK):
            pairs.append((words_of(glyphs(nat, k['box'])), k['text']))
        print(i, os.path.basename(f), len(pairs), flush=True)
    votes = defaultdict(Counter)
    for gw, text in pairs:
        tw = text.split()
        if len(tw) != len(gw): continue
        for t, g in zip(tw, gw):
            n = len(g)
            if re.fullmatch(r'[\d.:\-]+', t) and len(t) == n:      # numeri: le cifre sono gia' sicure
                truth = t
            else:
                cand = difflib.get_close_matches(t, bylen.get(n, []), n=2, cutoff=0.7)
                if not cand: continue
                if len(cand) > 1 and difflib.SequenceMatcher(None, t, cand[1]).ratio() == difflib.SequenceMatcher(None, t, cand[0]).ratio() and cand[0] != cand[1]:
                    continue                                       # ambiguo: non imparare
                truth = cand[0]
            for ch, key in zip(truth, g): votes[key][ch] += 1
    font = {}
    for key, c in votes.items():
        ch, n = c.most_common(1)[0]
        if n >= 2 and n >= 0.9 * sum(c.values()): font[key] = ch
    # cifre dalle forme esatte gia' note
    for key in list(votes):
        d = reader.DIG_BY_SHAPE.get(reader.shape(key))
        if d: font[key] = d
    json.dump(font, open(os.path.join(here, 'font.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('salvate', len(font), 'forme:', ''.join(sorted(set(font.values()))))
