"""Papers, Please document checker: a small always-on-top window with the verdict."""
import ctypes
import logging
import os
import queue
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = 'Papers, Please - document checker'


def alert(text):
    """There is no console, so problems before the window exists need a message box."""
    ctypes.windll.user32.MessageBoxW(None, text, NAME, 0x30)


if sys.platform != 'win32':
    sys.exit('This program only runs on Windows.')
try:
    import tkinter as tk

    import capture
    from checks import Inspection, Session, show_date, story_day, verdict
    from gamedata import GameData, find_install
    from layout import TITLES
    from reader import Reader, to_native
except ImportError as error:
    alert('A component is missing (%s).\n\nOpen install.bat to repair the installation.' % error)
    raise

INTERVAL, CONFIRM = 0.1, 0.03            # seconds between captures; before the one that confirms a change
BACKGROUND, TEXT, DIM = '#1d1f16', '#ece6d2', '#a9a68f'
VERDICT_COLOURS = {'DENY': '#c8261b', 'CHECK': '#b07d00', 'LOOKS OK': '#2f7a3a', '': '#555555'}
MARKS = {'bad': ('✖', '#ff6b5e'), 'warn': ('!', '#ffc94a'), 'ok': ('✔', '#7fd38a')}


class Worker(threading.Thread):
    """Watches the game and puts ('message', text) or ('result', ...) on the queue."""

    def __init__(self, output):
        super().__init__(daemon=True)
        self.output = output
        self.paused, self.stopping = threading.Event(), threading.Event()
        self.report, self.saved = threading.Event(), threading.Event()
        self.reader = None
        self.last = None

    def send(self, item):
        if item != self.last:           # nothing new: do not redraw
            self.last = item
            self.output.put(item)

    def run(self):
        session, screen, frame = Session(), None, None
        while not self.stopping.is_set():
            wait, report = INTERVAL, self.report.is_set()
            self.report.clear()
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
                    self.publish(session, frame['language'])
                else:
                    wait = CONFIRM              # something changed: look again at once
                if report:
                    self.save_report(image, frame)
            except Exception as error:   # keep watching: one bad capture must not end the program
                logging.exception('Reading failed')
                self.send(('message', 'Error: %s (details in errors.log)' % error))
                wait = 2
            finally:
                self.stopping.wait(wait)

    def publish(self, session, language):
        check = Inspection(session.date, session.weight, session.documents(), self.reader.data,
                           session.page, session.said, language, session.order)
        self.send(('result', verdict(check.results), check.today, session.weight,
                   sorted({TITLES[d['kind']] for d in session.documents()}), check.rules_text(),
                   check.results, check.reminders()))

    def save_report(self, image, frame):
        """The picture of the game window and what was read in it, to find out what went wrong."""
        folder = os.path.join(HERE, 'reports')
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, time.strftime('%Y-%m-%d %H.%M.%S'))
        image.save(path + '.png')
        with open(path + '.txt', 'w', encoding='utf-8') as f:
            f.write('\n'.join('%s: %s' % item for item in frame.items()) + '\n\n')
            f.write('\n'.join(map(str, self.last)) + '\n')
        self.saved.set()


