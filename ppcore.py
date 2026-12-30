"""Funzioni di base: cattura, conversione a pixel nativi, segmentazione dei caratteri."""
import ctypes, re, numpy as np
try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception: pass
from PIL import Image

NW, NH = 570, 320  # risoluzione nativa del gioco

def to_native(img):
    """Riduce la cattura della finestra ai pixel nativi del gioco (scala intera, centrata)."""
    W, H = img.size
    s = max(1, min(W // NW, H // NH))
    ox, oy = (W - NW * s) // 2, (H - NH * s) // 2
    return np.array(img.convert('RGB').crop((ox, oy, ox + NW * s, oy + NH * s)).resize((NW, NH), Image.NEAREST)).astype(np.int16)

def capture():
    import win32gui, mss
    hs = []
    win32gui.EnumWindows(lambda h, _: hs.append(h) if win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h) == 'PapersPlease' else None, None)
    if not hs: return None
    h = hs[0]
    l, t = win32gui.ClientToScreen(h, (0, 0)); _, _, w, hh = win32gui.GetClientRect(h)
    if w < NW or hh < NH: return None
    with mss.MSS() as s:
        g = s.grab({'left': l, 'top': t, 'width': w, 'height': hh})
    return Image.frombytes('RGB', g.size, g.rgb)

def glyphs(nat, box, thr=90):
    """Divide il testo di un riquadro nativo (x0,y0,x1,y1) in caratteri a pixel.
    Ritorna lista di (x, chiave) dove chiave e' la bitmap del carattere come stringa;
    None nella lista = spazio."""
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0 = max(0, x0), max(0, y0); x1, y1 = min(NW, x1), min(NH, y1)
    reg = nat[y0:y1, x0:x1]
    if reg.size == 0: return []
    flat = reg.reshape(-1, 3)
    vals, cnt = np.unique(flat, axis=0, return_counts=True)
    bg = vals[cnt.argmax()]
    ink = np.abs(reg - bg).sum(2) > thr
    W = ink.shape[1]
    # togli righe tipo sottolineatura
    ink[ink.sum(1) > 0.6 * W] = False
    rows = ink.any(1)
    # banda di testo principale: la serie di righe piena piu' lunga
    best, cur, bs = (0, 0), 0, 0
    for i, r in enumerate(list(rows) + [False]):
        if r:
            if cur == 0: bs = i
            cur += 1
        else:
            if cur > best[1] - best[0]: best = (bs, bs + cur)
            cur = 0
    a, b = best
    if b - a < 4: return []
    band = ink[max(0, a - 2):b + 2]  # margine per virgole e accenti
    out, c, prev = [], 0, None
    while c < W:
        if not band[:, c].any(): c += 1; continue
        s = c
        while c < W and band[:, c].any(): c += 1
        g = band[:, s:c]
        rr = np.where(g.any(1))[0]
        key = '%d|%d|' % (g.shape[1], rr[0] + max(0, a - 2) - a) + '/'.join(''.join('1' if v else '0' for v in row) for row in g[rr[0]:rr[-1] + 1])
        if prev is not None and s - prev >= 3: out.append(None)
        out.append((s + x0, key)); prev = c
    return out

def ascii_key(key):
    return key.split('|', 2)[2].replace('1', '#').replace('0', '.').split('/')
