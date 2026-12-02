"""CLLG: find the exact duplicated citation values (@n) in an XML edition.

Commands (Command Palette: "CLLG: ..."):
  digilibt_dups_next / _prev    jump to the next / previous duplicated n value
  digilibt_dups_list            quick panel of every duplicated element, with live preview
  digilibt_dups_goto_twin       from the element under the cursor, jump to its other occurrences
  digilibt_dups_next_file       open the next file of the corpus that still has duplicates
  digilibt_dups_scan            (re)scan the current file
Duplicated values are underlined: red = identical text (repeated block), orange = different text (number clash).
"""
import glob
import os
import re

import sublime
import sublime_plugin

from .dups_core import find_duplicates, scan_folder, format_results, suffix_edits, renumber_edits
from xml.parsers.expat import ExpatError

KEY = "digilibt_dups"
STATE = {}          # view id -> {"groups": [...], "flat": [(item, group)], "tick": change_count}
SETTINGS = "CLLG.sublime-settings"


def settings():
    return sublime.load_settings(SETTINGS)


def is_target(view):
    fn = view.file_name() or ""
    return fn.endswith(".xml") and ("digilibLT" in os.path.basename(fn) or settings().get("any_xml", False))


def scan(view, quiet=False):
    text = view.substr(sublime.Region(0, view.size()))
    try:
        groups = find_duplicates(text)
    except ExpatError as e:
        view.erase_regions(KEY + "_same")
        view.erase_regions(KEY + "_diff")
        view.set_status(KEY, "CLLG: XML error (%s)" % e)
        STATE.pop(view.id(), None)
        return None
    flat = []
    for g in groups:
        for it in g.items:
            flat.append((it, g))
    flat.sort(key=lambda x: x[0].value_start)
    STATE[view.id()] = {"groups": groups, "flat": flat, "tick": view.change_count()}
    same = [sublime.Region(i.value_start, i.value_end) for i, g in flat if g.identical]
    diff = [sublime.Region(i.value_start, i.value_end) for i, g in flat if not g.identical]
    flags = sublime.DRAW_NO_FILL | sublime.DRAW_SOLID_UNDERLINE | sublime.DRAW_NO_OUTLINE
    view.add_regions(KEY + "_same", same, settings().get("scope_identical", "region.redish"), "circle", flags | sublime.PERSISTENT)
    view.add_regions(KEY + "_diff", diff, settings().get("scope_different", "region.orangish"), "dot", flags | sublime.PERSISTENT)
    if groups:
        view.set_status(KEY, "CLLG: %d duplicated values (%d elements)" % (len(groups), len(flat)))
    else:
        view.erase_status(KEY)
        if not quiet:
            sublime.status_message("CLLG: no duplicated citation value in this file")
    return STATE[view.id()]


def state(view):
    st = STATE.get(view.id())
    if st is None or st["tick"] != view.change_count():
        st = scan(view, quiet=True)
    return st


def goto(view, item, group=None, idx=None, total=None):
    r = sublime.Region(item.value_start, item.value_end)
    view.sel().clear()
    view.sel().add(r)
    view.show_at_center(r)
    if group is not None:
        others = ", ".join(str(i.line) for i in group.items if i is not item)
        view.set_status(KEY + "_pos", "ref %s (%d/%d) · %s · also at line %s" % (
            group.value, idx, total, "identical text" if group.identical else "different text", others))


def row(view, item, group):
    where = ("in " + group.parent_path) if group.parent_path else "top level"
    tag = "identical" if group.identical else "different"
    return ["%s   %s · %s · line %d" % (group.value, group.kind, where, item.line), "%s · %s" % (tag, item.text[:90])]


class DigilibtDupsScanCommand(sublime_plugin.TextCommand):
    def run(self, edit):
        scan(self.view)


class _Step(sublime_plugin.TextCommand):
    direction = 1

    def run(self, edit):
        st = state(self.view)
        if not st or not st["flat"]:
            sublime.status_message("CLLG: no duplicated citation value in this file")
            return
        flat = st["flat"]
        cur = self.view.sel()[0].begin() if len(self.view.sel()) else 0
        if self.direction > 0:
            nxt = next((x for x in flat if x[0].value_start > cur), flat[0])
        else:
            prv = [x for x in flat if x[0].value_start < cur]
            nxt = prv[-1] if prv else flat[-1]
        item, group = nxt
        goto(self.view, item, group, group.items.index(item) + 1, len(group.items))

    def is_enabled(self):
        return is_target(self.view)


class DigilibtDupsNextCommand(_Step):
    direction = 1


class DigilibtDupsPrevCommand(_Step):
    direction = -1