class App:
    def __init__(self):
        self.root = root = tk.Tk()
        root.title(NAME)
        root.configure(bg=BACKGROUND)
        root.attributes('-topmost', True)
        scale = max(1.0, root.winfo_fpixels('1i') / 96)
        width, height = int(390 * scale), int(480 * scale)
        root.geometry('%dx%d+%d+40' % (width, height, root.winfo_screenwidth() - width - 20))
        root.minsize(int(280 * scale), int(240 * scale))
        self.verdict = tk.Label(root, text='Waiting', font=('Segoe UI', 26, 'bold'), fg='white', bg='#555555', pady=6)
        self.verdict.pack(fill='x')
        self.info = self.small_label()
        self.info.pack(fill='x', padx=8, pady=(4, 0))
        bar = tk.Frame(root, bg=BACKGROUND)
        bar.pack(side='bottom', fill='x', padx=8, pady=(0, 6))
        self.paused = tk.BooleanVar()
        tk.Checkbutton(bar, text='Pause', variable=self.paused, command=self.toggle, fg=TEXT, bg=BACKGROUND,
                       selectcolor='#3c4a2a', activebackground=BACKGROUND, activeforeground='white').pack(side='left')
        self.report = tk.Button(bar, text='Save report', command=lambda: self.worker.report.set(), fg=TEXT, bg='#3c4a2a',
                                relief='flat', activebackground='#55683c', activeforeground='white')
        self.report.pack(side='right')
        self.yourself = self.small_label()
        self.yourself.pack(side='bottom', fill='x', padx=8, pady=(0, 4))
        # one text box: no flicker, and it scrolls when there is a lot to say
        self.list = tk.Text(root, bg=BACKGROUND, fg=TEXT, font=('Segoe UI', 9), wrap='word', bd=0, padx=8, pady=4,
                            highlightthickness=0, cursor='arrow', height=1, state='disabled')
        self.list.pack(fill='both', expand=True)
        indent = int(20 * scale)
        for level, (_, colour) in MARKS.items():
            self.list.tag_config(level, foreground=colour, font=('Segoe UI', 10, 'bold'), tabs=(indent,))
        self.list.tag_config('title', font=('Segoe UI', 10, 'bold'), lmargin2=indent, spacing1=int(5 * scale))
        self.list.tag_config('detail', foreground=DIM, lmargin1=indent, lmargin2=indent)
        self.list.tag_config('passed', foreground=DIM, lmargin2=indent, spacing1=int(8 * scale))
        self.list.tag_raise('ok')
        root.update_idletasks()
        if not capture.hide_from_captures(root.winfo_id()):
            logging.warning('This Windows version cannot hide the window from captures: keep it off the desk.')
        self.queue = queue.Queue()
        self.worker = Worker(self.queue)
        self.worker.start()
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.poll()

    def small_label(self):
        label = tk.Label(self.root, font=('Segoe UI', 9), fg=DIM, bg=BACKGROUND, anchor='w', justify='left')
        label.bind('<Configure>', lambda event: label.config(wraplength=event.width))
        return label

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
        if self.worker.saved.is_set():
            self.worker.saved.clear()
            self.report.config(text='Saved in the "reports" folder')
            self.root.after(3000, lambda: self.report.config(text='Save report'))
        self.root.after(60, self.poll)

    def show(self, item):
        results = []
        if item[0] == 'message':
            name, title, info, yourself = '', 'Waiting', item[1], ''
        else:
            _, name, today, weight, papers, rules, results, yourself = item
            title = name or 'No documents'
            day = story_day(today)
            info = 'Today: %s%s   Scale: %s\nRules: %s\nPapers: %s' % (
                show_date(today) if today else 'not read', ' (day %d)' % day if day else '',
                '%d kg' % weight if weight else 'empty', rules or 'unknown', ', '.join(papers) or 'none')
        self.verdict.config(text=title, bg=VERDICT_COLOURS[name])
        self.info.config(text=info)
        self.yourself.config(text='Check yourself: %s' % yourself if yourself and results else '')
        self.list.config(state='normal')
        self.list.delete('1.0', 'end')
        for level in ('bad', 'warn'):
            for _, title, detail in (r for r in results if r[0] == level):
                self.list.insert('end', MARKS[level][0] + '\t', (level, 'title'), title + '\n', 'title')
                if detail:
                    self.list.insert('end', detail + '\n', 'detail')
        passed = [title for level, title, _ in results if level == 'ok']
        if passed:
            self.list.insert('end', MARKS['ok'][0] + '\t', ('ok', 'passed'), ' · '.join(passed), 'passed')
        self.list.config(state='disabled')


def main():
    log = logging.FileHandler(os.path.join(HERE, 'errors.log'), encoding='utf-8', delay=True)    # only when needed
    logging.basicConfig(handlers=[log], level=logging.WARNING, format='%(asctime)s %(levelname)s %(message)s')
    try:
        if not capture.first_instance():
            return alert('The checker is already running.')
        capture.use_real_pixels()       # before the first window exists
        app = App()
        app.root.report_callback_exception = lambda *e: logging.error('Window error', exc_info=e)
        app.root.mainloop()
    except Exception as error:
        logging.exception('The program stopped')
        alert('The program stopped: %s\n\nThe details are in errors.log.' % error)


if __name__ == '__main__':
    main()
