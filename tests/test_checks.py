import copy
import datetime
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from checks import (Inspection, Session, active_rules, inspect, look_up, possible_orders, same_name,   # noqa: E402
                    stay_ends, verdict)

DATA = SimpleNamespace(
    cities={'VEDOR': 'Vedor', 'SKAL': 'Skal', 'GRESTIN OVEST': 'West Grestin', 'ORVECH VONOR': 'Orvech Vonor'},
    nations={'KOLECHIA': 'Kolechia', 'OBRISTAN': 'Obristan', 'ARSTOTZKA': 'Arstotzka', 'U.F.': 'UnitedFed'},
    purposes={'WORK': 'work', 'LAVORO': 'work', 'VISIT': 'visit'},
    durations={'14 DAYS': '14 DAYS', '1 YEAR': '1 YEAR', '3 MONTHS': '3 MONTHS'},
    districts={'ALTAN': 'Altan', 'BURNTON': 'Burnton'}, polio={'POLIO'},
    names={'it': {'West Grestin': 'Grestin Ovest', 'work': 'lavoro'}})
DAY = {n: (datetime.date(1982, 11, 22) + datetime.timedelta(days=n)).strftime('%d.%m.%y') for n in range(1, 32)}


def passport(**fields):
    base = dict(name='Virtanen, Simo', number='MAQ67-P6KWP', birth='01.05.1939', sex='M',
                city='Vedor', expires='25.10.1983')
    return {'kind': 'passport', 'nation': 'Kolechia', 'fields': dict(base, **fields)}


def permit(**fields):
    base = dict(name='SIMO VIRTANEN', number='MAQ67-P6KWP', purpose='VISIT', duration='14 DAYS',
                expires='24.12.1982', seal='valid')
    return {'kind': 'entry_permit', 'fields': dict(base, **fields)}


def paper(kind, **fields):
    return {'kind': kind, 'fields': fields}


def supplement(**fields):
    return paper('id_supplement', **dict(dict(weight='91kg', expires='12.12.1982'), **fields))


def citizen(district='BURNTON DISTRICT'):
    card = paper('id_card', name='Virtanen, Simo', birth='01.05.1939', weight='91kg', district=district)
    return [dict(passport(city='Orvech Vonor'), nation='Arstotzka'), card]


def vaccine(*shots):
    return paper('vaccine', name='SIMO VIRTANEN', number='MAQ67-P6KWP', shots=shots)


def titles(documents, level, date='06.12.82', weight=91, **more):
    return [t for lv, t, _ in inspect(date, weight, documents, DATA, **more) if lv == level]


class Rules(unittest.TestCase):
    def test_good_papers(self):
        self.assertEqual(verdict(inspect('06.12.82', 91, [passport(), permit(), supplement()], DATA)), 'LOOKS OK')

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
                results = inspect('06.12.82', 91, [passport(**{field: value}), permit(), supplement()], DATA)
                self.assertEqual(verdict(results), 'CHECK', field)
        for field in ('name', 'number', 'purpose', 'duration', 'expires', 'seal'):
            results = inspect('06.12.82', 91, [passport(), permit(**{field: None}), supplement()], DATA)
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
        self.assertIn('Work pass needed, not seen', titles([passport(), permit(purpose='LAVORO')], 'warn'))
        detail = [d for _, t, d in inspect('06.12.82', 91, [passport(city='Skal')], DATA, language='it') if 'city' in t]
        self.assertIn('Grestin Ovest', detail[0])

    def test_two_passports(self):
        self.assertIn('Two passports', titles([passport(), passport(number='AAAAA-BBBBB')], 'warn'))

    def test_names(self):
        self.assertTrue(same_name('Van Der Berg, Ann', 'ANN VAN DER BERG'))
        self.assertFalse(same_name('Berg, Ann', 'ANN BERK'))
        self.assertIsNone(same_name('Berg, Ann', 'A?N BERG'))
        self.assertIsNone(same_name('Berg, Ann ?', 'ANN BERG'))
        self.assertFalse(same_name('Berg, A?n', 'LUND ANN'))


    def test_one_unknown_letter_in_a_known_word(self):
        self.assertEqual(look_up(DATA.cities, 'Ved?r'), 'Vedor')
        self.assertIsNone(look_up(DATA.cities, '????'))
        self.assertIsNone(look_up({'AB': 1, 'AC': 2}, 'A?'))
        self.assertEqual(titles([passport(city='S?al'), permit()], 'bad'), ['Wrong issuing city'])

    def test_seals(self):
        self.assertIn('Forged seal on the entry permit', titles([passport(), permit(seal='forged')], 'bad'))
        self.assertIn('No seal on the entry permit', titles([passport(), permit(seal='missing')], 'bad'))
        self.assertEqual(titles([passport(), permit(seal='missing')], 'bad', date=DAY[5]), [])

    def test_work_pass_must_cover_the_stay(self):
        title = 'Work pass ends before the stay does'
        for duration, until, level in (('3 MONTHS', '01.02.1983', 'bad'), ('3 MONTHS', '06.03.1983', 'warn'),
                                       ('3 MONTHS', '01.04.1983', None), ('1 YEAR', '01.11.1983', 'bad')):
            papers = [passport(), permit(purpose='WORK', duration=duration),
                      paper('work_pass', name='SIMO VIRTANEN', expires=until, seal='valid')]
            self.assertEqual([lv for lv, t, _ in inspect('06.12.82', 91, papers, DATA) if t == title], [level] if level else [])

    def test_answers(self):
        papers = [passport(), permit(), supplement()]
        said = {'purpose': {'visit'}, 'duration': {'14 DAYS'}}
        self.assertEqual(verdict(inspect('06.12.82', 91, papers, DATA, said=said)), 'LOOKS OK')
        self.assertIn('Stated another purpose', titles(papers, 'warn', said={'purpose': {'transit'}}))
        # 30, 60 and 90 days look alike: no complaint while one of them fits
        self.assertEqual(titles([passport(), permit(duration='3 MONTHS'), supplement()], 'warn',
                                said={'duration': {'1 MONTH', '2 MONTHS', '3 MONTHS'}}), [])

    def test_alias_in_the_identity_record(self):
        papers = [passport(), permit(name='SIMO BERG')]
        self.assertEqual(titles(papers, 'bad'), ['Different name on the entry permit'])
        papers.append(paper('identity_record', name='Simo Virtanen', alias='Simo Berg'))
        self.assertEqual(titles(papers, 'bad'), [])
        self.assertIn('The entry permit uses an alias', titles(papers, 'warn'))
        papers[-1] = paper('identity_record', name='Simo Virtanen', alias='Simo Lund')
        self.assertEqual(titles(papers, 'bad'), ['Different name on the entry permit'])

    def test_check_yourself(self):
        check = Inspection(DAY[20], 91, [passport(), supplement(height='178cm')], DATA)
        for text in ('sex M', 'height 178cm', 'wanted', 'reason stamp'):
            self.assertIn(text, check.reminders())