class DigilibtDupsListCommand(sublime_plugin.TextCommand):
    def run(self, edit):
        st = state(self.view)
        if not st or not st["flat"]:
            sublime.status_message("CLLG: no duplicated citation value in this file")
            return
        view = self.view
        entries = []
        for g in st["groups"]:
            for it in g.items:
                entries.append((it, g))
        old_sel = [r for r in view.sel()]
        old_vp = view.viewport_position()

        def on_done(i):
            if i < 0:
                view.sel().clear()
                view.sel().add_all(old_sel)
                view.set_viewport_position(old_vp, False)
                return
            it, g = entries[i]
            goto(view, it, g, g.items.index(it) + 1, len(g.items))

        def on_hl(i):
            it, _ = entries[i]
            r = sublime.Region(it.value_start, it.value_end)
            view.sel().clear()
            view.sel().add(r)
            view.show_at_center(r)

        view.window().show_quick_panel([row(view, it, g) for it, g in entries], on_done,
                                       sublime.KEEP_OPEN_ON_FOCUS_LOST, 0, on_hl)

    def is_enabled(self):
        return is_target(self.view)


class DigilibtDupsGotoTwinCommand(sublime_plugin.TextCommand):
    def run(self, edit):
        st = state(self.view)
        if not st or not st["flat"]:
            return
        pos = self.view.sel()[0].begin()
        here = next((x for x in st["flat"] if x[0].tag_start <= pos <= x[0].tag_end), None)
        if here is None:
            prev = [x for x in st["flat"] if x[0].tag_start <= pos]
            here = prev[-1] if prev else None
        if here is None:
            sublime.status_message("CLLG: the cursor is not on a duplicated element")
            return
        item, group = here
        others = [i for i in group.items if i is not item]
        view = self.view
        if len(others) == 1:
            goto(view, others[0], group, group.items.index(others[0]) + 1, len(group.items))
            return
        view.window().show_quick_panel([row(view, i, group) for i in others],
                                       lambda k: k >= 0 and goto(view, others[k], group, group.items.index(others[k]) + 1, len(group.items)),
                                       sublime.KEEP_OPEN_ON_FOCUS_LOST)

    def is_enabled(self):
        return is_target(self.view)


def corpus_files(window):
    root = settings().get("corpus_root") or (window.folders() or [""])[0]
    tsv = os.path.join(root, "reports", "duplicate_refs.tsv")
    files = []
    if os.path.exists(tsv):
        with open(tsv, encoding="utf-8") as fh:
            next(fh, None)
            for line in fh:
                f = line.split("\t")[0]
                if f and f not in files:
                    files.append(f)
        files = [os.path.join(root, f) for f in files]
    else:
        files = sorted(glob.glob(os.path.join(root, "data", "*", "*", "*lat[0-9].xml")))
    return files


