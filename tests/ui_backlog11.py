# Backlog 11 in the window: the list filled at start, a missing music folder, the browser and the
# search, Get Info refusing a bad year, the Mini Player's and the Equalizer's keys, files that can't
# be read and playlists that can't hold a name, a passcode too short.
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.environ["BPSS_TESTS"])
from uicommon import answer, check, music, pump, run, wait  # noqa: E402
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
from bpss_music import dialogs, tags  # noqa: E402

XDO = shutil.which("xdotool") and os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY")


def xdo(*args):
    subprocess.run(["xdotool"] + [str(a) for a in args], check=False)
    pump(0.3)


def key(widget, keyval, mods=0):
    """A key press, through X where there is X (the real thing), else straight to the window."""
    top = widget.get_toplevel()
    if XDO:
        names = {Gdk.KEY_Escape: "Escape", Gdk.KEY_m: "m"}
        combo = ("ctrl+" if mods & Gdk.ModifierType.CONTROL_MASK else "") + ("shift+" if mods & Gdk.ModifierType.SHIFT_MASK else "") + names[keyval]
        top.present()
        pump(0.3)
        xdo("windowfocus", "--sync", top.get_window().get_xid())
        xdo("key", combo)
        return
    ev = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
    ev.key.window = top.get_window()
    ev.key.keyval = keyval
    ev.key.state = Gdk.ModifierType(mods)
    ev.key.time = Gtk.get_current_event_time()
    ev.set_device(Gdk.Display.get_default().get_default_seat().get_keyboard())
    top.event(ev)
    pump(0.2)


