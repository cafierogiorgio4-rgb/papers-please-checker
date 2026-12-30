"""Legge i documenti sul banco di Papers, Please da un'immagine della finestra
e restituisce i campi di ogni documento e la lista delle discrepanze."""
import re, csv, io, zipfile, difflib, os, glob
import numpy as np
from PIL import Image
from ppcore import to_native, glyphs, NW, NH

# --- cifre del font principale (6 righe), imparate dalle schermate ---------
DIGITS = {
    '0': '.##./#..#/#.##/##.#/#..#/.##.', '1': '.#/##/.#/.#/.#/.#',
    '2': '.##./#..#/..#./.#../#.../####', '3': '.##./#..#/..#./...#/#..#/.##.',
    '4': '#.#./#.#./#.#./####/..#./..#.', '5': '####/#.../###./...#/...#/###.',
    '6': '.##./#.../###./#..#/#..#/.##.', '7': '####/#..#/..#./..#./.#../.#..',
    '8': '.##./#..#/.##./#..#/#..#/.##.', '9': '.##./#..#/#..#/.###/...#/.##.',
}
DIG_BY_SHAPE = {v.replace('#', '1').replace('.', '0'): k for k, v in DIGITS.items()}

def shape(key):
    return key.split('|', 2)[2]

def read_digits(nat, box):
    """Rilegge un riquadro carattere per carattere: cifre esatte, '.' per i punti, '?' altrimenti."""
    out = ''
    for g in glyphs(nat, box):
        if g is None: out += ' '; continue
        s = shape(g[1])
        if s == '1': out += '.'; continue
        d = DIG_BY_SHAPE.get(s)
        if d is None:
            # pixel di una riga vicina (es. la coda della 'g' di "Shingleton") attaccati alla cifra:
            # prova ogni finestra di 6 righe
            rows = s.split('/')
            for i in range(len(rows) - 5):
                w = rows[i:i + 6]
                lo = min(r.find('1') for r in w if '1' in r) if any('1' in r for r in w) else 0
                hi = max(r.rfind('1') for r in w if '1' in r) + 1 if any('1' in r for r in w) else 0
                d = DIG_BY_SHAPE.get('/'.join(r[lo:hi] for r in w))
                if d: break
        out += d or '?'
    return out

DATE = re.compile(r'(\d\d)\.(\d\d)\.(\d{4})')

# --- nomi localizzati, letti dai file del gioco installato ----------------
EN = {
 'Arstotzka': ['Orvech Vonor', 'East Grestin', 'Paradizna'],
 'Antegria': ['St. Marmero', 'Glorian', 'Outer Grouse'],
 'Impor': ['Enkyo', 'Haihan', 'Tsunkeido'],
 'Kolechia': ['Yurko City', 'Vedor', 'West Grestin'],
 'Obristan': ['Skal', 'Lorndaz', 'Mergerous'],
 'Republia': ['True Glorian', 'Lesrenadi', 'Bostan'],
 'United Federation': ['Great Rapid', 'Shingleton', 'Korista City'],
}
DISTRICTS = ['Altan', 'Vescillo', 'Burnton', 'Octovalis', 'Gennistora', 'Lendiforma', 'Wozenfield', 'Fardesto']

def find_game():
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam')
        steam = winreg.QueryValueEx(k, 'SteamPath')[0]
        libs = [steam] + re.findall(r'"path"\s+"([^"]+)"', open(os.path.join(steam, 'steamapps', 'libraryfolders.vdf'), encoding='utf-8').read())
        for l in libs:
            p = os.path.join(l.replace('\\\\', '\\'), 'steamapps', 'common', 'PapersPlease')
            if os.path.isdir(p): return p
    except Exception: pass
    return None

def load_names(lang='it'):
    """Mappa nome inglese -> nome nella lingua del gioco (citta', nazioni, distretti)."""
    tr = {}
    g = find_game()
    if g:
        z = os.path.join(g, 'PapersPlease_Data', 'StreamingAssets', 'loc', lang + '.zip')
        try:
            with zipfile.ZipFile(z) as zf:
                name = [n for n in zf.namelist() if n.endswith('data/Loc.csv')][0]
                rows = csv.reader(io.TextIOWrapper(zf.open(name), encoding='utf-8'), skipinitialspace=True)
                for r in rows:
                    if len(r) >= 3 and r[0] == 'facts': tr[r[1]] = r[2]
        except Exception: pass
    t = lambda s: tr.get(s, s)
    countries = {t(c): [t(x) for x in cs] for c, cs in EN.items()}
    return countries, [t(d) for d in DISTRICTS]

