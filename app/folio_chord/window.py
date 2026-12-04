"""The Folio Chord window (C3-08): menu bar, the top bar with the transport buttons, volume, the
status display and search; the source list on the left (Library, Devices, Playlists) with the
artwork underneath; songs, podcasts or radio on the right; and the bottom bar with new playlist,
shuffle, repeat and the song count."""
import os

from gi.repository import Gdk, GLib, Gtk, Pango

from . import APP_NAME, VERSION, appearance, art, cd, theme, views
from .tags import is_audio as tags_is_audio

NOT_HERE = "“%s” isn't available in Folio Chord."


def icon(name, size=Gtk.IconSize.BUTTON):
    return Gtk.Image.new_from_icon_name("chord-%s-symbolic" % name, size)


def round_button(name, tip, cb, big=False):
    b = Gtk.Button()
    b.set_image(icon(name, Gtk.IconSize.LARGE_TOOLBAR if big else Gtk.IconSize.BUTTON))
    b.get_style_context().add_class("chord-round")
    if big:
        b.get_style_context().add_class("big")
    b.set_tooltip_text(tip)
    b.set_relief(Gtk.ReliefStyle.NONE)
    b.set_valign(Gtk.Align.CENTER)
    b.connect("clicked", lambda *_: cb())
    return b


def seg_button(name, tip, cb, toggle=False, label=None):
    b = Gtk.ToggleButton() if toggle else Gtk.Button()
    if name:
        b.set_image(icon(name))
    if label:
        b.set_label(label)
        b.set_always_show_image(True)
    b.get_style_context().add_class("chord-seg")
    b.set_tooltip_text(tip)
    b.set_valign(Gtk.Align.CENTER)
    b.set_focus_on_click(False)
    if toggle:
        b.connect("toggled", lambda w: None if getattr(w, "_quiet", False) else cb(w.get_active()))
    else:
        b.connect("clicked", lambda *_: cb())
    return b


def sharing_min():
    from . import sharing
    return sharing.MIN_PASSCODE


