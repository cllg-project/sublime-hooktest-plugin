# CLLG – Sublime Text package

Finds the exact duplicated citation values (`@n`) in the DigilibLT TEI editions, so they can be fixed by hand.
Same rule as the corpus scripts: inside `<body>`, `div[@n]` / `p[@n]` grouped by (parent element, tag, whitespace-stripped value);
`milestone[@unit='page']` grouped by value when the file declares a page tree. Stdlib only (Sublime's Python 3.8).

Underline colours: red = identical text (repeated block), orange = different text (number clash).

| Command | Keys |
|---|---|
| Next / previous duplicate | `ctrl+alt+d` / `ctrl+alt+shift+d` |
| List duplicates of the file (live preview) | `ctrl+alt+shift+l` |
| Other occurrence(s) of the element under the cursor | `ctrl+alt+shift+t` (also right-click) |
| Next file of the corpus with duplicates left | `ctrl+alt+shift+f` |
| **Fix** the duplicated value under the cursor: a-z suffix (keep first / all), renumber its level 1..N, or suffix every duplicate of the file; one undo step | `ctrl+alt+shift+x` |
| **Scan a whole folder**, results in a tab (Enter / double-click opens a row) | `ctrl+alt+shift+p`, palette "CLLG: Scan the project folder", or sidebar right-click on a folder |

All are in the Command Palette as "CLLG: …".

## Install
```
ln -s "$PWD" ~/.config/sublime-text/Packages/CLLG
```
Set `corpus_root` in `CLLG.sublime-settings` (Preferences > Package Settings, or the file itself) if the project folder is not the corpus root;
it must contain `data/` (and optionally `reports/duplicate_refs.tsv`, which speeds up "next file").
By default the package only acts on `*digilibLT*.xml`; set `"any_xml": true` to use it on any XML file.

## Test (outside Sublime)
`python3 tests/check_corpus.py /path/to/digiliblt` compares the finder with `reports/duplicate_refs.tsv`.

`python -m unittest discover -s tests` runs the self-contained unit tests (also run by GitHub Actions on Python 3.8 and 3.12).
