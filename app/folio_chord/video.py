"""Videos in the library (C12-01): movies, TV episodes, music videos and home videos, from the
video folders the library is given (C12-02). What a file is comes from its own tags where it has
them (the MP4 "media kind" and TV atoms iTunes writes), else from its name and folder: "Show
S01E02", "Show 1x02", or a "Season 2" folder under the show's. A file that says nothing is a
movie; Get Info changes it (C12-06).

  is_video(path)          by its ending
  read(path)              the library's fields for it (see FIELDS below), "media" among them
  artwork(path)           (bytes, mime) of its own cover, or None
  poster(path, size)      a GdkPixbuf: its cover, else a frame from a tenth of the way in, kept in
                          the cache so it is made once
  write(path, changes)    title, artist, genre, year, comments, media, show, season, episode into
                          MP4/M4V/MOV files; other kinds keep them in the library only
"""
import hashlib
import os
import re

EXTENSIONS = (".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".ogv", ".mpg", ".mpeg", ".wmv", ".ts", ".m2ts",
              ".mts", ".flv", ".3gp", ".divx")
MEDIA = ("movie", "tv", "musicvideo", "home")
MEDIA_NAMES = {"movie": "Movie", "tv": "TV Show", "musicvideo": "Music Video", "home": "Home Video", "song": "Music"}
# the MP4 "stik" atom (media kind) iTunes writes
_STIK = {0: "movie", 9: "movie", 6: "musicvideo", 10: "tv"}
_STIK_OF = {"movie": 9, "musicvideo": 6, "tv": 10, "home": 0}
# words release names carry that aren't the title
_JUNK = re.compile(r"\b(480p|576p|720p|1080p|1080i|2160p|4k|uhd|hdr|hdr10|x264|x265|h264|h265|hevc|xvid|divx|"
                   r"bluray|blu-ray|brrip|bdrip|dvdrip|webrip|web-dl|webdl|web|hdtv|aac|ac3|dts|5\.1|repack|proper|"
                   r"extended|remastered|unrated|multi|subs?)\b.*$", re.I)
_TV = re.compile(r"^(?P<show>.*?)[\s._-]*[sS](?P<season>\d{1,2})[\s._-]*[eE](?P<episode>\d{1,3})(?P<rest>.*)$")
_TVX = re.compile(r"^(?P<show>.*?)[\s._-]+(?P<season>\d{1,2})x(?P<episode>\d{1,3})(?P<rest>.*)$")
_SEASON_DIR = re.compile(r"^(season|series|staffel|saison|temporada)[\s._-]*(\d{1,2})$", re.I)
_YEAR = re.compile(r"[\s._(\[-]((?:19|20)\d{2})[\s._)\]-]|[\s._(\[-]((?:19|20)\d{2})$")


def is_video(path):
    return path.lower().endswith(EXTENSIONS)


def _tidy(s):
    """A name out of a file name: dots and underscores as spaces, release words cut off."""
    s = re.sub(r"[._]+", " ", s or "")
    s = _JUNK.sub("", s)
    s = re.sub(r"[\[(]\s*[\])]", "", s)
    s = re.sub(r"\s+-\s*$", "", s)
    return re.sub(r"\s{2,}", " ", s).strip(" -")


