# Papers, Please document checker

A small always-on-top window for *Papers, Please* (Windows) that reads the documents on your desk
and points out what does not match.

It only looks at the game window. It does not click, change the game, touch your saves, or go online.

## Verdicts

| Verdict | Meaning |
| --- | --- |
| **DENY** | It read a discrepancy. The reason is listed. |
| **CHECK** | Something is missing, covered or unclear, or needs you to act. Look at the listed item. |
| **LOOKS OK** | Every field it checks was read and matches. **This is not a guarantee**, see the limits below. |

## What it checks

- **Dates:** every expiration date, the entry ticket, and whether the work pass covers the whole stay
- **Identity:** name, passport number, date of birth and nationality on every paper against the passport;
  a different name that is an alias in the identity record is reported as such
- **Places:** issuing city against the passport's country, district on the ID card, Cobrastan
- **Seals:** valid, forged or missing on entry permits, access permits, work passes and grants of asylum
- **Weight:** printed weight against the scale
- **Papers the entrant needs today:** entry ticket, entry permit, access permit, ID supplement, ID card, work pass,
  diplomatic authorization, grant of asylum, vaccine certificate
- **Other rules of the day:** citizens only, banned countries, people to search, passports to confiscate
- **Vaccinations:** polio, not older than three years
- **Diplomats:** access to Arstotzka in the list of countries
- **What the entrant says:** purpose and duration in the speech bubbles against the permit (warning only, because
  the entrant may correct it when asked)

The rules of the day follow the calendar of the story. If you open the rulebook on the page with the rules,
the program reads that page and uses it instead. The window always shows which rules it is using.

## What you must check yourself

- Photo, sex, height, physical description, fingerprints
- Wanted criminals in the bulletin
- The seal on diplomatic authorizations
- Anything special that a character asks you to do

The window reminds you of these, with the printed sex and height to compare.

## Install

1. Install [Python](https://www.python.org/downloads/) 3.10 or newer.
2. On this page choose **Code > Download ZIP** and extract it to a short path such as `C:\Games\`.
   Very long paths can make the installation fail.

The first time you open `start.bat` it installs what it needs, in its own folder. This takes about a minute and
needs the internet. To repair the installation, open `install.bat`.

## Use

1. Start the game **in a window** (or borderless). In exclusive full screen Windows hides other windows.
2. Open `start.bat`.
3. Put the papers on the desk. They may overlap: what has been read is remembered until the next entrant.

Tick **Pause** to stop reading. If you change the language of the game, restart the program.

### If it reads something wrong

Leave the papers where they are and press **Save report**. It saves a picture of the game window and what was read
in the `reports` folder. Please open an issue and attach both files. Nothing is ever sent by itself.
Errors are written to `errors.log` in the program's folder.

## Tested so far

- **Real screenshots** of the Steam version in Italian, on Windows 10 at 1920x1080: passports of Kolechia, Republia
  and the United Federation, entry permits, work passes, seals on both, and answers in the speech bubbles were read
  correctly. Only part of the rulebook page was visible in them.
- **Generated images** (the game's own blank papers with text drawn on them): every paper in every language pack,
  all nine seal drawings, the rulebook page, vaccine certificates and lists of countries.
- **Not tested yet** in a complete game from day 1 to day 31, and not in endless mode.
- In languages that do not use the Latin alphabet the letters are unknown, so expect **CHECK** often.

## How it works

The game always draws the same blank papers and the same pixel font. The program loads the blank papers from
*your* installed copy, finds them on the desk by comparing exact pixels, and reads whatever differs from the blank
paper. There is no OCR and no guessing: if anything else lies on a field, the field counts as covered. Seals are
compared with the game's nine drawings in the same way. One reading takes about a hundredth of a second, and the
verdict follows a change on the desk in about a quarter of a second.

| File | Purpose |
| --- | --- |
| `main.py` | Window and background loop |
| `capture.py` | Finds the game window and takes the pictures |
| `gamedata.py` | Loads blank papers, seals, names and sentences from the installed game |
| `layout.py` | Position of every field |
| `reader.py` | Finds papers and reads text, seals, the rulebook page and speech bubbles |
| `checks.py` | Inspection rules, calendar and memory of the current entrant |

Run the tests with `python -m unittest discover -s tests`. The tests that need the game are skipped if it
is not installed. `tools/find_patches.py` rebuilds `patches.json` after a game update.

## License

[MIT](LICENSE). This is an unofficial fan project, not affiliated with 3909 LLC. It contains no files from
the game; you need your own copy.