COUNTRIES, DISTRICTS_L = load_names()

# --- confronto tollerante per testo letto dall'OCR ------------------------
CONF = str.maketrans({'V': 'P', 'F': 'P', 'K': 'H', 'N': 'H', 'O': '0', 'D': '0', 'Q': '0',
                      'I': '1', 'L': '1', 'J': '1', 'S': '5', 'Z': '2', 'B': '8', 'G': '6', 'U': 'P', 'Y': 'P', 'E': 'E', 'X': 'H', 'W': 'H', 'M': 'H'})
def norm(s):
    s = re.sub(r'[^A-Z0-9]', '', s.upper())
    return s.translate(CONF)

def name_key(s):
    """Parole del nome normalizzate e ordinate (passaporto 'Cognome, Nome' vs permesso 'NOME COGNOME')."""
    return sorted(norm(w) for w in re.split(r'[\s,.]+', s) if len(norm(w)) > 1)

def best(text, options, cutoff=0.6):
    m = difflib.get_close_matches(norm(text), {norm(o): o for o in options}.keys(), n=1, cutoff=cutoff)
    if not m: return None
    return {norm(o): o for o in options}[m[0]]

# --- OCR ---------------------------------------------------------------------
_ocr = None
def ocr_region(nat, x0, y0, x1, y1, k=3):
    global _ocr
    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr = RapidOCR()
    crop = Image.fromarray(nat[y0:y1, x0:x1].astype(np.uint8))
    res, _ = _ocr(np.array(crop.resize((crop.width * k, crop.height * k), Image.NEAREST)), use_cls=False)
    out = []
    for b, t, c in res or []:
        xs = [p[0] for p in b]; ys = [p[1] for p in b]
        out.append({'box': (int(min(xs) / k) + x0 - 1, int(min(ys) / k) + y0 - 1,
                            int(np.ceil(max(xs) / k)) + x0 + 1, int(np.ceil(max(ys) / k)) + y0 + 1),
                    'text': t, 'conf': float(c)})
    return out

# --- lettura veloce: rileva le scritte, poi le decodifica con il font a pixel --------
import json as _json
try: FONT = _json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'font.json'), encoding='utf-8'))
except Exception: FONT = {}
STATS = {'pixel': 0, 'ocr': 0}

def decode(nat, box):
    """Testo di un riquadro dal font a pixel; None se c'e' una forma sconosciuta."""
    gl = glyphs(nat, box)
    if not gl: return None
    out = ''
    for g in gl:
        if g is None: out += ' '; continue
        ch = FONT.get(g[1])
        if ch is None: return None
        out += ch
    return out

_HERE = os.path.dirname(os.path.abspath(__file__))
TCACHE_P = os.path.join(_HERE, 'textcache.json')
try: TCACHE = _json.load(open(TCACHE_P, encoding='utf-8'))
except Exception: TCACHE = {}
_tc_dirty = [0]

def signature(nat, box):
    """Impronta del testo di un riquadro: le forme dei caratteri, indipendenti da posizione e colore."""
    gl = glyphs(nat, box)
    if not gl: return None
    return ' '.join('_' if g is None else g[1] for g in gl)

def save_cache():
    if _tc_dirty[0]:
        try:
            _json.dump(TCACHE, open(TCACHE_P, 'w', encoding='utf-8'), ensure_ascii=False)
            _tc_dirty[0] = 0
        except Exception: pass