def from_name(path):
    """What a file's name and folders say: {"media", "title", "show", "season", "episode", "year"}."""
    base = os.path.splitext(os.path.basename(path))[0]
    folder = os.path.basename(os.path.dirname(path))
    above = os.path.basename(os.path.dirname(os.path.dirname(path)))
    out = {}
    m = _TV.match(base) or _TVX.match(base)
    if m:
        show = _tidy(m.group("show"))
        rest = _tidy(m.group("rest"))
        sd = _SEASON_DIR.match(folder)
        if not show:
            show = _tidy(above if sd else folder)
        out.update(media="tv", show=show, season=int(m.group("season")), episode=int(m.group("episode")),
                   title=rest or "Episode %d" % int(m.group("episode")))
        return out
    sd = _SEASON_DIR.match(folder)
    if sd:
        # "Show/Season 2/03 Name.mkv"
        n = re.match(r"^(?:e|ep|episode)?\s*(\d{1,3})\b[\s._-]*(.*)$", base, re.I)
        out.update(media="tv", show=_tidy(above), season=int(sd.group(2)),
                   episode=int(n.group(1)) if n else 0, title=_tidy(n.group(2)) if n and n.group(2) else _tidy(base))
        return out
    y = _YEAR.search(" " + base + " ")
    title = base
    if y:
        out["year"] = int(y.group(1) or y.group(2))
        title = base[:max(0, y.start() - 1)] or base
    out["title"] = _tidy(title) or base
    low = path.lower()
    if "music video" in low or "musicvideo" in low or "music-video" in low:
        out["media"] = "musicvideo"
        a = re.match(r"^(.+?)\s+-\s+(.+)$", out["title"])
        if a:
            out["artist"], out["title"] = a.group(1), a.group(2)
    elif "home video" in low or "home-video" in low:
        out["media"] = "home"
    return out


def _discover(path):
    import gi
    gi.require_version("Gst", "1.0")
    gi.require_version("GstPbutils", "1.0")
    from gi.repository import Gst, GstPbutils
    Gst.init(None)
    d = GstPbutils.Discoverer.new(15 * Gst.SECOND)
    info = d.discover_uri(Gst.filename_to_uri(os.path.abspath(path)))
    vids = [v for v in info.get_video_streams() if not v.is_image()]
    if not vids:
        raise ValueError("no picture in %s" % os.path.basename(path))
    v = vids[0]
    aud = info.get_audio_streams()
    t = {"duration": (info.get_duration() or 0) / float(Gst.SECOND), "width": v.get_width(), "height": v.get_height(),
         "bitrate": int(((v.get_bitrate() or 0) + sum(a.get_bitrate() or 0 for a in aud)) / 1000),
         "sample_rate": aud[0].get_sample_rate() if aud else 0, "channels": aud[0].get_channels() if aud else 0,
         "audio_tracks": len(aud), "subtitle_tracks": len(info.get_subtitle_streams())}
    tl = info.get_tags()
    if tl is not None:
        for key, tag in (("title", Gst.TAG_TITLE), ("artist", Gst.TAG_ARTIST), ("album", Gst.TAG_ALBUM),
                         ("genre", Gst.TAG_GENRE), ("comments", Gst.TAG_COMMENT), ("show", Gst.TAG_SHOW_NAME),
                         ("description", Gst.TAG_DESCRIPTION)):
            ok, s = tl.get_string(tag)
            if ok and s:
                t[key] = s
        for key, tag in (("season", Gst.TAG_SHOW_SEASON_NUMBER), ("episode", Gst.TAG_SHOW_EPISODE_NUMBER)):
            ok, n = tl.get_uint(tag)
            if ok and n:
                t[key] = int(n)
        # no year from the date tag: muxers put the day the file was made there, not the film's year
        t["has_art"] = bool(tl.get_sample(Gst.TAG_IMAGE)[0] or tl.get_sample(Gst.TAG_PREVIEW_IMAGE)[0])
    return t


def _mp4(path):
    """What iTunes' MP4 atoms say: media kind, show, season, episode, description, cover."""
    try:
        from mutagen.mp4 import MP4
        f = MP4(path)
    except Exception:       # noqa: BLE001
        return {}
    tg = f.tags or {}
    out = {}

    def first(k):
        v = tg.get(k)
        return v[0] if isinstance(v, list) and v else v
    for key, atom in (("title", "\xa9nam"), ("artist", "\xa9ART"), ("album", "\xa9alb"), ("genre", "\xa9gen"),
                      ("show", "tvsh"), ("comments", "\xa9cmt"), ("description", "desc")):
        v = first(atom)
        if v:
            out[key] = str(v)
    long_desc = first("ldes")
    if long_desc:
        out["description"] = str(long_desc)
    y = first("\xa9day")
    m = re.search(r"\d{4}", str(y or ""))
    if m:
        out["year"] = int(m.group(0))
    for key, atom in (("season", "tvsn"), ("episode", "tves")):
        v = first(atom)
        if isinstance(v, int) and v:
            out[key] = v
    stik = first("stik")
    if isinstance(stik, int) and stik in _STIK:
        out["media"] = _STIK[stik]
    elif out.get("show"):
        out["media"] = "tv"
    out["has_art"] = bool(tg.get("covr"))
    return out