class RulesOfTheDay(unittest.TestCase):
    def needed(self, documents, day, **more):
        return [t[:-len(' needed, not seen')] for t in titles(documents, 'warn', DAY[day], **more) if t.endswith('needed, not seen')]

    def test_papers_needed_by_foreigners(self):
        for day, papers in ((1, []), (2, []), (3, ['Entry ticket']), (4, ['Entry permit']), (12, ['Entry permit']),
                            (13, ['Entry permit', 'ID supplement']), (26, ['Entry permit', 'ID supplement', 'Vaccine certificate']),
                            (27, ['Access permit', 'Vaccine certificate']), (31, ['Access permit', 'Vaccine certificate'])):
            self.assertEqual(self.needed([passport()], day), papers, day)

    def test_papers_needed_by_citizens(self):
        for day, papers in ((1, []), (3, []), (4, ['ID card']), (25, ['ID card']), (26, ['ID card', 'Vaccine certificate'])):
            self.assertEqual(self.needed(citizen()[:1], day), papers, day)

    def test_work_diplomats_and_asylum(self):
        self.assertEqual(self.needed([passport(), permit(purpose='WORK')], 5), [])
        self.assertEqual(self.needed([passport(), permit(purpose='WORK')], 6), ['Work pass'])
        diplomat = paper('diplomatic', name='SIMO VIRTANEN', number='MAQ67-P6KWP', access='OBRISTAN, ARSTOTZKA')
        self.assertEqual(self.needed([passport(), diplomat], 20), [])
        self.assertEqual(self.needed([passport()], 20, said={'purpose': {'diplomat'}}), ['Diplomatic authorization'])
        self.assertEqual(self.needed([passport(), paper('asylum')], 22), [])
        self.assertEqual(self.needed([passport()], 22, said={'purpose': {'asylum'}}), ['Grant of asylum'])

    def test_bans(self):
        impor, united = dict(passport(), nation='Impor'), dict(passport(), nation='UnitedFed')
        for entrant, day, title in ((passport(), 1, 'Only citizens of Arstotzka today'), (impor, 19, 'No entry from Impor today'),
                                    (united, 25, 'No entry from United Federation today')):
            self.assertIn(title, titles([entrant], 'bad', DAY[day]))
            self.assertNotIn(title, titles([entrant], 'bad', DAY[day + 1]))
        self.assertNotIn('Only citizens of Arstotzka today', titles(citizen(), 'bad', DAY[1]))

    def test_search_and_confiscation(self):
        self.assertIn('Search this entrant', titles([passport()], 'warn', DAY[7]))
        self.assertNotIn('Search this entrant', titles([passport()], 'warn', DAY[8]))
        title = 'Confiscate this passport'
        for day, altan, others in ((23, 0, 0), (24, 1, 0), (27, 1, 0), (28, 1, 1), (31, 1, 1)):
            self.assertEqual(titles(citizen('ALTAN DISTRICT'), 'warn', DAY[day]).count(title), altan, day)
            self.assertEqual(titles(citizen(), 'warn', DAY[day]).count(title), others, day)
        self.assertNotIn(title, titles([passport()], 'warn', DAY[30]))

    def test_vaccination(self):
        polio = lambda *shots: [(lv, t) for lv, t, _ in inspect(DAY[28], 91, [passport(), vaccine(*shots)], DATA)   # noqa: E731
                                if 'olio' in t]
        self.assertEqual(polio(('01.05.1981', 'HPV'), ('20.12.1979', 'POLIO')), [('warn', 'Polio vaccination is too old')])
        self.assertEqual(polio(('21.12.1979', 'POLIO')), [('ok', 'Polio vaccination is current')])
        self.assertEqual(polio(('19.12.1979', 'POLIO')), [('bad', 'Polio vaccination is too old')])
        self.assertEqual(polio(('01.05.1981', 'HPV')), [('bad', 'No polio vaccination')])
        self.assertEqual(polio(('01.05.1981', 'P?X')), [('warn', 'No polio vaccination')])

    def test_diplomatic_access(self):
        papers = lambda text: [passport(), paper('diplomatic', name='SIMO VIRTANEN', number='MAQ67-P6KWP', access=text)]  # noqa: E731
        self.assertEqual(titles(papers('OBRISTAN, ARSTOTZKA'), 'bad'), [])
        self.assertEqual(titles(papers('OBRISTAN, U.F.'), 'bad'), ['No diplomatic access to Arstotzka'])
        self.assertEqual(titles(papers('OBRISTAN, ????'), 'bad'), [])

    def test_cobrastan(self):
        self.assertIn('Cobrastan is not a real country', titles([paper('cobrastan')], 'bad'))

    def test_open_rulebook_beats_the_calendar(self):
        page = ('current', 'entry_ticket', 'passport')
        self.assertEqual(self.needed([passport()], 20, page=page), ['Entry ticket'])
        self.assertIn('seal', active_rules(datetime.date(1982, 12, 12), page))
        self.assertEqual(active_rules(None, page), {'current', 'entry_ticket', 'passport', 'seal'})
        # outside the story only the rulebook can tell
        self.assertIn('Rules of the day unknown', titles([passport()], 'warn', '15.03.83'))
        self.assertNotIn('Rules of the day unknown', titles([passport()], 'warn', '15.03.83', page=page))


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

    def test_one_impossible_date_does_not_stop_the_others(self):
        papers = [passport(expires='31.02.1983'), permit(expires='01.12.1982')]
        self.assertIn('Passport: check the date', titles(papers, 'warn'))
        self.assertEqual(titles(papers, 'bad'), ['Entry permit expired'])

    def test_durations(self):
        day = datetime.date(1982, 12, 6)
        self.assertEqual(stay_ends(day, '14 DAYS'), (datetime.date(1982, 12, 20),) * 2)
        self.assertEqual(stay_ends(day, '1 YEAR')[1], datetime.date(1983, 12, 6))
        first, last = stay_ends(day, '2 MONTHS')
        self.assertTrue(first <= datetime.date(1983, 2, 4) <= datetime.date(1983, 2, 6) <= last)
        self.assertIsNone(stay_ends(day, 'FOREVER'))


