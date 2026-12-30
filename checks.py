"""The inspection rules, plus the memory of what has been read for the current entrant."""
import datetime
import re

from layout import DISTRICTS, ISSUING_CITIES, NATION_LABEL, TITLES

OK, WARN, BAD = 'ok', 'warn', 'bad'
ORDERS = {'DMY': (0, 1, 2), 'MDY': (1, 0, 2), 'YMD': (2, 1, 0)}     # where day, month, year are
FIRST_DAY, LAST_DAY = datetime.date(1982, 11, 23), datetime.date(1982, 12, 31)

FIELD_TITLES = {'name': 'name', 'number': 'passport number', 'birth': 'date of birth',
                'city': 'issuing city', 'expires': 'expiration date', 'weight': 'weight',
                'purpose': 'purpose', 'valid_on': 'date', 'nation': 'nationality'}
REQUIRED = {
    'passport': ('name', 'number', 'birth', 'city', 'expires'),
    'entry_permit': ('name', 'number', 'purpose', 'expires'),
    'work_pass': ('name', 'expires'),
    'id_supplement': ('weight', 'expires'),
    'id_card': ('name', 'birth', 'weight'),
    'access_permit': ('name', 'number', 'nation', 'purpose', 'weight', 'expires'),
    'asylum': ('name', 'number', 'nation', 'birth', 'weight', 'expires'),
    'diplomatic': ('name', 'number'),
    'vaccine': ('name', 'number'),
    'entry_ticket': ('valid_on',),
}


def parse_date(text, order):
    parts = (text or '').split('.')
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    day, month, year = (int(parts[i]) for i in ORDERS[order])
    try:
        return datetime.date(year if year > 99 else 1900 + year, month, day)
    except ValueError:
        return None


def possible_orders(today, others):
    """Date formats that fit everything on screen (the game lets the player choose one)."""
    result = []
    for order in ORDERS:
        date = parse_date(today, order)
        if date and FIRST_DAY <= date <= LAST_DAY and all(parse_date(t, order) for t in others):
            result.append(order)
    return result


def show_date(date):
    return '%d %s %d' % (date.day, date.strftime('%b'), date.year)


def same_text(a, b):
    """True, False, or None when an unknown character ('?') makes it impossible to tell."""
    if len(a) != len(b) or any(x != y and '?' not in (x, y) for x, y in zip(a, b)):
        return False
    return None if '?' in a + b else True


def name_words(name):
    return sorted(w for w in re.split(r'[\s,]+', name.upper()) if w)


def same_name(a, b):
    """Passports print 'Last, First', the other papers print 'FIRST LAST'."""
    a, b = name_words(a), name_words(b)
    if '?' not in ''.join(a + b):
        return a == b
    if len(a) != len(b):
        return False
    rest, unsure = list(b), False
    for word in a:                      # known words first match exactly, then allow '?'
        match = next((w for w in rest if same_text(word, w)), None) or \
            next((w for w in rest if same_text(word, w) is None), None)
        if match is None:
            return False
        rest.remove(match)
        unsure = unsure or '?' in word + match
    return None if unsure else True


def number_in(text):
    match = re.match(r'(\d+)', text or '')
    return int(match.group(1)) if match else None