def _kind(path):
    ext = os.path.splitext(path)[1].lower()
    return {".mp4": "MPEG-4 video file", ".m4v": "MPEG-4 video file", ".mov": "QuickTime movie file",
            ".mkv": "Matroska video file", ".webm": "WebM video file", ".avi": "AVI video file",
            ".ogv": "Ogg video file", ".wmv": "Windows Media video file", ".flv": "Flash video file",
            ".3gp": "3GP video file"}.get(ext, "Video file")


def read(path):
    """The library's fields for a video file. Raises ValueError when it holds no picture."""
    d = _discover(path)
    t = from_name(path)
    if path.lower().endswith((".mp4", ".m4v", ".mov")):
        t.update({k: v for k, v in _mp4(path).items() if v not in (None, "")})
    for k in ("title", "artist", "album", "genre", "year", "show", "season", "episode", "comments", "description"):
        if d.get(k) and not t.get(k):
            t[k] = d[k]
    if d.get("show") and t.get("media") in (None, "movie"):
        t["media"] = "tv"
    media = t.get("media") or "movie"
    desc = t.get("description") or ""
    return {"title": t.get("title") or os.path.splitext(os.path.basename(path))[0], "artist": t.get("artist") or "",
            "album_artist": "", "album": t.get("album") or (t.get("show") if media == "tv" else "") or "",
            "genre": t.get("genre") or "", "composer": "", "year": int(t.get("year") or 0),
            "track_no": int(t.get("episode") or 0), "track_count": 0, "disc_no": int(t.get("season") or 0),
            "disc_count": 0, "comments": t.get("comments") or "", "compilation": False, "bpm": 0, "grouping": "",
            "rg_track": None, "rg_album": None, "duration": d["duration"], "bitrate": d["bitrate"],
            "sample_rate": d["sample_rate"], "channels": d["channels"], "kind": _kind(path),
            "has_art": bool(t.get("has_art") or d.get("has_art")),
            "media": media, "show": t.get("show") or "", "season": int(t.get("season") or 0),
            "episode": int(t.get("episode") or 0), "description": desc,
            "width": d["width"], "height": d["height"]}


def artwork(path):
    """(bytes, mime) of the video's own cover (MP4 covr, or a Matroska cover attachment), or None."""
    if path.lower().endswith((".mp4", ".m4v", ".mov")):
        try:
            from mutagen.mp4 import MP4, MP4Cover
            c = (MP4(path).tags or {}).get("covr")
            if c:
                return bytes(c[0]), "image/png" if c[0].imageformat == MP4Cover.FORMAT_PNG else "image/jpeg"
        except Exception:       # noqa: BLE001
            pass
        return None
    try:
        import gi
        gi.require_version("Gst", "1.0")
        gi.require_version("GstPbutils", "1.0")
        from gi.repository import Gst, GstPbutils
        Gst.init(None)
        info = GstPbutils.Discoverer.new(10 * Gst.SECOND).discover_uri(Gst.filename_to_uri(os.path.abspath(path)))
        tl = info.get_tags()
        for tag in (Gst.TAG_IMAGE, Gst.TAG_PREVIEW_IMAGE):
            ok, sample = tl.get_sample(tag) if tl is not None else (False, None)
            if ok:
                buf = sample.get_buffer()
                ok, mi = buf.map(Gst.MapFlags.READ)
                data = bytes(mi.data)
                buf.unmap(mi)
                caps = sample.get_caps()
                return data, caps.get_structure(0).get_name() if caps else "image/jpeg"
    except Exception:       # noqa: BLE001
        pass
    return None


