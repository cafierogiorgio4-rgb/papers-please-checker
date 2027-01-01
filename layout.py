"""Where every field sits on every paper (English version), in the game's own pixels.

Coordinates are relative to the top-left corner of the paper's image that ships with
the game. `y` is the text baseline. `x0`/`x1` bound the area that can only contain
that field, so everything drawn there on top of the blank paper is text.
"""

ISSUING_CITIES = {
    'Antegria': ['St. Marmero', 'Glorian', 'Outer Grouse'],
    'Arstotzka': ['Orvech Vonor', 'East Grestin', 'Paradizna'],
    'Impor': ['Enkyo', 'Haihan', 'Tsunkeido'],
    'Kolechia': ['Yurko City', 'Vedor', 'West Grestin'],
    'Obristan': ['Skal', 'Lorndaz', 'Mergerous'],
    'Republia': ['True Glorian', 'Lesrenadi', 'Bostan'],
    'UnitedFed': ['Great Rapid', 'Shingleton', 'Korista City'],
}
NATION_LABEL = {'UnitedFed': 'United Federation'}
DISTRICTS = ['Altan', 'Vescillo', 'Burnton', 'Octovalis', 'Gennistora',
             'Lendiforma', 'Wozenfield', 'Fardesto']


def _passport(name, x, ys, number, xmax=126):
    fields = {'name': (name[0] - 1, 126, name[1]),
              'number': (number[0], number[1], number[2])}
    for key, y in zip(('birth', 'sex', 'city', 'expires'), ys):
        fields[key] = (x - 1, xmax, y)
    return fields


# key: (image file in the game's language pack, {field: (x0, x1, baseline y)})
DOCUMENTS = {
    'Antegria': ('PassportInnerAntegria',
                 _passport((8, 144), 25, (106, 115, 124, 133), (60, 126, 154), 82)),
    'Arstotzka': ('PassportInnerArstotzka',
                  _passport((8, 93), 68, (103, 111, 119, 127), (7, 70, 153))),
    'Impor': ('PassportInnerImpor',
              _passport((8, 91), 70, (102, 110, 118, 126), (58, 122, 151), 124)),
    'Kolechia': ('PassportInnerKolechia',
                 _passport((8, 103), 69, (112, 120, 128, 136), (58, 126, 153))),
    'Obristan': ('PassportInnerObristan',
                 _passport((8, 103), 27, (116, 124, 132, 140), (9, 74, 153), 83)),
    'Republia': ('PassportInnerRepublia',
                 _passport((8, 92), 27, (103, 111, 119, 127), (58, 126, 153), 84)),
    'UnitedFed': ('PassportInnerUnitedFed',
                  _passport((8, 103), 69, (111, 119, 127, 135), (58, 126, 153))),
    'entry_permit': ('EntryPermitInner', {
        'name': (16, 134, 96), 'number': (16, 134, 129), 'purpose': (52, 134, 145),
        'duration': (52, 134, 160), 'expires': (52, 134, 175)}),
    'work_pass': ('WorkPermitInner', {
        'name': (38, 138, 72), 'field': (38, 138, 87), 'expires': (38, 138, 102)}),
    'id_supplement': ('IdSupplementInner', {
        'height': (26, 80, 37), 'weight': (26, 80, 48), 'expires': (30, 82, 144)}),
    'id_card': ('IdCardInner', {
        'district': (5, 122, 15), 'name': (49, 122, 24), 'name2': (49, 122, 32),
        'birth': (64, 122, 44), 'height': (64, 122, 54), 'weight': (64, 122, 64)}),
    'access_permit': ('AccessPermitInner', {
        'name': (15, 132, 59), 'nation': (15, 70, 81), 'number': (78, 137, 81),
        'purpose': (15, 70, 103), 'duration': (78, 137, 103),
        'height': (15, 70, 125), 'weight': (78, 137, 125), 'expires': (78, 137, 169)}),
    'asylum': ('AsylumGrantInner', {
        'name': (72, 150, 59), 'nation': (90, 150, 83), 'number': (90, 150, 92),
        'birth': (90, 150, 101), 'height': (90, 150, 110), 'weight': (90, 150, 119),
        'expires': (50, 112, 168)}),
    'diplomatic': ('DiplomaticAuthInner', {
        'name': (44, 144, 96), 'number': (58, 144, 108)}),
    'vaccine': ('VaccineCertInner', {
        'name': (16, 119, 56), 'number': (36, 122, 69),
        'date1': (19, 58, 100), 'date2': (19, 58, 112), 'date3': (19, 58, 124),
        'shot1': (63, 118, 100), 'shot2': (63, 118, 112), 'shot3': (63, 118, 124)}),
    'entry_ticket': ('EntryTicketInner', {'valid_on': (56, 130, 36)}),
    'identity_record': ('IdentityRecordInner', {'name': (41, 168, 21), 'alias': (41, 168, 31)}),
    'cobrastan': ('PezpertInner', {}),
    # the rulebook page with the rules of the day: ten rules of up to two lines
    'rules': ('RulesInnerBasic', {
        'rule%d%s' % (i, line): (x - 1, x + 97, 31 + 24 * (i % 5) + down)
        for i, x in enumerate([22] * 5 + [143] * 5) for line, down in (('a', 0), ('b', 9))}),
}
# fields without a position mark of their own: they move together with another field
FOLLOWS = {'name2': 'name', 'date2': 'date1', 'date3': 'date1', 'shot2': 'shot1', 'shot3': 'shot1'}
FOLLOWS.update({'rule%db' % i: 'rule%da' % i for i in range(10)})
ACCESS_LIST = (20, 141, 149, 180)       # x0, x1, y0, y1 of the countries on a diplomatic authorization

# Ministry seals: nine 35x35 drawings per sheet. The first two are the valid ones (round with
# letters, square without); the others are the variations the game uses for forgeries.
SEALS = {'entry_permit': 'EmblemsMOA', 'access_permit': 'EmblemsMOA', 'asylum': 'EmblemsMOA',
         'work_pass': 'EmblemsMOL'}
SEAL_SIZE, SEAL_COUNT, VALID_SEALS = 35, 9, {0, 1}

TITLES = {
    'passport': 'passport', 'entry_permit': 'entry permit', 'work_pass': 'work pass',
    'id_supplement': 'ID supplement', 'id_card': 'ID card',
    'access_permit': 'access permit', 'asylum': 'grant of asylum',
    'diplomatic': 'diplomatic authorization', 'vaccine': 'vaccine certificate',
    'entry_ticket': 'entry ticket', 'identity_record': 'identity record',
    'cobrastan': 'Cobrastan passport',
}

NATIVE_W, NATIVE_H = 570, 320          # the game's internal resolution
DESK = (178, 103, 570, 320)            # x0, y0, x1, y1 of the desk
BOOTH_DATE = (3, 312, 32, 317)
BOOTH_WEIGHT = (152, 298, 174, 303)
BOOTH = (0, 103, 178, 320)             # the booth, where speech bubbles appear
BUBBLE, BUBBLE_TEXT = 0xEDE0D8, 0x34353F
