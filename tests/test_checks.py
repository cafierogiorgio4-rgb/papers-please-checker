import copy
import datetime
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from checks import (Session, add_duration, inspect, possible_orders, same_name, verdict)   # noqa: E402

DATA = SimpleNamespace(
    cities={'VEDOR': 'Vedor', 'SKAL': 'Skal', 'GRESTIN OVEST': 'West Grestin'},
    nations={'KOLECHIA': 'Kolechia', 'OBRISTAN': 'Obristan'},
    purposes={'WORK': 'work', 'LAVORO': 'work', 'VISIT': 'visit'},
    durations={'14 DAYS': '14 DAYS', '1 YEAR': '1 YEAR'}, districts={'ALTAN': 'Altan'})


def passport(**fields):
    base = dict(name='Virtanen, Simo', number='MAQ67-P6KWP', birth='01.05.1939', sex='M',
                city='Vedor', expires='25.10.1983')
    return {'kind': 'passport', 'nation': 'Kolechia', 'fields': dict(base, **fields)}


def permit(**fields):
    base = dict(name='SIMO VIRTANEN', number='MAQ67-P6KWP', purpose='VISIT', duration='14 DAYS',
                expires='24.12.1982')
    return {'kind': 'entry_permit', 'fields': dict(base, **fields)}


def paper(kind, **fields):
    return {'kind': kind, 'fields': fields}


def titles(documents, level, date='06.12.82', weight=91):
    return [t for lv, t, _ in inspect(date, weight, documents, DATA) if lv == level]


class Rules(unittest.TestCase):
    def test_good_papers(self):
        self.assertEqual(verdict(inspect('06.12.82', 91, [passport(), permit()], DATA)), 'LOOKS OK')

    def test_each_forgery_is_denied(self):
        for documents, title in (
                ([passport(expires='05.12.1982'), permit()], 'Passport expired'),
                ([passport(), permit(expires='01.12.1982')], 'Entry permit expired'),
                ([passport(city='Skal'), permit()], 'Wrong issuing city'),
                ([passport(city='Nowhere'), permit()], 'Wrong issuing city'),
                ([passport(), permit(number='MAQ67-P6KWR')], 'Different passport number on the entry permit'),
                ([passport(), permit(name='SIMO VIRTAMEN')], 'Different name on the entry permit'),
                ([passport(), paper('id_supplement', weight='80kg', expires='12.12.1982')],
                 'Weight does not match the ID supplement'),
                ([passport(), paper('id_card', name='Virtanen, Simo', birth='01.05.1938', weight='91kg')],
                 'Different date of birth on the ID card'),
                ([passport(), paper('access_permit', nation='OBRISTAN')], 'Different nationality on the access permit'),
                ([passport(), paper('entry_ticket', valid_on='05.12.1982')], 'Entry ticket is not for today')):
            self.assertIn(title, titles(documents, 'bad'))

    def test_unread_fields_never_look_ok(self):
        for field in ('name', 'number', 'birth', 'city', 'expires'):
            for value in (None, ''):
                results = inspect('06.12.82', 91, [passport(**{field: value}), permit()], DATA)
                self.assertEqual(verdict(results), 'CHECK', field)
        self.assertEqual(verdict(inspect(None, 91, [passport(), permit()], DATA)), 'CHECK')
        self.assertEqual(verdict(inspect('06.12.82', 91, [permit()], DATA)), 'CHECK')

    def test_unknown_letters_are_not_called_forgeries(self):
        self.assertEqual(titles([passport(name='Virtanen, S?mo'), permit()], 'bad'), [])
        self.assertIn('Compare the name on the entry permit', titles([passport(name='Virtanen, S?mo'), permit()], 'warn'))

    def test_expires_today_is_left_to_the_player(self):
        self.assertIn('Entry permit expires today', titles([passport(), permit(expires='06.12.1982')], 'warn'))

    def test_translated_city_and_work(self):
        self.assertEqual(titles([passport(city='Grestin Ovest'), permit()], 'bad'), [])
        self.assertIn('Purpose is work, no work pass seen', titles([passport(), permit(purpose='LAVORO')], 'warn'))

    def test_two_passports(self):
        self.assertIn('Two passports', titles([passport(), passport(number='AAAAA-BBBBB')], 'warn'))

    def test_names(self):
        self.assertTrue(same_name('Van Der Berg, Ann', 'ANN VAN DER BERG'))
        self.assertFalse(same_name('Berg, Ann', 'ANN BERK'))
        self.assertIsNone(same_name('Berg, Ann', 'A?N BERG'))