def frame(path, at=0.1, width=480):
    """A frame of the video, a share `at` of the way in (at most five minutes), as PNG bytes."""
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
    Gst.init(None)
    uri = Gst.filename_to_uri(os.path.abspath(path))
    p = Gst.parse_launch("uridecodebin uri=\"%s\" name=d d. ! queue ! videoconvert ! videoscale "
                         "! video/x-raw,format=RGB,width=%d,pixel-aspect-ratio=1/1 ! appsink name=s sync=false max-buffers=1"
                         % (uri.replace('"', '\\"'), int(width)))
    s = p.get_by_name("s")
    try:
        p.set_state(Gst.State.PAUSED)
        if p.get_state(10 * Gst.SECOND)[0] == Gst.StateChangeReturn.FAILURE:
            return None
        ok, dur = p.query_duration(Gst.Format.TIME)
        if ok and dur > 0:
            p.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT,
                          int(min(dur * at, 300 * Gst.SECOND)))
            p.get_state(10 * Gst.SECOND)
        sample = s.emit("try-pull-preroll", 10 * Gst.SECOND)
        if sample is None:
            return None
        st = sample.get_caps().get_structure(0)
        w, h = st.get_value("width"), st.get_value("height")
        buf = sample.get_buffer()
        ok, mi = buf.map(Gst.MapFlags.READ)
        data = bytes(mi.data)
        buf.unmap(mi)
    finally:
        p.set_state(Gst.State.NULL)
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib
    stride = len(data) // h if h else 0
    pb = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(data), GdkPixbuf.Colorspace.RGB, False, 8, w, h, stride)
    ok, png = pb.save_to_bufferv("png", [], [])
    return bytes(png) if ok else None


def poster(path, size=128):
    """A picture for the video: its cover, else a frame (kept in the cache), else None."""
    from . import art
    a = artwork(path)
    if a:
        return art._from_bytes(a[0], size)
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = hashlib.sha1(("%s|%s|%s" % (path, st.st_mtime, st.st_size)).encode("utf-8", "surrogateescape")).hexdigest()
    f = os.path.join(art.cache_dir(), "frame-%s.png" % key)
    if not os.path.exists(f):
        try:
            png = frame(path)
        except Exception:       # noqa: BLE001
            png = None
        if not png:
            return None
        with open(f + ".tmp", "wb") as fh:
            fh.write(png)
        os.replace(f + ".tmp", f)
    with open(f, "rb") as fh:
        return art._from_bytes(fh.read(), size)


def write(path, changes):
    """Write title, artist, album, genre, year, comments, media, show, season, episode and
    description into an MP4/M4V/MOV file. Returns True when written, False for other kinds (the
    library keeps the change then)."""
    if not path.lower().endswith((".mp4", ".m4v", ".mov")):
        return False
    from mutagen.mp4 import MP4
    f = MP4(path)
    if f.tags is None:
        f.add_tags()
    tg = f.tags
    for key, atom in (("title", "\xa9nam"), ("artist", "\xa9ART"), ("album", "\xa9alb"), ("genre", "\xa9gen"),
                      ("comments", "\xa9cmt"), ("show", "tvsh"), ("description", "ldes")):
        if key in changes:
            v = changes[key]
            if v in (None, ""):
                tg.pop(atom, None)
            else:
                tg[atom] = [str(v)]
    if "year" in changes:
        if changes["year"]:
            tg["\xa9day"] = [str(int(changes["year"]))]
        else:
            tg.pop("\xa9day", None)
    for key, atom in (("season", "tvsn"), ("episode", "tves")):
        if key in changes:
            if changes[key]:
                tg[atom] = [int(changes[key])]
            else:
                tg.pop(atom, None)
    if changes.get("media") in _STIK_OF:
        tg["stik"] = [_STIK_OF[changes["media"]]]
    f.save()
    return True


def set_artwork(path, data, mime):
    """Cover artwork into an MP4/M4V/MOV file (None removes it). False for other kinds."""
    if not path.lower().endswith((".mp4", ".m4v", ".mov")):
        return False
    from mutagen.mp4 import MP4, MP4Cover
    f = MP4(path)
    if f.tags is None:
        f.add_tags()
    if data is None:
        f.tags.pop("covr", None)
    else:
        fmt = MP4Cover.FORMAT_PNG if "png" in (mime or "") else MP4Cover.FORMAT_JPEG
        f.tags["covr"] = [MP4Cover(data, imageformat=fmt)]
    f.save()
    return True
