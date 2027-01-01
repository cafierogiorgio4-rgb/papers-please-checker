"""The inspection rules, plus the memory of what has been read for the current entrant."""
import datetime
import re

from layout import ISSUING_CITIES, NATION_LABEL, TITLES

OK, WARN, BAD = 'ok', 'warn', 'bad'
ORDERS = {'DMY': (0, 1, 2), 'MDY': (1, 0, 2), 'YMD': (2, 1, 0)}     # where day, month, year are
DAY_ONE, LAST_DAY = datetime.date(1982, 11, 23), 31

# First and last day of each rule in the story. The seals and everything from 'confiscate'
# on are not on the rulebook page that lists the rules of the day.
CALENDAR = {
    'passport': (1, 31), 'citizens only': (1, 1), 'entry_ticket': (3, 3), 'id_card': (4, 31),
    'entry_permit': (4, 26), 'work_pass': (6, 31), 'search Kolechia': (7, 7), 'diplomatic': (8, 31),
    'id_supplement': (13, 26), 'ban Impor': (19, 19), 'asylum': (21, 31), 'ban UnitedFed': (25, 25),
    'vaccine': (26, 31), 'access_permit': (27, 31),
    'seal': (11, 31), 'confiscate Altan': (24, 27), 'confiscate all': (28, 31), 'wanted': (14, 31), 'reason': (18, 31),
}
NOT_ON_PAGE = {'seal', 'confiscate Altan', 'confiscate all', 'wanted', 'reason'}

FIELD_TITLES = {'name': 'name', 'number': 'passport number', 'birth': 'date of birth', 'city': 'issuing city',
                'expires': 'expiration date', 'weight': 'weight', 'purpose': 'purpose', 'duration': 'duration',
                'valid_on': 'date', 'nation': 'nationality', 'district': 'district', 'seal': 'seal',
                'access': 'list of countries', 'shots': 'vaccinations', 'alias': 'alias'}
REQUIRED = {
    'passport': ('name', 'number', 'birth', 'city', 'expires'),
    'entry_permit': ('name', 'number', 'purpose', 'duration', 'expires', 'seal'),
    'work_pass': ('name', 'expires', 'seal'),
    'id_supplement': ('weight', 'expires'),
    'id_card': ('name', 'birth', 'weight', 'district'),
    'access_permit': ('name', 'number', 'nation', 'purpose', 'duration', 'weight', 'expires', 'seal'),
    'asylum': ('name', 'number', 'nation', 'birth', 'weight', 'expires', 'seal'),
    'diplomatic': ('name', 'number', 'access'),
    'vaccine': ('name', 'number', 'shots'),
    'entry_ticket': ('valid_on',),
    'identity_record': ('name',),
    'cobrastan': (),
}
# how to show the rules that are not simply the name of a paper
RULE_TITLES = {'seal': 'valid seals', 'citizens only': 'citizens only', 'search Kolechia': 'search everybody from Kolechia',
               'confiscate Altan': 'confiscate passports from Altan', 'confiscate all': 'confiscate passports of Arstotzka'}


def capital(text):
    return text[0].upper() + text[1:]


def parse_date(text, order):
    parts = (text or '').split('.')
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    day, month, year = (int(parts[i]) for i in ORDERS[order])
    try:
        return datetime.date(year if year > 99 else 1900 + year, month, day)
    except ValueError:
        return None


def story_day(date):
    """1 to 31, or None outside the story."""
    day = (date - DAY_ONE).days + 1 if date else 0
    return day if 1 <= day <= LAST_DAY else None


def possible_orders(today, others=()):
    """Date formats that fit what is on screen (the game lets the player choose one)."""
    dates = {order: parse_date(today, order) for order in ORDERS}
    orders = [o for o, date in dates.items() if story_day(date)] or \
             [o for o, date in dates.items() if date and 1982 <= date.year <= 1984]
    fits = {o: sum(parse_date(text, o) is not None for text in others) for o in orders}
    return [o for o in orders if fits[o] == max(fits.values())]


