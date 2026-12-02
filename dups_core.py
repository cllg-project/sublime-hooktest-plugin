"""Duplicate citation finder (stdlib only, no Sublime import: testable outside the editor).

Same rule as scripts/structure_v2.py / scripts/duplicates_app.py:
  inside <body>: div[@n] and p[@n], key = (parent element, tag, whitespace-stripped @n);
  milestone[@unit='page'][@n], key = value only, only when the file declares a page tree.
"""
import re
import xml.parsers.expat as expat

WS = re.compile(r"[\s  -​ 　]+")
N_ATTR = re.compile(r"""\sn\s*=\s*(["'])(.*?)\1""", re.S)


class Item(object):
    __slots__ = ("tag_start", "tag_end", "value_start", "value_end", "line", "text", "raw", "parent_key")

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


class Group(object):
    def __init__(self, value, kind, parent_path):
        self.value, self.kind, self.parent_path = value, kind, parent_path
        self.items = []
        self.siblings = []   # every element with an @n of the same kind under the same parent, document order

    @property
    def identical(self):
        return len(set(i.text for i in self.items)) == 1


def strip(v):
    return WS.sub("", v or "")


def find_duplicates(text):
    """-> list of Group (len(items) >= 2), items in document order. Raises expat.ExpatError on bad XML."""
    has_page = "milestone[@unit='page']" in text   # a declared page tree (citeStructure), not just page milestones
    data = text.encode("utf-8")

    # incremental byte -> char offset (events arrive in document order)
    pos = {"b": 0, "c": 0}

    def char_at(byte_idx):
        if byte_idx > pos["b"]:
            pos["c"] += len(data[pos["b"]:byte_idx].decode("utf-8", "ignore"))
            pos["b"] = byte_idx
        return pos["c"]

    parser = expat.ParserCreate("utf-8", namespace_separator="}")
    parser.buffer_text = False
    stack = []          # (element id, n or None, local tag)
    in_body = [0]
    counter = [0]
    groups = {}
    sibs = {}
    open_items = []     # (item, group) still collecting text
    state = {}

    def local(name):
        return name.rsplit("}", 1)[-1]

    def start(name, attrs):
        ln = local(name)
        counter[0] += 1
        eid = counter[0]
        byte = parser.CurrentByteIndex
        n = attrs.get("n")
        stack.append((eid, n, ln))
        if ln == "body":
            in_body[0] += 1
            return
        if not in_body[0] or n is None:
            return
        kind = None
        if ln in ("div", "p"):
            kind, key_parent = ln, stack[-2][0] if len(stack) > 1 else 0
        elif ln == "milestone" and has_page and attrs.get("unit") == "page":
            kind, key_parent = "page", None
        if not kind:
            return
        v = strip(n)
        if not v:
            return
        start_c = char_at(byte)
        tag_end_b = _tag_end(data, byte)
        tag_txt = data[byte:tag_end_b].decode("utf-8", "ignore")
        m = N_ATTR.search(tag_txt)
        if m:
            vs = start_c + m.start(2)
            ve = start_c + m.end(2)
        else:
            vs, ve = start_c, start_c + 1
        item = Item(tag_start=start_c, tag_end=start_c + len(tag_txt), value_start=vs, value_end=ve,
                    line=parser.CurrentLineNumber, text="", raw=n, parent_key=key_parent)
        key = (key_parent, kind, v)
        sibs.setdefault((key_parent, kind), []).append(item)
        if key not in groups:
            path = ".".join(strip(x[1]) for x in stack[:-1] if x[2] == "div" and x[1])
            groups[key] = Group(v, kind, path)
        groups[key].items.append(item)
        open_items.append((eid, item))

    def end(name):
        ln = local(name)
        eid, _, _ = stack.pop()
        if ln == "body":
            in_body[0] -= 1
        while open_items and open_items[-1][0] == eid:
            open_items.pop()

    def chars(s):
        for _, it in open_items:
            if len(it.text) < 200:
                it.text = (it.text + s)[:400]

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = chars
    parser.Parse(data, True)
    out = []
    for g in groups.values():
        if len(g.items) > 1:
            for it in g.items:
                it.text = " ".join(it.text.split())[:160]
            g.siblings = sibs[(g.items[0].parent_key, g.kind)]
            out.append(g)
    out.sort(key=lambda g: g.items[0].tag_start)
    return out


