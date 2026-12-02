"""Self-contained tests (no corpus needed): python -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import dups_core as d

NS = 'xmlns="http://www.tei-c.org/ns/1.0"'
DOC = ('<TEI %s><text><body><div n="pr"/><div n="1"><p n="1">a</p><p n="1">b</p><p n="1">c</p><p n="2">d</p></div>'
       '<div n="2"/><div n="2"/><div n="2"/></body></text></TEI>' % NS)


class Core(unittest.TestCase):
    def test_finds_groups(self):
        g = d.find_duplicates(DOC)
        self.assertEqual([(x.kind, x.value, len(x.items)) for x in g], [("p", "1", 3), ("div", "2", 3)])

    def test_identical_text(self):
        g = d.find_duplicates(DOC.replace(">b<", ">a<").replace(">c<", ">a<"))
        self.assertTrue(g[0].identical)

    def test_whitespace_in_value_is_ignored(self):
        g = d.find_duplicates(DOC.replace('<p n="2">', '<p n=" 1 ">'))
        self.assertEqual(len(g[0].items), 4)

    def test_no_dups_outside_body(self):
        x = '<TEI %s><teiHeader><p n="1"/><p n="1"/></teiHeader><text><body/></text></TEI>' % NS
        self.assertEqual(d.find_duplicates(x), [])

    def test_bad_xml(self):
        with self.assertRaises(d.expat.ExpatError):
            d.find_duplicates("<a><b></a>")

    def test_offsets_with_non_ascii(self):
        x = DOC.replace(">a<", ">ēāū é<")
        g = d.find_duplicates(x)[0]
        it = g.items[1]
        self.assertEqual(x[it.value_start:it.value_end], "1")

    def test_letters(self):
        self.assertEqual([d.letters(i) for i in (0, 25, 26, 701, 702)], ["a", "z", "aa", "zz", "aaa"])

    def test_suffix_keep_first(self):
        g = d.find_duplicates(DOC)[0]
        out = d.apply_edits(DOC, d.suffix_edits(g, True))
        self.assertIn('<p n="1">a</p><p n="1a">b</p><p n="1b">c</p>', out)
        self.assertEqual([x.value for x in d.find_duplicates(out)], ["2"])

    def test_suffix_all(self):
        g = d.find_duplicates(DOC)[0]
        out = d.apply_edits(DOC, d.suffix_edits(g, False))
        self.assertIn('<p n="1a">a</p><p n="1b">b</p><p n="1c">c</p>', out)

    def test_renumber_level_skips_non_numeric(self):
        g = d.find_duplicates(DOC)[1]
        out = d.apply_edits(DOC, d.renumber_edits(g))
        self.assertIn('<div n="pr"/>', out)
        self.assertIn('<div n="2"/><div n="3"/><div n="4"/>', out)
        self.assertEqual([x.value for x in d.find_duplicates(out)], ["1"])

    def test_scan_folder(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "a"))
            open(os.path.join(t, "a", "x.digilibLT-lat1.xml"), "w", encoding="utf-8").write(DOC)
            open(os.path.join(t, "a", "y.digilibLT-lat1.xml"), "w", encoding="utf-8").write("<TEI %s><text><body/></text></TEI>" % NS)
            res, n = d.scan_folder(t)
            self.assertEqual((len(res), n), (1, 2))
            txt = d.format_results(t, res, n)
            self.assertIn("a/x.digilibLT-lat1.xml:", txt)
            self.assertRegex(txt, r"\n\s+\d+:  n=1  p")


if __name__ == "__main__":
    unittest.main()