def fast_region(nat, x0, y0, x1, y1):
    """Come ocr_region ma molto piu' veloce: l'OCR trova solo dove sono le scritte;
    il testo si legge dal font a pixel o dalla memoria delle scritte gia' viste
    (etichette fisse, nomi gia' letti). Solo le scritte mai viste vanno al riconoscitore,
    tutte insieme in un'unica chiamata."""
    global _ocr
    if _ocr is None: ocr_region(nat, 0, 0, 8, 8)
    k = 2
    crop = Image.fromarray(nat[y0:y1, x0:x1].astype(np.uint8))
    res, _ = _ocr(np.array(crop.resize((crop.width * k, crop.height * k), Image.NEAREST)), use_det=True, use_cls=False, use_rec=False)
    out, todo = [], []
    for b in res or []:
        xs = [q[0] for q in b]; ys = [q[1] for q in b]
        box = (int(min(xs) / k) + x0 - 1, int(min(ys) / k) + y0 - 1, int(np.ceil(max(xs) / k)) + x0 + 1, int(np.ceil(max(ys) / k)) + y0 + 1)
        t = decode(nat, box)
        sig = None
        if t is None:
            sig = signature(nat, box)
            t = TCACHE.get(sig) if sig else None
        if t is not None:
            STATS['pixel'] += 1; out.append({'box': box, 'text': t, 'conf': 1.0}); continue
        bx0, by0, bx1, by1 = max(0, box[0]), max(0, box[1]), min(NW, box[2]), min(NH, box[3])
        if bx1 - bx0 < 2 or by1 - by0 < 2: continue
        c = Image.fromarray(nat[by0:by1, bx0:bx1].astype(np.uint8))
        todo.append((box, sig, np.array(c.resize((c.width * 3, c.height * 3), Image.NEAREST))))
    if todo:
        STATS['ocr'] += len(todo)
        rec, _ = _ocr.text_rec([t[2] for t in todo])
        for (box, sig, _), (txt, sc) in zip(todo, rec):
            if not txt.strip(): continue
            out.append({'box': box, 'text': txt, 'conf': float(sc)})
            if sig and sc > 0.8:
                TCACHE[sig] = txt; _tc_dirty[0] += 1
        if len(TCACHE) > 20000: TCACHE.clear()
    return out

PAPER = {(237, 224, 216): 'passaporto', (224, 233, 199): 'permesso',
         (233, 199, 211): 'lavoro', (232, 218, 199): 'supplemento'}

DESK = (178, 103, 570, 320)   # area dove si appoggiano i documenti (pixel nativi)

def documents(nat):
    """Trova i fogli chiari sul banco come componenti connesse."""
    import cv2
    x0, y0, x1, y1 = DESK
    reg = nat[y0:y1, x0:x1]
    mask = (reg.max(2) > 120).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    docs = []
    for i in range(1, n):
        x, y, w, h, a = stats[i]
        if a > 1500 and w > 40 and h > 40:
            docs.append({'id': i, 'rect': (x + x0, y + y0, x + x0 + w, y + y0 + h), 'lab': lab, 'tokens': []})
    return docs, lab

def classify(doc):
    t = ' '.join(k['text'] for k in doc['tokens']).lower()
    if 'permesso' in t or 'sovrano' in t or 'condizionato' in t: return 'permesso'
    if 'foglio' in t or ('campo' in t and 'durata' in t): return 'lavoro'
    if 'identi' in t and 'ficativo' in t or 'pollice' in t: return 'supplemento'
    if 'carta' in t and 'identit' in t: return 'carta'
    if 'sommario' in t or 'solo richiedenti' in t or 'norme' in t: return None
    if 'asilo' in t: return 'asilo'
    if 'vaccin' in t: return 'vaccino'
    if 'diplomat' in t: return 'diplomatico'
    if 'visto' in t or any(',' in k['text'] for k in doc['tokens']): return 'passaporto'
    return None

NAMERE = re.compile(r"^[A-Za-z'\-]{2,}[,.] ?[A-Za-z'\-]{2,}$")
NUMRE = re.compile(r'([A-Z0-9]{5})-([A-Z0-9]{5})')

def field_dates(nat, doc):
    """Tutte le date del documento, rilette con le forme esatte delle cifre."""
    ds = []
    for k in doc['tokens']:
        loose = re.sub(r'[\s]', '', k['text'])
        if not re.search(r'\d.?\d[.,]\d.?\d[.,]\d', loose): continue
        m = None
        x0, y0, x1, y1 = k['box']
        for dx in range(0, max(1, x1 - x0 - 38), 2):   # salta etichette scure tipo 'DDN' a sinistra
            m = DATE.search(read_digits(nat, (x0 + dx, y0, x1 + 4, y1)).replace(' ', ''))
            if m: break
        if m:
            ds.append((k['box'][1], k['box'][0], '%s-%s-%s' % (m.group(3), m.group(2), m.group(1)), k))
        else:
            m2 = re.search(r'(\d\d)[.,](\d\d)[.,](\d{4})', loose.replace('O', '0').replace('o', '0'))
            # cifre sicure dai pixel; solo quelle illeggibili (coperte) si prendono dall'OCR
            pm = re.search(r'([\d?]{2})\.([\d?]{2})\.([\d?]{4})', read_digits(nat, (x0, y0, x1 + 4, y1)).replace(' ', ''))
            if pm and m2:
                pix, ocr = ''.join(pm.groups()), ''.join(m2.groups())
                merged = ''.join(o if p == '?' else p for p, o in zip(pix, ocr))
                unsure = '?' if pix.count('?') > 1 else ''
                ds.append((k['box'][1], k['box'][0], '%s-%s-%s%s' % (merged[4:], merged[2:4], merged[:2], unsure), k))
            elif m2: ds.append((k['box'][1], k['box'][0], '%s-%s-%s?' % (m2.group(3), m2.group(2), m2.group(1)), k))
    ds.sort(key=lambda d: (d[0], d[1]))
    return ds