def has_dups(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return bool(find_duplicates(fh.read()))
    except (OSError, ExpatError, UnicodeDecodeError):
        return False


class DigilibtDupsNextFileCommand(sublime_plugin.WindowCommand):
    def run(self):
        files = corpus_files(self.window)
        if not files:
            sublime.status_message("CLLG: no corpus found (set corpus_root in CLLG.sublime-settings)")
            return
        sublime.set_timeout_async(lambda: self._go(files), 0)

    def _go(self, files):
        cur = self.window.active_view().file_name() if self.window.active_view() else None
        todo = [f for f in files if has_dups(f)]
        if not todo:
            sublime.status_message("CLLG: no duplicated citation left in %d files" % len(files))
            return
        # files are in report order: take the first one after the current one, else the first
        nxt = todo[0]
        if cur in todo:
            i = todo.index(cur)
            nxt = todo[(i + 1) % len(todo)]
        elif cur in files:
            after = files[files.index(cur) + 1:]
            nxt = next((f for f in after if f in todo), todo[0])
        sublime.set_timeout(lambda: self._open(nxt, len(todo)), 0)

    def _open(self, path, left):
        view = self.window.open_file(path)

        def ready():
            if view.is_loading():
                sublime.set_timeout(ready, 50)
                return
            scan(view, quiet=True)
            view.run_command("digilibt_dups_next")
            sublime.status_message("CLLG: %d file(s) with duplicates left (this one included)" % left)
        ready()


class DigilibtDupsProjectCommand(sublime_plugin.WindowCommand):
    """Scan a whole folder (sidebar right-click, or the project folder) and show every duplicate in a results tab."""

    def run(self, dirs=None):
        root = (dirs or [None])[0] or settings().get("corpus_root") or (self.window.folders() or [None])[0]
        if not root or not os.path.isdir(root):
            sublime.status_message("CLLG: open a folder first")
            return
        sublime.set_timeout_async(lambda: self._scan(root), 0)

    def _scan(self, root):
        def progress(i, n):
            if i % 20 == 0:
                sublime.set_timeout(lambda: sublime.status_message("CLLG: scanning %d/%d ..." % (i, n)), 0)
        results, n = scan_folder(root, progress)
        text = format_results(root, results, n)
        sublime.set_timeout(lambda: self._show(root, text, len(results)), 0)

    def _show(self, root, text, nfiles):
        v = self.window.new_file()
        v.set_scratch(True)
        v.set_name("CLLG duplicates")
        v.assign_syntax("Packages/Default/Find Results.hidden-tmLanguage")
        v.settings().set("digilibt_results_root", root)
        v.settings().set("word_wrap", False)
        v.run_command("append", {"characters": text})
        v.set_read_only(True)
        v.sel().clear()
        v.sel().add(sublime.Region(0, 0))
        sublime.status_message("CLLG: %d editions with duplicates (Enter / double-click opens a row)" % nfiles)


class DigilibtDupsOpenResultCommand(sublime_plugin.TextCommand):
    """On a results row ('  123:  ...') open the file at that line; on a path heading open the file."""

    def run(self, edit, event=None):
        v = self.view
        root = v.settings().get("digilibt_results_root")
        if event:
            pt = v.window_to_text((event["x"], event["y"]))
        else:
            pt = v.sel()[0].begin()
        row = v.rowcol(pt)[0]
        m = re.match(r"\s*(\d+):", v.substr(v.line(pt)))
        line = int(m.group(1)) if m else 1
        r = row
        while r >= 0:
            t = v.substr(v.line(v.text_point(r, 0)))
            if t and not t[0].isspace() and t.endswith(":"):
                path = os.path.join(root, t[:-1])
                self.view.window().open_file("%s:%d" % (path, line), sublime.ENCODED_POSITION)
                return
            r -= 1

    def want_event(self):
        return True

    def is_enabled(self):
        return bool(self.view.settings().get("digilibt_results_root"))


class DigilibtDupsApplyCommand(sublime_plugin.TextCommand):
    """Apply [(start, end, new)] edits to @n values (one undo step)."""

    def run(self, edit, edits):
        for a, b, new in sorted(edits, reverse=True):
            self.view.replace(edit, sublime.Region(a, b), new)


class DigilibtDupsFixCommand(sublime_plugin.TextCommand):
    """Fix the duplicated value under the cursor: a-z suffixes, or automatic numbering of its level."""

    def run(self, edit):
        view = self.view
        st = state(view)
        if not st or not st["flat"]:
            sublime.status_message("CLLG: no duplicated citation value in this file")
            return
        pos = view.sel()[0].begin()
        here = next((x for x in st["flat"] if x[0].tag_start <= pos <= x[0].tag_end), None)
        if here is None:
            prev = [x for x in st["flat"] if x[0].tag_start <= pos]
            here = prev[-1] if prev else st["flat"][0]
        g = here[1]
        v = g.value
        n = len(g.siblings)
        choices = [
            ("Suffix, keep the first: %s, %sa, %sb ..." % (v, v, v), lambda: suffix_edits(g, True)),
            ("Suffix all: %sa, %sb, %sc ..." % (v, v, v), lambda: suffix_edits(g, False)),
            ("Every duplicated value of this file: keep the first, suffix the others",
             lambda: [e for gg in st["groups"] for e in suffix_edits(gg, True)]),
        ]
        if g.kind != "page":
            choices.insert(2, ("Renumber this level 1..%d (%d numbered <%s> under %s)" % (
                n, n, g.kind, g.parent_path or "the body"), lambda: renumber_edits(g)))
        goto(view, here[0], g, g.items.index(here[0]) + 1, len(g.items))

        def done(i):
            if i < 0:
                return
            edits = choices[i][1]()
            if not edits:
                sublime.status_message("CLLG: nothing to change")
                return
            view.run_command("digilibt_dups_apply", {"edits": edits})
            scan(view, quiet=True)
            sublime.status_message("CLLG: %d value(s) changed (ctrl+z to undo)" % len(edits))

        view.window().show_quick_panel([c[0] for c in choices], done)

    def is_enabled(self):
        return is_target(self.view)


class DigilibtDupsListener(sublime_plugin.EventListener):
    _pending = {}

    def _later(self, view):
        if not is_target(view):
            return
        vid = view.id()
        tick = self._pending[vid] = self._pending.get(vid, 0) + 1

        def go():
            if self._pending.get(vid) == tick and view.is_valid():
                scan(view, quiet=True)
        sublime.set_timeout_async(go, 500)

    def on_load_async(self, view):
        self._later(view)

    def on_activated_async(self, view):
        self._later(view)

    def on_modified_async(self, view):
        self._later(view)

    def on_post_save_async(self, view):
        self._later(view)

    def on_pre_close(self, view):
        STATE.pop(view.id(), None)
