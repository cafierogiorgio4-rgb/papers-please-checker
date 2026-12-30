# Papers, Please document checker

A small always-on-top window for *Papers, Please* (Windows) that reads the documents on your desk
and points out what does not match.

It only looks at the game window. It does not click, change the game, touch your saves, or go online.

## Verdicts

| Verdict | Meaning |
| --- | --- |
| **DENY** | It read a discrepancy. The reason is listed. |
| **CHECK** | Something is covered, unclear or not read yet. Look at the listed item. |
| **LOOKS OK** | Every field it checks was read and matches. **This is not a guarantee**, see the limits below. |

## What it checks

- Expiration dates against today's date
- Issuing city against the passport's country
- Name, passport number, date of birth and nationality against the passport
- Printed weight against the scale
- Work pass missing or ending early when the purpose is work (warning)
- Date on the entry ticket, district on the ID card

## What it does not check

- **The rules of the day** in the bulletin: banned countries, required papers, wanted criminals
- Seals, stamps, photos, sex, height, description, fingerprints
- Vaccination dates and the country list on diplomatic papers
- Anything the entrant says

## Install

1. Install [Python](https://www.python.org/downloads/) 3.10 or newer.
2. On this page choose **Code > Download ZIP** and extract it to a short path such as `C:\Games\`.
   Very long paths can make the installation fail.
3. Open `install.bat` once.

## Use

1. Start the game **in a window** (or borderless). In exclusive full screen Windows hides other windows.
2. Open `start.bat`.
3. Put the papers on the desk. They may overlap: what has been read is remembered until the next entrant.

Tick **Pause** to stop reading. Errors are written to `errors.log` in the program's folder.

## Tested so far

- Passports of Kolechia and the United Federation, and entry permits, were read correctly in real
  screenshots of the Steam version in Italian, on Windows 10 at 1920x1080.
- All sixteen document types, in every language pack of the game, were tested only with **generated**
  images: the game's blank documents with text drawn on them.
- Languages that do not use the Latin alphabet may show **CHECK** often, because their letters are unknown.

If something is read wrong, please open an issue with a screenshot of the game window.

## How it works

The game always draws the same blank documents and the same pixel font. The program loads the blank
documents from *your* installed copy, finds them on the desk by comparing exact pixels, and reads whatever
differs from the blank paper. There is no OCR and no guessing: if anything else lies on a field, the field
counts as covered. One reading takes less than a tenth of a second.

| File | Purpose |
| --- | --- |
| `main.py` | Window and background loop |
| `capture.py` | Finds the game window and takes the pictures |
| `gamedata.py` | Loads blank documents and place names from the installed game |
| `layout.py` | Position of every field |
| `reader.py` | Finds documents and reads their text |
| `checks.py` | Inspection rules and memory of the current entrant |

Run the tests with `python -m unittest discover -s tests`. The tests that need the game are skipped if it
is not installed. `tools/find_patches.py` rebuilds `patches.json` after a game update.

## License

[MIT](LICENSE). This is an unofficial fan project, not affiliated with 3909 LLC. It contains no files from
the game; you need your own copy.