def passport_number(nat, doc):
    for k in doc['tokens']:
        t = k['text'].replace(' ', '').upper()
        m = re.search(r'[A-Z0-9.]{5}[-—_][A-Z0-9.]{5}', t)
        if m:
            keys = tuple(shape(g[1]) for g in glyphs(nat, k['box']) if g)
            return {'text': m.group(0), 'keys': keys}
    return None

def extract(nat, kind, doc):
    toks = sorted(doc['tokens'], key=lambda k: (k['box'][1], k['box'][0]))
    f = {'tipo': kind}
    dates = field_dates(nat, doc)
    f['numero'] = passport_number(nat, doc)
    if kind == 'passaporto':
        for k in toks:
            if NAMERE.match(k['text']):
                f['nome'] = k['text'].replace('.', ','); break
        if dates:
            f['nascita'] = dates[0][2]
            if len(dates) > 1: f['scadenza'] = dates[-1][2]
        # nazione e citta': vince la parola che somiglia di piu', non la prima trovata
        allc = [c for cs in COUNTRIES.values() for c in cs]
        bn, bc = (0, None, None), (0, None, None)
        for k in toks:
            txt = re.sub(r'^(?i:c[il1t]{1,2}t?)\s*(?=[A-Z])', '', k['text'].strip())
            nt = norm(txt)
            if len(nt) < 4 or re.search(r'\d', txt): continue
            for c in COUNTRIES:
                r = difflib.SequenceMatcher(None, nt, norm(c)).ratio()
                if r > bn[0]: bn = (r, c, txt)
            if ',' not in txt:
                for c in allc:
                    r = difflib.SequenceMatcher(None, nt, norm(c)).ratio()
                    if r > bc[0]: bc = (r, c, txt)
        if bn[0] >= 0.6: f['nazione'] = bn[1]; f['nazione_r'] = round(bn[0], 2)
        if bc[0] >= 0.7 and bc[2] != bn[2]: f['citta'] = bc[1]; f['citta_letta'] = bc[2]; f['citta_r'] = round(bc[0], 2)
    elif kind == 'permesso':
        skip = ('presente', 'condizionato', 'sovrano', 'avente', 'passaporto', 'scopo', 'durata', 'scadenza', 'ministero', 'permesso', 'arstotzka')
        for k in toks:
            t = k['text']
            if t.upper() == t and re.search(r'[A-Z]{2,}\s+[A-Z]{2,}', t) and not any(s in t.lower() for s in skip) and not re.search(r'\d', t):
                f['nome'] = t; break
        for k in toks:
            p = best(k['text'], ['TRANSITO', 'VISITA', 'LAVORO', 'IMMIGRAZIONE'], 0.7)
            if p: f['scopo'] = p
        if dates: f['scadenza'] = dates[-1][2]
    elif kind == 'lavoro':
        for k in toks:
            t = k['text']
            if t.upper() == t and re.search(r'[A-Z]{2,}\s+[A-Z]{2,}', t) and 'NOME' not in t and 'CAMPO' not in t and 'DURATA' not in t and not re.search(r'\d', t):
                f['nome'] = t; break
        if dates: f['fine'] = dates[-1][2]
    elif kind == 'supplemento':
        for k in toks:
            m = re.search(r'(\d{2,3})\s*[khKH]g', k['text'].replace('O', '0'))
            if m: f['peso'] = int(m.group(1))
        if dates: f['scadenza'] = dates[-1][2]
    elif kind == 'carta':
        for k in toks:
            if ',' in k['text'] and not re.search(r'\d', k['text']): f['nome'] = k['text']; break
        if dates: f['nascita'] = dates[0][2]
        for k in toks:
            d = best(k['text'], DISTRICTS_L, 0.75)
            if d: f['distretto'] = d
    else:
        if dates: f['scadenza'] = dates[-1][2]
    return f