class Dates(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(possible_orders('06.12.82', []), ['DMY'])
        self.assertEqual(possible_orders('12.06.82', []), ['MDY'])
        self.assertEqual(possible_orders('82.12.06', []), ['YMD'])
        self.assertEqual(possible_orders('23.11.82', []), ['DMY'])
        self.assertEqual(possible_orders('12.12.82', ['25.10.1983']), ['DMY'])
        self.assertEqual(possible_orders('12.12.82', ['10.25.1983']), ['MDY'])

    def test_every_day_of_the_story_in_every_format(self):
        for n in range(31):
            day = datetime.date(1982, 11, 23) + datetime.timedelta(days=n)
            for order, fmt in (('DMY', '%d.%m.%y'), ('MDY', '%m.%d.%y'), ('YMD', '%y.%m.%d')):
                orders = possible_orders(day.strftime(fmt), [])
                self.assertIn(order, orders)
                self.assertTrue(len(orders) == 1 or day == datetime.date(1982, 12, 12), (day, orders))

    def test_ambiguous_day_is_not_guessed(self):
        # on 12.12.82 both DD.MM and MM.DD fit: only say what is true in both
        doubtful = [passport(birth='01.05.1939', expires='01.05.1983'), permit(expires='12.11.1982')]
        self.assertEqual(titles(doubtful, 'bad', date='12.12.82'), ['Entry permit expired'])
        self.assertEqual(titles([passport(birth='01.05.1939', expires='11.12.1982')], 'bad', date='12.12.82'),
                         ['Passport expired'])

        doubtful = [passport(birth='01.05.1939', expires='01.02.1983', city='Vedor'), permit(expires='12.12.1982')]
        self.assertEqual(titles(doubtful, 'bad', date='12.12.82'), [])

    def test_impossible_date(self):
        self.assertIn("Today's date not read", titles([passport(expires='31.02.1983')], 'warn'))

    def test_durations(self):
        self.assertEqual(add_duration(datetime.date(1982, 12, 6), '14 DAYS'), datetime.date(1982, 12, 20))
        self.assertEqual(add_duration(datetime.date(1982, 12, 31), '2 MONTHS'), datetime.date(1983, 2, 28))
        self.assertEqual(add_duration(datetime.date(1982, 12, 6), '1 YEAR'), datetime.date(1983, 12, 6))
        self.assertIsNone(add_duration(datetime.date(1982, 12, 6), 'FOREVER'))


class Memory(unittest.TestCase):
    def setUp(self):
        self.session = Session()

    def see(self, *documents, date='06.12.82', weight=91, times=2):
        for _ in range(times):
            settled = self.session.update({'date': date, 'weight': weight, 'documents': copy.deepcopy(list(documents))})
        return settled

    def kinds(self):
        return sorted(d['kind'] for d in self.session.documents())

    def test_one_capture_is_not_enough(self):
        self.assertFalse(self.see(passport(), times=1))
        self.assertEqual(self.session.documents(), [])
        self.assertTrue(self.see(passport(), times=1))
        self.assertEqual(self.kinds(), ['passport'])

    def test_paper_added_later_is_shown(self):
        self.see(passport(), times=20)
        self.see(passport(), permit())
        self.assertEqual(self.kinds(), ['entry_permit', 'passport'])

    def test_covered_fields_are_remembered(self):
        self.see(passport())
        self.see(passport(name=None, expires=None), permit())
        self.assertEqual(self.session.documents()[0]['fields']['name'], 'Virtanen, Simo')

    def test_next_entrant_with_other_weight(self):
        self.see(passport(), permit())
        self.see(weight=70)
        self.assertEqual(self.session.documents(), [])

    def test_next_entrant_with_same_weight(self):
        self.see(passport(), permit())
        self.see(passport(name='Berg, Ann', number='AAAAA-BBBBB'))
        self.assertEqual(self.kinds(), ['passport'])

    def test_empty_scale_forgets(self):
        self.see(passport())
        self.see(weight=0)
        self.assertEqual(self.session.documents(), [])

    def test_unreadable_scale_keeps(self):
        self.see(passport())
        self.see(weight=None)
        self.assertEqual(self.kinds(), ['passport'])

    def test_two_passports_and_back(self):
        other = passport(number='AAAAA-BBBBB', name='Berg, Ann')
        other['nation'] = 'Obristan'
        self.see(passport())
        self.see(passport(), other)
        self.assertEqual(self.kinds(), ['passport', 'passport'])
        self.see(passport())
        self.assertEqual(self.kinds(), ['passport'])


if __name__ == '__main__':
    unittest.main()
