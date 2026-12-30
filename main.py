"""Papers, Please document checker: a small always-on-top window with the verdict."""
import logging
import os
import queue
import sys
import threading
import tkinter as tk

import capture
from checks import Session, inspect, parse_date, possible_orders, show_date, verdict
from gamedata import GameData, find_install
from layout import TITLES
from reader import Reader, to_native

HERE = os.path.dirname(os.path.abspath(__file__))
INTERVAL = 0.1                          # seconds between captures
BACKGROUND, ROW, TEXT, DIM = '#1d1f16', '#22251a', '#ece6d2', '#a9a68f'
VERDICT_COLOURS = {'DENY': '#c8261b', 'CHECK': '#b07d00', 'LOOKS OK': '#2f7a3a', '': '#555555'}
MARKS = {'bad': ('✖', '#ff6b5e'), 'warn': ('!', '#ffc94a'), 'ok': ('✔', '#7fd38a')}
ORDER = ('bad', 'warn', 'ok')


class Worker(threading.Thread):
    """Watches the game and puts ('message', text) or ('result', ...) on the queue."""

    def __init__(self, output):
        super().__init__(daemon=True)
        self.output = output
        self.paused, self.stopping = threading.Event(), threading.Event()
        self.reader = None
        self.last = None

    def send(self, item):
        if item != self.last:           # nothing new: do not redraw
            self.last = item
            self.output.put(item)

    def run(self):
        session, screen, frame = Session(), None, None
        while not self.stopping.is_set():
            wait = INTERVAL
            try:
                if self.paused.is_set():
                    self.send(('message', 'Paused.'))
                    session, screen = Session(), None
                    wait = 0.3
                    continue
                window = capture.find_window()
                if not window:
                    self.send(('message', 'Game not found. Start Papers, Please.'))
                    session, screen = Session(), None
                    wait = 1
                    continue
                if self.reader is None:
                    folder = find_install(capture.window_exe(window))
                    if folder is None:
                        self.send(('message', 'The game files were not found.'))
                        wait = 5
                        continue
                    self.reader = Reader(GameData(folder))
                image = capture.grab(window)
                new = image and to_native(image)
                if new is None:
                    self.send(('message', 'The game window is minimised or too small.'))
                    wait = 0.5
                    continue
                if screen is None or (new != screen).any():
                    screen, frame = new, self.reader.read(new)
                if session.update(frame):
                    self.publish(session)
            except Exception as error:   # keep watching: one bad capture must not end the program
                logging.exception('Reading failed')
                self.send(('message', 'Error: %s (details in errors.log)' % error))
                wait = 2
            finally:
                self.stopping.wait(wait)

    def publish(self, session):
        papers = session.documents()
        results = inspect(session.date, session.weight, papers, self.reader.data)
        self.send(('result', verdict(results), session.date, session.weight,
                   sorted({TITLES[d['kind']] for d in papers}), results))


class App:
    def __init__(self):
        self.root = root = tk.Tk()
        root.title('Papers, Please - document checker')
        root.configure(bg=BACKGROUND)
        root.attributes('-topmost', True)
        scale = max(1.0, root.winfo_fpixels('1i') / 96)
        width, height = int(390 * scale), int(480 * scale)
        root.geometry('%dx%d+%d+40' % (width, height, root.winfo_screenwidth() - width - 20))
        self.wrap = width - int(70 * scale)
        self.verdict = tk.Label(root, text='Waiting', font=('Segoe UI', 26, 'bold'), fg='white', bg='#555555', pady=6)
        self.verdict.pack(fill='x')
        self.info = tk.Label(root, font=('Segoe UI', 9), fg=DIM, bg=BACKGROUND, anchor='w', justify='left',
                             wraplength=width - 20)
        self.info.pack(fill='x', padx=8, pady=(4, 0))
        self.paused = tk.BooleanVar()
        bar = tk.Frame(root, bg=BACKGROUND)
        bar.pack(side='bottom', fill='x', padx=8, pady=(0, 6))
        tk.Checkbutton(bar, text='Pause', variable=self.paused, command=self.toggle, fg=TEXT, bg=BACKGROUND,
                       selectcolor='#3c4a2a', activebackground=BACKGROUND, activeforeground='white').pack(side='left')
        tk.Label(bar, text='Not checked: rules of the day, seals, photos', font=('Segoe UI', 8),
                 fg=DIM, bg=BACKGROUND).pack(side='right')
        self.rows = tk.Frame(root, bg=BACKGROUND)
        self.rows.pack(fill='both', expand=True, padx=8, pady=6)
        root.update_idletasks()
        self.hidden = capture.hide_from_captures(root.winfo_id())
        if not self.hidden:
            logging.warning('This Windows version cannot hide the window from captures: keep it off the desk.')
        self.queue = queue.Queue()
        self.worker = Worker(self.queue)
        self.worker.start()
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.poll()

    def toggle(self):
        (self.worker.paused.set if self.paused.get() else self.worker.paused.clear)()

    def close(self):
        self.worker.stopping.set()
        self.root.destroy()

    def poll(self):
        item = None
        while not self.queue.empty():   # only the latest state matters
            item = self.queue.get_nowait()
        if item:
            self.show(item)
        self.root.after(60, self.poll)

    def show(self, item):
        for row in self.rows.winfo_children():
            row.destroy()
        if item[0] == 'message':
            self.verdict.config(text='Waiting', bg=VERDICT_COLOURS[''])
            self.info.config(text=item[1])
            return
        _, name, date, weight, papers, results = item
        self.verdict.config(text=name or 'No documents', bg=VERDICT_COLOURS[name])
        orders = possible_orders(date, []) if date else []
        today = show_date(parse_date(date, orders[0])) if orders else 'not read'
        self.info.config(text='Today: %s  |  Scale: %s  |  Papers: %s' % (
            today, '%d kg' % weight if weight else 'empty', ', '.join(papers) or 'none'))
        for level, title, detail in sorted(results, key=lambda r: ORDER.index(r[0])):
            mark, colour = MARKS[level]
            row = tk.Frame(self.rows, bg=ROW)
            row.pack(fill='x', pady=1)
            tk.Label(row, text=mark, fg=colour, bg=ROW, font=('Segoe UI', 11, 'bold'), width=2).pack(side='left', anchor='n')
            column = tk.Frame(row, bg=ROW)
            column.pack(side='left', fill='x', expand=True)
            for text, fg, font in ((title, TEXT, ('Segoe UI', 9, 'bold')), (detail, DIM, ('Segoe UI', 8))):
                if text:
                    tk.Label(column, text=text, fg=fg, bg=ROW, font=font, anchor='w', justify='left',
                             wraplength=self.wrap).pack(fill='x')


def main():
    logging.basicConfig(filename=os.path.join(HERE, 'errors.log'), level=logging.WARNING, encoding='utf-8',
                        format='%(asctime)s %(levelname)s %(message)s')
    if sys.platform != 'win32':
        sys.exit('This program only runs on Windows.')
    try:
        capture.use_real_pixels()       # before the first window exists
        app = App()
        app.root.report_callback_exception = lambda *e: logging.error('Window error', exc_info=e)
        app.root.mainloop()
    except Exception:
        logging.exception('The program stopped')
        raise


if __name__ == '__main__':
    main()