def show_date(date):
    return '%d %s %d' % (date.day, date.strftime('%b'), date.year)


def fits(a, b):
    """Could these be the same text? '?' is one unknown character."""
    return len(a) == len(b) and all(x == y or '?' in (x, y) for x, y in zip(a, b))


def same_text(a, b):
    """True, False, or None when unknown characters make it impossible to tell."""
    if '?' not in a + b:
        return a == b
    return None if fits(a, b) or len(a) != len(b) else False


def look_up(table, text):
    """What a printed word means. An unknown letter is fine while only one word fits."""
    text = (text or '').upper()
    if text in table or '?' not in text:
        return table.get(text)
    found = {meaning for word, meaning in table.items() if fits(text, word)}
    return found.pop() if len(found) == 1 and text.strip('?. ') else None


def name_words(name):
    return sorted(w for w in re.split(r'[\s,]+', name.upper()) if w)


def same_name(a, b):
    """Passports print 'Last, First', the other papers print 'FIRST LAST'."""
    a, b = name_words(a), name_words(b)
    if '?' not in ''.join(a + b):
        return a == b
    if len(a) != len(b):
        return None
    rest, unsure = list(b), False
    for word in a:                      # known words first match exactly, then allow '?'
        match = word if word in rest else next((w for w in rest if fits(word, w)), None)
        if match is None:
            return False
        rest.remove(match)
        unsure = unsure or '?' in word + match
    return None if unsure else True


def number_in(text):
    match = re.match(r'(\d+)', text or '')
    return int(match.group(1)) if match else None


def add_years(date, years):
    try:
        return date.replace(year=date.year + years)
    except ValueError:                  # 29 February
        return date.replace(year=date.year + years, day=28)


def stay_ends(date, key):
    """(earliest, latest) last day of a stay such as '3 MONTHS': months may count as 30 days."""
    match = re.fullmatch(r'(\d+) (DAY|MONTH|YEAR)S?', key or '')
    if not match:
        return None
    n, unit = int(match.group(1)), match.group(2)
    if unit == 'DAY':
        return (date + datetime.timedelta(days=n),) * 2
    if unit == 'YEAR':
        return date + datetime.timedelta(days=360 * n), add_years(date, n)
    return date + datetime.timedelta(days=28 * n), date + datetime.timedelta(days=31 * n)


def active_rules(date, page=None):
    """Names of the rules in force: read from the open rulebook, else from the story's calendar."""
    day = story_day(date)
    rules = {rule for rule, (first, last) in CALENDAR.items() if day and first <= day <= last}
    if page:
        rules = set(page) | (rules & NOT_ON_PAGE if day else {'seal'})
    return rules


