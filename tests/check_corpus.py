"""python3 tests/check_corpus.py [corpus_root]  - run the finder on every edition listed in reports/duplicate_refs.tsv and compare counts."""
import collections, csv, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dups_core import find_duplicates

root = sys.argv[1] if len(sys.argv) > 1 else "."
exp = collections.defaultdict(int)
for r in list(csv.reader(open(os.path.join(root, "reports/duplicate_refs.tsv")), delimiter="\t"))[1:]:
    exp[r[0]] += 1
bad = 0
for f, n in sorted(exp.items()):
    got = len(find_duplicates(open(os.path.join(root, f), encoding="utf-8").read()))
    if got != n:
        bad += 1
        print("MISMATCH", f, "plugin", got, "report", n)
print(len(exp), "files,", bad, "mismatching")
sys.exit(1 if bad else 0)
