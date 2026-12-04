"""The song views (C3-01, C3-08): the striped song list with its columns, the column browser
(Genres, Artists, Albums), the album list and the grid of album covers."""
import time

from gi.repository import Gdk, GdkPixbuf, GLib, GObject, Gtk, Pango  # noqa: F401

from . import art, theme

# column key: (title, model index, width, sort index)
COLS = [
    ("checked", "", 1, 24, 1), ("track_no", "#", 2, 34, 19), ("title", "Name", 3, 230, 3),
    ("duration", "Time", 4, 52, 11), ("artist", "Artist", 5, 160, 5), ("album", "Album", 6, 170, 6),
    ("genre", "Genre", 7, 100, 7), ("rating", "Rating", 8, 80, 12), ("play_count", "Plays", 9, 48, 13),
    ("year", "Year", 10, 48, 14), ("album_artist", "Album Artist", 15, 140, 15), ("composer", "Composer", 16, 130, 16),
    ("kind", "Kind", 17, 120, 17), ("bitrate", "Bit Rate", 18, 70, 20), ("date_added", "Date Added", 21, 120, 22),
    ("last_played", "Last Played", 23, 120, 24), ("comments", "Comments", 25, 150, 25),
    # videos (C12-03)
    ("show", "Show", 28, 150, 28), ("season", "Season", 29, 58, 30), ("episode", "Episode", 31, 62, 32),
    ("media", "Media Kind", 33, 100, 33), ("description", "Description", 34, 260, 34),
]
# the columns each video section starts with (C12-03)
VIDEO_COLUMNS = {
    "movies": ["title", "duration", "year", "genre", "rating", "play_count", "media", "last_played"],
    "tv": ["show", "season", "episode", "title", "duration", "rating", "play_count", "last_played"],
    "musicvideos": ["title", "artist", "album", "duration", "genre", "year", "rating", "play_count"],
}
COL = {c[0]: c for c in COLS}
#        0 id, 1 checked, 2 num, 3 title, 4 time, 5 artist, 6 album, 7 genre, 8 stars, 9 plays, 10 year,
#        11 duration(f), 12 rating(i), 13 plays(i), 14 year(i), 15 album artist, 16 composer, 17 kind, 18 bitrate,
#        19 track(i), 20 bitrate(i), 21 date added, 22 added(f), 23 last played, 24 last(f), 25 comments, 26 order(i),
#        27 playing(bool), 28 show, 29 season, 30 season(i), 31 episode, 32 episode(i), 33 media kind,
#        34 description
TYPES = [int, bool, str, str, str, str, str, str, str, str, str, float, int, int, int, str, str, str, str, int, int,
         str, float, str, float, str, int, bool, str, str, int, str, int, str, str]
MEDIA_NAMES = {"song": "Music", "movie": "Movie", "tv": "TV Show", "musicvideo": "Music Video", "home": "Home Video"}


def _get(r, k, default=None):
    try:
        return r[k]
    except (KeyError, IndexError):
        return default


