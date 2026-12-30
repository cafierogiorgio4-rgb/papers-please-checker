"""Where every field sits on every document (English version), in the game's own pixels.

Coordinates are relative to the top-left corner of the document image that ships
with the game. `y` is the text baseline. `x0`/`x1` bound the area that can only
contain that field, so everything drawn there on top of the blank document is text.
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
        'name': (16, 119, 56), 'number': (36, 122, 69)}),
    'entry_ticket': ('EntryTicketInner', {'valid_on': (56, 130, 36)}),
}

TITLES = {
    'passport': 'passport', 'entry_permit': 'entry permit', 'work_pass': 'work pass',
    'id_supplement': 'ID supplement', 'id_card': 'ID card',
    'access_permit': 'access permit', 'asylum': 'grant of asylum',
    'diplomatic': 'diplomatic authorization', 'vaccine': 'vaccine certificate',
    'entry_ticket': 'entry ticket',
}

NATIVE_W, NATIVE_H = 570, 320          # the game's internal resolution
DESK = (178, 103, 570, 320)            # x0, y0, x1, y1 of the desk
BOOTH_DATE = (3, 312, 32, 317)
BOOTH_WEIGHT = (152, 298, 174, 303)