def _tag_end(data, i):
    """Index just after the '>' that closes the start tag beginning at byte i (quote aware)."""
    q = None
    j = i
    n = len(data)
    while j < n:
        c = data[j:j + 1]
        if q:
            if c == q:
                q = None
        elif c in (b'"', b"'"):
            q = c
        elif c == b">":
            return j + 1
        j += 1
    return n


def scan_folder(root, progress=None):
    """-> list of (relative path, [Group]) for every XML edition under root that has duplicates.
    Looks for *lat<N>.xml (the data/ layout) and falls back to every .xml file."""
    import os
    paths = []
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if not d.startswith(".") and d not in ("node_modules", "reports")]
        paths += [os.path.join(dp, f) for f in fn if f.endswith(".xml")]
    ed = [p for p in paths if re.search(r"lat\d\.xml$", p)]
    paths = sorted(ed or paths)
    out = []
    for i, p in enumerate(paths):
        if progress:
            progress(i, len(paths))
        try:
            with open(p, encoding="utf-8") as fh:
                groups = find_duplicates(fh.read())
        except (OSError, UnicodeDecodeError, expat.ExpatError):
            continue
        if groups:
            out.append((os.path.relpath(p, root), groups))
    return out, len(paths)


def format_results(root, results, n_scanned):
    """Text in the Find Results layout: 'path:' headings, '  line:  text' rows (clickable in Sublime)."""
    ngroups = sum(len(g) for _, g in results)
    nelems = sum(len(g.items) - 1 for _, gs in results for g in gs)
    lines = ["CLLG duplicated citations in %s" % root,
             "%d of %d editions have duplicates: %d values, %d surplus elements" % (len(results), n_scanned, ngroups, nelems),
             ""]
    for rel, groups in sorted(results, key=lambda r: -sum(len(g.items) for g in r[1])):
        lines.append("%s:" % rel)
        rows = []
        for g in groups:
            for k, it in enumerate(g.items, 1):
                rows.append((it.line, "n=%s  %s  %d/%d  %s  %s" % (
                    g.value, g.kind, k, len(g.items), "identical" if g.identical else "different", it.text[:80])))
        for ln, txt in sorted(rows):
            lines.append("%6d:  %s" % (ln, txt))
        lines.append("")
    return "\n".join(lines)


def letters(i):
    """0 -> a, 25 -> z, 26 -> aa ..."""
    out = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        out = chr(97 + r) + out
    return out


def suffix_edits(group, keep_first=True):
    """[(start, end, new_value)]: 13,13 -> 13,13a (keep_first) or 13a,13b. Replaces the whole @n value."""
    edits = []
    for k, it in enumerate(group.items):
        if keep_first:
            new = group.value if k == 0 else group.value + letters(k - 1)
        else:
            new = group.value + letters(k)
        edits.append((it.value_start, it.value_end, new))
    return edits


def renumber_edits(group, start=1):
    """Number the numeric siblings of the group's level 1..N in document order (non-numeric values such as
    'pr' are left alone). Returns [(start, end, new_value)] for the values that change."""
    edits, n = [], start
    for it in group.siblings:
        if strip(it.raw).isdigit():
            if strip(it.raw) != str(n):
                edits.append((it.value_start, it.value_end, str(n)))
            n += 1
    return edits


def apply_edits(text, edits):
    for a, b, new in sorted(edits, reverse=True):
        text = text[:a] + new + text[b:]
    return text