class Inspection:
    """Compares the papers. `results` is a list of (level, title, detail)."""

    def __init__(self, date, weight, documents, data, page=None, said=None, language='en', order=None):
        self.results = []
        self.weight, self.documents, self.data, self.said = weight, documents, data, said or {}
        self.words = data.names.get(language, {})
        self.papers = {}
        for d in documents:
            self.papers.setdefault(d['kind'], d)
        self.passport = self.papers.get('passport')
        self.record = self.papers.get('identity_record')
        texts = [t for d in documents for f in ('birth', 'expires', 'valid_on')
                 for t in [d['fields'].get(f)] if t and '?' not in t]
        self.orders = possible_orders(date, texts) if date else []
        if order in self.orders:
            self.orders = [order]
        self.date = date
        self.today = parse_date(date, self.orders[0]) if self.orders else None
        self.rules = active_rules(self.today, page)
        if documents:
            for check in (self.complete, self.expirations, self.city, self.against_passport, self.weights,
                          self.seals, self.work, self.residence, self.vaccination, self.diplomat, self.entry,
                          self.answers):
                check()

    def add(self, level, title, detail=''):
        self.results.append((level, title, detail))

    def word(self, key):
        """The word the player's game prints for a city, purpose, duration..."""
        return self.words.get(key) or NATION_LABEL.get(key, key)

    def permit(self):
        return self.papers.get('access_permit') or self.papers.get('entry_permit')

    def complete(self):
        """Every paper must be fully read before anything can be called fine."""
        if self.passport is None and 'cobrastan' not in self.papers:
            self.add(WARN, 'No passport seen', 'Open it on the desk.')
        if sum(d['kind'] == 'passport' for d in self.documents) > 1:
            self.add(WARN, 'Two passports', 'Compare them yourself: only the first one is checked.')
        for d in self.documents:
            missing = [FIELD_TITLES[f] for f in REQUIRED[d['kind']]
                       if not d['fields'].get(f) and (f != 'seal' or 'seal' in self.rules)]
            if missing:
                self.add(WARN, '%s not fully read' % capital(TITLES[d['kind']]),
                         'Uncover or open it. Missing: %s.' % ', '.join(missing))
        if self.today is None:
            self.add(WARN, "Today's date not read", 'Expiration dates are not checked.')
        elif not self.rules:
            self.add(WARN, 'Rules of the day unknown', 'Open the page with the rules in the rulebook.')

    def expirations(self):
        for d in self.documents:
            title, text = capital(TITLES[d['kind']]), d['fields'].get('expires')
            if text and self.today:
                dates = {o: parse_date(text, o) for o in self.orders}
                if None in dates.values():
                    self.add(WARN, '%s: check the date' % title, 'Printed as %s.' % text)
                    continue
                today = {o: parse_date(self.date, o) for o in self.orders}
                states = {(dates[o] > today[o]) - (dates[o] < today[o]) for o in self.orders}
                expires = show_date(dates[self.orders[0]])
                if states == {1}:
                    self.add(OK, '%s is current' % title, 'Until %s.' % expires)
                elif states == {-1}:
                    self.add(BAD, '%s expired' % title, 'Expired %s, today is %s.' % (expires, show_date(self.today)))
                elif states == {0}:
                    self.add(WARN, '%s expires today' % title, 'Check the rulebook.')
                else:
                    self.add(WARN, '%s: check the date' % title, 'Printed as %s.' % text)
            text = d['fields'].get('valid_on')
            if text and self.today:
                if any(parse_date(text, o) == parse_date(self.date, o) for o in self.orders):
                    self.add(OK, 'Entry ticket is for today')
                else:
                    self.add(BAD, 'Entry ticket is not for today', 'Printed as %s.' % text)

    def city(self):
        city = self.passport and self.passport['fields'].get('city')
        if not city:
            return
        nation = self.passport['nation']
        known, valid = look_up(self.data.cities, city), ISSUING_CITIES[nation]
        cities = '%s: %s.' % (self.word(nation), ', '.join(self.word(c) for c in valid))
        if known in valid:
            self.add(OK, 'Issuing city is valid', '%s, %s' % (city, self.word(nation)))
        elif known or '?' not in city:
            self.add(BAD, 'Wrong issuing city', '%s. Valid for %s' % (city, cities))
        else:
            self.add(WARN, 'Check the issuing city', 'Read "%s". Valid for %s' % (city, cities))

    def recorded(self, name):
        """Is this the name or the alias in the identity record?"""
        names = [self.record['fields'].get(f) for f in ('name', 'alias')] if self.record else []
        return any(known and same_name(name, known) for known in names)

    def against_passport(self):
        if 'cobrastan' in self.papers:
            self.add(BAD, 'Cobrastan is not a real country', 'This passport is a fake.')
        if self.passport is None:
            return
        name = self.passport['fields'].get('name')
        if name and self.record and self.record['fields'].get('name'):
            if self.recorded(name):
                self.add(OK, 'Name is in the identity record')
            else:
                self.add(WARN, 'Name is not in the identity record', 'Compare the two papers.')
        for d in self.documents:
            if d['kind'] in ('passport', 'identity_record'):
                continue
            title, nation = TITLES[d['kind']], d['fields'].get('nation')
            for field, compare in (('name', same_name), ('number', same_text), ('birth', same_text)):
                mine, theirs = d['fields'].get(field), self.passport['fields'].get(field)
                if not mine or not theirs:
                    continue
                what, same = FIELD_TITLES[field], compare(mine, theirs)
                if same:
                    self.add(OK, 'Same %s on the %s' % (what, title))
                elif same is None:
                    self.add(WARN, 'Compare the %s on the %s' % (what, title), '"%s" and "%s".' % (mine, theirs))
                elif field == 'name' and self.recorded(mine) and self.recorded(theirs):
                    self.add(WARN, 'The %s uses an alias' % title,
                             '"%s" is in the identity record: compare the fingerprints.' % mine)
                else:
                    self.add(BAD, 'Different %s on the %s' % (what, title), '"%s", passport "%s".' % (mine, theirs))
            if nation:
                known = look_up(self.data.nations, nation)
                if known is None:
                    self.add(WARN, 'Compare the nationality on the %s' % title, 'Printed as "%s".' % nation)
                elif known != self.passport['nation']:
                    self.add(BAD, 'Different nationality on the %s' % title, '"%s".' % nation)
                else:
                    self.add(OK, 'Same nationality on the %s' % title)

    def weights(self):
        for d in self.documents:
            printed, title = number_in(d['fields'].get('weight')), TITLES[d['kind']]
            if printed is None:
                continue
            if not self.weight:
                self.add(WARN, 'Scale not read', 'The %s says %d kg.' % (title, printed))
            elif printed == self.weight:
                self.add(OK, 'Weight matches the %s' % title, '%d kg' % printed)
            else:
                self.add(BAD, 'Weight does not match the %s' % title,
                         'Printed %d kg, scale %d kg: ask, then search.' % (printed, self.weight))

    def seals(self):
        for d in self.documents:
            seal, title = d['fields'].get('seal'), TITLES[d['kind']]
            if seal == 'valid':
                self.add(OK, 'Seal on the %s is valid' % title)
            elif seal == 'forged':
                self.add(BAD, 'Forged seal on the %s' % title, 'It is not one of the two valid seals.')
            elif seal == 'missing' and 'seal' in self.rules:
                self.add(BAD, 'No seal on the %s' % title)

    def work(self):
        permit, work = self.permit(), self.papers.get('work_pass')
        until = work and self.today and parse_date(work['fields'].get('expires'), self.orders[0])
        leaves = until and permit and stay_ends(self.today, look_up(self.data.durations, permit['fields'].get('duration')))
        if leaves and self.today < until < leaves[1]:
            self.add(BAD if until < leaves[0] else WARN, 'Work pass ends before the stay does',
                     'Ends %s, the stay is %s.' % (show_date(until), permit['fields']['duration'].lower()))

    def residence(self):
        card = self.papers.get('id_card')
        text = (card['fields'].get('district') or '').upper() if card else ''
        if not text:
            return
        district = next((v for k, v in self.data.districts.items() if k in text), None) or next(
            (v for v in [look_up(self.data.districts, word) for word in text.split()] if v), None)
        if district:
            self.add(OK, 'District is valid', district)
        else:
            self.add(WARN, 'Check the district', '"%s" is not in the rulebook.' % text)
        if 'confiscate Altan' in self.rules and district == 'Altan':
            self.add(WARN, 'Confiscate this passport', 'The entrant lives in %s.' % self.word('Altan'))

    def vaccination(self):
        shots = self.papers['vaccine']['fields'].get('shots') if 'vaccine' in self.papers else None
        if not shots or not self.today or 'vaccine' not in self.rules:
            return
        dates = [parse_date(date, self.orders[0]) for date, name in shots if name.upper() in self.data.polio]
        if not dates:
            unsure = any('?' in name for _, name in shots)
            self.add(WARN if unsure else BAD, 'No polio vaccination', 'Read: %s.' % ', '.join(name for _, name in shots))
        elif None in dates:
            self.add(WARN, 'Check the date of the polio vaccination')
        else:
            until = add_years(max(dates), 3)
            level = OK if until > self.today else WARN if until == self.today else BAD
            self.add(level, 'Polio vaccination %s' % ('is current' if level == OK else 'is too old'),
                     'Valid until %s.' % show_date(until))

    def diplomat(self):
        text = self.papers['diplomatic']['fields'].get('access') if 'diplomatic' in self.papers else None
        if not text:
            return
        nations = [look_up(self.data.nations, n.strip()) for n in text.split(',') if n.strip()]
        if 'Arstotzka' in nations:
            self.add(OK, 'Diplomatic access includes Arstotzka')
        else:
            self.add(WARN if None in nations else BAD, 'No diplomatic access to Arstotzka', 'Listed: %s.' % text)

    def entry(self):
        """The rules of the day: who may enter, and with which papers."""
        if self.passport is None or not self.rules:
            return
        nation, rules = self.passport['nation'], self.rules
        citizen = nation == 'Arstotzka'
        if 'citizens only' in rules and not citizen:
            self.add(BAD, 'Only citizens of Arstotzka today')
        if 'ban ' + nation in rules:
            self.add(BAD, 'No entry from %s today' % self.word(nation))
        if 'search ' + nation in rules:
            self.add(WARN, 'Search this entrant', 'Everybody from %s must be searched today.' % self.word(nation))
        if citizen and 'confiscate all' in rules:
            self.add(WARN, 'Confiscate this passport', 'All passports of Arstotzka are confiscated today.')

        says = self.said.get('purpose', ())
        needed = {'vaccine'}
        if citizen:
            needed.add('id_card')
        elif 'diplomatic' in self.papers or set(says) == {'diplomat'}:
            needed.add('diplomatic')
        elif 'asylum' in self.papers or set(says) == {'asylum'}:
            needed.add('asylum')
        else:
            needed.update(('entry_ticket', 'entry_permit', 'access_permit', 'id_supplement'))
            permit = self.permit()
            if 'work' in (permit and look_up(self.data.purposes, permit['fields'].get('purpose')), *says):
                needed.add('work_pass')
        for kind in REQUIRED:                   # always in the same order
            if kind in needed & rules and kind not in self.papers:
                self.add(WARN, '%s needed, not seen' % capital(TITLES[kind]),
                         'Open it on the desk or ask for it. Without it: deny.')

    def answers(self):
        permit = self.permit()
        for field, table in (('purpose', self.data.purposes), ('duration', self.data.durations)):
            printed = permit and look_up(table, permit['fields'].get(field))
            heard = self.said.get(field)
            if not printed or not heard:
                continue
            if printed in heard:
                self.add(OK, 'Stated %s matches' % field)
            else:
                self.add(WARN, 'Stated another %s' % field, 'Said "%s", printed "%s". Ask: if the entrant does not '
                         'correct it, deny.' % (' / '.join(sorted(self.word(h).lower() for h in heard)),
                                                permit['fields'][field].lower()))

    def rules_text(self):
        """The rules this inspection used, so the player can compare them with the bulletin."""
        shown = [TITLES[r] for r in REQUIRED if r in self.rules]
        shown += ['no entry from %s' % self.word(r[4:]) for r in sorted(self.rules) if r.startswith('ban ')]
        return ', '.join(shown + [title for rule, title in RULE_TITLES.items() if rule in self.rules])

    def reminders(self):
        """What the program cannot see, with the printed values to compare."""
        fields = [d['fields'] for d in self.documents]
        sex = self.passport and self.passport['fields'].get('sex')
        height = next((f['height'] for f in fields if f.get('height')), None)
        items = ['photo', 'sex %s' % sex if sex else 'sex', 'height %s' % height if height else '',
                 'seal of the diplomatic authorization' if 'diplomatic' in self.papers else '',
                 'wanted faces' if 'wanted' in self.rules else '']
        if 'reason' in self.rules:
            items.append('reason stamp when denying')
        return ', '.join(i for i in items if i)