def main():
    w = win  # noqa: F821
    a = app  # noqa: F821
    lib = a.lib
    d, songs = music(w, secs=2.0)
    tmp = os.path.join(os.environ.get("TMPDIR", "/tmp"), "chord_b11_%d" % os.getpid())
    os.makedirs(tmp, exist_ok=True)
    said = []
    answer("Music Player", lambda dl: (said.append(" ".join(_texts(dl))), Gtk.ResponseType.OK)[1])

    # ---- C11-04 a second start shows the songs straight away, without waiting for a check
    with lib.lock:
        lib.db.commit()
    child = os.path.join(tmp, "child.py")
    with open(child, "w") as f:
        f.write("import sys, os\nsys.path.insert(0, os.environ['BPSS_TESTS'])\nfrom uicommon import pump, wait\n"
                "wait(lambda: len(win.rows) > 0, 3)\nprint('ROWS %d' % len(win.rows))\nsys.stdout.flush()\nos._exit(0)\n")
    import bpss_music
    base = os.path.dirname(os.path.dirname(os.path.abspath(bpss_music.__file__)))     # the source or the installed copy
    env = dict(os.environ, BPSS_TEST_SCRIPT=child, BPSS_TEST_DELAY="300", BPSS_MUSIC_NO_SCAN="1", PYTHONPATH=base)
    out = subprocess.run([sys.executable, "-m", "bpss_music"], env=env, cwd=base, capture_output=True, text=True, timeout=90).stdout
    got = [ln for ln in out.splitlines() if ln.startswith("ROWS ")]
    check(got and int(got[0].split()[1]) == len(lib.tracks()), "C11-04: opening the app again shows every song at once, before any folder check", got or out[-300:])

    # ---- C11-03 a music folder that isn't there isn't an empty library
    away = d + "-unplugged"
    os.rename(d, away)
    w.rescan()
    wait(lambda: not w.scanning, 20)
    pump(0.5)
    text = w.banner_label.get_text()
    check(w.banner.get_visible() and "isn't there" in text and "empty" not in text and w.banner_btn.get_label() == "Check Again",
          "C11-03: an unplugged music folder is named, not called an empty library", text)
    os.rename(away, d)
    w.banner_btn.clicked()
    wait(lambda: not w.scanning and not w.banner.get_visible(), 20)
    check(not w.banner.get_visible() and len(w.rows) == len(lib.tracks()) > 0, "C11-03: “Check Again” brings the songs back once it's there", len(w.rows))

    # ---- C11-08, C11-15 the search folds accents and the browser shows only what it found
    T = {r["title"]: r["id"] for r in lib.tracks()}
    lib.update([T["Blue Train"]], title="Blüe Träin")
    lib.changed()
    w.load_songs()
    if not w.browser_box.get_visible():
        w.run("toggle-browser")
    pump(0.3)
    w.search.set_text("blue train")
    wait(lambda: len(w.rows) == 1, 5)
    check([r["title"] for r in w.rows] == ["Blüe Träin"], "C11-08: “blue train” finds “Blüe Träin”", [r["title"] for r in w.rows])
    w.search.set_text("garage")
    wait(lambda: len(w.rows) == 2, 5)
    artists = [r[1] for r in w.browser.lists["artist"][1] if not r[2]]
    albums = [r[1] for r in w.browser.lists["album"][1] if not r[2]]
    check(artists == ["The Garage"] and albums == ["Loud Nineties"], "C11-15: the browser shows only the artists and albums the search found", (artists, albums))
    w.search.set_text("")
    wait(lambda: len(w.rows) == len(lib.tracks()), 5)
    artists = [r[1] for r in w.browser.lists["artist"][1] if not r[2]]
    check(artists == sorted({r["album_artist"] or r["artist"] or "" for r in lib.tracks()}, key=str.lower), "C11-15: and all of them again when the search is cleared", artists)
    w.run("toggle-browser")
    pump(0.3)

    # ---- C11-09 Get Info keeps the window open for a year that isn't a number
    tid = T["Sonata in C"]
    path = lib.track(tid)["path"]
    steps = []

    def first():
        dl = getattr(w, "info_dialog", None)
        if dl is None or not dl.get_visible():
            return True
        dl.entries["year"].set_text("19x9")
        steps.append("typed")
        dl.response(Gtk.ResponseType.OK)
        GLib.timeout_add(900, second)
        return False

    def second():
        dl = w.info_dialog
        steps.append("open" if dl.get_visible() else "closed")
        dl.entries["year"].set_text("1999")
        dl.response(Gtk.ResponseType.OK)
        return False
    n0 = len(said)
    GLib.timeout_add(900, first)
    ok = dialogs.get_info(w, [tid])
    check(steps == ["typed", "open"] and any("19x9" in s for s in said[n0:]),
          "C11-09: “19x9” as a year is pointed out and the window stays open", (steps, said[n0:]))
    check(ok and tags.read(path)["year"] == 1999, "C11-09: the year put right is saved", tags.read(path)["year"])

    # ---- C11-13 the Mini Player's own shortcut goes back; Escape closes the Equalizer
    mini = w.run("mini-player")
    pump(0.5)
    check(mini.get_visible() and not w.get_visible(), "C11-13: the Mini Player opens instead of the window")
    key(mini, Gdk.KEY_m, Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK)
    wait(lambda: w.get_visible(), 3)
    check(w.get_visible() and not mini.get_visible(), "C11-13: Shift+Ctrl+M in the Mini Player goes back to the full window")
    eq = w.run("equalizer")
    pump(0.5)
    key(eq, Gdk.KEY_Escape)
    wait(lambda: not eq.get_visible(), 3)
    check(not eq.get_visible(), "C11-13: Escape closes the Equalizer")
    w.run("equalizer")
    pump(0.4)
    eq.close()
    pump(0.4)
    gone = not eq.get_visible()
    eq2 = w.run("equalizer")
    pump(0.4)
    check(gone and eq2 is eq and eq.get_visible() and len(eq.get_children()) == 1, "C11-13: and it opens again after its close button, sliders and all")
    eq.hide()

    # ---- C11-11 a song file that can't be read is named
    bad_dir = os.path.join(tmp, "odd")
    os.makedirs(bad_dir)
    with open(os.path.join(bad_dir, "broken track.mp3"), "wb") as f:
        f.write(b"\0" * 4000)
    shutil.copy(songs["Blue Train"], os.path.join(bad_dir, "flac named mp3.mp3"))
    n0 = len(said)
    w.add_paths([bad_dir])
    pump(0.5)
    check(any("broken track.mp3" in s and "couldn't be read" in s for s in said[n0:]), "C11-11: a file that can't be read is reported", said[n0:])
    check(any(r["path"].endswith("flac named mp3.mp3") for r in lib.tracks()), "C11-11: a FLAC file named .mp3 comes in")

    # ---- C8-02 a song named on an older computer: offered a fix, renamed and added
    od = os.path.join(tmp, "olddrive").encode()
    os.makedirs(od + b"/Caf\xe9")
    shutil.copy(songs["Blue Train"], os.fsdecode(od + b"/Caf\xe9/R\xe9sum\xe9.flac"))
    answer("Choose", lambda dl: 2)          # Fix the Names
    w.add_paths([os.fsdecode(od)])
    pump(0.5)
    dialogs.RESPONSE.pop("Choose", None)
    check(any(r["path"].endswith("/Café/Résumé.flac") for r in lib.tracks()) and os.path.exists(os.fsdecode(od) + "/Café/Résumé.flac"),
          "C8-02: Fix the Names renames a song from an older computer and adds it")

    # ---- C11-14 exporting a playlist with a name it can't hold says so
    odd = os.path.join(bad_dir, "two\nlines.flac")
    shutil.copy(songs["Sonata in C"], odd)
    w.add_paths([odd])
    w.select_source("music")
    w.load_songs()
    out = os.path.join(tmp, "all.m3u")
    keep = dialogs.save_file
    dialogs.save_file = lambda *a, **k: out
    n0 = len(said)
    try:
        w.run("export-playlist")
    finally:
        dialogs.save_file = keep
    pump(0.3)
    body = open(out, encoding="utf-8").read()
    check("lines.flac" not in body and any("line break" in s for s in said[n0:]), "C11-14: a name with a line break is left out and the export says so", said[n0:])

    # ---- C11-01 a new passcode needs six characters
    def short(dlg):
        e = [c for c in _all(dlg) if isinstance(c, Gtk.Entry) and not c.get_visibility()][0]
        e.set_text("abc")
        pump(0.1)
        ok = dlg.get_widget_for_response(Gtk.ResponseType.OK)
        warn = " ".join(_texts(dlg))
        short.result = (ok.get_sensitive(), "at least 6" in warn)
        e.set_text("abcdef")
        pump(0.1)
        short.after = ok.get_sensitive()
        return Gtk.ResponseType.CANCEL
    answer("Library Sharing", short)
    w.run("share-settings")
    pump(0.3)
    dialogs.RESPONSE.pop("Library Sharing", None)
    check(getattr(short, "result", None) == (False, True) and short.after, "C11-01: OK waits for a passcode of six characters, and says why",
          getattr(short, "result", None))
    dialogs.RESPONSE.pop("Music Player", None)


def _all(widget):
    out = [widget]
    if isinstance(widget, Gtk.Container):
        for c in widget.get_children():
            out += _all(c)
    return out


def _texts(dlg):
    return [c.get_text() for c in _all(dlg) if isinstance(c, Gtk.Label) and c.get_text()]


run(main)