_booth_cache = {}

def _cached(key, fn):
    if key not in _booth_cache:
        if len(_booth_cache) > 200: _booth_cache.clear()
        _booth_cache[key] = fn()
    return _booth_cache[key]

def booth(nat):
    """Data di oggi e peso sulla bilancia. Ognuno si rilegge solo quando cambiano i suoi pixel
    (la data una volta al giorno, il peso una volta per richiedente)."""
    r = {}
    d = _cached(('d', nat[304:320, 0:50].tobytes()), lambda: _read_date(nat))
    if d: r['oggi'] = d
    w = _cached(('w', nat[292:308, 145:180].tobytes()), lambda: _read_weight(nat))
    if w: r['bilancia'] = w
    return r

def _read_date(nat):
    for k in ocr_region(nat, 0, 304, 50, 320, k=4):
        m = re.search(r'(\d\d)[.,](\d\d)[.,](\d\d)', k['text'].replace('O', '0').replace(' ', ''))
        if m: return '19%s-%s-%s' % (m.group(3), m.group(2), m.group(1))
    return None

def _read_weight(nat):
    # cifre scure su fondo oliva: se serve alza il contrasto prima dell'OCR
    reg = nat[292:308, 145:180].mean(2)
    lo, hi = np.percentile(reg, 5), np.percentile(reg, 95)
    hc = np.clip((reg - lo) * 255.0 / max(1, hi - lo), 0, 255)
    hc = np.where(hc < 110, 0, 255)
    hcn = nat.copy(); hcn[292:308, 145:180] = hc[..., None]
    for k in ocr_region(nat, 145, 292, 180, 308, k=4) or ocr_region(hcn, 145, 292, 180, 308, k=5):
        m = re.search(r'(\d{2,3})', k['text'].replace('O', '0'))
        if m:
            v = int(m.group(1))
            return v // 10 if v > 200 else v
    return None

def fmt(d):
    d = d.rstrip('?'); y, m, g = d.split('-'); return '%s.%s.%s' % (g, m, y)

_doc_cache = []   # (pixel del documento, testi con coordinate relative)

def cached_tokens(nat, docs):
    """OCR con memoria per documento: un documento gia' letto (anche spostato, o con il
    cursore sopra) non viene riletto. Se c'e' qualcosa di nuovo si fa un solo passaggio
    OCR su tutto il banco e si memorizza ogni documento."""
    toks, miss = [], []
    for d in docs:
        x0, y0, x1, y1 = d['rect']
        x0, y0 = max(DESK[0], x0 - 2), max(DESK[1], y0 - 2); x1, y1 = min(NW, x1 + 2), min(NH, y1 + 2)
        crop = nat[y0:y1, x0:x1]
        hit = None
        for c_img, c_toks in _doc_cache:
            if c_img.shape == crop.shape and (np.abs(c_img - crop).sum(2) > 30).mean() < 0.03:
                hit = c_toks; break
        if hit is None: miss.append((x0, y0, x1, y1, crop)); continue
        for k in hit:
            bx = k['box']; toks.append(dict(k, box=(bx[0] + x0, bx[1] + y0, bx[2] + x0, bx[3] + y0)))
    if miss:
        allt = REGION_FN(nat, *DESK)
        for x0, y0, x1, y1, crop in miss:
            rel = []
            for k in allt:
                cx = (k['box'][0] + k['box'][2]) / 2; cy = (k['box'][1] + k['box'][3]) / 2
                if x0 <= cx < x1 and y0 <= cy < y1:
                    toks.append(k)
                    bx = k['box']; rel.append(dict(k, box=(bx[0] - x0, bx[1] - y0, bx[2] - x0, bx[3] - y0)))
            _doc_cache.insert(0, (crop.copy(), rel)); del _doc_cache[30:]
    return toks

REGION_FN = fast_region

