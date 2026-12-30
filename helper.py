"""Finestrella sempre in primo piano: legge i documenti sul banco di Papers, Please
e mostra il verdetto con le discrepanze. Non modifica il gioco: guarda solo lo schermo."""
import threading, time, queue, traceback
import tkinter as tk
import numpy as np
import ppcore, reader

COL = {'NEGA': '#c8261b', 'CONTROLLA': '#d99a00', 'APPROVA': '#2f7a3a', '': '#555'}
ICON = {'bad': '✖', 'warn': '!', 'ok': '✔'}
ICOL = {'bad': '#ff6b5e', 'warn': '#ffc94a', 'ok': '#7fd38a'}

from collections import Counter

def _mode(vals):
    vals = [v for v in vals if v is not None]
    if not vals: return None
    c = Counter(repr(v) for v in vals).most_common(1)[0][0]
    return next(v for v in vals if repr(v) == c)

def vote_booth(hist):
    return {k: _mode([h.get(k) for h in hist]) for k in ('oggi', 'bilancia') if _mode([h.get(k) for h in hist]) is not None}

def vote_found(hist):
    """Per ogni tipo di documento tiene il valore piu' frequente di ogni campo nelle ultime letture.
    Un documento conta solo se compare in almeno meta' delle letture."""
    n = len(hist); out = []
    kinds = Counter(k for h in hist for k in {f['tipo'] for f in h})
    for kind, cnt in kinds.items():
        if cnt < min(2, n): continue
        fs = [f for h in hist for f in h if f['tipo'] == kind]
        d = {'tipo': kind}
        for field in {k for f in fs for k in f if k != 'tipo'}:
            v = _mode([f.get(field) for f in fs])
            if v is not None: d[field] = v
        out.append(d)
    return out

