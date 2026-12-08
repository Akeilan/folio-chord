# Video in the window (C12): Movies, TV Shows and Music Videos in the sidebar, filled only from the
# video folders added; a video plays in the Music Player window, full screen on F or a double-click and
# back on Esc; subtitles and sound tracks; the picture gets its own window in the classic look.
import os
import sys

sys.path.insert(0, os.environ["BPSS_TESTS"])
from uicommon import check, music, pump, run, shot, wait  # noqa: E402
from gi.repository import Gdk, Gtk  # noqa: E402

import mkvideo  # noqa: E402


def press(widget, double=False):
    """A click (or a double click) on a widget, sent straight to it."""
    for t in ([Gdk.EventType.BUTTON_PRESS, Gdk.EventType._2BUTTON_PRESS] if double else [Gdk.EventType.BUTTON_PRESS]):
        ev = Gdk.Event.new(t)
        ev.button.button = 1
        ev.button.window = widget.get_window()
        ev.button.x = ev.button.y = 20
        ev.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
        widget.emit("button-press-event", ev)
    pump(0.3)


def pick(w, ids):
    """Select videos in whichever view the section shows: posters or the list."""
    if w.songview.get_visible_child_name() == "vgrid":
        w.vgrid.select_ids(ids)
    else:
        w.songs.select_ids(ids)
    pump(0.1)


def key(widget, keyval):
    ev = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
    ev.key.window = widget.get_window()
    ev.key.keyval = keyval
    ev.key.time = Gtk.get_current_event_time()
    ev.set_device(Gdk.Display.get_default().get_default_seat().get_keyboard())
    widget.emit("key-press-event", ev)
    pump(0.3)