class Memory(unittest.TestCase):
    def setUp(self):
        self.session = Session()

    def see(self, *documents, date='06.12.82', weight=91, times=2, **more):
        for _ in range(times):
            settled = self.session.update({'date': date, 'weight': weight, 'documents': copy.deepcopy(list(documents)), **more})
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

    def test_answers_belong_to_who_gave_them(self):
        self.see(said={'purpose': {'visit'}})
        self.see(passport())                                # the bubble is gone, the answer stays
        self.assertEqual(self.session.said, {'purpose': {'visit'}})
        self.see(said={'purpose': {'work'}})                # corrected after being asked
        self.assertEqual(self.session.said, {'purpose': {'work'}})
        self.see(weight=0, said={'purpose': {'work'}})      # leaves, the bubble is still there
        self.see(weight=70, said={'purpose': {'work'}})
        self.assertEqual(self.session.said, {})
        self.see(weight=70)
        self.see(weight=70, said={'purpose': {'work'}})
        self.assertEqual(self.session.said, {'purpose': {'work'}})

    def test_rulebook_page_is_kept_until_the_next_day(self):
        self.see(page=('passport',))
        self.see(weight=70)
        self.assertEqual(self.session.page, ('passport',))
        self.see(date='07.12.82')
        self.assertIsNone(self.session.page)

    def test_date_format_is_remembered(self):
        self.see(passport(), date='12.11.82')               # 11 December, month first
        self.assertEqual(self.session.order, 'MDY')
        self.see(date='12.12.82')
        self.assertEqual(self.session.order, 'MDY')
        papers = [passport(birth='01.05.1939', expires='12.11.1982')]
        late = lambda order: titles(papers, 'bad', date='12.12.82', order=order)   # noqa: E731
        self.assertEqual((late('MDY'), late('DMY')), (['Passport expired'], ['Passport expired']))
        papers = [passport(birth='01.05.1939', expires='01.02.1983'), permit(expires='12.11.1982')]
        self.assertEqual(titles(papers, 'bad', date='12.12.82', order='MDY'), ['Entry permit expired'])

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