def add_duration(date, key):
    """Last day of a stay; `key` is the English text such as '14 DAYS'."""
    match = re.fullmatch(r'(\d+) (DAY|MONTH|YEAR)S?', key or '')
    if not match:
        return None
    n, unit = int(match.group(1)), match.group(2)
    if unit == 'DAY':
        return date + datetime.timedelta(days=n)
    months = date.month - 1 + n * (12 if unit == 'YEAR' else 1)
    year, month = date.year + months // 12, months % 12 + 1
    last = (datetime.date(year + month // 12, month % 12 + 1, 1) - datetime.timedelta(days=1)).day
    return datetime.date(year, month, min(date.day, last))


def inspect(date, weight, documents, data):
    """Compare the documents. Returns [(level, title, detail)]."""
    results = []

    def add(level, title, detail=''):
        results.append((level, title, detail))

    if not documents:
        return results
    passports = [d for d in documents if d['kind'] == 'passport']
    by_kind = {}
    for d in documents:
        by_kind.setdefault(d['kind'], d)
    passport = by_kind.get('passport')

    if passport is None:
        add(WARN, 'No passport seen', 'Open it on the desk.')
    if len(passports) > 1:
        add(WARN, 'Two passports', 'Compare them yourself: only the first one is checked.')

    missing = {}
    for d in documents:
        names = [FIELD_TITLES[f] for f in REQUIRED[d['kind']] if not d['fields'].get(f)]
        if names:
            missing[TITLES[d['kind']]] = names
    for title, names in missing.items():
        add(WARN, '%s not fully read' % (title[0].upper() + title[1:]), 'Uncover or open it. Missing: %s.' % ', '.join(names))

    # --- dates
    texts = [t for d in documents for f in ('birth', 'expires', 'valid_on')
             for t in [d['fields'].get(f)] if t and '?' not in t]
    orders = possible_orders(date, texts) if date else []
    today = parse_date(date, orders[0]) if orders else None
    if today is None:
        add(WARN, "Today's date not read", 'Expiration dates are not checked.')
    for d in documents:
        title = TITLES[d['kind']]
        title = title[0].upper() + title[1:]
        text = d['fields'].get('expires')
        if text and today:
            readings = {parse_date(text, o) for o in orders}
            states = {(e > parse_date(date, o)) - (e < parse_date(date, o))
                      for o in orders for e in [parse_date(text, o)] if e}
            expires = parse_date(text, orders[0])
            if None in readings or len(states) != 1:
                add(WARN, '%s: check the date' % title, 'Printed as %s.' % text)
            elif states == {-1}:
                add(BAD, '%s expired' % title, 'Expired %s, today is %s.' % (show_date(expires), show_date(today)))
            elif states == {0}:
                add(WARN, '%s expires today' % title, 'Check the rulebook.')
            else:
                add(OK, '%s is current' % title, 'Until %s.' % show_date(expires))
        text = d['fields'].get('valid_on')
        if text and today:
            if parse_date(text, orders[0]) == today:
                add(OK, 'Entry ticket is for today')
            else:
                add(BAD, 'Entry ticket is not for today', 'Printed as %s.' % text)

    # --- issuing city
    if passport:
        nation, city = passport['nation'], passport['fields'].get('city')
        label, valid = NATION_LABEL.get(nation, nation), ISSUING_CITIES[nation]
        if city:
            known = data.cities.get(city.upper())
            if known in valid:
                add(OK, 'Issuing city is valid', '%s, %s' % (city, label))
            elif '?' in city:
                add(WARN, 'Check the issuing city', 'Read "%s". Valid for %s: %s.' % (city, label, ', '.join(valid)))
            else:
                add(BAD, 'Wrong issuing city', '%s does not issue in %s. Valid: %s.' % (label, city, ', '.join(valid)))

    # --- the other papers against the passport
    for d in documents:
        if passport is None or d['kind'] == 'passport':
            continue
        title = TITLES[d['kind']]
        for field, compare in (('name', same_name), ('number', same_text), ('birth', same_text)):
            mine, theirs = d['fields'].get(field), passport['fields'].get(field)
            if not mine or not theirs:
                continue
            what = FIELD_TITLES[field]
            same = compare(mine, theirs)
            if same:
                add(OK, 'Same %s on the %s' % (what, title))
            elif same is None:
                add(WARN, 'Compare the %s on the %s' % (what, title), '"%s" and "%s".' % (mine, theirs))
            else:
                add(BAD, 'Different %s on the %s' % (what, title), '"%s", passport "%s".' % (mine, theirs))
        nation = d['fields'].get('nation')
        if nation:
            known = data.nations.get(nation.upper())
            if known is None:
                add(WARN, 'Compare the nationality on the %s' % title, 'Printed as "%s".' % nation)
            elif known != passport['nation']:
                add(BAD, 'Different nationality on the %s' % title, '"%s".' % nation)
            else:
                add(OK, 'Same nationality on the %s' % title)

    # --- weight
    for d in documents:
        printed = number_in(d['fields'].get('weight'))
        if printed is None:
            continue
        title = TITLES[d['kind']]
        if not weight:
            add(WARN, 'Scale not read', 'The %s says %d kg.' % (title, printed))
        elif printed == weight:
            add(OK, 'Weight matches the %s' % title, '%d kg' % printed)
        else:
            add(BAD, 'Weight does not match the %s' % title,
                'Printed %d kg, scale %d kg: ask, then search.' % (printed, weight))

    # --- work and district
    permit = by_kind.get('entry_permit') or by_kind.get('access_permit')
    if permit and data.purposes.get((permit['fields'].get('purpose') or '').upper()) == 'work':
        work = by_kind.get('work_pass')
        if work is None:
            add(WARN, 'Purpose is work, no work pass seen', 'Ask for it if the rules require one.')
        elif today and work['fields'].get('expires'):
            until = parse_date(work['fields']['expires'], orders[0])
            leaves = add_duration(today, data.durations.get((permit['fields'].get('duration') or '').upper()))
            if until and leaves and today < until < leaves:
                add(WARN, 'Work pass ends before the stay does', 'Ends %s.' % show_date(until))
    card = by_kind.get('id_card')
    district = card and card['fields'].get('district')
    if district and '?' not in district:
        name = next((v for k, v in data.districts.items() if k in district.upper()), None)
        if name in DISTRICTS:
            add(OK, 'District is valid', name)
        else:
            add(WARN, 'Check the district', 'Read "%s".' % district)
    return results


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
        self.date = self.weight = None
        self.papers = {}
        self.previous = {}

    def update(self, frame):
        """Add one capture. True if everything in it was confirmed by the previous one."""
        seen = {'date': frame['date'], 'weight': frame['weight']}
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
                self.papers = {}
            self.date = seen['date']
        if 'weight' in confirmed and seen['weight'] is not None:
            if seen['weight'] != self.weight or seen['weight'] == 0:
                self.papers = {}
            self.weight = seen['weight']

        clean = {}
        for key, d in papers.items():
            if key in confirmed:
                clean[key] = dict(d, fields={f: v for f, v in d['fields'].items() if key + (f,) in confirmed})
        if any(self._is_someone_else(key, d) for key, d in clean.items()):
            self.papers = {}
        if passports > 1:
            self.papers.pop(('passport', 0), None)
        elif any(k[0] == 'passport' for k in clean):
            self.papers = {k: v for k, v in self.papers.items() if k[0] != 'passport' or k[1] == 0}
        for key, d in clean.items():
            old = self.papers.setdefault(key, dict(d, fields={}))
            old['fields'].update(d['fields'])
        return settled

    def documents(self):
        return list(self.papers.values())

    def _is_someone_else(self, key, document):
        old = self.papers.get(key)
        if old is None:
            return False
        if old.get('nation') != document.get('nation'):
            return True
        return any(old['fields'].get(f) and document['fields'].get(f)
                   and old['fields'][f] != document['fields'][f] for f in ('name', 'number'))