def main():
    w = win  # noqa: F821
    a = app  # noqa: F821
    lib, pb = a.lib, a.playback
    d, songs = music(w, secs=2.0)
    vd = os.path.join(os.environ.get("TMPDIR", "/tmp"), "chord_ui_video_%d" % os.getpid())
    vids = mkvideo.make(vd)

    # ---- the sidebar and the empty sections
    w.select_source("movies")
    pump(0.3)
    check(w.source[0] == "movies" and not w.rows, "C12-01: Movies is in the sidebar, empty before a video folder is added")
    check(w.banner.get_visible() and w.banner_btn.get_label() == "Add Video Folder…",
          "C12-01: an empty video section offers Add Video Folder", (w.banner.get_visible(), w.banner_btn.get_label()))

    # ---- a video folder, and only it, fills the video sections
    w.add_video_folder(vd)
    wait(lambda: not w.scanning, 60)
    pump(0.5)
    from bpss_music import video
    tr = lib.tracks()
    check(not any(video.is_video(r["path"]) for r in tr) and not any(r["path"].startswith(vd) for r in tr),
          "C12-02: Music stays songs only; a video folder brings in its videos and nothing else",
          [r["path"] for r in tr if r["path"].startswith(vd)])
    check(vd in w.settings["video_folders"], "C12-02: the video folder is remembered")
    w.select_source("movies")
    pump(0.5)
    titles = sorted(r["title"] for r in w.rows)
    check(titles == ["Big Test Movie", "Subtitled Film"], "C12-01: Movies holds the films", titles)
    w.select_source("tv")
    pump(0.5)
    shows = sorted((r["show"], r["season"], r["episode"]) for r in w.rows)
    check(shows == [("Folder Show", 3, 7), ("Tagged Show", 1, 3), ("Testing Show", 2, 5)], "C12-01: TV Shows holds the episodes", shows)
    w.select_source("musicvideos")
    pump(0.5)
    check([r["title"] for r in w.rows] == ["Loud Song"], "C12-01: Music Videos holds the clip", [r["title"] for r in w.rows])
    w.select_source("music")
    pump(0.3)
    check(not any((r["media"] or "song") != "song" for r in w.rows), "C12-01: no video shows under Music")

    # ---- grid of posters
    w.select_source("tv")
    pump(0.3)
    w.set_view("grid")
    wait(lambda: w.songview.get_visible_child_name() == "vgrid", 3)
    pump(1.5)
    check(w.songview.get_visible_child_name() == "vgrid" and len(w.vgrid.store) == 3, "C12-03: TV Shows as posters, one for each show",
          (w.songview.get_visible_child_name(), len(w.vgrid.store) if hasattr(w.vgrid, "store") else None))
    shot(w, "video-grid")
    w.set_view("list")
    pump(0.3)

    # ---- play a film: it shows in the window
    w.select_source("movies")
    pump(0.3)
    film = [r for r in w.rows if r["title"] == "Big Test Movie"][0]
    pick(w, [film["id"]])
    w.run("play-selection")
    wait(lambda: pb.engine.state == "playing" and w.content.get_visible_child_name() == "video", 8)
    check(w.content.get_visible_child_name() == "video" and w.video_widget is not None and w.video_widget.get_parent() is w.video_frame,
          "C12-04: a film plays in the Music Player window", w.content.get_visible_child_name())
    pump(1.0)
    shot(w, "video-playing")
    check(w.v_title.get_text() == "Big Test Movie", "C12-04: the video bar names it", w.v_title.get_text())
    # full screen and back, by double click, F and Esc
    press(w.video_bg, double=True)
    wait(lambda: w.video_fs, 3)
    check(w.video_fs and w.video_holder.get_toplevel() is w.video_fs_win, "C12-04: a double click fills the screen")
    key(w.video_fs_win, Gdk.KEY_Escape)
    check(not w.video_fs and w.video_holder.get_toplevel() is w and w.content.get_visible_child_name() == "video",
          "C12-04: Esc comes back to the window")
    w.run("fullscreen")
    check(w.video_fs, "C12-04: F11 / View > Full Screen fills the screen with the video")
    key(w.video_fs_win, Gdk.KEY_f)
    check(not w.video_fs, "C12-04: F leaves full screen")
    # back to the library while it plays, and View > Show Video
    w.hide_video()
    pump(0.3)
    check(w.content.get_visible_child_name() != "video" and pb.engine.state == "playing", "C12-04: Library goes back, the video plays on")
    w.run("show-video")
    check(w.content.get_visible_child_name() == "video", "C12-04: Show Video brings it back")
    wait(lambda: pb.engine.state != "playing" or pb.now.get("title") != "Big Test Movie", 10)
    pump(0.5)

    # ---- subtitles from a file beside the film
    w.run("stop")
    pump(0.3)
    check(w.content.get_visible_child_name() != "video", "C12-04: stopping goes back to the library")
    sub = [r for r in lib.videos("movies") if r["title"] == "Subtitled Film"][0]
    w.select_source("movies")
    pump(0.3)
    pick(w, [sub["id"]])
    w.run("play-selection")
    wait(lambda: pb.engine.state == "playing" and pb.engine.text_tracks(), 8)
    check(len(pb.engine.text_tracks()) >= 1, "C12-05: the .srt beside the film is its subtitles", pb.engine.text_tracks())
    w.run("subtitles:off")
    pump(0.3)
    check(pb.engine.current_text() == -1, "C12-05: Subtitles > Off")
    w.run("subtitles:next")
    pump(0.3)
    check(pb.engine.current_text() >= 0, "C12-05: Subtitles > Next turns them on", pb.engine.current_text())
    m = w._fill_tracks_menu()
    labels = [c.get_label() for c in m.get_children() if isinstance(c, Gtk.MenuItem) and not isinstance(c, Gtk.SeparatorMenuItem)]
    check("Off" in labels and "Subtitles" in labels, "C12-05: the subtitles menu on the video bar", labels)
    w.run("stop")
    pump(0.3)

    # ---- songs after a video: no picture
    w.select_source("music")
    pump(0.3)
    w.songs.emit("play", 0)
    wait(lambda: pb.engine.state == "playing", 4)
    pump(0.3)
    check(w.content.get_visible_child_name() != "video", "C12-04: a song shows no video page")
    w.run("stop")

    # ---- Get Info: a video's kind, show, season and episode (C12-06)
    from uicommon import answer
    from bpss_music import dialogs, video
    film = [r for r in lib.videos("movies") if r["title"] == "Big Test Movie"][0]

    def edit_mkv(dl):
        edit_mkv.pages = [dl.nb.get_tab_label_text(dl.nb.get_nth_page(i)) for i in range(dl.nb.get_n_pages())]
        dl.media.set_active_id("tv")
        dl.entries["show"].set_text("Made Up Show")
        dl.entries["season"].set_text("4")
        dl.entries["episode"].set_text("9")
        return Gtk.ResponseType.OK
    answer("Get Info", edit_mkv)
    w.select_source("movies")
    pump(0.3)
    pick(w, [film["id"]])
    w.run("get-info")
    pump(0.5)
    check("Video" in edit_mkv.pages and "Lyrics" not in edit_mkv.pages, "C12-06: Get Info on a video has a Video page", edit_mkv.pages)
    r = lib.track(film["id"])
    check((r["media"], r["show"], r["season"], r["episode"], r["album"]) == ("tv", "Made Up Show", 4, 9, "Made Up Show"),
          "C12-06: a film made a TV episode (a Matroska file: kept by the library)", tuple(r))
    w.rescan()
    wait(lambda: not w.scanning, 60)
    r = lib.track(film["id"])
    check((r["media"], r["show"]) == ("tv", "Made Up Show"), "C12-06: a check of the folder keeps it", (r["media"], r["show"]))
    w.select_source("tv")
    pump(0.3)
    check(any(x["id"] == film["id"] for x in w.rows), "C12-06: it moves to TV Shows")
    tagged = [x for x in lib.videos("tv") if x["path"] == vids["tagged"]][0]

    def edit_m4v(dl):
        dl.desc.get_buffer().set_text("A new description.")
        dl.entries["title"].set_text("Renamed Episode")
        return Gtk.ResponseType.OK
    answer("Get Info", edit_m4v)
    pick(w, [tagged["id"]])
    w.run("get-info")
    pump(0.5)
    got = video.read(vids["tagged"])
    check((got["description"], got["title"]) == ("A new description.", "Renamed Episode"),
          "C12-06: an M4V's changes are written into the file", (got["description"], got["title"]))
    check(lib.track(tagged["id"])["title"] == "Renamed Episode", "C12-06: and the library shows them")
    dialogs.RESPONSE.pop("Get Info", None)

    # ---- a film carries on where it was left (C12-04)
    lib.update([film["id"]], duration=600.0, position=42.0)
    it = pb.song_item(film["id"])
    check(it["video"] and abs(it["start"] - 42.0) < 0.01, "C12-04: a film starts where it was left", it["start"])
    lib.update([film["id"]], duration=3.0, position=0)

    # ---- the classic look: a window of its own
    from bpss_music import classic
    classic.switch(w, "classic")
    pump(0.5)
    w.select_source("musicvideos")
    pump(0.3)
    w.songs.emit("play", 0)
    wait(lambda: pb.engine.state == "playing" and w.video_win is not None and w.video_win.get_visible(), 8)
    check(w.video_win is not None and w.video_win.get_visible() and w.video_holder.get_toplevel() is w.video_win,
          "C12-04: in the classic look the video gets a window of its own")
    w.run("stop")
    pump(0.3)
    check(not w.video_win.get_visible(), "C12-04: its window closes when it stops")
    classic.switch(w, "standard")
    pump(0.5)


run(main)