class Lcd(Gtk.Box):
    """The status display: what's playing, where, how long; or what Folio Chord is busy with."""

    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.win = win
        self.get_style_context().add_class("chord-lcd")
        self.set_size_request(430, -1)
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.pack_start(self.stack, True, True, 0)
        logo = Gtk.Label(label=APP_NAME)
        logo.get_style_context().add_class("chord-lcd-logo")
        self.stack.add_named(logo, "idle")
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.title = Gtk.Label(xalign=0.5)
        self.title.get_style_context().add_class("chord-lcd-title")
        self.title.set_ellipsize(Pango.EllipsizeMode.END)
        self.sub = Gtk.Label(xalign=0.5)
        self.sub.get_style_context().add_class("chord-lcd-sub")
        self.sub.set_ellipsize(Pango.EllipsizeMode.END)
        row = Gtk.Box(spacing=6)
        self.elapsed = Gtk.Label(label="0:00")
        self.elapsed.get_style_context().add_class("chord-lcd-time")
        self.elapsed.set_width_chars(6)
        self.elapsed.set_xalign(1)
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.5)
        self.scale.set_draw_value(False)
        self.scale.set_hexpand(True)
        self.scale.connect("change-value", self._seek)
        self.remaining = Gtk.Button(label="-0:00")
        self.remaining.get_style_context().add_class("chord-flat")
        self.remaining.get_child().get_style_context().add_class("chord-lcd-time")
        self.remaining.set_tooltip_text("Show the total time or the time left")
        self.remaining.connect("clicked", self._flip)
        self.show_total = False
        # podcast controls (C3-15): back 15 s, forward 30 s, speed
        self.b_back = Gtk.Button()
        self.b_back.set_image(icon("skip-back"))
        self.b_back.set_tooltip_text("Back 15 seconds")
        self.b_fwd = Gtk.Button()
        self.b_fwd.set_image(icon("skip-fwd"))
        self.b_fwd.set_tooltip_text("Forward 30 seconds")
        self.b_speed = Gtk.Button(label="1×")
        self.b_speed.set_tooltip_text("Playback speed (click to change)")
        for pb_ in (self.b_back, self.b_fwd, self.b_speed):
            pb_.get_style_context().add_class("chord-flat")
            pb_.set_no_show_all(True)
        self.b_speed.get_child().get_style_context().add_class("chord-lcd-time")
        self.b_back.connect("clicked", lambda *_: win.run("skip:-15"))
        self.b_fwd.connect("clicked", lambda *_: win.run("skip:30"))
        self.b_speed.connect("clicked", lambda *_: self._next_speed())
        row.pack_start(self.b_back, False, False, 0)
        row.pack_start(self.elapsed, False, False, 0)
        row.pack_start(self.scale, True, True, 0)
        row.pack_start(self.remaining, False, False, 0)
        row.pack_start(self.b_fwd, False, False, 0)
        row.pack_start(self.b_speed, False, False, 0)
        b.pack_start(self.title, False, False, 0)
        b.pack_start(self.sub, False, False, 0)
        b.pack_start(row, False, False, 0)
        self.stack.add_named(b, "playing")
        bb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.busy_label = Gtk.Label(xalign=0.5)
        self.busy_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.busy_bar = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.01)
        self.busy_bar.set_draw_value(False)
        self.busy_bar.set_sensitive(False)
        bb.pack_start(self.busy_label, True, True, 0)
        bb.pack_start(self.busy_bar, False, False, 0)
        bb.set_valign(Gtk.Align.CENTER)
        self.stack.add_named(bb, "busy")
        self._seeking = False
        self._alt = 0
        self.busy = None
        GLib.timeout_add(500, self._tick)
        GLib.timeout_add_seconds(4, self._alternate)

    def _next_speed(self):
        pb = self.win.app.playback
        speeds = list(pb.SPEEDS)
        cur = pb.engine.rate
        nxt = speeds[(min(range(len(speeds)), key=lambda i: abs(speeds[i] - cur)) + 1) % len(speeds)]
        self.win.run("speed:%g" % nxt)

    def _flip(self, *_):
        self.show_total = not self.show_total
        self._tick()

    def _seek(self, scale, scroll, value):
        pb = self.win.app.playback
        if pb.now and not pb.now.get("stream"):
            pb.engine.seek(value)
        return False

    def set_busy(self, text, fraction=None):
        """Show what's going on (importing, burning) instead of the song; None to stop."""
        self.busy = text
        if text is None:
            self.update()
            return
        self.busy_label.set_text(text)
        self.busy_bar.set_visible(fraction is not None)
        if fraction is not None:
            self.busy_bar.set_value(fraction)
        self.stack.set_visible_child_name("busy")

    def _alternate(self):
        self._alt += 1
        self.update()
        return True

    def update(self):
        if self.busy:
            return
        pb = self.win.app.playback
        n = pb.now
        if not n or pb.engine.state == "stopped" and n.get("kind") == "station":
            self.stack.set_visible_child_name("idle" if not n else "playing")
            if not n:
                return
        self.stack.set_visible_child_name("playing")
        ep = n["kind"] == "episode"
        for b in (self.b_back, self.b_fwd, self.b_speed):
            b.set_visible(ep)
        if ep:
            self.b_speed.set_label("%g×" % self.win.app.playback.engine.rate)
        if n["kind"] == "station":
            self.title.set_text(n["title"])
            self.sub.set_text(pb.stream_title or n.get("album") or "Internet radio")
        else:
            self.title.set_text(n.get("title") or "")
            parts = [x for x in (n.get("artist"), n.get("album")) if x]
            self.sub.set_text(parts[self._alt % len(parts)] if parts else "")
        self._tick()

    def _tick(self):
        pb = self.win.app.playback
        n = pb.now
        if not n or self.busy:
            return True
        pos = pb.engine.position() if pb.engine.state != "stopped" else 0
        if n.get("stream") and not n.get("duration"):
            self.scale.set_visible(False)
            self.remaining.set_visible(False)
            self.elapsed.set_text(views.fmt_time(pos))
            return True
        self.scale.set_visible(True)
        self.remaining.set_visible(True)
        dur = pb.engine.duration() or n.get("duration") or 0
        self.scale.set_range(0, max(1, dur))
        self.scale.set_value(pos)
        self.elapsed.set_text(views.fmt_time(pos))
        self.remaining.set_label(views.fmt_time(dur) if self.show_total else "-" + views.fmt_time(max(0, dur - pos)))
        return True


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=APP_NAME)
        self.app = app
        self.lib = app.lib
        self.pods = app.pods
        self.settings = app.settings
        self.get_style_context().add_class("chord-own")
        self.set_default_size(1180, 740)
        self.set_icon_name("folio-chord")
        # the title bar in Chord's colour, drawn by Chord on X11 and Wayland alike (as the rest of the suite)
        self.header = Gtk.HeaderBar()
        self.header.set_show_close_button(True)
        self.header.set_title(APP_NAME)
        self.header.get_style_context().add_class("chord-titlebar")
        self.set_titlebar(self.header)
        self.dark = appearance.is_dark()
        appearance.on_change(self._dark_changed)
        self.accel = Gtk.AccelGroup()
        self.add_accel_group(self.accel)
        self.commands = []          # every menu command, for the command walk
        self.missing_log = []
        self.source = ("music", None)
        self.all_rows = []
        self.shares = []            # the shared libraries found on the network (C4-01)
        self.share_server = None    # this library, offered to the network
        self._remotes = {}          # share index: the Remote already opened
        self._shared_rows = {}      # sidebar key: (share index, its playlist id)
        self.rows = []
        self.cd_info = None
        self.cd_device = None
        self.mini = self.vis = self.eq_win = None
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(box)
        self.menubar = self._menubar()
        box.pack_start(self.menubar, False, False, 0)
        box.pack_start(self._topbar(), False, False, 0)
        self.paned = Gtk.Paned()
        box.pack_start(self.paned, True, True, 0)
        self.paned.pack1(self._sourcepane(), False, False)
        self.paned.set_position(200)
        self.content = Gtk.Stack()
        self.content.set_transition_type(Gtk.StackTransitionType.NONE)
        self.paned.pack2(self.content, True, False)
        self._songs_page()
        from .podview import PodcastsView
        from .radioview import RadioView
        self.podview = PodcastsView(self)
        self.content.add_named(self.podview, "podcasts")
        self.radioview = RadioView(self)
        self.content.add_named(self.radioview, "radio")
        self._cd_page()
        self._video_page()
        box.pack_start(self._bottombar(), False, False, 0)
        self.connect("key-press-event", self._key)
        # songs, folders and playlists dropped from the file manager anywhere on the window (C8-26)
        self.drag_dest_set(Gtk.DestDefaults.ALL, [Gtk.TargetEntry.new("text/uri-list", Gtk.TargetFlags.OTHER_APP, 2)],
                           Gdk.DragAction.COPY)
        self.connect("drag-data-received", self._files_dropped)
        self.connect("delete-event", self._closing)
        app.playback.listen(self._playback)
        self.lib.listeners.append(self._lib_changed)
        self._lib_pending = None
        self.scanning = False
        self.fill_sources()

    def after_show(self):
        self.select_source("music")
        # Music is chosen already when the window opens, so choosing it again fires nothing:
        # fill the list now rather than when the first folder check ends (C11-04)
        self.show_source()
        self._sync_modes()
        self.set_view(self.settings["view"])
        self.browser_box.set_visible(self.settings["browser"])
        self.art_box.set_visible(self.settings["artwork"])
        self.art_img.set_from_pixbuf(art.placeholder(180, self.dark))
        if self.settings.get("lyrics"):
            self.lyrics_box.set_visible(True)
            self.lyrics_box.show_all()
        from . import watcher
        self.watcher = watcher.Watcher(self.lib, on_change=lambda: None)
        if not os.environ.get("FOLIO_CHORD_NO_SCAN"):
            GLib.timeout_add(1500, lambda: (self.watcher.watch(self.music_roots() + self.video_roots()), False)[1])
        if self.settings.get("resume", True) and not os.environ.get("FOLIO_CHORD_NO_RESUME"):
            GLib.idle_add(lambda: (self.app.playback.restore_session(), False)[1])
        if self.settings.get("look") == "classic":
            GLib.idle_add(lambda: (self.run("look:classic"), False)[1])
        note = getattr(self.app, "startup_note", None)
        if note:
            self.app.startup_note = None
            GLib.timeout_add(600, lambda: (self.info(note, "Your Library"), False)[1])
        if not os.environ.get("FOLIO_CHORD_NO_SCAN"):
            GLib.timeout_add(400, lambda: (self.rescan(), False)[1])
        GLib.timeout_add_seconds(3, self._check_cd)
        GLib.timeout_add_seconds(60, self._podcast_timer)
        if self.settings.get("share"):
            self.start_sharing()
        if not os.environ.get("FOLIO_TEST_SCRIPT"):     # a test asks for the network itself
            GLib.timeout_add(2000, lambda: (self.find_shares_later(), False)[1])
            GLib.timeout_add_seconds(120, lambda: (self.find_shares_later(), True)[1])
        if not os.environ.get("FOLIO_CHORD_NO_AUTOSYNC"):
            GLib.timeout_add_seconds(8, lambda: (self.podview.refresh_due(), False)[1])

    def _dark_changed(self, dark):
        self.dark = dark
        self.queue_draw()

    def _closing(self, *a):
        self.settings.save()
        self.stop_sharing()
        return False

    # ================================================================ menus
    def _menubar(self):
        mb = Gtk.MenuBar()
        mb.get_style_context().add_class("chord-menubar")
        M = [
            ("_File", [
                ("New Playlist", "new-playlist", "<Control>n"),
                ("New Playlist from Selection", "new-playlist-selection", "<Shift><Control>n"),
                ("New Smart Playlist…", "new-smart", "<Alt><Control>n"),
                ("New Playlist Folder", "new-folder", None),
                ("Edit Smart Playlist…", "edit-smart", None),
                None,
                ("Add File to Library…", "add-file", "<Control>o"),
                ("Add Folder to Library…", "add-folder", "<Shift><Control>o"),
                ("Add Video Folder…", "add-video-folder", None),
                ("Check Music Folders Again", "rescan", None),
                None,
                ("sub", "Library", [("Import Playlist…", "import-playlist", None),
                                    ("Export Playlist…", "export-playlist", None), None,
                                    ("Import iTunes Library…", "import-itunes", None), None,
                                    ("Share My Library…", "share-settings", None),
                                    ("Look for Shared Libraries", "shared-refresh", None)]),
                ("sub", "Devices", [("Sync", "na:Sync", None), ("Back Up", "na:Back Up", None)]),
                None,
                ("Subscribe to Podcast…", "subscribe", None),
                ("Import Podcasts (OPML)…", "import-opml", None),
                ("Export Podcasts (OPML)…", "export-opml", None),
                None,
                ("Show in Files", "show-in-files", "<Shift><Control>r"),
                ("Burn Playlist to Disc…", "burn", None),
                None,
                ("Close Window", "close", "<Control>w"),
                ("Quit", "quit", "<Control>q")]),
            ("_Edit", [
                ("Copy", "copy", "<Control>c"),
                ("Delete", "delete", None),
                ("Select All", "select-all", "<Control>a"),
                ("Select None", "select-none", "<Shift><Control>a"),
                None,
                ("Get Info", "get-info", "<Control>i"),
                ("sub", "Rating", [("★★★★★", "rate:100", None), ("★★★★", "rate:80", None), ("★★★", "rate:60", None),
                                   ("★★", "rate:40", None), ("★", "rate:20", None), ("None", "rate:0", None)]),
                ("Check Selection", "check-selection", None),
                ("Uncheck Selection", "uncheck-selection", None),
                None,
                ("View Options…", "view-options", "<Control>j"),
                ("Options…", "options", "<Control>comma")]),
            ("_View", [
                ("as List", "view:list", "<Alt><Control>3"),
                ("as Album List", "view:albums", "<Alt><Control>4"),
                ("as Grid", "view:grid", "<Alt><Control>5"),
                ("as Cover Flow", "view:coverflow", "<Alt><Control>6"),
                None,
                ("Show Duplicate Items", "duplicates:name", None),
                ("Show Exact Duplicate Items", "duplicates:exact", None),
                ("Show All Items", "duplicates:off", None),
                ("Remove Duplicate Items…", "remove-duplicates", None),
                None,
                ("Show/Hide Lyrics", "toggle-lyrics", "<Control>y"),
                ("Show/Hide Column Browser", "toggle-browser", "<Control>b"),
                ("Show/Hide Artwork", "toggle-artwork", "<Control>g"),
                ("Show Up Next", "up-next", None),
                None,
                ("Show Visualizer", "visualizer", "<Control>t"),
                ("Switch to Mini Player", "mini-player", "<Shift><Control>m"),
                ("Full Screen", "fullscreen", "<Control><Shift>f"),
                ("Show Video", "show-video", "<Control><Shift>v"),
                None,
                ("sub", "Look", [("Standard", "look:standard", None), ("Chordamp", "look:classic", "<Control><Shift>w")])]),
            ("_Controls", [
                ("Play/Pause", "play-pause", None),
                ("Stop", "stop", "<Control>period"),
                ("Next", "next", "<Control>Right"),
                ("Previous", "previous", "<Control>Left"),
                ("Go to Current Song", "go-current", "<Control>l"),
                None,
                ("Increase Volume", "volume-up", "<Control>Up"),
                ("Decrease Volume", "volume-down", "<Control>Down"),
                ("Mute", "mute", "<Alt><Control>Down"),
                None,
                ("Skip Back 15 Seconds", "skip:-15", "<Control><Shift>Left"),
                ("Skip Forward 30 Seconds", "skip:30", "<Control><Shift>Right"),
                ("sub", "Subtitles", [("Off", "subtitles:off", None), ("Next Subtitles", "subtitles:next", None)]),
                ("Next Sound Track", "audio-track:next", None),
                ("sub", "Playback Speed", [("%s×" % ("%g" % r), "speed:%g" % r, None) for r in (0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0)]),
                ("sub", "Sleep Timer", [("Off", "sleep:0", None), ("In 15 Minutes", "sleep:15", None),
                                        ("In 30 Minutes", "sleep:30", None), ("In 45 Minutes", "sleep:45", None),
                                        ("In 1 Hour", "sleep:60", None), ("In 90 Minutes", "sleep:90", None),
                                        ("At the End of This Song or Episode", "sleep:-1", None)]),
                None,
                ("sub", "Shuffle", [("Shuffle On/Off", "shuffle", "<Control>s"), ("By Songs", "shuffle-by:songs", None),
                                    ("By Albums", "shuffle-by:albums", None)]),
                ("sub", "Repeat", [("Off", "repeat:off", None), ("All", "repeat:all", None), ("One", "repeat:one", None)]),
                None,
                ("Play Next (selection)", "play-next", None),
                ("Add to Up Next", "add-up-next", None),
                ("Clear Up Next", "clear-up-next", None),
                None,
                ("Eject Disc", "eject", "<Control>e")]),
            ("_Store", [
                ("Search the Store", "na:Search the Store", None),
                ("Sign In…", "na:Sign In", None),
                ("Authorize This Computer…", "na:Authorize This Computer", None),
                ("Check for Available Downloads…", "na:Check for Available Downloads", None),
                ("Turn On Match", "na:Match", None)]),
            ("_Advanced", [
                ("Open Stream…", "open-stream", "<Control>u"),
                ("Add Stream to Favourites…", "add-stream", None),
                ("Subscribe to Podcast…", "subscribe", None),
                ("Refresh All Podcasts", "refresh-podcasts", None),
                None,
                ("Import CD", "import-cd", None),
                ("Get Track Names", "get-track-names", None),
                None,
                ("sub", "Create Version", [("Create AAC Version", "convert:AAC", None), ("Create MP3 Version", "convert:MP3", None),
                                           ("Create FLAC Version", "convert:FLAC", None),
                                           ("Create Apple Lossless Version", "convert:Apple Lossless", None)]),
                ("Get Album Artwork", "get-artwork", None),
                None,
                ("Organize Music Folder…", "organize", None),
                ("Undo Organize Music Folder", "undo-organize", None)]),
            ("_Window", [
                ("Minimize", "minimize", "<Control>m"),
                ("Zoom", "zoom", None),
                None,
                ("Equalizer", "equalizer", "<Alt><Control>e"),
                ("Sound Output…", "outputs", None),
                (APP_NAME, "front", "<Alt><Control>1")]),
            ("_Help", [
                ("Keyboard Shortcuts", "shortcuts", "F1"),
                ("About Folio Chord", "about", None)]),
        ]
        self.menu_spec = M
        for label, items in M:
            top = Gtk.MenuItem.new_with_mnemonic(label)
            top.set_submenu(self._menu(items))
            mb.append(top)
        return mb

    def _menu(self, items):
        m = Gtk.Menu()
        m.get_style_context().add_class("chord-menu")
        m.set_accel_group(self.accel)
        for it in items:
            if it is None:
                m.append(Gtk.SeparatorMenuItem())
                continue
            if it[0] == "sub":
                mi = Gtk.MenuItem(label=it[1])
                mi.set_submenu(self._menu(it[2]))
                m.append(mi)
                continue
            label, cmd, accel = it
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", lambda _w, c=cmd: self.run(c))
            if accel:
                key, mods = Gtk.accelerator_parse(accel)
                mi.add_accelerator("activate", self.accel, key, mods, Gtk.AccelFlags.VISIBLE)
            self.commands.append((label, cmd))
            m.append(mi)
        return m

    # ================================================================ top bar
    def _topbar(self):
        bar = Gtk.Box(spacing=8)
        bar.get_style_context().add_class("chord-topbar")
        t = Gtk.Box(spacing=4)
        self.b_prev = round_button("prev", "Previous", lambda: self.run("previous"))
        self.b_play = round_button("play", "Play", lambda: self.run("play-pause"), big=True)
        self.b_next = round_button("next", "Next", lambda: self.run("next"))
        for b in (self.b_prev, self.b_play, self.b_next):
            t.pack_start(b, False, False, 0)
        bar.pack_start(t, False, False, 0)
        v = Gtk.Box(spacing=2)
        v.pack_start(icon("volume-low"), False, False, 0)
        self.volume = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.02)
        self.volume.set_draw_value(False)
        self.volume.set_size_request(100, -1)
        self.volume.set_value(self.settings["volume"])
        self.volume.connect("value-changed", lambda s: None if getattr(self, "_vol_quiet", False) else self.app.playback.set_volume(s.get_value()))
        self.volume.set_tooltip_text("Volume")
        v.pack_start(self.volume, False, False, 0)
        v.pack_start(icon("volume-high"), False, False, 0)
        v.set_valign(Gtk.Align.CENTER)
        bar.pack_start(v, False, False, 6)
        self.lcd = Lcd(self)
        bar.set_center_widget(self.lcd)
        right = Gtk.Box(spacing=6)
        self.viewbtns = {}
        vb = Gtk.Box(spacing=0)
        vb.get_style_context().add_class("linked")
        for key, name, tip in (("list", "view-list", "View as list"), ("albums", "view-albums", "View as album list"),
                               ("grid", "view-grid", "View as grid"), ("coverflow", "coverflow", "View in Cover Flow")):
            b = seg_button(name, tip, lambda on, k=key: on and self.run("view:" + k), toggle=True)
            self.viewbtns[key] = b
            vb.pack_start(b, False, False, 0)
        vb.set_valign(Gtk.Align.CENTER)
        right.pack_start(vb, False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.get_style_context().add_class("chord-search")
        self.search.set_placeholder_text("Search Music")
        self.search.set_width_chars(18)
        self.search.set_valign(Gtk.Align.CENTER)
        self.search.connect("search-changed", lambda e: self.apply_search())
        right.pack_start(self.search, False, False, 0)
        bar.pack_end(right, False, False, 0)
        return bar

    # ================================================================ source list
    def _sourcepane(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        #                          icon, name, kind, id, badge, header, editable
        self.src_store = Gtk.TreeStore(str, str, str, int, str, bool, bool)
        v = Gtk.TreeView(model=self.src_store)
        v.get_style_context().add_class("chord-source")
        v.set_headers_visible(False)
        v.set_enable_search(False)
        v.set_show_expanders(True)
        v.set_level_indentation(0)
        col = Gtk.TreeViewColumn()
        ir = Gtk.CellRendererPixbuf()
        col.pack_start(ir, False)
        col.set_cell_data_func(ir, self._src_icon)
        tr = Gtk.CellRendererText()
        tr.set_property("ellipsize", Pango.EllipsizeMode.END)
        tr.connect("edited", self._src_renamed)
        tr.connect("editing-canceled", self._src_edit_ended)
        col.pack_start(tr, True)
        col.set_cell_data_func(tr, self._src_text)
        br = Gtk.CellRendererText()
        col.pack_end(br, False)
        col.set_cell_data_func(br, self._src_badge)
        col.set_expand(True)
        self.src_text = tr
        v.append_column(col)
        v.get_selection().set_select_function(lambda sel, model, path, cur: not model[path][5])
        v.get_selection().connect("changed", self._src_changed)
        v.connect("button-press-event", self._src_press)
        v.connect("key-press-event", self._src_key)
        t = [Gtk.TargetEntry.new("application/x-chord-tracks", Gtk.TargetFlags.SAME_APP, 1),
             Gtk.TargetEntry.new("text/uri-list", Gtk.TargetFlags.OTHER_APP, 2)]
        v.enable_model_drag_dest(t, Gdk.DragAction.COPY)
        v.connect("drag-data-received", self._src_drop)
        v.connect("drag-motion", self._src_drag_motion)
        self.src_view = v
        sw = Gtk.ScrolledWindow()
        sw.get_style_context().add_class("chord-source")
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.add(v)
        box.pack_start(sw, True, True, 0)
        self.art_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.art_box.get_style_context().add_class("chord-art-pane")
        self.art_title = Gtk.Label(label="Now Playing", xalign=0.5)
        self.art_title.set_margin_top(3)
        self.art_img = Gtk.Image()
        self.art_img.set_margin_bottom(6)
        self.art_box.pack_start(self.art_title, False, False, 0)
        self.art_box.pack_start(self.art_img, False, False, 0)
        box.pack_start(self.art_box, False, False, 0)
        return box

    def _src_icon(self, col, cell, model, it, d=None):
        name = model[it][0]
        cell.set_property("icon-name", ("chord-%s-symbolic" % name) if name else None)
        cell.set_property("visible", bool(name))

    def _src_text(self, col, cell, model, it, d=None):
        c = theme.colours(self.dark)
        sel = self.src_view.get_selection().iter_is_selected(it)
        if model[it][5]:
            cell.set_property("markup", "<small><b>%s</b></small>" % GLib.markup_escape_text(model[it][1]))
            cell.set_property("foreground", c["src_head"])
            cell.set_property("editable", False)
        else:
            cell.set_property("text", model[it][1])
            cell.set_property("foreground", c["sel_fg"] if sel else c["src_fg"])
            cell.set_property("editable", model[it][6] and getattr(self, "_editing", False))

    def _src_badge(self, col, cell, model, it, d=None):
        t = model[it][4]
        c = theme.colours(self.dark)
        cell.set_property("visible", bool(t))
        if t:
            cell.set_property("markup", "<small><b> %s </b></small>" % GLib.markup_escape_text(t))
            cell.set_property("foreground", c["badge_fg"])
            cell.set_property("background", c["badge"])

    def fill_sources(self):
        sel_key = self.source
        s = self.src_store
        self._src_quiet = True      # emptying the list moves the selection about: not a choice
        s.clear()
        lib = s.append(None, ["", "LIBRARY", "header", 0, "", True, False])
        s.append(None, ["music", "Music", "music", 0, "", False, False])
        # the videos, each kind in its own section (C12-02)
        s.append(None, ["movies", "Movies", "movies", 0, "", False, False])
        s.append(None, ["tv", "TV Shows", "tv", 0, "", False, False])
        s.append(None, ["musicvideo", "Music Videos", "musicvideos", 0, "", False, False])
        unplayed = sum(p["unplayed"] for p in self.pods.shows())
        s.append(None, ["podcast", "Podcasts", "podcasts", 0, str(unplayed) if unplayed else "", False, False])
        s.append(None, ["radio", "Radio", "radio", 0, "", False, False])
        if self.cd_info is not None:
            s.append(None, ["", "DEVICES", "header", 0, "", True, False])
            s.append(None, ["cd", self.cd_info.get("album") or "Audio CD", "cd", 0, "", False, False])
        self._shared_rows = {}
        if self.shares:
            s.append(None, ["", "SHARED", "header", 0, "", True, False])
            for i, d in enumerate(self.shares):
                it = s.append(None, ["shared", d.get("name") or d.get("host") or "Shared Library",
                                     "shared", i, "", False, False])
                for pl in d.get("playlists") or []:
                    key = len(self._shared_rows) + 1
                    self._shared_rows[key] = (i, pl["id"])
                    s.append(it, [{"smart": "smart"}.get(pl["kind"], "playlist"), pl["name"],
                                  "sharedpl", key, "", False, False])
        s.append(None, ["", "PLAYLISTS", "header", 0, "", True, False])
        pls = self.lib.playlists()
        nodes = {}

        def add(p, parent):
            kind = p["kind"]
            it = s.append(parent, [{"smart": "smart", "folder": "folder"}.get(kind, "playlist"), p["name"], kind, p["id"], "", False, True])
            nodes[p["id"]] = it
            for c in pls:
                if c["parent"] == p["id"]:
                    add(c, it)
        for p in pls:
            if p["parent"] is None or p["parent"] not in {x["id"] for x in pls}:
                add(p, None)
        self.src_view.expand_all()
        del lib
        self._src_quiet = False
        self._select_src_row(*sel_key, quiet=True)

    def _select_src_row(self, kind, pid=None, quiet=False):
        found = []

        def walk(model, path, it):
            r = model[it]
            if r[2] == kind and (pid is None or r[3] == pid) and not r[5]:
                found.append(path.copy())
                return True
            return False
        self.src_store.foreach(walk)
        if found:
            self._src_quiet = quiet
            self.src_view.get_selection().select_path(found[0])
            self._src_quiet = False
            return True
        return False

    def select_source(self, kind, pid=None):
        if not self._select_src_row(kind, pid):
            self._select_src_row("music")

    def _src_changed(self, sel):
        model, it = sel.get_selected()
        if it is None or getattr(self, "_src_quiet", False):
            return
        r = model[it]
        self.source = (r[2], r[3] if r[2] not in ("music", "podcasts", "radio", "cd") + ("movies", "tv", "musicvideos") else None)
        self.show_source()

    def show_source(self):
        kind, pid = self.source
        self.search.set_text("")
        if kind == "podcasts":
            self.content.set_visible_child_name("podcasts")
            self.search.set_placeholder_text("Search Podcasts")
            self.podview.refresh()
        elif kind == "radio":
            self.content.set_visible_child_name("radio")
            self.search.set_placeholder_text("Search Stations")
            self.radioview.refresh()
        elif kind == "cd":
            self.content.set_visible_child_name("cd")
            self.search.set_placeholder_text("Search")
            self.fill_cd()
        else:
            self.content.set_visible_child_name("songs")
            self.search.set_placeholder_text({"music": "Search Music", "shared": "Search Shared Library",
                                              "sharedpl": "Search Playlist", "movies": "Search Movies",
                                              "tv": "Search TV Shows", "musicvideos": "Search Music Videos"}.get(kind, "Search Playlist"))
            self.section_layout(kind)
            self.load_songs()
        self.update_status()

    def current_playlist(self):
        kind, pid = self.source
        return self.lib.playlist(pid) if kind in ("playlist", "smart", "folder") else None

    # ================================================================ Home Sharing (C4-01)
    def start_sharing(self):
        """Offer this library to the network."""
        from . import sharing
        self.stop_sharing()
        try:
            self.share_server = sharing.Share(self.lib, self.settings.get("share_name") or None,
                                              self.settings.get("share_pass") or "")
            self.share_server.start()
        except OSError as e:
            self.share_server = None
            self.info("Your library couldn't be shared: %s" % e, "Home Sharing")
            return None
        code = self.settings.get("share_pass") or ""
        if 0 < len(code) < sharing.MIN_PASSCODE and not getattr(self, "_short_pass_told", False):
            # set before passcodes had to be longer (C11-01): say so once, keep sharing
            self._short_pass_told = True
            GLib.timeout_add(800, lambda: (self.info(
                "Your Home Sharing passcode is shorter than %d characters, which is easy to guess. "
                "Choose a longer one in File > Library > Share My Library." % sharing.MIN_PASSCODE, "Home Sharing"), False)[1])
        return self.share_server.port

    def stop_sharing(self):
        if self.share_server is not None:
            self.share_server.stop()
            self.share_server = None

    def find_shares(self, timeout=1.2, **kw):
        """Look for shared libraries on the network and put them in the sidebar."""
        from . import sharing
        return self._shares_found(sharing.probe(timeout=timeout, **kw))

    def find_shares_later(self):
        """The same, off the main loop, so the window doesn't wait for the network."""
        from . import net, sharing
        net.in_thread(lambda: sharing.probe(), lambda found: self._shares_found(found))

    def _shares_found(self, found):
        mine = self.share_server.port if self.share_server else None
        name = self.share_server.name if self.share_server else None
        found = [d for d in found if not (mine and d.get("port") == mine and d.get("name") == name)]
        if [(d.get("host"), d.get("port")) for d in found] != [(d.get("host"), d.get("port")) for d in self.shares]:
            was = self.source
            self.shares = found
            self._remotes = {}
            self.fill_sources()
            if was[0] in ("shared", "sharedpl") and not self._select_src_row(*was):
                self.select_source("music")     # the library being looked at stopped sharing
        return found

    def remote_for(self, i):
        """The shared library at this place in the sidebar, opened (asking for its passcode once)."""
        from . import dialogs, sharing
        if i in self._remotes:
            return self._remotes[i]
        if not 0 <= i < len(self.shares):
            return None
        d = self.shares[i]
        key = "%s:%s" % (d.get("host"), d.get("port"))
        known = dict(self.settings.get("share_known") or {})
        r = sharing.Remote(d["host"], d["port"], known.get(key, ""), d.get("name") or "")
        if d.get("needs_pass") and not r.passcode:
            got = dialogs.ask_text(self, "Home Sharing", "Passcode for “%s”:" % r.name)
            if not got:
                return None
            r.passcode = got
        try:
            r.tracks()
        except Exception as e:      # noqa: BLE001
            import urllib.error
            if isinstance(e, urllib.error.HTTPError) and e.code == 403:
                known.pop(key, None)
                self.settings.set("share_known", known)
                self.info("That passcode wasn't right for “%s”." % r.name, "Home Sharing")
            elif isinstance(e, urllib.error.HTTPError) and e.code == 429:
                wait = e.headers.get("Retry-After", "") if e.headers else ""
                self.info("Too many wrong passcodes for “%s”. Try again in %s." % (
                    r.name, ("%s seconds" % wait) if wait.isdigit() else "a few minutes"), "Home Sharing")
            else:
                self.info("“%s” couldn't be opened: %s" % (r.name, e), "Home Sharing")
            return None
        if r.passcode and known.get(key) != r.passcode:
            known[key] = r.passcode
            self.settings.set("share_known", known)
        try:
            d["playlists"] = r.playlists()
        except Exception:           # noqa: BLE001
            d["playlists"] = []
        self._remotes[i] = r
        self.fill_sources()
        return r

    def load_shared(self, kind, key):
        """The songs of a shared library, or of one of its playlists."""
        i, pid = self._shared_rows.get(key, (None, None)) if kind == "sharedpl" else (key, None)
        r = self.remote_for(i) if i is not None else None
        if r is None:
            self.all_rows = []
            self.apply_search()
            return None
        try:
            self.all_rows = r.playlist(pid) if pid is not None else (r.songs or r.tracks())
        except Exception as e:      # noqa: BLE001
            self.info("“%s” couldn't be read: %s" % (r.name, e), "Home Sharing")
            self.all_rows = []
        self.browser.set_rows(self.all_rows)
        self.apply_search()
        return self.all_rows

    def act_shared_refresh(self):
        """File > Library > Look for Shared Libraries."""
        found = self.find_shares()
        self.fill_sources()
        if not found:
            self.info("No shared libraries answered on this network. Another Folio Chord has to be "
                      "running with “Share My Library” turned on.", "Home Sharing")
        return len(found)

    def act_share_settings(self, *_a):  # noqa: C901
        """File > Library > Share My Library…"""
        from . import dialogs
        on, name, code = dialogs.sharing(self, bool(self.settings.get("share")),
                                         self.settings.get("share_name") or "",
                                         self.settings.get("share_pass") or "")
        if on is None:
            return None
        if code and len(code) < sharing_min():
            self.info("A passcode needs at least %d characters, so this one wasn't kept." % sharing_min(), "Home Sharing")
            return None
        self.settings.set("share_name", name)
        self.settings.set("share_pass", code)
        self.settings.set("share", on)
        if on:
            self.start_sharing()
        else:
            self.stop_sharing()
        return on

    def play_from_rows(self, ids, index=0):
        """Play what the list is showing: a shared library streams, this library plays its files."""
        if self.source[0] in ("shared", "sharedpl"):
            by = {r["id"]: r for r in self.rows}
            rows = [by[i] for i in ids if i in by]
            kind, key = self.source
            i = key if kind == "shared" else self._shared_rows.get(key, (None, None))[0]
            r = self._remotes.get(i)
            return self.app.playback.play_shared(rows, index, r.headers() if r else None)
        return self.app.playback.play_songs(ids, index)

    def _src_press(self, v, ev):
        hit = v.get_path_at_pos(int(ev.x), int(ev.y))
        if ev.button == 3:
            if hit and not self.src_store[hit[0]][5]:
                v.get_selection().select_path(hit[0])
            self._src_menu(ev)
            return True
        if ev.type == Gdk.EventType._2BUTTON_PRESS and hit and self.src_store[hit[0]][6]:
            self.rename_playlist(hit[0])
            return True
        return False

    def _src_key(self, v, ev):
        if ev.keyval in (Gdk.KEY_Delete, Gdk.KEY_KP_Delete) and self.current_playlist():
            self.run("delete-playlist")
            return True
        if ev.keyval == Gdk.KEY_F2 and self.current_playlist():
            self.rename_playlist()
            return True
        return False

    def rename_playlist(self, path=None):
        if path is None:
            model, it = self.src_view.get_selection().get_selected()
            if it is None:
                return
            path = model.get_path(it)
        kind, pid = self.src_store[path][2], self.src_store[path][3]
        self._editing = True

        def start():
            # after the sources list has been rebuilt for the new playlist, or the edit is lost (C8-21)
            if self._lib_pending:
                return True
            self.fill_sources()
            found = []
            self.src_store.foreach(lambda m, pth, it: (found.append(pth.copy()), True)[1]
                                   if m[it][2] == kind and m[it][3] == pid else False)
            if not found:
                self._editing = False
                return False
            self._src_quiet = True
            self.src_view.get_selection().select_path(found[0])
            self._src_quiet = False
            self.src_view.grab_focus()
            self.src_view.set_cursor_on_cell(found[0], self.src_view.get_column(0), self.src_text, True)
            return False
        GLib.idle_add(start, priority=GLib.PRIORITY_LOW)

    def _src_renamed(self, cell, path, text):
        self._editing = False
        r = self.src_store[path]
        if text.strip() and r[6]:
            self.lib.rename_playlist(r[3], text.strip())
            r[1] = text.strip()

    def _src_edit_ended(self, *_a):
        self._editing = False

    def _src_menu(self, ev):
        items = [("New Playlist", "new-playlist"), ("New Smart Playlist…", "new-smart"), ("New Playlist Folder", "new-folder")]
        p = self.current_playlist()
        if p:
            items += [None, ("Play", "play-source"), ("Rename", "rename-playlist")]
            if p["kind"] == "smart":
                items.append(("Edit Smart Playlist…", "edit-smart"))
            items += [("Burn Playlist to Disc…", "burn"), ("Export Playlist…", "export-playlist"), None,
                      ("Delete Playlist", "delete-playlist")]
        elif self.source[0] == "cd":
            items += [None, ("Import CD", "import-cd"), ("Get Track Names", "get-track-names"), ("Eject", "eject")]
        self.popup(items, ev)

    def popup(self, items, ev=None):
        m = Gtk.Menu()
        m.get_style_context().add_class("chord-menu")
        for it in items:
            if it is None:
                m.append(Gtk.SeparatorMenuItem())
                continue
            if isinstance(it[1], list):
                mi = Gtk.MenuItem(label=it[0])
                sub = Gtk.Menu()
                sub.get_style_context().add_class("chord-menu")
                for a in it[1]:
                    x = Gtk.MenuItem(label=a[0])
                    x.connect("activate", lambda _w, c=a[1]: self.run(c))
                    sub.append(x)
                mi.set_submenu(sub)
                m.append(mi)
                continue
            mi = Gtk.MenuItem(label=it[0])
            mi.connect("activate", lambda _w, c=it[1]: self.run(c))
            m.append(mi)
        m.show_all()
        m.attach_to_widget(self, None)
        if os.environ.get("FOLIO_TEST_SCRIPT"):
            self.last_popup = [it for it in items if it]
            return m
        m.popup_at_pointer(ev)
        return m

    def _src_drag_motion(self, v, ctx, x, y, t):
        dest = v.get_dest_row_at_pos(x, y)
        if Gdk.Atom.intern("text/uri-list", False) in ctx.list_targets():
            # files from the file manager: onto a playlist, or anywhere for the library
            if dest and self.src_store[dest[0]][2] == "playlist":
                v.set_drag_dest_row(dest[0], Gtk.TreeViewDropPosition.INTO_OR_BEFORE)
            Gdk.drag_status(ctx, Gdk.DragAction.COPY, t)
            return True
        if dest and self.src_store[dest[0]][2] == "playlist":
            v.set_drag_dest_row(dest[0], Gtk.TreeViewDropPosition.INTO_OR_BEFORE)
            Gdk.drag_status(ctx, Gdk.DragAction.COPY, t)
            return True
        if dest and self.src_store[dest[0]][2] == "header" and self.src_store[dest[0]][1] == "PLAYLISTS":
            Gdk.drag_status(ctx, Gdk.DragAction.COPY, t)
            return True
        Gdk.drag_status(ctx, 0, t)
        return True

    def _src_drop(self, v, ctx, x, y, data, info, t):
        dest = v.get_dest_row_at_pos(x, y)
        row = self.src_store[dest[0]] if dest else None
        if info == 2:
            ids = self.add_paths(paths_of(data))
            if ids and row is not None and row[2] == "playlist":
                self.lib.add_to_playlist(row[3], ids)
            ctx.finish(True, False, t)
            return
        ids = [int(i) for i in (data.get_data() or b"").decode().split(",") if i]
        self.drop_on_source(row, ids)
        ctx.finish(True, False, t)

    def _files_dropped(self, w, ctx, x, y, data, info, t):
        ids = self.add_paths(paths_of(data))
        p = self.current_playlist()
        if ids and p is not None and p["kind"] == "playlist":
            self.lib.add_to_playlist(p["id"], ids)
        return ids

    def drop_on_source(self, row, ids):
        """Songs dropped on the source list: onto a playlist adds them; elsewhere makes a new one."""
        if not ids:
            return
        if row is not None and row[2] == "playlist":
            self.lib.add_to_playlist(row[3], ids)
            return row[3]
        first = self.lib.track(ids[0])
        name = (first["album"] if all((self.lib.track(i) or {"album": None})["album"] == first["album"] for i in ids) else None) \
            or (first["artist"] if all((self.lib.track(i) or {"artist": None})["artist"] == first["artist"] for i in ids) else None) \
            or "untitled playlist"
        pid = self.lib.new_playlist(name, tracks=ids)
        self.fill_sources()
        return pid

    # ================================================================ songs page
    def _songs_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.banner = Gtk.Box(spacing=8)
        self.banner.get_style_context().add_class("chord-banner")
        self.banner_label = Gtk.Label(xalign=0)
        self.banner.pack_start(self.banner_label, True, True, 0)
        self.banner_btn = Gtk.Button(label="Add Folder…")
        self.banner_btn.get_style_context().add_class("chord-button")
        self.banner_btn.connect("clicked", lambda b: self.run({"Show All Items": "duplicates:off", "Check Again": "rescan",
                                                               "Add Video Folder…": "add-video-folder"}.get(b.get_label(), "add-folder")))
        self.banner.pack_end(self.banner_btn, False, False, 0)
        self.banner.set_no_show_all(True)
        box.pack_start(self.banner, False, False, 0)
        self.browser = views.ColumnBrowser(self)
        self.browser.connect("changed", lambda *_: self.apply_search())
        self.browser_box = Gtk.Box()
        self.browser_box.pack_start(self.browser, True, True, 0)
        box.pack_start(self.browser_box, False, False, 0)
        self.songview = Gtk.Stack()
        self.songs = views.SongList(self, self.settings["columns"])
        self.songs.connect("play", lambda w, i: self.play_from_list(i))
        self.songs.connect("context", lambda w, ev: self.song_menu(ev))
        self.songs.connect("selection", lambda *_: self._selection_changed())
        self.albumlist = views.AlbumList(self)
        self.albumlist.connect("play", lambda w, rows, i: self.play_from_rows([r["id"] for r in rows], i))
        self.albumlist.connect("context", lambda w, ev: self.song_menu(ev))
        self.grid = views.AlbumGrid(self)
        self.grid.connect("play", lambda w, rows: self.play_from_rows([r["id"] for r in rows], 0))
        self.grid.connect("context", lambda w, ev: self.song_menu(ev))
        self.vgrid = views.VideoGrid(self)
        self.vgrid.connect("play", lambda w, rows: self.play_from_rows([r["id"] for r in rows], 0))
        self.vgrid.connect("open", lambda w, rows: self.open_show(rows))
        self.vgrid.connect("context", lambda w, ev: self.song_menu(ev))
        self.songview.add_named(self.songs, "list")
        self.songview.add_named(self.albumlist, "albums")
        self.songview.add_named(self.grid, "grid")
        self.songview.add_named(self.vgrid, "vgrid")
        # Cover Flow sits above the song list (C3-21)
        self.coverflow = views.CoverFlow(self)
        self.coverflow.connect("chosen", lambda w, rows: self.songs.select_ids([r["id"] for r in rows]))
        self.coverflow.connect("play", lambda w, rows: self.play_from_rows([r["id"] for r in rows], 0))
        self.coverflow.set_no_show_all(True)
        box.pack_start(self.coverflow, False, False, 0)
        # the lyrics beside the songs (C3-19)
        h = Gtk.Paned()
        h.pack1(self.songview, True, False)
        self.lyrics_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.lyrics_box.get_style_context().add_class("chord-lyrics")
        self.lyrics_box.set_size_request(260, -1)
        self.lyrics_title = Gtk.Label(xalign=0)
        self.lyrics_title.set_margin_start(8)
        self.lyrics_title.set_margin_top(6)
        self.lyrics_title.set_ellipsize(Pango.EllipsizeMode.END)
        self.lyrics_view = Gtk.TextView()
        self.lyrics_view.set_editable(False)
        self.lyrics_view.set_cursor_visible(False)
        self.lyrics_view.set_wrap_mode(Gtk.WrapMode.WORD)
        self.lyrics_view.set_left_margin(8)
        self.lyrics_view.set_right_margin(8)
        self.lyrics_view.get_style_context().add_class("chord-notes")
        lsw = Gtk.ScrolledWindow()
        lsw.add(self.lyrics_view)
        self.lyrics_box.pack_start(self.lyrics_title, False, False, 0)
        self.lyrics_box.pack_start(lsw, True, True, 0)
        self.lyrics_box.set_no_show_all(True)
        h.pack2(self.lyrics_box, False, False)
        box.pack_start(h, True, True, 0)
        self.content.add_named(box, "songs")

    def load_songs(self):
        kind, pid = self.source
        if kind in ("shared", "sharedpl"):
            return self.load_shared(kind, pid)
        if kind == "music":
            self.all_rows = self.lib.tracks()
        elif kind in ("movies", "tv", "musicvideos"):
            self.all_rows = self.lib.videos(kind)
        else:
            self.all_rows = self.lib.playlist_tracks(pid)
        self.browser.set_rows(self.all_rows)
        self.apply_search()
        if kind in ("movies", "tv", "musicvideos"):
            return self._video_banner(kind)
        n = len(self.lib.q("select id from tracks where not missing and media='song' limit 1"))
        gone = self.missing_folders() if kind == "music" else []
        if gone:
            # a folder that isn't there (an unplugged drive) isn't an empty library (C11-03)
            folder, count = gone[0]
            more = " (and %d more folders)" % (len(gone) - 1) if len(gone) > 1 else ""
            self.banner_label.set_text("The music folder “%s”%s isn't there, so %d song%s in it %s hidden. If it's on a "
                                       "drive, plug the drive in: the songs come back with their ratings and plays."
                                       % (folder, more, count, "" if count == 1 else "s", "is" if count == 1 else "are"))
            self.banner_btn.set_label("Check Again")
            self.banner.set_no_show_all(False)
            self.banner.show_all()
        elif kind == "music" and not n:
            self.banner_btn.set_label("Add Folder…")
            self.banner_label.set_text("Your library is empty. Add the folder your music is in, or check it again." if not self.scanning
                                       else "Looking through your music folders…")
            self.banner.set_no_show_all(False)
            self.banner.show_all()
        else:
            self.banner.hide()

    def _video_banner(self, kind):
        """An empty video section says where videos come from (C12-02)."""
        if self.all_rows:
            self.banner.hide()
            return
        name = {"movies": "movies", "tv": "TV shows", "musicvideos": "music videos"}[kind]
        if not self.lib.video_folders():
            self.banner_label.set_text("Your %s come from the video folders you add. Add the folder they are in." % name)
        else:
            self.banner_label.set_text("No %s were found in your video folders. A file named like “Show S01E02” is a TV "
                                       "episode; Get Info changes what kind of video something is." % name)
        self.banner_btn.set_label("Add Video Folder…")
        self.banner.set_no_show_all(False)
        self.banner.show_all()

    # ---- the layout of each part of the library (C12-03)
    def section_layout(self, kind):
        """Columns, column browser and views for music or for a video section."""
        section = kind if kind in ("movies", "tv", "musicvideos") else "music"
        if section == getattr(self, "_layout", "music"):
            return
        self._layout = section
        self.browser.set_section(section)
        self.browser_box.show_all()
        self.browser_box.set_visible(self.settings["browser"])
        if section == "music":
            self.songs.set_columns(self.settings["columns"])
        else:
            self.songs.set_columns((self.settings.get("video_columns") or {}).get(section) or views.VIDEO_COLUMNS[section])
        for k in ("albums", "coverflow"):
            self.viewbtns[k].set_sensitive(section == "music")
        self.set_view(self.section_view())

    def section_view(self):
        sec = getattr(self, "_layout", "music")
        if sec == "music":
            return self.settings["view"]
        return (self.settings.get("video_view") or {}).get(sec, "grid")

    def missing_folders(self):
        """[(folder, songs hidden)] for the library's folders that aren't there right now."""
        out = []
        for f in self.lib.folders():
            if os.path.isdir(f):
                continue
            pre = f.rstrip("/") + "/"
            c = self.lib.q("select count(*) from tracks where missing and substr(path, 1, ?) = ?", (len(pre), pre))[0][0]
            if c:
                out.append((f, c))
        return out

    def apply_search(self):
        kind = self.source[0]
        q = self.search.get_text().strip().lower()
        if kind == "podcasts":
            self.podview.search(q)
            return
        if kind == "radio":
            self.radioview.search(q)
            return
        if kind == "cd":
            return
        from .library import fold
        found = self.all_rows
        if q:
            # accents and capitals in any language don't matter: "test" finds "Tëst" (C11-08)
            words = fold(q).split()
            cols = ("title", "artist", "album", "album_artist", "genre", "composer")
            if kind in ("movies", "tv", "musicvideos"):
                cols += ("show", "description")
            found = [r for r in found if all(any(w in fold(r[c] or "") for c in cols) for w in words)]
        if self.browser_box.get_visible():
            # the Genres, Artists and Albums columns show only what the search found (C11-15)
            if getattr(self, "_browser_for", None) != (id(self.all_rows), q):
                self._browser_for = (id(self.all_rows), q)
                self.browser.set_rows(found)
            found = self.browser.filter(found)
        rows = self.duplicate_filter(found)
        self.rows = rows
        p = self.current_playlist()
        self.songs.set_rows(rows, p["id"] if p and p["kind"] == "playlist" and not q else None)
        if self.songview.get_visible_child_name() == "vgrid":
            self.vgrid.set_rows(rows, kind)
        elif self.songview.get_visible_child_name() == "albums":
            self.albumlist.set_rows(rows)
        elif self.songview.get_visible_child_name() == "grid":
            self.grid.set_rows(rows)
        if self.coverflow.get_visible():
            self.coverflow.set_rows(rows)
        if getattr(self, "dup_mode", None):
            self.banner_label.set_text("Showing %sduplicate items: %d songs." % ("exact " if self.dup_mode == "exact" else "", len(rows)))
            self.banner_btn.set_label("Show All Items")
            self.banner.set_no_show_all(False)
            self.banner.show_all()
        elif self.banner_btn.get_label() == "Show All Items":
            self.banner.hide()
            self.banner_btn.set_label("Add Folder…")
        self.update_status()

    def set_view(self, key):
        sec = getattr(self, "_layout", "music")
        if sec != "music":
            # a video section shows a list or posters (C12-03)
            key = "grid" if key == "grid" else "list"
            v = dict(self.settings.get("video_view") or {})
            v[sec] = key
            self.settings["video_view"] = v
            self.coverflow.set_visible(False)
            self.songview.set_visible_child_name("vgrid" if key == "grid" else "list")
            for k, b in self.viewbtns.items():
                b._quiet = True
                b.set_active(k == key)
                b._quiet = False
            if key == "grid":
                self.vgrid.set_rows(self.rows, self.source[0])
            return
        flow = key == "coverflow"
        self.coverflow.set_visible(flow)
        if flow:
            self.coverflow.show()
            self.coverflow.set_rows(self.rows)
            key_list = "list"
        else:
            key_list = key
        self.songview.set_visible_child_name(key_list)
        for k, b in self.viewbtns.items():
            b._quiet = True
            b.set_active(k == key)
            b._quiet = False
        self.settings["view"] = key
        if key == "albums":
            self.albumlist.set_rows(self.rows)
        elif key == "grid":
            self.grid.set_rows(self.rows)

    def selected_rows(self):
        kind = self.source[0]
        if kind in ("podcasts", "radio", "cd"):
            return []
        v = self.songview.get_visible_child_name()
        if v == "albums":
            return self.albumlist.selected_rows()
        if v == "grid":
            return self.grid.selected_rows()
        if v == "vgrid":
            return self.vgrid.selected_rows()
        ids = self.songs.selected_ids()
        by = {r["id"]: r for r in self.rows}
        return [by[i] for i in ids if i in by]

    def selected_ids(self):
        return [r["id"] for r in self.selected_rows()]

    def play_from_list(self, index):
        ids = self.songs.ids_in_order()
        if ids:
            self.play_from_rows(ids, index)

    def song_menu(self, ev):
        if not self.selected_ids():
            return
        pls = [p for p in self.lib.playlists() if p["kind"] == "playlist"]
        items = [("Play", "play-selection"), ("Play Next", "play-next"), ("Add to Up Next", "add-up-next"), None,
                 ("Get Info", "get-info"),
                 ("Rating", [("★★★★★", "rate:100"), ("★★★★", "rate:80"), ("★★★", "rate:60"), ("★★", "rate:40"),
                             ("★", "rate:20"), ("None", "rate:0")]),
                 ("Add to Playlist", [("New Playlist from Selection", "new-playlist-selection")] +
                  [(p["name"], "add-to:%d" % p["id"]) for p in pls]),
                 None, ("Check Selection", "check-selection"), ("Uncheck Selection", "uncheck-selection"),
                 ("Show in Files", "show-in-files"), ("Copy", "copy"), None]
        items.append(("Remove from Playlist", "delete") if (self.current_playlist() or {"kind": ""})["kind"] == "playlist"
                     else ("Delete from Library", "delete"))
        self.popup(items, ev)

    def _selection_changed(self):
        rows = self.selected_rows()
        if self.app.playback.now is None or self.app.playback.engine.state == "stopped":
            self.update_lyrics()
        if self.app.playback.now is None and rows:
            self._show_art(rows[0], "Selected Item")

    # ================================================================ CD page
    def _cd_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        bar = Gtk.Box(spacing=8)
        bar.get_style_context().add_class("chord-sectionbar")
        self.cd_title = Gtk.Label(xalign=0)
        self.cd_title.get_style_context().add_class("chord-heading")
        bar.pack_start(self.cd_title, True, True, 0)
        for label, cmd in (("Get Track Names", "get-track-names"), ("Eject", "eject"), ("Import CD", "import-cd")):
            b = Gtk.Button(label=label)
            b.get_style_context().add_class("chord-button" if cmd != "import-cd" else "chord-default")
            b.connect("clicked", lambda _b, c=cmd: self.run(c))
            bar.pack_end(b, False, False, 0)
        box.pack_start(bar, False, False, 0)
        #                         import?, n, title, time, artist
        self.cd_store = Gtk.ListStore(bool, int, str, str, str)
        v = Gtk.TreeView(model=self.cd_store)
        r = Gtk.CellRendererToggle()
        r.set_activatable(True)
        r.connect("toggled", lambda c, p: self.cd_store[p].__setitem__(0, not self.cd_store[p][0]))
        v.append_column(Gtk.TreeViewColumn("", r, active=0))
        for title, i, w in (("#", 1, 36), ("Name", 2, 300), ("Time", 3, 60), ("Artist", 4, 200)):
            c = Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=i)
            c.set_fixed_width(w)
            c.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            v.append_column(c)
        v.append_column(Gtk.TreeViewColumn(""))
        v.connect("row-activated", lambda v, p, c: self.play_cd_track(p.get_indices()[0] + 1))
        self.cd_view = v
        sw = Gtk.ScrolledWindow()
        sw.add(v)
        box.pack_start(sw, True, True, 0)
        self.content.add_named(box, "cd")

    def fill_cd(self):
        info = self.cd_info or {"tracks": []}
        self.cd_title.set_text("%s%s" % (info.get("album") or "Audio CD", (" — " + info["artist"]) if info.get("artist") else ""))
        self.cd_store.clear()
        for i, secs in enumerate(info.get("lengths", [])):
            t = info["tracks"][i] if i < len(info.get("tracks") or []) else {}
            self.cd_store.append([True, i + 1, t.get("title") or "Track %d" % (i + 1), views.fmt_time(secs),
                                  t.get("artist") or info.get("artist") or ""])

    def _check_cd(self):
        if getattr(self, "_cd_busy", False):
            return True
        drives = cd.drives()
        dev = drives[0] if drives else None
        if dev is None:
            if self.cd_info is not None:
                self.cd_info = None
                self.fill_sources()
            return True
        if self.cd_info is not None and self.cd_device == dev:
            return True
        self._cd_busy = True
        from . import net

        def read():
            return cd.read_disc(dev)

        def got(d):
            self._cd_busy = False
            if d is None:
                if self.cd_info is not None:
                    self.cd_info = None
                    self.fill_sources()
                return
            self.cd_device = dev
            n = len(d["tracks"])
            text = d.get("cdtext") or {}
            self.cd_info = {"album": text.get("album") or "Audio CD", "artist": text.get("artist") or "", "year": 0,
                            "genre": "", "tracks": [{} for _ in range(n)], "lengths": d["tracks"], "discid": d.get("discid", ""),
                            "disc_no": 1, "disc_count": 1}
            self.fill_sources()
            if self.settings["cd_lookup"] and d.get("discid"):
                self.run("get-track-names")
            else:
                self._cd_inserted()
        net.in_thread(read, got, lambda e: setattr(self, "_cd_busy", False))
        return True

    def _cd_inserted(self):
        """What Options says to do when a CD goes in (C3-12): show it, ask, or import it."""
        key = (self.cd_info or {}).get("discid") or id(self.cd_info)
        if getattr(self, "_cd_acted", None) == key:
            return
        self._cd_acted = key
        how = self.settings.get("cd_after_import") or "nothing"
        if how == "nothing":
            return
        self.select_source("cd")
        if how == "ask":
            from . import dialogs
            if dialogs.confirm(self, "Import “%s” into your library?" % (self.cd_info.get("album") or "this CD"),
                               "As %s; change this in Options." % self.settings["import_format"], "Import"):
                self.run("import-cd")
        elif how in ("import", "import-eject"):
            self.run("import-cd")

    def play_cd_track(self, n):
        if self.cd_device and self.cd_device.startswith("fake:"):
            import glob
            f = sorted(glob.glob(os.path.join(self.cd_device[5:], "*.wav")))[n - 1]
            uri = "file://" + f
        else:
            uri = "cdda://%d#%s" % (n, self.cd_device)
        info = self.cd_info or {}
        t = info["tracks"][n - 1] if n <= len(info.get("tracks") or []) else {}
        self.app.playback.queue.start([], 0)
        self.app.playback._start({"kind": "cd", "id": n, "uri": uri, "title": t.get("title") or "Track %d" % n,
                                  "artist": t.get("artist") or info.get("artist", ""), "album": info.get("album", ""),
                                  "duration": info["lengths"][n - 1] if info.get("lengths") else 0, "rg": None})

    # ================================================================ bottom bar
    def _bottombar(self):
        bar = Gtk.Box(spacing=6)
        bar.get_style_context().add_class("chord-bottombar")
        add = seg_button("add", "New playlist (hold for more)", lambda: self.run("new-playlist"))
        add.connect("button-press-event", lambda w, ev: ev.button == 3 and (self.popup(
            [("New Playlist", "new-playlist"), ("New Smart Playlist…", "new-smart"), ("New Playlist Folder", "new-folder")], ev), True)[1])
        bar.pack_start(add, False, False, 0)
        self.b_shuffle = seg_button("shuffle", "Shuffle", lambda on: self.run("shuffle-set:%d" % on), toggle=True)
        self.b_repeat = seg_button("repeat", "Repeat: off", lambda: self.run("repeat-cycle"))
        self.b_art = seg_button("info", "Show or hide artwork", lambda on: self.run("artwork-set:%d" % on), toggle=True)
        for b in (self.b_shuffle, self.b_repeat, self.b_art):
            bar.pack_start(b, False, False, 0)
        self.status = Gtk.Label()
        bar.set_center_widget(self.status)
        right = Gtk.Box(spacing=4)
        right.pack_start(seg_button("up-next", "Up Next", lambda: self.run("up-next")), False, False, 0)
        self.b_output = seg_button("speaker", "Sound output", lambda: self.run("outputs"))
        right.pack_start(self.b_output, False, False, 0)
        right.pack_start(seg_button("equalizer", "Equalizer", lambda: self.run("equalizer")), False, False, 0)
        right.pack_start(seg_button("visualizer", "Visualizer", lambda: self.run("visualizer")), False, False, 0)
        right.pack_start(seg_button("mini", "Mini Player", lambda: self.run("mini-player")), False, False, 0)
        self.b_upnext = right.get_children()[0]
        self.sleep_label = Gtk.Label()
        self.sleep_label.get_style_context().add_class("chord-dim")
        bar.pack_end(self.sleep_label, False, False, 4)
        bar.pack_end(right, False, False, 0)
        return bar

    def update_status(self):
        kind = self.source[0]
        if kind == "podcasts":
            self.status.set_text(self.podview.status_text())
        elif kind == "radio":
            self.status.set_text(self.radioview.status_text())
        elif kind == "cd":
            n = len((self.cd_info or {}).get("lengths") or [])
            self.status.set_text("%d songs, %s" % (n, views.fmt_time(sum((self.cd_info or {}).get("lengths") or []))))
        else:
            self.status.set_text(self.lib.stats(self.rows))

    def _sync_modes(self):
        q = self.app.playback.queue
        self.b_shuffle._quiet = True
        self.b_shuffle.set_active(q.shuffle)
        self.b_shuffle._quiet = False
        self.b_repeat.set_image(icon("repeat-one" if q.repeat == "one" else "repeat"))
        sc = self.b_repeat.get_style_context()
        (sc.add_class if q.repeat != "off" else sc.remove_class)("on")
        self.b_repeat.set_tooltip_text("Repeat: %s" % {"off": "off", "all": "all", "one": "one"}[q.repeat])
        self.b_shuffle.set_tooltip_text("Shuffle: %s (by %s)" % ("on" if q.shuffle else "off", q.shuffle_by))
        self.b_art._quiet = True
        self.b_art.set_active(self.settings["artwork"])
        self.b_art._quiet = False

    # ================================================================ events
    def _playback(self, ev, val):
        pb = self.app.playback
        if ev == "state":
            playing = pb.engine.state == "playing"
            self.b_play.set_image(icon("pause" if playing and not (pb.now or {}).get("kind") == "station" else
                                       "stop" if playing else "play", Gtk.IconSize.LARGE_TOOLBAR))
            self.b_play.set_tooltip_text("Pause" if playing else "Play")
            self.lcd.update()
        elif ev == "track":
            self.lcd.update()
            if val and val.get("video"):
                self.v_title.set_text(val.get("title") or "")
            if val and val.get("kind") == "song":
                self.songs.mark_playing(val["id"])
                r = self.lib.track(val["id"])
                if r:
                    self._show_art(r, "Now Playing")
            elif val and val.get("artwork"):
                art.for_url(val["artwork"], 180, lambda pb_: self.art_img.set_from_pixbuf(pb_ or art.placeholder(180, self.dark)))
                self.art_title.set_text("Now Playing")
            else:
                self.art_img.set_from_pixbuf(art.placeholder(180, self.dark))
            if self.mini:
                self.mini.update()
            self.update_lyrics()
        elif ev == "sleep":
            self.sleep_label.set_text("" if not val else "Sleep: end of this one" if val == -1 else "Sleep in %d min" % val)
        elif ev == "speed":
            self.lcd.update()
        elif ev == "tags":
            self.lcd.update()
            if self.mini:
                self.mini.update()
        elif ev == "volume":
            self._vol_quiet = True
            self.volume.set_value(val)
            self._vol_quiet = False
        elif ev == "modes":
            self._sync_modes()
        elif ev == "video":
            self.show_video(val)
        elif ev in ("error", "busy", "note"):
            self.lcd.set_busy(val)
            if getattr(self, "_busy_timer", None):
                GLib.source_remove(self._busy_timer)

            def clear():
                self._busy_timer = None
                self.lcd.set_busy(None)
                return False
            self._busy_timer = GLib.timeout_add_seconds(5, clear)
        elif ev == "play-selection":
            self.run("play-selection")
        elif ev == "spectrum" and self.vis:
            self.vis.feed(val)

    def _show_art(self, row, title):
        self.art_title.set_text(title)
        if (row["media"] if "media" in row.keys() else "song") != "song":
            from . import video
            pix = video.poster(row["path"], 180)        # its cover, or a frame from it (C12)
        else:
            pix = art.for_song(row["path"], 180)
        self.art_img.set_from_pixbuf(pix or art.placeholder(180, self.dark))

    def _lib_changed(self, what, ids=None):
        """Library changes, gathered and handled together once the main loop is free. A rating or a
        play redraws only its own rows; anything else reloads the list, keeping its place (C8-10, C8-11)."""
        p = self._lib_pending
        if not p:
            p = self._lib_pending = {"what": set(), "ids": set(), "full": False}
            GLib.idle_add(self._lib_flush)
        p["what"].add(what)
        if what in ("tracks", "plays"):
            if ids is None:
                p["full"] = True
            else:
                p["ids"].update(ids)
        elif what in ("playlist-items", "playlists"):
            p["full"] = True

    def _lib_flush(self):
        p, self._lib_pending = self._lib_pending, None
        if not p:
            return False
        what = p["what"]
        if what & {"playlists", "podcasts"} and not getattr(self, "_editing", False):
            self.fill_sources()
        kind = self.source[0]
        if kind in ("music", "playlist", "smart", "folder") and what & {"tracks", "playlist-items", "playlists", "plays"}:
            if p["full"] or kind in ("smart", "folder"):
                self.reload_songs()
            else:
                for tid in p["ids"]:
                    self.songs.refresh_row(tid)
                self.update_status()
        return False

    def reload_songs(self):
        """load_songs, keeping the selection and the scroll position."""
        sel = self.songs.selected_ids()
        adj = self.songs.get_vadjustment()
        top = adj.get_value()
        self.load_songs()
        self.songs.select_ids(sel, scroll=False)

        def back():
            adj.set_value(min(top, max(0, adj.get_upper() - adj.get_page_size())))
            return False
        back()
        GLib.idle_add(back)

    def _key(self, w, ev):
        focus = self.get_focus()
        typing = isinstance(focus, (Gtk.Entry, Gtk.TextView)) or getattr(self, "_editing", False)
        if self.content.get_visible_child_name() == "video" and not typing and \
                ev.keyval in (Gdk.KEY_f, Gdk.KEY_F, Gdk.KEY_F11, Gdk.KEY_Escape) and not ev.state & Gdk.ModifierType.CONTROL_MASK:
            if ev.keyval == Gdk.KEY_Escape:
                self.hide_video()
            else:
                self.run("fullscreen")
            return True
        if ev.keyval == Gdk.KEY_space and not typing:
            self.run("play-pause")
            return True
        if ev.keyval in (Gdk.KEY_AudioPlay, Gdk.KEY_AudioPause):
            self.run("play-pause")
            return True
        if ev.keyval == Gdk.KEY_AudioNext:
            self.run("next")
            return True
        if ev.keyval == Gdk.KEY_AudioPrev:
            self.run("previous")
            return True
        if ev.keyval == Gdk.KEY_f and ev.state & Gdk.ModifierType.CONTROL_MASK:
            self.search.grab_focus()
            return True
        if ev.keyval == Gdk.KEY_Escape and self.is_fullscreen():
            self.unfullscreen()
            return True
        return False

    def is_fullscreen(self):
        gw = self.get_window()
        return bool(gw and gw.get_state() & Gdk.WindowState.FULLSCREEN)

    # ================================================================ scanning and adding
    def rescan(self):
        if self.scanning:
            return
        self.scanning = True
        self.lcd.set_busy("Checking your music folders…")
        from . import net

        def work():
            return self.lib.scan(progress=lambda n: GLib.idle_add(lambda: (self.lcd.set_busy("Checking your music folders… %d songs" % n), False)[1]))

        def done(res):
            self.scanning = False
            self.lcd.set_busy(None)
            self.reload_songs() if self.source[0] in ("music", "movies", "tv", "musicvideos") else None
            self.report_bad_names()

        def fail(e):
            self.scanning = False
            self.lcd.set_busy(None)
            self.info("Checking your music folders stopped: %s" % e)
        net.in_thread(work, done, fail)

    def report_bad_names(self):
        """Files whose names aren't valid text (an old Windows or Mac drive) are offered a fix: the
        names read the way that computer wrote them, renamed on disk, and the songs come in (C8-02)."""
        self.report_unreadable()
        bad = list(self.lib.bad_names)
        if not bad:
            return None
        self.lib.bad_names = []
        from . import dialogs, library
        one = len(bad) == 1
        shown = "\n".join("%s  →  %s" % (os.fsencode(b).decode("utf-8", "replace"), library.readable_name(b))
                          for b in bad[:12]) + ("\n…" if len(bad) > 12 else "")
        fix = dialogs.choose(
            self, "%d file%s couldn't be added: %s name%s characters that aren't valid text."
            % (len(bad), "" if one else "s", "its" if one else "their", " has" if one else "s have"),
            "They were probably named on an older computer. Folio Chord can rename %s on disk as that "
            "computer wrote %s, and add %s:\n\n%s" % ("it" if one else "them", "it" if one else "them",
                                                     "it" if one else "them", shown),
            [("Leave Them", False), ("Fix the Names", True)])
        if not fix:
            return bad
        added, failed = 0, []
        for b in bad:
            try:
                new = library.fix_name(b)
            except OSError as e:
                failed.append("%s (%s)" % (os.fsencode(b).decode("utf-8", "replace"), e.strerror or e))
                continue
            if self.lib.add_file(new):
                added += 1
        self.lib.changed()
        if failed:
            self.info("%d song%s renamed and added. These couldn't be renamed:\n\n%s"
                      % (added, "" if added == 1 else "s", "\n".join(failed[:12])))
        return bad

    def report_unreadable(self):
        """Song files a scan couldn't read are named, not left out silently (C11-11)."""
        told = self.__dict__.setdefault("_told_unreadable", set())
        bad = [b for b in (getattr(self.lib, "unreadable", []) or []) if b not in told]
        self.lib.unreadable = []
        if not bad:
            return None
        told.update(bad)        # each file is named once a session, not at every check
        one = len(bad) == 1
        self.info("%d file%s couldn't be read as %s and %s left out. %s damaged, or not the "
                  "kind of file %s name says:\n\n%s%s"
                  % (len(bad), "" if one else "s", "a song" if one else "songs", "was" if one else "were",
                     "It may be" if one else "They may be", "its" if one else "their",
                     "\n".join(os.fsencode(b).decode("utf-8", "replace") for b in bad[:12]),
                     "\n…" if len(bad) > 12 else ""))
        return bad

    def add_paths(self, paths, play=False, background=False):
        """Add files and folders to the library; a playlist file (.m3u, .m3u8, .pls) comes in as a
        playlist (C8-26). background: folders are looked through off the main loop, so the
        window keeps answering (C8-10); the ids of the files are returned either way."""
        from .library import walk_audio
        ids = []
        folders_to_scan = []
        from . import video
        for p in paths:
            if os.path.isdir(p) and self.source[0] in ("movies", "tv", "musicvideos"):
                # a folder dropped on a video section is a video folder (C12-02)
                self.add_video_folder(p)
                continue
            if os.path.isfile(p) and video.is_video(p) and not p.lower().endswith((".m4a", ".m4b")):
                tid = self.lib.add_file(p, as_video=True)       # a video added by hand comes in
                if tid:
                    ids.append(tid)
                continue
            if os.path.isdir(p):
                self.lib.add_folder(p)
                folders = self.settings["music_folders"] or []
                if p not in folders:
                    self.settings.set("music_folders", folders + [p])
                folders_to_scan.append(p)
            elif p.lower().endswith((".m3u", ".m3u8", ".pls")):
                pid = self.lib.import_m3u(p)
                self.fill_sources()
                self.select_source("playlist", pid)
                ids += [r["id"] for r in self.lib.playlist_tracks(pid)]
                self.report_import_missing(p)
            else:
                if self.settings.get("copy_to_media") and tags_is_audio(p) and not self._inside_roots(p):
                    from . import organize, tags
                    try:
                        p = organize.copy_in(p, self.app.media_folder(), tags.read(p))
                    except Exception:       # noqa: BLE001
                        pass
                tid = self.lib.add_file(p)
                if tid:
                    ids.append(tid)

        def scan_folders():
            got = []
            self.lib.new_ids = set()
            for top in folders_to_scan:
                for f in walk_audio(top):
                    try:
                        tid = self.lib.add_file(f, commit=False)
                    except Exception:       # noqa: BLE001
                        tid = None
                    if tid:
                        got.append(tid)
            with self.lib.lock:
                self.lib.db.commit()
            self.lib.follow_moves(self.lib.new_ids)
            return got
        if folders_to_scan and background:
            self.lcd.set_busy("Adding your music…")
            from . import net

            def done(got):
                self.lcd.set_busy(None)
                self.lib.changed()
                self.report_bad_names()
                if play and got:
                    self.app.playback.play_songs(got, 0)
            net.in_thread(scan_folders, done, lambda e: (self.lcd.set_busy(None), self.info("Adding the folder stopped: %s" % e)))
        elif folders_to_scan:
            ids += scan_folders()
            self.report_bad_names()
        self.lib.changed()
        if play and ids:
            self.app.playback.play_songs(ids, 0)
        return ids

    def report_import_missing(self, path):
        miss = list(getattr(self.lib, "import_missing", []) or [])
        if miss:
            self.info("%d of the entries in “%s” couldn't be found in your library or on this computer:\n\n%s%s"
                      % (len(miss), os.path.basename(path), "\n".join(miss[:12]), "\n…" if len(miss) > 12 else ""))
        return miss

    def _inside_roots(self, p):
        p = os.path.abspath(p)
        return any(p.startswith(os.path.abspath(r).rstrip("/") + "/") for r in self.music_roots())

    def _podcast_timer(self):
        self.podview.refresh_due()
        return True

    # ================================================================ commands
    # these change this library or the files in it, so they are not offered for someone else's
    NOT_SHARED = {
        "add_file", "add_folder", "add_to", "add_up_next", "artwork_set", "burn", "check_selection",
        "convert", "delete", "delete_playlist", "duplicates", "edit_smart", "export_playlist",
        "get_artwork", "get_info", "get_track_names", "import_cd", "import_itunes", "import_opml",
        "import_playlist", "new_folder", "new_playlist", "new_playlist_selection", "new_smart",
        "organize", "play_next", "rate", "remove_duplicates", "rename_playlist", "rescan",
        "show_in_files", "subscribe", "uncheck_selection", "undo_organize", "up_next",
    }

    def run(self, cmd, *args):
        name, _, arg = cmd.partition(":")
        fn = getattr(self, "act_" + name.replace("-", "_"), None)
        if self.source[0] in ("shared", "sharedpl") and name.replace("-", "_") in self.NOT_SHARED:
            self.info("A shared library can be listened to, but not changed.", "Home Sharing")
            return None
        if fn is None:
            self.missing_log.append(cmd)
            self.info(NOT_HERE % (arg or cmd))
            return None
        try:
            return fn(arg) if arg else fn(*args)
        except Exception as e:      # noqa: BLE001
            import traceback
            traceback.print_exc()
            self.info("Something went wrong: %s" % e)
            return None

    def act_na(self, what):
        self.missing_log.append("na:" + what)
        self.info(NOT_HERE % what)

    def info(self, text, title=None):
        from . import dialogs
        return dialogs.message(self, text, title)

    # ---- File
    def act_new_playlist(self, tracks=()):
        pid = self.lib.new_playlist("untitled playlist", tracks=list(tracks))
        self.fill_sources()
        self.select_source("playlist", pid)
        self.rename_playlist()
        return pid

    def act_new_playlist_selection(self):
        ids = self.selected_ids()
        if not ids:
            self.info("Select some songs first.")
            return None
        pid = self.drop_on_source(None, ids)
        self.select_source("playlist", pid)
        return pid

    def act_new_smart(self):
        from . import dialogs
        spec = dialogs.smart_playlist(self, None)
        if spec is None:
            return None
        pid = self.lib.new_playlist(spec.pop("name", "untitled playlist"), kind="smart", rules=spec)
        self.fill_sources()
        self.select_source("smart", pid)
        return pid

    def act_edit_smart(self):
        import json
        from . import dialogs
        p = self.current_playlist()
        if not p or p["kind"] != "smart":
            self.info("Select a Smart Playlist first.")
            return None
        spec = dialogs.smart_playlist(self, dict(json.loads(p["rules"] or "{}"), name=p["name"]))
        if spec is None:
            return None
        name = spec.pop("name", p["name"])
        self.lib.set_rules(p["id"], spec)
        if name != p["name"]:
            self.lib.rename_playlist(p["id"], name)
        self.load_songs()
        return p["id"]

    def act_new_folder(self):
        pid = self.lib.new_playlist("untitled folder", kind="folder")
        self.fill_sources()
        self.select_source("folder", pid)
        self.rename_playlist()
        return pid

    def act_rename_playlist(self):
        self.rename_playlist()

    def act_delete_playlist(self):
        from . import dialogs
        p = self.current_playlist()
        if not p:
            return
        if dialogs.confirm(self, "Delete the playlist “%s”?" % p["name"],
                           "The songs stay in your library." if p["kind"] != "folder" else "The playlists in it stay.", "Delete"):
            self.lib.delete_playlist(p["id"])
            self.source = ("music", None)
            self.fill_sources()
            self.select_source("music")

    def act_play_source(self):
        self.load_songs()
        if self.rows:
            self.play_from_rows([r["id"] for r in self.rows], 0)

    def act_add_file(self):
        from . import dialogs
        files = dialogs.choose_files(self, "Add to Library", audio=True, video=True)
        if files:
            return self.add_paths(files, background=True)

    def act_add_folder(self):
        from . import dialogs
        d = dialogs.choose_folder(self, "Add Folder to Library")
        if d:
            return self.add_paths([d], background=True)

    def act_rescan(self):
        self.rescan()

    def act_import_playlist(self):
        from . import dialogs
        f = dialogs.choose_files(self, "Import Playlist", patterns=[("Playlists", ["*.m3u", "*.m3u8", "*.pls"])], multiple=False)
        if f:
            pid = self.lib.import_m3u(f[0])
            self.fill_sources()
            self.select_source("playlist", pid)
            self.report_import_missing(f[0])
            return pid

    def act_export_playlist(self):
        from . import dialogs
        p = self.current_playlist()
        rows = self.lib.playlist_tracks(p["id"]) if p else self.rows
        name = (p["name"] if p else "Library") + ".m3u"
        f = dialogs.save_file(self, "Export Playlist", name)
        if f:
            left = self.lib.export_m3u(rows, f)
            if left:
                one = len(left) == 1
                self.info("%d song%s left out of the playlist: %s name%s a line break, which a "
                          "playlist file can't hold. Renaming %s in Files lets %s in.\n\n%s"
                          % (len(left), " was" if one else "s were", "its" if one else "their",
                             " has" if one else "s have", "it" if one else "them", "it" if one else "them",
                             "\n".join(" ".join(x.split()) for x in left[:12])))
            return f

    def act_subscribe(self):
        from . import dialogs
        url = dialogs.ask_text(self, "Subscribe to Podcast", "Podcast address (the feed's URL):", "")
        if url:
            self.podview.subscribe(url.strip())

    def act_import_opml(self):
        from . import dialogs
        f = dialogs.choose_files(self, "Import Podcasts", patterns=[("OPML", ["*.opml", "*.xml"])], multiple=False)
        if f:
            from .podcasts import Podcasts
            for _title, url in Podcasts.read_opml(f[0]):
                self.podview.subscribe(url, quiet=True)

    def act_export_opml(self):
        from . import dialogs
        f = dialogs.save_file(self, "Export Podcasts", "Podcasts.opml")
        if f:
            self.pods.export_opml(f)
            return f

    def act_show_in_files(self):
        rows = self.selected_rows()
        if not rows and self.app.playback.now and self.app.playback.now.get("path"):
            rows = [self.lib.track(self.app.playback.now["id"])]
        if not rows:
            return None
        uri = GLib.filename_to_uri(rows[0]["path"], None)
        from . import folio_os
        if folio_os.WINDOWS:
            folio_os.show_in_folder(rows[0]["path"])
            return uri
        try:
            from gi.repository import Gio
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            bus.call_sync("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1",
                          "ShowItems", GLib.Variant("(ass)", ([uri], "")), None, Gio.DBusCallFlags.NONE, 2000, None)
        except Exception:       # noqa: BLE001
            if not os.environ.get("FOLIO_TEST_SCRIPT"):
                Gtk.show_uri_on_window(self, GLib.filename_to_uri(os.path.dirname(rows[0]["path"]), None), Gdk.CURRENT_TIME)
        return uri

    def act_burn(self):
        from . import dialogs
        p = self.current_playlist()
        if not p:
            self.info("Choose the playlist to burn in the source list first.")
            return None
        rows = self.lib.playlist_tracks(p["id"])
        return dialogs.burn(self, p["name"], rows)

    def act_close(self):
        self.close()

    def act_quit(self):
        self.app.quit()

    # ---- Edit
    def act_copy(self):
        rows = self.selected_rows()
        text = "\n".join("%s\t%s\t%s\t%s" % (r["title"], views.fmt_time(r["duration"]), r["artist"] or "", r["album"] or "") for r in rows)
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text, -1)
        return text

    def act_delete(self):
        from . import dialogs
        p = self.current_playlist()
        if self.source[0] == "podcasts":
            return self.podview.delete_selected()
        if self.source[0] == "radio":
            return self.radioview.remove_selected()
        ids = self.selected_ids()
        if not ids:
            return None
        if p and p["kind"] == "playlist":
            self.lib.remove_from_playlist(p["id"], self.songs.selected_positions())
            return ids
        if p and p["kind"] != "playlist":
            self.info("Songs can't be removed from a Smart Playlist; change its rules instead.")
            return None
        r = dialogs.choose(self, "Remove %s from your library?" % ("the selected song" if len(ids) == 1 else "%d songs" % len(ids)),
                           "Keep the files, or move them to the Trash as well.", [("Cancel", 0), ("Keep Files", 1), ("Move to Trash", 2)])
        if r in (1, 2):
            if r == 2:
                from gi.repository import Gio
                for i in ids:
                    t = self.lib.track(i)
                    try:
                        Gio.File.new_for_path(t["path"]).trash(None)
                    except GLib.Error:
                        pass
            self.lib.remove(ids)
            return ids
        return None

    def act_select_all(self):
        if isinstance(self.get_focus(), Gtk.Entry):
            self.get_focus().select_region(0, -1)
            return
        self.songs.view.get_selection().select_all()

    def act_select_none(self):
        self.songs.view.get_selection().unselect_all()

    def act_get_info(self):
        from . import dialogs
        if self.source[0] == "podcasts":
            return self.podview.info_selected()
        rows = self.selected_rows()
        if not rows:
            return None
        return dialogs.get_info(self, [r["id"] for r in rows])

    def act_rate(self, v):
        ids = self.selected_ids()
        if ids:
            self.lib.rate(ids, int(v))
        return ids

    def act_check_selection(self):
        self.lib.update(self.selected_ids(), checked=1)

    def act_uncheck_selection(self):
        self.lib.update(self.selected_ids(), checked=0)

    def act_view_options(self):
        from . import dialogs
        sec = getattr(self, "_layout", "music")
        now = self.settings["columns"] if sec == "music" else \
            (self.settings.get("video_columns") or {}).get(sec) or views.VIDEO_COLUMNS[sec]
        cols = dialogs.view_options(self, now)
        if cols is not None:
            if sec == "music":
                self.settings.set("columns", cols)
            else:
                vc = dict(self.settings.get("video_columns") or {})
                vc[sec] = cols
                self.settings.set("video_columns", vc)
            self.songs.set_columns(cols)
            self.apply_search()
        return cols

    def act_options(self):
        from . import dialogs
        return dialogs.options(self)

    def act_add_to(self, pid):
        ids = self.selected_ids()
        if ids:
            self.lib.add_to_playlist(int(pid), ids)
        return ids

    # ---- View
    def act_view(self, key):
        self.set_view(key)

    def act_toggle_browser(self):
        on = not self.browser_box.get_visible()
        self.browser_box.set_visible(on)
        self.settings.set("browser", on)
        self.apply_search()

    def act_toggle_artwork(self):
        self.act_artwork_set("0" if self.art_box.get_visible() else "1")

    def act_artwork_set(self, on):
        on = on == "1"
        self.art_box.set_visible(on)
        self.settings.set("artwork", on)
        self._sync_modes()

    def act_up_next(self):
        from . import extras
        return extras.up_next(self, self.b_upnext)

    def act_visualizer(self):
        from . import extras
        if self.vis is None:
            self.vis = extras.Visualizer(self)
        self.vis.show_all()
        self.vis.present()
        return self.vis

    def act_mini_player(self):
        from . import extras
        if self.mini is None:
            self.mini = extras.MiniPlayer(self)
        self.mini.show_all()
        self.mini.present()
        self.hide()
        return self.mini

    def act_fullscreen(self):
        if self.video_showing():
            return self.video_full(not self.video_fs)      # a video fills the screen (C12-04)
        if self.is_fullscreen():
            self.unfullscreen()
        else:
            self.fullscreen()

    # ================================================================ video (C12-04)
    def _video_page(self):
        """The picture of a video playing, in the main pane, with its own small controls: they show
        while the mouse moves, and stay away in full screen until it does."""
        self.video_fs = False
        self.video_fs_win = None
        self.video_win = None           # Chordamp's video window
        self.video_prev = "songs"
        self.video_widget = None
        self.video_slot = Gtk.Box()
        self.video_holder = Gtk.Overlay()
        self.video_bg = Gtk.EventBox()
        self.video_bg.get_style_context().add_class("chord-video")
        self.video_bg.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK)
        self.video_bg.connect("button-press-event", self._video_press)
        self.video_bg.connect("motion-notify-event", lambda *_: self._video_controls_show())
        self.video_frame = Gtk.Box()
        self.video_bg.add(self.video_frame)
        self.video_holder.add(self.video_bg)
        bar = Gtk.Box(spacing=6)
        bar.get_style_context().add_class("chord-video-bar")
        bar.set_valign(Gtk.Align.END)
        bar.set_margin_start(12)
        bar.set_margin_end(12)
        bar.set_margin_bottom(12)
        self.v_play = round_button("pause", "Pause", lambda: self.run("play-pause"))
        bar.pack_start(self.v_play, False, False, 0)
        self.v_title = Gtk.Label(xalign=0)
        self.v_title.set_ellipsize(Pango.EllipsizeMode.END)
        self.v_title.set_width_chars(16)
        bar.pack_start(self.v_title, False, False, 4)
        self.v_time = Gtk.Label(label="0:00")
        bar.pack_start(self.v_time, False, False, 0)
        self.v_seek = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 1)
        self.v_seek.set_draw_value(False)
        self.v_seek.connect("change-value", lambda w, sc, v: (self.app.playback.engine.seek(max(0.0, v)), False)[1])
        bar.pack_start(self.v_seek, True, True, 0)
        self.v_left = Gtk.Label(label="")
        bar.pack_start(self.v_left, False, False, 0)
        self.v_subs = Gtk.MenuButton()
        self.v_subs.set_image(icon("subtitles"))
        self.v_subs.set_tooltip_text("Subtitles and sound")
        self.v_subs.set_relief(Gtk.ReliefStyle.NONE)
        self.v_subs.connect("toggled", lambda b: b.get_active() and self._fill_tracks_menu())
        bar.pack_start(self.v_subs, False, False, 0)
        self.v_full = round_button("fullscreen", "Full screen (F)", lambda: self.run("fullscreen"))
        bar.pack_start(self.v_full, False, False, 0)
        self.v_back = Gtk.Button(label="Library")
        self.v_back.set_tooltip_text("Back to the library; the video keeps playing (View > Show Video brings it back)")
        self.v_back.set_relief(Gtk.ReliefStyle.NONE)
        self.v_back.connect("clicked", lambda *_: self.hide_video())
        bar.pack_start(self.v_back, False, False, 0)
        self.video_bar = bar
        self.video_holder.add_overlay(bar)
        self.video_slot.pack_start(self.video_holder, True, True, 0)
        self.content.add_named(self.video_slot, "video")
        self._vbar_timer = None
        GLib.timeout_add(250, self._video_tick)

    def video_showing(self):
        return self.video_widget is not None and (self.content.get_visible_child_name() == "video" or self.video_fs
                                                  or (self.video_win is not None and self.video_win.get_visible()))

    def show_video(self, widget):
        """A video starts (widget: its picture) or stops (None)."""
        if widget is None:
            if self.video_fs:
                self.video_full(False)
            if self.content.get_visible_child_name() == "video":
                self.content.set_visible_child_name(self.video_prev or "songs")
            if self.video_win is not None:
                self.video_win.hide()
            self.video_widget_on = False
            return
        if self.video_widget is not widget:
            for c in self.video_frame.get_children():
                self.video_frame.remove(c)
            if widget.get_parent() is not None:
                widget.get_parent().remove(widget)
            self.video_frame.pack_start(widget, True, True, 0)
            widget.show()
            self.video_widget = widget
        self.video_widget_on = True
        n = self.app.playback.now or self.app.playback.engine.item or {}
        self.v_title.set_text(n.get("title") or "")
        if self.settings.get("look") == "classic":
            self._video_window()
            return
        if self.content.get_visible_child_name() != "video":
            self.video_prev = self.content.get_visible_child_name() or "songs"
        self.video_holder.show_all()
        self.content.set_visible_child_name("video")
        self._video_controls_show()

    def hide_video(self):
        """Back to the library while the video plays on."""
        if self.video_fs:
            self.video_full(False)
        self.content.set_visible_child_name(self.video_prev or "songs")

    def act_show_video(self):
        if not getattr(self, "video_widget_on", False):
            self.info("No video is playing.")
            return None
        self.show_video(self.video_widget)
        return True

    def _video_window(self):
        """In Chordamp the main window is away: the picture gets a window of its own, as Winamp's did."""
        if self.video_win is None:
            w = Gtk.Window(title="%s Video" % APP_NAME)
            w.set_default_size(640, 400)
            w.set_transient_for(None)
            w.connect("delete-event", lambda *_: (w.hide(), True)[1])
            w.connect("key-press-event", self._video_key)
            self.video_win = w
        if self.video_holder.get_parent() is not self.video_win:
            self.video_holder.get_parent().remove(self.video_holder)
            self.video_win.add(self.video_holder)
        self.video_win.show_all()
        self.video_win.present()

    def video_full(self, on):
        """The picture over the whole screen, or back where it was."""
        if on == self.video_fs or self.video_widget is None:
            return self.video_fs
        if on:
            w = Gtk.Window()
            w.get_style_context().add_class("chord-video")
            w.connect("key-press-event", self._video_key)
            w.connect("delete-event", lambda *_: (self.video_full(False), True)[1])
            self._video_home = self.video_holder.get_parent()
            self._video_home.remove(self.video_holder)
            w.add(self.video_holder)
            w.show_all()
            w.fullscreen()
            self.video_fs_win = w
            self.video_fs = True
            self._video_controls_show()
        else:
            w, self.video_fs_win = self.video_fs_win, None
            if w is not None:
                w.remove(self.video_holder)
                w.destroy()
            home = getattr(self, "_video_home", None) or self.video_slot
            home.add(self.video_holder) if not isinstance(home, Gtk.Box) else home.pack_start(self.video_holder, True, True, 0)
            self.video_holder.show_all()
            self.video_fs = False
            self.video_bar.show()
        return self.video_fs

    def _video_press(self, w, ev):
        if ev.type == Gdk.EventType._2BUTTON_PRESS and ev.button == 1:
            self.run("fullscreen")
            return True
        if ev.button == 1:
            self._video_controls_show()
        return False

    def _video_key(self, w, ev):
        """Keys while the picture fills the screen or sits in its own window."""
        k = ev.keyval
        if k == Gdk.KEY_Escape and self.video_fs:
            self.video_full(False)
        elif k in (Gdk.KEY_f, Gdk.KEY_F, Gdk.KEY_F11):
            self.run("fullscreen")
        elif k == Gdk.KEY_space:
            self.run("play-pause")
        elif k == Gdk.KEY_Left:
            self.run("skip:-10")
        elif k == Gdk.KEY_Right:
            self.run("skip:10")
        else:
            return False
        self._video_controls_show()
        return True

    def _video_controls_show(self):
        self.video_bar.show()
        win = (self.video_fs_win or self).get_window()
        if win is not None:
            win.set_cursor(None)
        if self._vbar_timer:
            GLib.source_remove(self._vbar_timer)
        self._vbar_timer = GLib.timeout_add_seconds(3, self._video_controls_hide)

    def _video_controls_hide(self):
        self._vbar_timer = None
        if self.app.playback.engine.state == "playing":
            self.video_bar.hide()
            if self.video_fs and self.video_fs_win is not None and self.video_fs_win.get_window() is not None:
                self.video_fs_win.get_window().set_cursor(Gdk.Cursor.new_from_name(self.get_display(), "none"))
        return False

    def _video_tick(self):
        if not getattr(self, "video_widget_on", False) or not self.video_bar.get_visible():
            return True
        e = self.app.playback.engine
        pos, dur = e.position(), e.duration()
        self.v_time.set_text(views.fmt_time(pos))
        self.v_left.set_text("-" + views.fmt_time(max(0.0, dur - pos)) if dur else "")
        self.v_seek.set_range(0, max(1.0, dur))
        self.v_seek.set_value(pos)
        playing = e.state == "playing"
        self.v_play.set_image(icon("pause" if playing else "play"))
        self.v_play.set_tooltip_text("Pause" if playing else "Play")
        return True

    def _fill_tracks_menu(self):
        """The subtitles and sound tracks of the video playing, to choose from."""
        e = self.app.playback.engine
        m = Gtk.Menu()
        cur = e.current_text()
        head = Gtk.MenuItem(label="Subtitles")
        head.set_sensitive(False)
        m.append(head)
        group = None
        texts = e.text_tracks()
        for i, name in [(-1, "Off")] + texts:
            it = Gtk.RadioMenuItem.new_with_label_from_widget(group, name)
            group = it
            it.set_active(i == cur)
            it.connect("activate", lambda w, i=i: w.get_active() and self.run("subtitles:%s" % ("off" if i < 0 else i)))
            m.append(it)
        auds = e.audio_tracks()
        if len(auds) > 1:
            m.append(Gtk.SeparatorMenuItem())
            head = Gtk.MenuItem(label="Sound")
            head.set_sensitive(False)
            m.append(head)
            group = None
            ca = e.cur.pb.get_property("current-audio")
            for i, name in auds:
                it = Gtk.RadioMenuItem.new_with_label_from_widget(group, name)
                group = it
                it.set_active(i == ca)
                it.connect("activate", lambda w, i=i: w.get_active() and self.run("audio-track:%d" % i))
                m.append(it)
        m.show_all()
        self.v_subs.set_popup(m)
        self.tracks_menu = m
        return m

    def act_subtitles(self, which="next"):
        """Subtitles: "off", a number, or "next" (round to off and on again)."""
        e = self.app.playback.engine
        texts = [i for i, _n in e.text_tracks()]
        if which == "off":
            e.set_text(-1)
            return -1
        if which == "next":
            cur = e.current_text()
            order = [-1] + texts
            nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else (texts[0] if texts else -1)
            e.set_text(nxt)
            return nxt
        i = int(which)
        e.set_text(i if i in texts else -1)
        return i if i in texts else -1

    def act_audio_track(self, which="next"):
        e = self.app.playback.engine
        n = len(e.audio_tracks())
        if n < 2:
            return None
        i = (e.cur.pb.get_property("current-audio") + 1) % n if which == "next" else max(0, min(n - 1, int(which)))
        e.set_audio_track(i)
        return i

    def act_add_video_folder(self):
        """File > Add Video Folder (C12-02): its movies, TV shows and music videos come in, and
        Chord watches it from then on."""
        from . import dialogs
        d = dialogs.choose_folder(self, "Add Video Folder")
        if d:
            return self.add_video_folder(d)
        return None

    def add_video_folder(self, d):
        folders = list(self.settings.get("video_folders") or [])
        if d not in folders:
            self.settings.set("video_folders", folders + [d])
        self.lib.add_video_folder(d)
        if getattr(self, "watcher", None):
            self.watcher.watch([d])
        self.rescan()
        return d

    def video_roots(self):
        return [r for r in (self.settings.get("video_folders") or []) if os.path.isdir(r)]

    def open_show(self, rows):
        """A TV show's poster opened: its episodes, in the list."""
        show = (rows[0]["show"] or rows[0]["album"]) if rows else None
        if show and "show" in self.browser.choice:
            self.browser.choice = {k: None for k in self.browser.choice}
            self.browser.choice["show"] = show
            self.browser.set_rows(self.all_rows)
            self.browser_box.set_visible(True)
        self.set_view("list")
        self.apply_search()
        return show

    # ---- Controls
    def act_play_pause(self):
        self.app.playback.toggle()

    def act_play_selection(self):
        rows = self.selected_rows()
        if rows:
            ids = self.songs.ids_in_order() if self.songview.get_visible_child_name() == "list" else [r["id"] for r in rows]
            first = rows[0]["id"]
            self.play_from_rows(ids, ids.index(first) if first in ids else 0)
        elif self.source[0] in ("music", "playlist", "smart", "folder", "shared", "sharedpl") + ("movies", "tv", "musicvideos") and self.rows:
            self.play_from_rows(self.songs.ids_in_order(), 0)
        elif self.source[0] == "podcasts":
            self.podview.play_selected()
        elif self.source[0] == "radio":
            self.radioview.play_selected()

    def act_stop(self):
        self.app.playback.stop()

    def act_next(self):
        self.app.playback.next()

    def act_previous(self):
        self.app.playback.previous()

    def act_go_current(self):
        n = self.app.playback.now
        if not n:
            return False
        if n["kind"] == "song":
            if self.source[0] not in ("music", "playlist", "smart", "folder") or not self.songs.select_ids([n["id"]]):
                self.source = ("music", None)
                self.select_source("music")
                self.songs.select_ids([n["id"]])
            return True
        if n["kind"] == "episode":
            self.select_source("podcasts")
            return True
        if n["kind"] == "station":
            self.select_source("radio")
            return True
        return False

    def act_volume_up(self):
        self.app.playback.set_volume(min(1.0, self.app.playback.engine.volume + 0.1))

    def act_volume_down(self):
        self.app.playback.set_volume(max(0.0, self.app.playback.engine.volume - 0.1))

    def act_mute(self):
        self.app.playback.mute()

    def act_shuffle(self):
        self.app.playback.set_shuffle(not self.app.playback.queue.shuffle)

    def act_shuffle_set(self, on):
        self.app.playback.set_shuffle(on == "1")

    def act_shuffle_by(self, by):
        self.app.playback.set_shuffle(True, by)

    def act_repeat(self, mode):
        self.app.playback.set_repeat(mode)

    def act_repeat_cycle(self):
        q = self.app.playback.queue
        self.app.playback.set_repeat({"off": "all", "all": "one", "one": "off"}[q.repeat])

    def act_play_next(self):
        ids = self.selected_ids()
        self.app.playback.queue.play_next(ids)
        return ids

    def act_add_up_next(self):
        ids = self.selected_ids()
        self.app.playback.queue.add(ids)
        return ids

    def act_clear_up_next(self):
        self.app.playback.queue.clear_up_next()

    def act_eject(self):
        if self.cd_device:
            cd.eject(self.cd_device)
            self.cd_info = None
            self.cd_device = None if not self.cd_device.startswith("fake:") else self.cd_device
            self._ejected = True
            self.fill_sources()
            if self.source[0] == "cd":
                self.select_source("music")
            return True
        return False

    # ---- Advanced
    def act_open_stream(self):
        from . import dialogs
        url = dialogs.ask_text(self, "Open Stream", "Address of the stream (http://… or https://…):", "")
        if url and "://" in url:
            self.app.playback.play_uri(url.strip())
            return url.strip()

    def act_refresh_podcasts(self):
        self.podview.refresh_all()

    def act_import_cd(self):
        from . import dialogs
        if not self.cd_info:
            self.info("There's no audio CD in the drive.")
            return None
        return dialogs.import_cd(self)

    def act_get_track_names(self):
        if not self.cd_info:
            self.info("There's no audio CD in the drive.")
            return None
        from . import net
        if not self.cd_info.get("discid"):
            self.info("This disc can't be looked up.")
            return None
        self.lcd.set_busy("Getting track names…")

        def got(found):
            self.lcd.set_busy(None)
            if not found:
                self.info("No track names were found for this CD.")
                self._cd_inserted()
                return
            self.cd_info.update({k: found[k] for k in ("album", "artist", "year", "disc_no", "disc_count")})
            self.cd_info["tracks"] = (found["tracks"] + [{}] * len(self.cd_info["lengths"]))[:len(self.cd_info["lengths"])]
            self.fill_sources()
            if self.source[0] == "cd":
                self.fill_cd()
            self._cd_inserted()

        def fail(e):
            self.lcd.set_busy(None)
            self.info("Track names couldn't be looked up: %s" % e)
            self._cd_inserted()
        net.in_thread(lambda: cd.lookup(self.cd_info["discid"]), got, fail)
        return True

    def act_get_artwork(self):
        """Covers for the selected songs' albums that have none, from the Cover Art Archive."""
        rows = [r for r in self.selected_rows() if not r["has_art"]]
        if not rows:
            self.info("The selected songs already have artwork." if self.selected_rows() else "Select songs first.")
            return None
        albums = {}
        for r in rows:
            albums.setdefault((r["album"] or "", r["album_artist"] or r["artist"] or ""), []).append(r)
        from . import net
        self.lcd.set_busy("Getting album artwork…")

        def work():
            got = {}
            for key in albums:
                try:
                    data = cd.find_artwork(*key)
                except Exception:       # noqa: BLE001
                    data = None
                if data:
                    got[key] = data
            return got

        def done(got):
            self.lcd.set_busy(None)
            n = 0
            for key, data in got.items():
                for r in albums[key]:
                    try:
                        from . import tags
                        tags.set_artwork(r["path"], data)
                        self.lib.add_file(r["path"])
                        n += 1
                    except Exception:       # noqa: BLE001
                        pass
            art._cache.clear()
            self.lib.changed()
            self.last_artwork = n
            if len(got) < len(albums):
                self.info("Artwork was found for %d of %d albums." % (len(got), len(albums)))

        def fail(e):
            self.lcd.set_busy(None)
            self.info("Artwork couldn't be looked up: %s" % e)
        net.in_thread(work, done, fail)
        return list(albums)

    def act_convert(self, fmt):
        from . import dialogs
        rows = self.selected_rows()
        if not rows:
            self.info("Select the songs to convert first.")
            return None
        return dialogs.convert(self, rows, fmt)

    # ---- Window and Help
    def act_minimize(self):
        self.iconify()

    def act_zoom(self):
        if self.is_maximized():
            self.unmaximize()
        else:
            self.maximize()

    def act_equalizer(self):
        from . import extras
        if self.eq_win is None:
            self.eq_win = extras.Equalizer(self)
        self.eq_win.show_all()
        self.eq_win.present()
        return self.eq_win

    def act_front(self):
        if self.mini:
            self.mini.hide()
        self.show()
        self.present()

    def act_shortcuts(self):
        from . import dialogs
        return dialogs.shortcuts(self)

    # ---- Chord 0.2
    def act_import_itunes(self):
        from . import dialogs, itunes
        f = dialogs.choose_files(self, "Import iTunes Library", patterns=[("iTunes library (XML)", ["*.xml"])], multiple=False)
        if not f:
            return None
        try:
            res = itunes.import_library(self.lib, f[0])
        except Exception as e:      # noqa: BLE001
            self.info("That file couldn't be read as an iTunes library: %s" % e)
            return None
        self.fill_sources()
        miss = res["unmatched"]
        self.info("%d songs matched: their ratings, play counts and dates came across, with %d playlists.%s" % (
            res["songs"], res["playlists"],
            ("\n\n%d songs from iTunes aren't in this library (they may be in a folder Chord doesn't watch):\n%s"
             % (len(miss), "\n".join(miss[:40]) + ("\n…" if len(miss) > 40 else ""))) if miss else ""))
        return res

    def act_duplicates(self, how):
        """View > Show Duplicate Items (C3-20)."""
        self.dup_mode = None if how == "off" else how
        if self.source[0] not in ("music", "playlist", "smart", "folder"):
            self.select_source("music")
        self.load_songs()
        return len(self.rows)

    def duplicate_filter(self, rows):
        how = getattr(self, "dup_mode", None)
        if not how:
            return rows

        def key(r):
            k = ((r["title"] or "").strip().lower(), (r["artist"] or "").strip().lower())
            if how == "exact":
                k += ((r["album"] or "").strip().lower(), int(round((r["duration"] or 0) / 2.0)))
            return k
        groups = {}
        for r in rows:
            groups.setdefault(key(r), []).append(r)
        return [r for r in rows if len(groups[key(r)]) > 1]

    def duplicate_groups(self, how="name", rows=None):
        """The duplicates in the whole library, grouped, the copy worth keeping first (C4-03)."""
        rows = list(self.lib.tracks()) if rows is None else list(rows)
        groups = {}
        for r in rows:
            if how != "exact" and not (r["artist"] or "").strip():
                continue        # a song with no artist (an untagged rip) is never a duplicate by name (C8-04)
            k = ((r["title"] or "").strip().lower(), (r["artist"] or "").strip().lower())
            if how == "exact":
                k += ((r["album"] or "").strip().lower(), int(round((r["duration"] or 0) / 2.0)))
            groups.setdefault(k, []).append(r)
        # keep the copy with a rating, then the one played most, then the biggest file, then the oldest
        def best(r):
            return (-(r["rating"] or 0), -(r["play_count"] or 0), -(r["size"] or 0),
                    r["date_added"] or 0, r["id"])
        out = [sorted(g, key=best) for k, g in sorted(groups.items()) if len(g) > 1]
        return out

    def act_remove_duplicates(self, how=None):
        """View > Remove Duplicate Items (C4-03): keeps one copy of each song, deletes the rest."""
        from . import dialogs
        by_name = self.duplicate_groups("name")
        by_exact = self.duplicate_groups("exact")
        def extra(gs):
            return [r for g in gs for r in g[1:]]
        if how is None:
            if not extra(by_name):
                self.info("No duplicate songs to remove.")
                return 0
            how = dialogs.choose(
                self, "Remove duplicate songs?",
                "Same name and artist: %d extra file%s.\nExact duplicates (same album and length too): %d."
                % (len(extra(by_name)), "" if len(extra(by_name)) == 1 else "s", len(extra(by_exact))),
                [("Cancel", None), ("Same Name and Artist", "name"), ("Exact Duplicates", "exact")])
            if how is None:
                return None
        groups = by_exact if how == "exact" else by_name
        gone = extra(groups)
        if not gone:
            self.info("No %sduplicate songs to remove." % ("exact " if how == "exact" else ""))
            return 0
        names = "\n".join("%s — %s" % (r["title"] or os.path.basename(r["path"]), r["artist"] or "")
                          for r in gone[:20])
        if not dialogs.confirm(
                self, "Move %d duplicate file%s to the Trash?" % (len(gone), "" if len(gone) == 1 else "s"),
                "One copy of each of these %d songs is kept: the one with a rating, else the one played "
                "most, else the largest file. The others go to the Trash, where they can be restored.\n\n%s%s"
                % (len(groups), names, "\n…" if len(gone) > 20 else ""), ok="Move to Trash"):
            return None
        from gi.repository import Gio
        done, failed = [], []
        for r in gone:
            try:
                Gio.File.new_for_path(r["path"]).trash(None)
            except GLib.Error as e:
                if os.path.exists(r["path"]):
                    failed.append("%s (%s)" % (r["path"], e.message))
                    continue
            done.append(r["id"])
        if done:
            self.lib.remove(done)
            self.load_songs()
        if failed:
            self.info("%d file%s moved to the Trash. %d couldn't be (a drive without a Trash, perhaps), so they were left where they are:\n%s"
                      % (len(done), "" if len(done) == 1 else "s", len(failed), "\n".join(failed[:20])))
        return len(done)

    def act_toggle_lyrics(self):
        on = not self.lyrics_box.get_visible()
        self.lyrics_box.set_visible(on)
        self.settings.set("lyrics", on)
        self.update_lyrics()
        return on

    def update_lyrics(self):
        if not self.lyrics_box.get_visible():
            return
        from . import tags
        n = self.app.playback.now
        rows = self.selected_rows()
        playing = n and n.get("kind") == "song" and self.app.playback.engine.state != "stopped"
        r = self.lib.track(n["id"]) if playing else (rows[0] if rows else None)
        text = ""
        if r:
            try:
                text = tags.lyrics(r["path"])
            except Exception:       # noqa: BLE001
                text = ""
        self.lyrics_title.set_markup("<b>%s</b>\n<small>%s</small>" % (GLib.markup_escape_text(r["title"] or "") if r else "Lyrics",
                                                                        GLib.markup_escape_text(r["artist"] or "") if r else ""))
        self.lyrics_view.get_buffer().set_text(text or ("No lyrics for this song. Add them in Get Info > Lyrics." if r else ""))

    def act_skip(self, secs):
        self.app.playback.skip(float(secs))

    def act_speed(self, rate):
        n = self.app.playback.now
        if not n or n.get("kind") != "episode":
            self.info("Playback speed is for podcast episodes.")
            return None
        self.app.playback.set_speed(float(rate))
        self.lcd.update()
        return self.app.playback.engine.rate

    def act_sleep(self, minutes):
        self.app.playback.sleep_in(int(minutes))
        return int(minutes)

    def act_add_stream(self):
        from . import dialogs, radio
        n = self.app.playback.now
        url = n["uri"] if n and n.get("kind") == "station" else ""
        name = (n.get("title") if n and n.get("kind") == "station" and n.get("title") != url else "") or ""
        d = dialogs.Dialog(self, "Add Stream to Favourites")
        g = dialogs.grid()
        e_name = Gtk.Entry(text=name, width_chars=40)
        e_url = Gtk.Entry(text=(n.get("station") or {}).get("url") or url if n else "", width_chars=40)
        g.attach(dialogs.lab("Name"), 0, 0, 1, 1)
        g.attach(e_name, 1, 0, 1, 1)
        g.attach(dialogs.lab("Address"), 0, 1, 1, 1)
        g.attach(e_url, 1, 1, 1, 1)
        d.body.pack_start(g, False, False, 0)
        d.name_entry, d.url_entry = e_name, e_url
        r = d.ask()
        nm, u = e_name.get_text().strip(), e_url.get_text().strip()
        d.destroy()
        if r != Gtk.ResponseType.OK or "://" not in u:
            return None
        st = radio.custom_station(nm or u, u)
        radio.set_favourite(self.lib, st, True)
        if self.source[0] == "radio":
            self.radioview.refresh()
        return st

    def music_roots(self):
        roots = list(self.settings["music_folders"] or [])
        m = self.app.media_folder()
        if m and m not in roots:
            roots.append(m)
        return [r for r in roots if os.path.isdir(r)]

    def act_organize(self):
        """Advanced > Organize Music Folder (C3-26): show what moves, then move it."""
        from . import dialogs, organize
        roots = self.music_roots()
        moves = organize.plan(self.lib, roots)
        if not moves:
            self.info("Your music folder is in order: every song is in Artist / Album / Song.")
            return []
        d = dialogs.Dialog(self, "Organize Music Folder", (("Cancel", Gtk.ResponseType.CANCEL), ("Organize", Gtk.ResponseType.OK)))
        d.set_default_size(720, 460)
        head = Gtk.Label(xalign=0)
        head.set_markup("<b>%d songs will move</b> into Artist / Album / Song. Playlists, play counts and ratings stay "
                        "with them; you can undo this afterwards." % len(moves))
        head.set_line_wrap(True)
        d.body.pack_start(head, False, False, 0)
        store = Gtk.ListStore(str, str)
        for _t, old, new in moves:
            root = organize.root_of(old, roots) or ""
            store.append([os.path.relpath(old, root), os.path.relpath(new, root)])
        v = Gtk.TreeView(model=store)
        for title, i in (("Now", 0), ("Moves to", 1)):
            rr = Gtk.CellRendererText()
            rr.set_property("ellipsize", Pango.EllipsizeMode.START)
            c = Gtk.TreeViewColumn(title, rr, text=i)
            c.set_expand(True)
            c.set_resizable(True)
            v.append_column(c)
        sw = Gtk.ScrolledWindow()
        sw.add(v)
        d.body.pack_start(sw, True, True, 0)
        d.moves = moves
        r = d.ask()
        d.destroy()
        if r != Gtk.ResponseType.OK:
            return None
        if getattr(self, "watcher", None):
            self.watcher.paused = True
        try:
            done, errors, rec = organize.apply(self.lib, moves, roots)
        finally:
            if getattr(self, "watcher", None):
                GLib.timeout_add(3000, lambda: (setattr(self.watcher, "paused", False), self.watcher.watch(roots), False)[2])
        import json
        self.lib.put("last_organize", json.dumps({"rec": rec, "roots": roots}))
        self.load_songs()
        if errors:
            self.info("%d songs moved. These couldn't be:\n%s" % (len(done), "\n".join(errors[:30])))
        return done

    def act_undo_organize(self):
        import json
        from . import organize
        d = json.loads(self.lib.get("last_organize") or "null")
        if not d:
            self.info("There's no Organize Music Folder to undo.")
            return None
        if getattr(self, "watcher", None):
            self.watcher.paused = True
        try:
            moved, errors = organize.undo(self.lib, d["rec"], d["roots"])
        finally:
            if getattr(self, "watcher", None):
                GLib.timeout_add(3000, lambda: (setattr(self.watcher, "paused", False), False)[1])
        self.lib.put("last_organize", "null")
        self.load_songs()
        if errors:
            self.info("%d songs went back. These couldn't:\n%s" % (len(moved), "\n".join(errors[:30])))
        return moved

    def act_speakers(self, relative=None):
        """Play to network speakers (C4-02): this computer, or a UPnP renderer on the network."""
        from . import cast
        pop = Gtk.Popover.new(relative or self.b_output)
        pop.get_style_context().add_class("chord-pop")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_border_width(6)
        t = Gtk.Label(xalign=0)
        t.set_markup("<b>Play to</b>")
        box.pack_start(t, False, False, 2)
        waiting = Gtk.Label(label="Looking for speakers...", xalign=0)
        box.pack_start(waiting, False, False, 2)
        pop.add(box)
        box.show_all()
        pop.popup()
        self.speaker_popover = pop
        eng = self.app.playback.engine
        here = eng.speaker

        def fill(found):
            waiting.destroy()
            group = None
            b = Gtk.RadioButton.new_with_label_from_widget(None, "This computer")
            group = b
            b.set_active(here is None)
            b.connect("toggled", lambda w: w.get_active() and self.choose_speaker(None))
            box.pack_start(b, False, False, 0)
            for info in found:
                r = Gtk.RadioButton.new_with_label_from_widget(group, info["name"])
                r.set_active(bool(here) and here.info.get("udn") == info.get("udn"))
                r.connect("toggled", lambda w, i=info: w.get_active() and self.choose_speaker(i))
                box.pack_start(r, False, False, 0)
            if not found:
                box.pack_start(Gtk.Label(label="No speakers answered.", xalign=0), False, False, 2)
            box.show_all()
            return False

        def look():
            found = cast.speakers(2.0)
            GLib.idle_add(fill, found)

        import threading
        threading.Thread(target=look, daemon=True).start()
        return True

    def choose_speaker(self, info):
        """Send the sound to a speaker, or bring it back to this computer."""
        from . import cast
        eng = self.app.playback.engine
        if info is None:
            eng.play_to(None)
            self.settings.set("speaker", "")
            return
        sp = cast.Speaker(info)
        eng.play_to(sp)
        self.settings.set("speaker", info.get("name", ""))

    def act_outputs(self, relative=None):
        """The sound outputs (C3-24): the desktop's choice, or a particular one."""
        from . import player
        devs = player.Engine.devices()
        pop = Gtk.Popover.new(relative or self.b_output)
        pop.get_style_context().add_class("chord-pop")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_border_width(6)
        t = Gtk.Label(xalign=0)
        t.set_markup("<b>Play through</b>")
        box.pack_start(t, False, False, 2)
        cur = self.settings.get("output") or ""
        group = None
        self.output_buttons = {}
        for name, dev in [("The desktop's choice", None)] + devs:
            b = Gtk.RadioButton.new_with_label_from_widget(group, name)
            group = group or b
            b.set_active((dev is None and not cur) or name == cur)
            b.connect("toggled", lambda w, n=name, d=dev: w.get_active() and self.choose_output(n if d else "", d))
            self.output_buttons[name] = b
            box.pack_start(b, False, False, 0)
        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        box.pack_start(sep, False, False, 4)
        nb = Gtk.Button.new_with_label("Play to a network speaker...")
        nb.set_relief(Gtk.ReliefStyle.NONE)
        nb.connect("clicked", lambda _w: (pop.popdown(), self.run("speakers")))
        box.pack_start(nb, False, False, 0)
        pop.add(box)
        box.show_all()
        pop.popup()
        self.output_popover = pop
        return [n for n, _d in devs]

    def choose_output(self, name, dev):
        self.settings.set("output", name)
        self.app.playback.engine.set_output(dev)

    def act_look(self, look):
        from . import classic
        return classic.switch(self, look)

    def act_pod(self, what):
        return self.podview.act(what)

    def act_radio(self, what):
        return self.radioview.act(what)

    def act_about(self):
        from . import dialogs
        return dialogs.about(self, VERSION)


def paths_of(data):
    """The local files in a drop from the file manager (text/uri-list)."""
    out = []
    for u in data.get_uris() or []:
        try:
            p, _host = GLib.filename_from_uri(u)
        except GLib.Error:
            continue
        if p:
            out.append(p)
    return out