def inspect(*args, **kwargs):
    return Inspection(*args, **kwargs).results


def verdict(results):
    levels = {level for level, _, _ in results}
    return 'DENY' if BAD in levels else 'CHECK' if WARN in levels else 'LOOKS OK' if results else ''


class Session:
    """Remembers clean readings, so papers may be covered, moved or put away.

    A reading counts once two captures in a row agree, because a capture taken while the
    game is drawing can mix two frames. Everything is forgotten when the entrant changes:
    the scale empties or shows another weight, the date changes, or a paper of the same
    kind carries another name or number.
    """

    def __init__(self):
        self.date = self.weight = self.page = None
        self.order = None                       # date format: 12.12.82 alone does not tell
        self.papers, self.said, self.old_words = {}, {}, set()
        self.previous = {}

    def forget_entrant(self, seen):
        self.papers, self.said = {}, {}
        self.old_words = {k for k in ('purpose', 'duration') if k in seen}      # bubbles of the one who left

    def update(self, frame):
        """Add one capture. True if everything in it was confirmed by the previous one."""
        seen = {'date': frame['date'], 'weight': frame['weight'], **frame.get('said', {})}
        if frame.get('page'):
            seen['page'] = frame['page']
        passports = sum(d['kind'] == 'passport' for d in frame['documents'])
        counts, papers = {}, {}
        for d in frame['documents']:
            slot = counts.get(d['kind'], 0)
            counts[d['kind']] = slot + 1
            if d['kind'] == 'passport' and passports > 1:
                slot = '%s %s' % (d['nation'], slot)      # two passports must not be mixed up
            key = d['kind'], slot
            papers[key] = d
            seen[key] = d.get('nation')
            for field, value in d['fields'].items():
                if value is not None:
                    seen[key + (field,)] = value
        confirmed = {k for k, v in seen.items() if k in self.previous and self.previous[k] == v}
        settled = len(confirmed) == len(seen)
        self.previous = seen

        if 'date' in confirmed and seen['date'] and '?' not in seen['date']:
            if self.date and seen['date'] != self.date:
                self.forget_entrant(seen)
                self.page = None                # new day, new rules
            self.date = seen['date']
            orders = possible_orders(self.date)
            if len(orders) == 1:
                self.order = orders[0]
        if 'page' in confirmed:
            self.page = seen['page']
        if 'weight' in confirmed and seen['weight'] is not None:
            if seen['weight'] == 0 or self.weight not in (None, seen['weight']):
                self.forget_entrant(seen)
            self.weight = seen['weight']

        clean = {}
        for key, d in papers.items():
            if key in confirmed:
                clean[key] = dict(d, fields={f: v for f, v in d['fields'].items() if key + (f,) in confirmed})
        if any(self._is_someone_else(key, d) for key, d in clean.items()):
            self.forget_entrant(seen)
        if passports > 1:
            self.papers.pop(('passport', 0), None)
        elif any(k[0] == 'passport' for k in clean):
            self.papers = {k: v for k, v in self.papers.items() if k[0] != 'passport' or k[1] == 0}
        for key, d in clean.items():
            old = self.papers.setdefault(key, dict(d, fields={}))
            for field, value in d['fields'].items():
                if not self._part_of(value, old['fields'].get(field)):
                    old['fields'][field] = value
        self.old_words &= set(seen)
        for question in ('purpose', 'duration'):
            if question in confirmed and question not in self.old_words:
                self.said[question] = seen[question]
        return settled

    def documents(self):
        return list(self.papers.values())

    @staticmethod
    def _part_of(text, known):
        """A paper of the same colour can hide the end of a word without leaving a trace."""
        return isinstance(text, str) and isinstance(known, str) and text in known

    def _is_someone_else(self, key, document):
        old = self.papers.get(key)
        if old is None:
            return False
        if old.get('nation') != document.get('nation'):
            return True
        pairs = [(old['fields'].get(f), document['fields'].get(f)) for f in ('name', 'number')]
        return any(a and b and not self._part_of(a, b) and not self._part_of(b, a) for a, b in pairs)