class App:
    def __init__(self):
        self.q = queue.Queue()
        self.root = tk.Tk()
        self.root.title('Controllo documenti')
        self.root.attributes('-topmost', True)
        self.root.configure(bg='#1d1f16')
        self.root.geometry('380x460+%d+40' % (self.root.winfo_screenwidth() - 400))
        self.v = tk.Label(self.root, text='In attesa…', font=('Segoe UI', 30, 'bold'), fg='#ddd', bg='#555', pady=8)
        self.v.pack(fill='x')
        self.info = tk.Label(self.root, text='', font=('Segoe UI', 9), fg='#a9a68f', bg='#1d1f16', anchor='w')
        self.info.pack(fill='x', padx=8, pady=(4, 0))
        self.box = tk.Frame(self.root, bg='#1d1f16'); self.box.pack(fill='both', expand=True, padx=8, pady=6)
        bar = tk.Frame(self.root, bg='#1d1f16'); bar.pack(fill='x', padx=8, pady=(0, 8))
        self.paused = tk.BooleanVar(value=False)
        tk.Checkbutton(bar, text='Pausa', variable=self.paused, fg='#ece6d2', bg='#1d1f16', selectcolor='#3c4a2a',
                       activebackground='#1d1f16', activeforeground='#fff').pack(side='left')
        tk.Label(bar, text='Si aggiorna da solo', font=('Segoe UI', 8), fg='#777', bg='#1d1f16').pack(side='right')
        self.last_today = None; self.cur_w = None; self.pending_w = None; self.shown = None
        threading.Thread(target=self.worker, daemon=True).start()
        self.root.after(200, self.poll)

    def worker(self):
        """Analizza solo quando il banco e' fermo e vota i campi su piu' letture,
        cosi' un errore di OCR isolato non fa cambiare il verdetto."""
        prev, done, hist, hist_b = None, None, [], []
        last_save = time.time()
        while True:
            try:
                if time.time() - last_save > 20:      # salva le scritte imparate, servono anche alla prossima partita
                    reader.save_cache(); last_save = time.time()
                if self.paused.get(): time.sleep(0.5); continue
                img = ppcore.capture()
                if img is None:
                    self.q.put(('msg', 'Finestra del gioco non trovata. Apri Papers, Please.')); time.sleep(2); continue
                nat = ppcore.to_native(img)
                small = nat[100::3, 170::3]
                if prev is not None and np.abs(small - prev).mean() < 0.3 and len(hist) >= 2:
                    time.sleep(0.15); continue       # banco identico: niente da rifare
                prev = small
                b, found, _ = reader.analyze(img)
                if b.get('oggi'): self.last_today = b['oggi']
                elif self.last_today: b['oggi'] = self.last_today
                if b.pop('coperto', False):
                    self.q.put(('note', 'Regolamento aperto sopra i documenti: verdetto fermo.'))
                    time.sleep(0.6); continue
                # nuovo richiedente = cambia il peso sulla bilancia (letto due volte uguale)
                w = b.get('bilancia')
                if w is not None:
                    if w == self.pending_w and w != self.cur_w:
                        hist, hist_b = [], []; self.cur_w = w
                    self.pending_w = w
                if not found and not hist: continue
                if found: hist = (hist + [found])[-12:]
                hist_b = (hist_b + [b])[-5:]
                vb, vf = vote_booth(hist_b), vote_found(hist)
                if self.cur_w is not None: vb['bilancia'] = self.cur_w
                res = reader.check(vb, vf)
                self.q.put(('res', vb, vf, res))
            except Exception:
                self.q.put(('msg', 'Errore: ' + traceback.format_exc().splitlines()[-1]))
                time.sleep(2)

    def poll(self):
        try:
            while True: self.show(self.q.get_nowait())
        except queue.Empty: pass
        self.root.after(200, self.poll)

    def show(self, m):
        if m[0] == 'note':
            self.info.config(text=m[1]); self.shown = None; return
        key = repr(m[1:]) if m[0] == 'msg' else repr((m[0], m[3], m[1].get('oggi'), m[1].get('bilancia'), [f['tipo'] for f in m[2]]))
        if key == self.shown: return             # niente di nuovo: non ridisegnare
        self.shown = key
        for w in self.box.winfo_children(): w.destroy()
        if m[0] == 'msg':
            self.v.config(text='—', bg='#555'); self.info.config(text=m[1]); return
        _, b, found, res = m
        vd = reader.verdict(res)
        self.v.config(text=vd or 'Nessun documento', bg=COL[vd], fg='#fff')
        docs = ', '.join(f['tipo'] for f in found) or 'nessuno'
        oggi = reader.fmt(b['oggi']) if b.get('oggi') else '?'
        self.info.config(text='Oggi %s · bilancia %s · letti: %s' % (oggi, '%d kg' % b['bilancia'] if b.get('bilancia') else '—', docs))
        order = {'bad': 0, 'warn': 1, 'ok': 2}
        for lv, t, d in sorted(res, key=lambda r: order[r[0]]):
            row = tk.Frame(self.box, bg='#22251a'); row.pack(fill='x', pady=2)
            tk.Label(row, text=ICON[lv], fg=ICOL[lv], bg='#22251a', font=('Segoe UI', 12, 'bold'), width=2).pack(side='left', anchor='n')
            col = tk.Frame(row, bg='#22251a'); col.pack(side='left', fill='x', expand=True)
            tk.Label(col, text=t, fg='#ece6d2', bg='#22251a', font=('Segoe UI', 10, 'bold'), anchor='w', justify='left', wraplength=320).pack(fill='x')
            if d: tk.Label(col, text=d, fg='#a9a68f', bg='#22251a', font=('Segoe UI', 9), anchor='w', justify='left', wraplength=320).pack(fill='x')

if __name__ == '__main__':
    import sys, os
    log = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'errori.log'), 'a', encoding='utf-8')
    sys.stderr = log; sys.stdout = log           # con pythonw non c'e' console: gli errori vanno nel file
    try:
        app = App()
        app.root.report_callback_exception = lambda *e: traceback.print_exception(*e, file=log) or log.flush()
        app.root.mainloop()
        reader.save_cache()
    except Exception:
        traceback.print_exc(file=log); log.flush()