def fmt_time(secs):
    secs = int(round(secs or 0))
    if secs >= 3600:
        return "%d:%02d:%02d" % (secs // 3600, secs // 60 % 60, secs % 60)
    return "%d:%02d" % (secs // 60, secs % 60)


def fmt_date(t):
    """A date and time the way this computer's language and region write them (C8-40)."""
    if not t:
        return ""
    import re
    try:
        txt = GLib.DateTime.new_from_unix_local(int(t)).format("%x %X") or ""
    except (TypeError, ValueError, OverflowError):
        return ""
    return re.sub(r"(\d{1,2}[:.]\d{2})[:.]\d{2}", r"\1", txt)      # no seconds


def stars(rating):
    n = int(round((rating or 0) / 20.0))
    return "★" * n + "·" * (5 - n) if n else "·····"


class SongList(Gtk.ScrolledWindow):
    """A list of songs. Signals: play(index), changed()."""
    __gsignals__ = {"play": (GObject.SignalFlags.RUN_FIRST, None, (int,)),
                    "context": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
                    "selection": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self, win, columns):
        super().__init__()
        self.win = win
        self.lib = win.app.lib
        self.rows = []
        self.playlist = None        # id of a plain playlist, when showing one (then rows can be reordered)
        self.store = Gtk.ListStore(*TYPES)
        self.view = Gtk.TreeView(model=self.store)
        self.view.set_name("chord-songs")
        self.view.set_rubber_banding(True)
        self.view.set_enable_search(False)
        self.view.set_headers_clickable(True)
        self.view.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        self.view.connect("row-activated", lambda v, p, c: self.emit("play", self._index(p)))
        self.view.connect("button-press-event", self._press)
        self.view.connect("key-press-event", self._key)
        self.view.get_selection().connect("changed", lambda s: self.emit("selection"))
        self.add(self.view)
        self.columns = {}
        self.set_columns(columns)
        # drag songs onto playlists, and within a playlist to reorder it
        t = [Gtk.TargetEntry.new("application/x-chord-tracks", Gtk.TargetFlags.SAME_APP, 1)]
        self.view.enable_model_drag_source(Gdk.ModifierType.BUTTON1_MASK, t, Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
        self.view.enable_model_drag_dest(t, Gdk.DragAction.MOVE)
        self.view.connect("drag-data-get", self._drag_get)
        self.view.connect("drag-data-received", self._drag_received)
        self.view.connect("drag-motion", self._drag_motion)
        self.view.connect("drag-drop", self._drag_drop)

    # ---------------------------------------------------------------- columns
    def set_columns(self, keys):
        for c in list(self.view.get_columns()):
            self.view.remove_column(c)
        self.columns = {}
        playing = Gtk.TreeViewColumn("")
        pr = Gtk.CellRendererPixbuf()
        playing.pack_start(pr, False)
        playing.set_cell_data_func(pr, self._playing_cell)
        playing.set_fixed_width(20)
        playing.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        self.view.set_fixed_height_mode(False)
        self.view.append_column(playing)
        for k in keys:
            if k not in COL:
                continue
            key, title, idx, width, sort = COL[k]
            if key == "checked":
                r = Gtk.CellRendererToggle()
                r.set_activatable(True)
                r.connect("toggled", self._toggled)
                col = Gtk.TreeViewColumn(title, r, active=idx)
                col.set_cell_data_func(r, self._stripe)
            else:
                r = Gtk.CellRendererText()
                r.set_property("ellipsize", Pango.EllipsizeMode.END)
                if key in ("duration", "play_count", "track_no", "bitrate", "year", "season", "episode"):
                    r.set_property("xalign", 1.0)
                col = Gtk.TreeViewColumn(title, r, text=idx)
                col.set_resizable(True)
                col.set_cell_data_func(r, self._stripe)
            col.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            col.set_fixed_width(width)
            col.set_sort_column_id(sort)
            col.key = key
            self.columns[key] = col
            self.view.append_column(col)
        last = Gtk.TreeViewColumn("")
        rr = Gtk.CellRendererText()
        last.pack_start(rr, True)
        last.set_cell_data_func(rr, self._stripe)
        last.set_expand(True)
        last.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        last.set_fixed_width(10)
        self.view.append_column(last)
        # every row is one line: the list only measures the rows it shows, not all of them (C8-10)
        self.view.set_fixed_height_mode(True)

    def _stripe(self, col, cell, model, it, data=None):
        path = model.get_path(it)
        sel = self.view.get_selection().iter_is_selected(it)
        c = theme.colours(self.win.dark)
        if sel:
            cell.set_property("cell-background-set", False)
            if isinstance(cell, Gtk.CellRendererText):
                cell.set_property("foreground", c["sel_fg"])
        else:
            if path.get_indices()[0] % 2:
                cell.set_property("cell-background", c["stripe"])
                cell.set_property("cell-background-set", True)
            else:
                cell.set_property("cell-background-set", False)
            if isinstance(cell, Gtk.CellRendererText):
                cell.set_property("foreground", c["star"] if getattr(col, "key", "") == "rating" and model[it][12] else
                                  c["star_off"] if getattr(col, "key", "") == "rating" else c["list_fg"])
        if isinstance(cell, Gtk.CellRendererText):
            cell.set_property("weight", Pango.Weight.BOLD if model[it][27] else Pango.Weight.NORMAL)

    def _playing_cell(self, col, cell, model, it, data=None):
        cell.set_property("icon-name", "chord-volume-high-symbolic" if model[it][27] else None)
        self._stripe(col, cell, model, it)

    # ---------------------------------------------------------------- rows
    def set_rows(self, rows, playlist=None, keep_sort=True):
        sort = self.store.get_sort_column_id() if keep_sort else (None, None)
        self.playlist = playlist
        self.rows = list(rows)
        self.store = Gtk.ListStore(*TYPES)
        playing = self.win.app.playback.now
        pid = playing["id"] if playing and playing.get("kind") == "song" else None
        cols = list(range(len(TYPES)))
        add = self.store.insert_with_valuesv
        for i, r in enumerate(self.rows):
            add(-1, cols, self._row(r, i, pid))
        self.view.set_model(self.store)
        self.view.set_reorderable(False)
        if sort and sort[0] is not None and sort[0] >= 0:
            self.store.set_sort_column_id(*sort)
        else:
            self.store.set_sort_column_id(26, Gtk.SortType.ASCENDING)

    def _row(self, r, i, playing_id):
        dur, rating, plays, year, tn, br = r["duration"], r["rating"], r["play_count"], r["year"], r["track_no"], r["bitrate"]
        added, last = r["date_added"], r["last_played"]
        # the dates are formatted only when their columns are showing (they are the slow part)
        show = self.columns
        return [r["id"], bool(r["checked"]), (str(tn) if tn else "") if self.playlist is None else str(i + 1),
                r["title"] or "", fmt_time(dur), r["artist"] or "", r["album"] or "", r["genre"] or "",
                stars(rating), str(plays) if plays else "", str(year) if year else "",
                float(dur or 0), int(rating or 0), int(plays or 0), int(year or 0),
                r["album_artist"] or "", r["composer"] or "", r["kind"] or "", "%d kbps" % br if br else "",
                int(tn or 0), int(br or 0), fmt_date(added) if "date_added" in show else "", float(added or 0),
                fmt_date(last) if "last_played" in show else "", float(last or 0), r["comments"] or "", i, r["id"] == playing_id,
                _get(r, "show") or "", str(_get(r, "season") or "") if _get(r, "season") else "", int(_get(r, "season") or 0),
                str(_get(r, "episode") or "") if _get(r, "episode") else "", int(_get(r, "episode") or 0),
                MEDIA_NAMES.get(_get(r, "media") or "song", ""), (_get(r, "description") or "").replace("\n", " ")]

    def refresh_row(self, tid):
        new = self.lib.track(tid)
        if new is None:
            return
        for i, r in enumerate(self.rows):
            if r["id"] == tid:
                d = dict(new)
                if "pl_pos" in r.keys():
                    d["pl_pos"] = r["pl_pos"]
                self.rows[i] = d
        playing = self.win.app.playback.now
        pid = playing["id"] if playing and playing.get("kind") == "song" else None
        for row in self.store:
            if row[0] == tid:
                vals = self._row(new, row[26], pid)
                for j, v in enumerate(vals):
                    row[j] = v

    def mark_playing(self, tid):
        for row in self.store:
            row[27] = row[0] == tid

    def ids_in_order(self):
        """The songs as shown (sorted as the list is), for playing through."""
        return [row[0] for row in self.store]

    def _index(self, path):
        return path.get_indices()[0]

    def selected_ids(self):
        model, paths = self.view.get_selection().get_selected_rows()
        return [model[p][0] for p in paths]

    def selected_positions(self):
        """The selected songs' places in the playlist shown (missing songs counted, C8-03)."""
        model, paths = self.view.get_selection().get_selected_rows()
        return [self._pos(model[p][26]) for p in paths]

    def _pos(self, i):
        r = self.rows[i]
        return r["pl_pos"] if "pl_pos" in r.keys() else i

    def select_ids(self, ids, scroll=True):
        sel = self.view.get_selection()
        sel.unselect_all()
        first = None
        for row in self.store:
            if row[0] in ids:
                sel.select_path(row.path)
                first = first or row.path
        if first is not None and scroll:
            self.view.scroll_to_cell(first, None, True, 0.4, 0)
        return first is not None

    # ---------------------------------------------------------------- clicks
    def _toggled(self, cell, path):
        row = self.store[path]
        row[1] = not row[1]
        self.lib.update([row[0]], checked=1 if row[1] else 0)

    def _press(self, view, ev):
        hit = view.get_path_at_pos(int(ev.x), int(ev.y))
        if ev.button == 3:
            if hit:
                sel = view.get_selection()
                if not sel.path_is_selected(hit[0]):
                    sel.unselect_all()
                    sel.select_path(hit[0])
            self.emit("context", ev)
            return True
        if ev.button == 1 and hit and ev.type == Gdk.EventType.BUTTON_PRESS and \
                not ev.state & (Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.CONTROL_MASK) and \
                not view.get_selection().path_is_selected(hit[0]) and getattr(hit[1], "key", "") not in ("rating", "checked"):
            # a press on a song not selected selects it first, so dragging it carries it
            # (rather than starting a rubber band over other songs, C8-15)
            view.get_selection().unselect_all()
            view.get_selection().select_path(hit[0])
            view.set_cursor(hit[0], None, False)
            return False
        if ev.button == 1 and hit and getattr(hit[1], "key", "") == "rating":
            x = hit[2]
            n = max(0, min(5, int((x - 4) / 12.0 + 1)))
            row = self.store[hit[0]]
            new = 0 if n * 20 == row[12] and n == 1 else n * 20
            self.lib.rate([row[0]], new)
            row[12] = new
            row[8] = stars(new)
            return True
        return False

    def _key(self, view, ev):
        if ev.keyval in (Gdk.KEY_Delete, Gdk.KEY_BackSpace, Gdk.KEY_KP_Delete):
            self.win.run("delete")
            return True
        if ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            model, paths = view.get_selection().get_selected_rows()
            if paths:
                self.emit("play", paths[0].get_indices()[0])
            return True
        return False

    # ---------------------------------------------------------------- drag and drop
    def _drag_get(self, view, ctx, data, info, t):
        ids = self.selected_ids()
        data.set(Gdk.Atom.intern("application/x-chord-tracks", False), 8, (",".join(map(str, ids))).encode())

    URIS = Gdk.Atom.intern("text/uri-list", False)
    TRACKS = Gdk.Atom.intern("application/x-chord-tracks", False)

    def _drag_motion(self, view, ctx, x, y, t):
        """Songs dragged within a playlist reorder it (the tree view's own handling only takes rows
        of its own model)."""
        targets = ctx.list_targets()
        files = False
        if self.TRACKS not in targets:
            # files from another program: left to the window, which takes them (C8-26)
            view.stop_emission_by_name("drag-motion")
            return False
        if self.playlist is None:
            Gdk.drag_status(ctx, 0, t)
            return True
        dest = view.get_dest_row_at_pos(x, y)
        if dest:
            view.set_drag_dest_row(dest[0], Gtk.TreeViewDropPosition.BEFORE if dest[1] in (
                Gtk.TreeViewDropPosition.BEFORE, Gtk.TreeViewDropPosition.INTO_OR_BEFORE) else Gtk.TreeViewDropPosition.AFTER)
        else:
            view.unset_rows_drag_dest()
        Gdk.drag_status(ctx, Gdk.DragAction.COPY if files else Gdk.DragAction.MOVE, t)
        return True

    def _drag_drop(self, view, ctx, x, y, t):
        targets = ctx.list_targets()
        target = self.TRACKS if self.TRACKS in targets else None
        if target is None:
            return False
        view.drag_get_data(ctx, target, t)
        return True

    def _drag_received(self, view, ctx, x, y, data, info, t):
        view.stop_emission_by_name("drag-data-received")
        info = 1
        dest = view.get_dest_row_at_pos(x, y)
        after = dest is not None and dest[1] in (Gtk.TreeViewDropPosition.AFTER, Gtk.TreeViewDropPosition.INTO_OR_AFTER)
        end = max([self._pos(i) for i in range(len(self.rows))] or [-1]) + 1
        at = (self._pos(self.store[dest[0]][26]) + (1 if after else 0)) if dest else end
        if info == 2:
            from .window import paths_of
            ids = self.win.add_paths(paths_of(data))
            if ids and self.playlist is not None:
                self.lib.add_to_playlist(self.playlist, ids, at)
            ctx.finish(True, False, t)
            return
        if self.playlist is None:
            ctx.finish(False, False, t)
            return
        self.reorder(self.selected_positions(), at)
        ctx.finish(True, False, t)

    def reorder(self, positions, at):
        self.lib.reorder_playlist(self.playlist, positions, at)
        self.set_rows(self.lib.playlist_tracks(self.playlist), self.playlist, keep_sort=False)


class ColumnBrowser(Gtk.Box):
    """Genres | Artists | Albums above the song list. Signal: changed()."""
    __gsignals__ = {"changed": (GObject.SignalFlags.RUN_FIRST, None, ())}
    KEYS = [("genre", "Genres"), ("artist", "Artists"), ("album", "Albums")]
    # what the columns are in each part of the library (C12-03)
    SECTION_KEYS = {"movies": [("genre", "Genres")], "tv": [("show", "Shows"), ("season", "Seasons")],
                    "musicvideos": [("genre", "Genres"), ("artist", "Artists")]}

    def __init__(self, win):
        super().__init__(spacing=0)
        self.win = win
        self.get_style_context().add_class("chord-browser")
        self.set_homogeneous(True)
        self.lists = {}
        self.choice = {"genre": None, "artist": None, "album": None}
        self.rows = []
        self._busy = False
        self.section = "music"
        self._build()

    def set_section(self, section):
        """The columns for a part of the library: Genres, Artists, Albums for music; Shows and
        Seasons for TV shows; and so on."""
        keys = self.SECTION_KEYS.get(section, ColumnBrowser.KEYS)
        if keys == self.KEYS and section == self.section:
            return
        self.section = section
        self.KEYS = keys
        for c in list(self.get_children()):
            self.remove(c)
            c.destroy()
        self.lists = {}
        self.choice = {k: None for k, _t in keys}
        self._build()
        self.show_all()

    def _build(self):
        for key, title in self.KEYS:
            store = Gtk.ListStore(str, str, bool)      # shown, value, the All row
            v = Gtk.TreeView(model=store)
            v.get_style_context().add_class("chord-browse")
            r = Gtk.CellRendererText()
            r.set_property("ellipsize", Pango.EllipsizeMode.END)
            col = Gtk.TreeViewColumn(title, r, text=0)
            v.append_column(col)
            v.set_enable_search(True)
            v.get_selection().connect("changed", self._picked, key)
            sw = Gtk.ScrolledWindow()
            sw.set_size_request(-1, 150)
            sw.add(v)
            self.pack_start(sw, True, True, 0)
            self.lists[key] = (v, store)

    def _value(self, r, key):
        if key == "artist":
            return r["album_artist"] or r["artist"] or ""
        if key == "season":
            n = _get(r, "season") or 0
            return "Season %d" % n if n else ""
        return _get(r, key) or ""

    def set_rows(self, rows):
        self.rows = rows
        self._fill()

    def _fill(self, start=None):
        self._busy = True
        rows = self.rows
        order = [k for k, _t in self.KEYS]
        if start not in order:
            start = order[0]
        for key in order:
            v, store = self.lists[key]
            if order.index(key) >= order.index(start):
                vals = sorted({self._value(r, key) for r in rows}, key=lambda s: s.lower())
                store.clear()
                name = dict(self.KEYS)[key]
                store.append(["All (%d %s)" % (len(vals), name if len(vals) != 1 else name[:-1]), "", True])
                for x in vals:
                    store.append([x or "Unknown " + name[:-1], x, False])
                want = self.choice[key]
                sel = v.get_selection()
                found = False
                for row in store:
                    if want is not None and not row[2] and row[1] == want:
                        sel.select_path(row.path)
                        found = True
                if not found:
                    self.choice[key] = None
                    sel.select_path(Gtk.TreePath.new_first())
            if self.choice[key] is not None:
                rows = [r for r in rows if self._value(r, key) == self.choice[key]]
        self._busy = False

    def _picked(self, sel, key):
        if self._busy:
            return
        model, it = sel.get_selected()
        if it is None:
            return
        self.choice[key] = None if model[it][2] else model[it][1]
        order = [k for k, _t in self.KEYS]
        nxt = order.index(key) + 1
        if nxt < len(order):
            self._fill(order[nxt])
        self.emit("changed")

    def filter(self, rows):
        for key, _t in self.KEYS:
            if self.choice[key] is not None:
                rows = [r for r in rows if self._value(r, key) == self.choice[key]]
        return rows

    def reset(self):
        self.choice = {k: None for k, _t in self.KEYS}


class AlbumGrid(Gtk.ScrolledWindow):
    """The albums as covers. Signals: play(album rows), open(album rows)."""
    __gsignals__ = {"play": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
                    "context": (GObject.SignalFlags.RUN_FIRST, None, (object,))}

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.store = Gtk.ListStore(GdkPixbuf.Pixbuf, str, object)
        self.view = Gtk.IconView(model=self.store)
        self.view.set_pixbuf_column(0)
        self.view.set_markup_column(1)
        self.view.set_item_width(140)
        self.view.set_selection_mode(Gtk.SelectionMode.MULTIPLE)
        self.view.connect("item-activated", lambda v, p: self.emit("play", self.store[p][2]))
        self.view.connect("button-press-event", self._press)
        self.add(self.view)
        self.albums = []

    def set_rows(self, rows):
        groups = {}
        for r in rows:
            k = ((r["album_artist"] or r["artist"] or "").lower(), (r["album"] or "").lower())
            groups.setdefault(k, []).append(r)
        self.albums = [groups[k] for k in sorted(groups, key=lambda k: (k[1], k[0]))]
        self.view.set_model(None)       # filled detached; covers come in afterwards (C8-10)
        self.store.clear()
        ph = art.placeholder(128, self.win.dark)
        for g in self.albums:
            r = g[0]
            a = GLib.markup_escape_text(r["album"] or "Unknown Album")
            b = GLib.markup_escape_text(r["album_artist"] or r["artist"] or "Unknown Artist")
            self.store.insert_with_valuesv(-1, [0, 1, 2], [ph, "<b>%s</b>\n<small>%s</small>" % (a, b), g])
        self.view.set_model(self.store)
        self._art_gen = getattr(self, "_art_gen", 0) + 1
        gen, store, n = self._art_gen, self.store, [0]

        def covers():
            if gen != self._art_gen:
                return False
            for _ in range(12):
                i = n[0]
                if i >= len(store):
                    return False
                n[0] += 1
                g = store[i][2]
                pb = art.for_song(g[0]["path"], 128)
                if pb is not None:
                    store[i][0] = pb
            return True
        GLib.idle_add(covers)

    def selected_rows(self):
        out = []
        for p in self.view.get_selected_items():
            out += self.store[p][2]
        return out

    def select_ids(self, ids):
        """Select the posters holding these videos."""
        ids = set(ids)
        self.view.unselect_all()
        for row in self.store:
            if any(r["id"] in ids for r in row[2]):
                self.view.select_path(row.path)
                self.view.scroll_to_path(row.path, False, 0, 0)

    def _press(self, v, ev):
        if ev.button == 3:
            p = v.get_path_at_pos(int(ev.x), int(ev.y))
            if p is not None and not v.path_is_selected(p):
                v.unselect_all()
                v.select_path(p)
            self.emit("context", ev)
            return True
        return False


class VideoGrid(Gtk.ScrolledWindow):
    """Movies and music videos as posters, one each; TV shows one poster a show (C12-03). Posters
    are the video's own cover, else a frame from it, made in the background. Signals:
    play(rows), open(rows) for a show's episodes, context(event)."""
    __gsignals__ = {"play": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
                    "open": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
                    "context": (GObject.SignalFlags.RUN_FIRST, None, (object,))}

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.store = Gtk.ListStore(GdkPixbuf.Pixbuf, str, object)
        self.view = Gtk.IconView(model=self.store)
        self.view.set_pixbuf_column(0)
        self.view.set_markup_column(1)
        self.view.set_item_width(170)
        self.view.set_selection_mode(Gtk.SelectionMode.MULTIPLE)
        self.view.connect("item-activated", self._activated)
        self.view.connect("button-press-event", self._press)
        self.add(self.view)
        self.section = "movies"
        self.tiles = []

    def set_rows(self, rows, section="movies"):
        self.section = section
        if section == "tv":
            groups = {}
            for r in rows:
                groups.setdefault((_get(r, "show") or r["album"] or "").lower(), []).append(r)
            self.tiles = [groups[k] for k in sorted(groups)]
        else:
            self.tiles = [[r] for r in rows]
        self.view.set_model(None)
        self.store.clear()
        ph = art.placeholder(150, self.win.dark)
        for g in self.tiles:
            r = g[0]
            if section == "tv":
                a = GLib.markup_escape_text(_get(r, "show") or r["album"] or "Unknown Show")
                n = len(g)
                b = "%d episode%s" % (n, "" if n == 1 else "s")
            else:
                a = GLib.markup_escape_text(r["title"] or "")
                b = GLib.markup_escape_text(r["artist"] or "" if section == "musicvideos" else
                                            str(r["year"]) if r["year"] else fmt_time(r["duration"]))
            self.store.insert_with_valuesv(-1, [0, 1, 2], [ph, "<b>%s</b>\n<small>%s</small>" % (a, b), g])
        self.view.set_model(self.store)
        self._gen = getattr(self, "_gen", 0) + 1
        gen, store = self._gen, self.store
        paths = [(i, g[0]["path"]) for i, g in enumerate(self.tiles)]

        def work():
            from . import video
            out = []
            for i, p in paths:
                if gen != self._gen:
                    return out
                try:
                    pb = video.poster(p, 150)
                except Exception:       # noqa: BLE001
                    pb = None
                if pb is not None:
                    GLib.idle_add(self._set_poster, gen, store, i, pb)
            return out
        import threading
        threading.Thread(target=work, daemon=True).start()

    def _set_poster(self, gen, store, i, pb):
        if gen == self._gen and i < len(store):
            store[i][0] = pb
        return False

    def _activated(self, v, p):
        g = self.store[p][2]
        self.emit("open" if self.section == "tv" else "play", g)

    def selected_rows(self):
        out = []
        for p in self.view.get_selected_items():
            out += self.store[p][2]
        return out

    def select_ids(self, ids):
        """Select the posters holding these videos."""
        ids = set(ids)
        self.view.unselect_all()
        for row in self.store:
            if any(r["id"] in ids for r in row[2]):
                self.view.select_path(row.path)
                self.view.scroll_to_path(row.path, False, 0, 0)

    def _press(self, v, ev):
        if ev.button == 3:
            p = v.get_path_at_pos(int(ev.x), int(ev.y))
            if p is not None and not v.path_is_selected(p):
                v.unselect_all()
                v.select_path(p)
            self.emit("context", ev)
            return True
        return False


class AlbumList(Gtk.ScrolledWindow):
    """iTunes' album list: each album's cover beside its songs."""
    __gsignals__ = {"play": (GObject.SignalFlags.RUN_FIRST, None, (object, int)),
                    "context": (GObject.SignalFlags.RUN_FIRST, None, (object,))}

    def __init__(self, win):
        super().__init__()
        self.win = win
        # a flat list (the album's row, then its songs) rather than a tree: expanding thousands of
        # albums made the view take minutes on a big library (C8-10)
        self.store = Gtk.ListStore(GdkPixbuf.Pixbuf, str, str, str, int, object)
        self.view = Gtk.TreeView(model=self.store)
        self.view.set_headers_visible(True)
        self.view.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        c0 = Gtk.TreeViewColumn("Album")
        pr = Gtk.CellRendererPixbuf()
        c0.pack_start(pr, False)
        c0.add_attribute(pr, "pixbuf", 0)
        tr = Gtk.CellRendererText()
        tr.set_property("ellipsize", Pango.EllipsizeMode.END)
        c0.pack_start(tr, True)
        c0.add_attribute(tr, "markup", 1)
        c0.set_fixed_width(300)
        c0.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        self.view.append_column(c0)
        for title, i, w in (("Name", 2, 260), ("Time", 3, 60)):
            r = Gtk.CellRendererText()
            r.set_property("ellipsize", Pango.EllipsizeMode.END)
            c = Gtk.TreeViewColumn(title, r, text=i)
            c.set_fixed_width(w)
            c.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            self.view.append_column(c)
        self.view.append_column(Gtk.TreeViewColumn(""))
        self.view.connect("row-activated", self._activated)
        self.view.connect("button-press-event", self._press)
        self.add(self.view)

    def set_rows(self, rows):
        self.view.set_model(None)       # filled detached, then shown: far quicker (C8-10)
        self.store.clear()
        groups, order = {}, []
        for r in rows:
            k = ((r["album_artist"] or r["artist"] or "").lower(), (r["album"] or "").lower())
            if k not in groups:
                groups[k] = []
                order.append(k)
            groups[k].append(r)
        ph = art.placeholder(64, self.win.dark)
        add = self.store.insert_with_valuesv
        for k in order:
            g = groups[k]
            r = g[0]
            head = "<b>%s</b>\n%s\n<small>%d songs, %s</small>" % (
                GLib.markup_escape_text(r["album"] or "Unknown Album"),
                GLib.markup_escape_text(r["album_artist"] or r["artist"] or ""), len(g),
                fmt_time(sum(x["duration"] or 0 for x in g)))
            add(-1, [0, 1, 2, 3, 4, 5], [ph, head, "", "", -1, g])
            for i, x in enumerate(g):
                add(-1, [2, 3, 4, 5], ["%s%s" % ("%d. " % x["track_no"] if x["track_no"] else "", x["title"] or ""),
                                       fmt_time(x["duration"]), i, g])
        self.view.set_model(self.store)
        # the covers come in afterwards, a few at a time, so the list shows at once
        self._art_gen = getattr(self, "_art_gen", 0) + 1
        gen, store = self._art_gen, self.store
        heads = []
        k = 0
        for key in order:
            heads.append(k)
            k += 1 + len(groups[key])

        def covers():
            if gen != self._art_gen:
                return False
            for _ in range(12):
                if not heads:
                    return False
                it = store.iter_nth_child(None, heads.pop(0))
                if it is None:
                    return False
                pb = art.for_song(store.get_value(it, 5)[0]["path"], 64)
                if pb is not None:
                    store.set_value(it, 0, pb)
            return True
        GLib.idle_add(covers)

    def _activated(self, v, path, col):
        row = self.store[path]
        self.emit("play", row[5], max(0, row[4]))

    def selected_rows(self):
        model, paths = self.view.get_selection().get_selected_rows()
        out, seen = [], set()
        for p in paths:
            row = model[p]
            items = row[5] if row[4] < 0 else [row[5][row[4]]]
            for x in items:
                if x["id"] not in seen:
                    seen.add(x["id"])
                    out.append(x)
        return out

    def _press(self, v, ev):
        if ev.button == 3:
            hit = v.get_path_at_pos(int(ev.x), int(ev.y))
            if hit and not v.get_selection().path_is_selected(hit[0]):
                v.get_selection().unselect_all()
                v.get_selection().select_path(hit[0])
            self.emit("context", ev)
            return True
        return False


class CoverFlow(Gtk.DrawingArea):
    """iTunes' Cover Flow (C3-21): the album covers in a row, the chosen one face on, the others
    turned away to the sides, with their reflections; click, scroll or the arrow keys to move.
    Signals: chosen(album rows) when an album comes to the front, play(album rows) on double-click."""
    __gsignals__ = {"chosen": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
                    "play": (GObject.SignalFlags.RUN_FIRST, None, (object,))}
    SIZE = 180

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.albums = []
        self.pos = 0.0          # where the row is drawn (animates toward self.index)
        self.index = 0
        self.set_size_request(-1, 300)
        self.set_can_focus(True)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK |
                        Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("draw", self._draw)
        self.connect("button-press-event", self._press)
        self.connect("scroll-event", self._scroll)
        self.connect("key-press-event", self._key)
        self._anim = None
        self._images = {}

    def set_rows(self, rows):
        groups, order = {}, []
        for r in rows:
            k = ((r["album_artist"] or r["artist"] or "").lower(), (r["album"] or "").lower())
            if k not in groups:
                groups[k] = []
                order.append(k)
            groups[k].append(r)
        self.albums = [groups[k] for k in sorted(order, key=lambda k: (k[1], k[0]))]
        self.index = min(self.index, max(0, len(self.albums) - 1))
        self.pos = float(self.index)
        self._images = {}
        self.queue_draw()

    def _surface(self, i):
        if i in self._images:
            return self._images[i]
        import cairo
        r = self.albums[i][0]
        pb = art.for_song(r["path"], self.SIZE) or art.placeholder(self.SIZE, self.win.dark)
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.SIZE, self.SIZE)
        cr = cairo.Context(s)
        Gdk.cairo_set_source_pixbuf(cr, pb, (self.SIZE - pb.get_width()) / 2, (self.SIZE - pb.get_height()) / 2)
        cr.paint()
        self._images[i] = s
        return s

    def go(self, i):
        if not self.albums:
            return
        i = max(0, min(len(self.albums) - 1, i))
        if i == self.index:
            return
        self.index = i
        self.emit("chosen", self.albums[i])
        if self._anim is None:
            self._anim = GLib.timeout_add(16, self._step)

    def _step(self):
        d = self.index - self.pos
        if abs(d) < 0.01:
            self.pos = float(self.index)
            self._anim = None
            self.queue_draw()
            return False
        self.pos += d * 0.22
        self.queue_draw()
        return True

    def _draw(self, w, cr):
        import cairo
        a = w.get_allocation()
        W, H = a.width, a.height
        dark = self.win.dark
        g = cairo.LinearGradient(0, 0, 0, H)
        if dark:
            g.add_color_stop_rgb(0, 0.10, 0.10, 0.10)
            g.add_color_stop_rgb(1, 0.0, 0.0, 0.0)
        else:
            g.add_color_stop_rgb(0, 0.16, 0.16, 0.17)
            g.add_color_stop_rgb(1, 0.02, 0.02, 0.02)
        cr.set_source(g)
        cr.paint()
        if not self.albums:
            return True
        S = self.SIZE
        cy = H * 0.42
        order = sorted(range(len(self.albums)), key=lambda i: -abs(i - self.pos))
        for i in order:
            off = i - self.pos
            if abs(off) > 9:
                continue
            t = min(1.0, abs(off))
            sign = 1 if off > 0 else -1
            # the front cover faces on; the others are turned, narrower and further back
            x = W / 2 + (off * S * 0.28 + (S * 0.55 * (1 if off > 0 else -1) * t))
            sx = 1.0 - 0.62 * t
            sc = 1.0 - 0.18 * t
            cr.save()
            cr.translate(x, cy)
            cr.scale(sc, sc)
            cr.transform(cairo.Matrix(sx, -0.18 * t * sign, 0, 1, 0, 0))   # turned away: narrower and slanted
            img = self._surface(i)
            cr.set_source_surface(img, -S / 2, -S / 2)
            cr.paint()
            # the reflection
            cr.scale(1, -1)
            cr.set_source_surface(img, -S / 2, -S / 2 - S)
            fade = cairo.LinearGradient(0, -S / 2 - S, 0, -S / 2)
            fade.add_color_stop_rgba(0, 0, 0, 0, 0.0)
            fade.add_color_stop_rgba(0.55, 0, 0, 0, 0.0)
            fade.add_color_stop_rgba(1, 0, 0, 0, 0.35)
            cr.mask(fade)
            cr.restore()
        r = self.albums[self.index][0]
        cr.set_source_rgb(0.94, 0.94, 0.94)
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(13)
        t1 = r["album"] or "Unknown Album"
        e = cr.text_extents(t1)
        cr.move_to(W / 2 - e.width / 2, H - 30)
        cr.show_text(t1)
        cr.set_source_rgb(0.7, 0.7, 0.7)
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(11)
        t2 = r["album_artist"] or r["artist"] or ""
        e = cr.text_extents(t2)
        cr.move_to(W / 2 - e.width / 2, H - 13)
        cr.show_text(t2)
        return True

    def hit(self, x):
        a = self.get_allocation()
        off = (x - a.width / 2) / (self.SIZE * 0.5)
        if abs(off) < 1:
            return self.index
        return self.index + int(off / abs(off)) * (1 + int((abs(off) - 1) / 0.56))

    def _press(self, w, ev):
        self.grab_focus()
        i = self.hit(ev.x)
        if ev.type == Gdk.EventType._2BUTTON_PRESS and i == self.index and self.albums:
            self.emit("play", self.albums[self.index])
            return True
        self.go(i)
        return True

    def _scroll(self, w, ev):
        d = ev.direction
        if d in (Gdk.ScrollDirection.DOWN, Gdk.ScrollDirection.RIGHT):
            self.go(self.index + 1)
        elif d in (Gdk.ScrollDirection.UP, Gdk.ScrollDirection.LEFT):
            self.go(self.index - 1)
        elif d == Gdk.ScrollDirection.SMOOTH:
            ok, dx, dy = ev.get_scroll_deltas()
            v = dx if abs(dx) > abs(dy) else dy
            if abs(v) > 0.3:
                self.go(self.index + (1 if v > 0 else -1))
        return True

    def _key(self, w, ev):
        if ev.keyval in (Gdk.KEY_Right, Gdk.KEY_Down):
            self.go(self.index + 1)
            return True
        if ev.keyval in (Gdk.KEY_Left, Gdk.KEY_Up):
            self.go(self.index - 1)
            return True
        if ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and self.albums:
            self.emit("play", self.albums[self.index])
            return True
        return False


def _children(store):
    it = store.get_iter_first()
    while it is not None:
        yield it
        it = store.iter_next(it)