def analyze(img):
    nat = to_native(img)
    b = booth(nat)
    docs, lab = documents(nat)
    toks = cached_tokens(nat, docs)
    alltext = ' '.join(k['text'].lower() for k in toks)
    b['coperto'] = any(w in alltext for w in ('norme', 'sommario', 'solo richiedenti', 'solo documenti', 'stranieri solo'))
    for k in toks:
        cx = (k['box'][0] + k['box'][2]) // 2 - DESK[0]; cy = (k['box'][1] + k['box'][3]) // 2 - DESK[1]
        cx = min(max(cx, 0), lab.shape[1] - 1); cy = min(max(cy, 0), lab.shape[0] - 1)
        for d in docs:
            if lab[cy, cx] == d['id']: d['tokens'].append(k); break
    # i documenti noti si riconoscono dal colore della carta dietro al testo
    groups = {}
    for k in toks:
        x0, y0, x1, y1 = k['box']
        reg = nat[max(0, y0):y1, max(0, x0):x1].reshape(-1, 3)
        if reg.size == 0: continue
        v, c = np.unique(reg, axis=0, return_counts=True)
        kind = PAPER.get(tuple(int(z) for z in v[c.argmax()]))
        if kind:
            cx = min(max((x0 + x1) // 2 - DESK[0], 0), lab.shape[1] - 1)
            cy = min(max((y0 + y1) // 2 - DESK[1], 0), lab.shape[0] - 1)
            groups.setdefault(kind, {}).setdefault(int(lab[cy, cx]), []).append(k); k['used'] = True
    found = []
    for kind, sub in groups.items():
        parts = sorted(sub.values(), key=len, reverse=True)
        if kind == 'passaporto':   # piu' passaporti separati = documenti distinti
            parts = [p for p in parts if any(NAMERE.match(t['text']) for t in p)] or []
        else:
            parts = [sum(parts, [])]
        for p in parts:
            # aggiungi i testi senza carta riconosciuta (etichette scure, timbri) che cadono nell'area del documento
            bx0 = min(t['box'][0] for t in p) - 4; by0 = min(t['box'][1] for t in p) - 4
            bx1 = max(t['box'][2] for t in p) + 4; by1 = max(t['box'][3] for t in p) + 4
            if kind == 'passaporto': by0 -= 30; by1 += 55; bx1 += 40   # campi su sfondi diversi a seconda della nazione
            extra = [t for t in toks if not t.get('used') and bx0 <= (t['box'][0] + t['box'][2]) / 2 <= bx1 and by0 <= (t['box'][1] + t['box'][3]) / 2 <= by1]
            for t in extra: t['used'] = True
            found.append(extract(nat, kind, {'tokens': p + extra}))
    for d in docs:
        d['tokens'] = [k for k in d['tokens'] if not k.get('used')]
        kind = classify(d)
        if kind and kind not in groups: found.append(extract(nat, kind, d))
    return b, found, check(b, found)

def check(b, found):
    """Ritorna lista di (livello, titolo, dettaglio) con livello 'ok' | 'warn' | 'bad'."""
    out = []
    bad = lambda t, d='': out.append(('bad', t, d))
    warn = lambda t, d='': out.append(('warn', t, d))
    ok = lambda t, d='': out.append(('ok', t, d))
    today = b.get('oggi')
    if not found: return out
    by = {}
    for f in found: by.setdefault(f['tipo'], f)
    p = by.get('passaporto')
    NOMI = {'passaporto': 'passaporto', 'permesso': 'permesso', 'lavoro': 'foglio di lavoro',
            'supplemento': 'supplemento ID', 'carta': "carta d'identità"}
    if not p:
        warn('Passaporto non visibile', 'Aprilo sul banco senza coprirlo.')
    else:
        if 'nazione' in p and 'citta' in p:
            if p['citta'] in COUNTRIES[p['nazione']]: ok('Città di emissione corretta', '%s (%s)' % (p['citta'], p['nazione']))
            elif min(p.get('citta_r', 1), p.get('nazione_r', 1)) < 0.85:
                warn('Città da verificare', 'Letta "%s" (%s?): lettura incerta. Valide per %s: %s' % (p.get('citta_letta', p['citta']), p['citta'], p['nazione'], ', '.join(COUNTRIES[p['nazione']])))
            else: bad('Città di emissione sbagliata', '%s non è di %s. Valide: %s' % (p['citta'], p['nazione'], ', '.join(COUNTRIES[p['nazione']])))
        else:
            warn('Nazione o città non lette', 'Controlla a occhio.')
    if not today: warn('Data di oggi non letta', 'Le scadenze non sono controllate.')
    for f in found:
        exp = f.get('scadenza') or f.get('fine')
        nome = NOMI.get(f['tipo'], f['tipo']).capitalize()
        if exp and today:
            if exp.endswith('?'): warn('%s: data poco leggibile' % nome, 'Letta come %s, verifica.' % fmt(exp))
            elif exp <= today: bad('%s scaduto' % nome, 'Scadenza %s, oggi %s.' % (fmt(exp), fmt(today)))
            else: ok('%s valido' % nome, 'Fino al %s.' % fmt(exp))
    if p:
        pn = p.get('nome')
        for f in found:
            if f is p or not f.get('nome') or not pn: continue
            a, c = ' '.join(name_key(f['nome'])), ' '.join(name_key(pn))
            r = difflib.SequenceMatcher(None, a, c).ratio()
            fa, fc = name_key(f['nome']), name_key(pn)
            # nome tagliato (documento coperto da un altro): ogni parola letta e' l'inizio di una parola vera
            def inside(short, long_):
                return short and all(len(w) >= 2 and any(w[:-1] in w2 or w[1:] in w2 for w2 in long_) for w in short)
            short, long_ = (fa, fc) if len(a) < len(c) else (fc, fa)
            if a == c: ok('Nome uguale su %s' % NOMI.get(f['tipo'], f['tipo']))
            elif inside(short, long_) and len(''.join(short)) < len(''.join(long_)) - 1:
                warn('Nome coperto su %s' % NOMI.get(f['tipo'], f['tipo']), '"%s" / "%s": un documento è coperto, scoprilo.' % (f['nome'], pn))
            elif r >= 0.5: warn('Nome simile su %s' % NOMI.get(f['tipo'], f['tipo']), '"%s" / "%s": lettura incerta, guarda le lettere.' % (f['nome'], pn))
            else: bad('Nome diverso su %s' % NOMI.get(f['tipo'], f['tipo']), '"%s" invece di "%s".' % (f['nome'], pn))
        num = p.get('numero')
        for f in found:
            if f is p or not f.get('numero') or not num: continue
            if f['numero']['keys'] == num['keys']: ok('Numero passaporto uguale su %s' % NOMI.get(f['tipo'], f['tipo']))
            elif norm(f['numero']['text']) == norm(num['text']): warn('Numero passaporto da verificare su %s' % NOMI.get(f['tipo'], f['tipo']), '%s / %s' % (f['numero']['text'], num['text']))
            else: bad('Numero passaporto diverso su %s' % NOMI.get(f['tipo'], f['tipo']), '%s invece di %s.' % (f['numero']['text'], num['text']))
        c = by.get('carta')
        if c and c.get('nascita') and p.get('nascita') and not c['nascita'].endswith('?') and not p['nascita'].endswith('?'):
            if c['nascita'] == p['nascita']: ok("Data di nascita uguale sulla carta d'identità")
            else: bad('Data di nascita diversa', '%s invece di %s.' % (fmt(c['nascita']), fmt(p['nascita'])))
    pr = by.get('permesso')
    if pr and pr.get('scopo') == 'LAVORO' and 'lavoro' not in by:
        warn('Scopo: lavoro, ma nessun foglio di lavoro', 'Se oggi è obbligatorio, chiedilo.')
    s = by.get('supplemento')
    if s and s.get('peso') and b.get('bilancia'):
        if abs(s['peso'] - b['bilancia']) < 1: ok('Peso uguale alla bilancia', '%d kg' % s['peso'])
        else: bad('Peso diverso dalla bilancia', 'Documento %d kg, bilancia %d kg: perquisisci.' % (s['peso'], b['bilancia']))
    return out

def verdict(res):
    lv = {l for l, _, _ in res}
    if 'bad' in lv: return 'NEGA'
    if 'warn' in lv: return 'CONTROLLA'
    return 'APPROVA' if res else ''

if __name__ == '__main__':
    import sys, time
    for f in sys.argv[1:]:
        t = time.time()
        b, found, res = analyze(Image.open(f))
        print('==', os.path.basename(f), round(time.time() - t, 1), 's', b)
        for d in found:
            d2 = dict(d)
            if d2.get('numero'): d2['numero'] = d2['numero']['text']
            print('   ', d2)
        print('    VERDETTO', verdict(res))
        for lv, t1, t2 in res: print('     ', lv.ljust(4), t1, '-', t2)
