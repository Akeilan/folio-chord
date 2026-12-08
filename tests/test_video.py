"""Engine tests for video (C12): reading a video's kind, show, season and episode; video folders
and only they bring videos in; the sections; Smart Playlists and Library Sharing stay music; a video
plays with its picture and its subtitles, and is never joined gaplessly to a song."""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
sys.path.insert(0, HERE)
os.environ.setdefault("BPSS_MUSIC_AUDIOSINK", "fakesink")
os.environ["BPSS_MUSIC_VIDEOSINK"] = "fakesink"
os.environ["BPSS_MUSIC_NO_KEYRING"] = "1"
TMP = tempfile.mkdtemp(prefix="chord-video-")
os.environ["XDG_CONFIG_HOME"] = os.path.join(TMP, "config")
os.environ["XDG_CACHE_HOME"] = os.path.join(TMP, "cache")
import gi  # noqa: E402
gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402
Gst.init(None)
import mkaudio  # noqa: E402
import mkvideo  # noqa: E402
from bpss_music import library as L, player, sharing, video  # noqa: E402

FAILS = []
N = [0]


def check(ok, what, info=None):
    N[0] += 1
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or info is None else "  -- %r" % (info,)))
    sys.stdout.flush()
    if not ok:
        FAILS.append(what)


V = mkvideo.make(os.path.join(TMP, "videos"))
MUSIC = os.path.join(TMP, "music")
mkaudio.make(MUSIC, 1.5)

# ---------------------------------------------------------------- reading a video (C12-01)
m = video.read(V["movie"])
check((m["media"], m["title"], m["year"]) == ("movie", "Big Test Movie", 2019), "a film's name gives its title and year",
      (m["media"], m["title"], m["year"]))
check(m["width"] == 320 and m["height"] == 180 and 2.5 < m["duration"] < 3.5, "its size and length", (m["width"], m["height"], m["duration"]))
e = video.read(V["episode"])
check((e["media"], e["show"], e["season"], e["episode"], e["title"]) == ("tv", "Testing Show", 2, 5, "The Pilot"),
      "S02E05 in a name makes a TV episode", (e["media"], e["show"], e["season"], e["episode"], e["title"]))
t = video.read(V["tagged"])
check((t["media"], t["show"], t["season"], t["episode"], t["title"]) == ("tv", "Tagged Show", 1, 3, "Atoms Episode")
      and t["description"].startswith("An episode"), "an M4V's own iTunes tags win over its name",
      (t["media"], t["show"], t["season"], t["episode"], t["title"]))
check(video.artwork(V["tagged"]) is not None, "its cover is read")
c = video.read(V["clip"])
check((c["media"], c["artist"], c["title"]) == ("musicvideo", "Some Band", "Loud Song"), "a Music Videos folder makes music videos",
      (c["media"], c["artist"], c["title"]))
s = video.read(V["season"])
check((s["media"], s["show"], s["season"], s["episode"], s["title"]) == ("tv", "Folder Show", 3, 7, "Deep Dive"),
      "Show/Season 3/07 Name.webm makes an episode", (s["media"], s["show"], s["season"], s["episode"], s["title"]))
try:
    video.read(V["audio"])
    refused = False
except ValueError:
    refused = True
check(refused and video.is_video(V["movie"]) and not video.is_video(V["audio"]), "a song isn't a video")
png = video.frame(V["episode"])
check(png and png[:4] == b"\x89PNG", "a frame from a video for its poster")
check(player.subtitle_file(V["subs"]) and player.subtitle_file(V["subs"]).endswith(".srt") and not player.subtitle_file(V["movie"]),
      "the .srt beside a film is found")

# ---------------------------------------------------------------- the library (C12-02)
lib = L.Library(os.path.join(TMP, "lib", "library.db"))
lib.add_folder(MUSIC)
lib.add_folder(os.path.dirname(V["movie"]))       # a music folder holding videos brings in its song only
lib.scan()
songs = lib.tracks()
check(not any(video.is_video(r["path"]) for r in songs) and not lib.videos(), "videos in a music folder stay out, as before",
      len(lib.videos()))
lib.remove_folder(os.path.dirname(V["movie"]))
lib.add_video_folder(os.path.dirname(V["movie"]))
lib.scan()
check(sorted(r["title"] for r in lib.videos("movies")) == ["Big Test Movie", "Subtitled Film"], "Movies",
      [r["title"] for r in lib.videos("movies")])
check([(r["show"], r["season"], r["episode"]) for r in lib.videos("tv")] ==
      [("Folder Show", 3, 7), ("Tagged Show", 1, 3), ("Testing Show", 2, 5)], "TV Shows, in show, season and episode order",
      [(r["show"], r["season"], r["episode"]) for r in lib.videos("tv")])
check([r["title"] for r in lib.videos("musicvideos")] == ["Loud Song"], "Music Videos")
check(not any((r["media"] or "song") != "song" for r in lib.tracks()), "Music is songs only")
n_before = len(lib.tracks())
check(not any(r["title"] == "Big Test Movie" for r in lib.tracks()), "the songs hold no video")
one = os.path.join(TMP, "one-off.mkv")
import shutil  # noqa: E402
shutil.copy(V["movie"], one)
tid = lib.add_file(one)
check(tid is None, "a video file outside a video folder isn't taken as a song")
tid = lib.add_file(one, as_video=True)
check(tid and lib.track(tid)["media"] == "movie", "but comes in as a video when added by hand")
check(len(lib.tracks()) == n_before, "and Music doesn't count it")
gone = lib.videos_only_in(os.path.dirname(V["movie"]))
check(len(gone) == 6, "the videos a video folder holds, to offer to remove with it", len(gone))

# Get Info on a file mutagen can't write: the library keeps the change through a folder check
mid = [r["id"] for r in lib.videos("movies") if r["title"] == "Big Test Movie"][0]
lib.put("video_set:%d" % mid, "1")
lib.update([mid], media="tv", show="Kept Show", season=2, episode=1, album="Kept Show")
lib.scan()
r = lib.track(mid)
check((r["media"], r["show"], r["season"]) == ("tv", "Kept Show", 2), "a change the file can't hold is kept by the library",
      (r["media"], r["show"], r["season"]))
lib.update([mid], media="movie", show="", season=0, episode=0, album="")

# ---------------------------------------------------------------- Smart Playlists and sharing stay music
all_spec = {"match": "all", "rules": [["duration", "greater", 0]]}
rows = lib.smart_tracks(all_spec)
check(rows and all(r["media"] == "song" for r in rows), "a Smart Playlist is songs unless it asks for a Media Kind")
vid_spec = {"match": "all", "rules": [["media", "is", "tv"]]}
check(sorted(r["show"] for r in lib.smart_tracks(vid_spec)) == ["Folder Show", "Tagged Show", "Testing Show"],
      "Media Kind is TV Show", [r["show"] for r in lib.smart_tracks(vid_spec)])
not_spec = {"match": "all", "rules": [["media", "is not", "song"]]}
check(len(lib.smart_tracks(not_spec)) == len(lib.videos()), "Media Kind is not Music: the videos")
share = sharing.Share(lib, name="t", port=0)
check(all(t_["id"] not in {v["id"] for v in lib.videos()} for t_ in share.tracks()), "Library Sharing offers no videos")
check(share.path_of(mid) is None, "and serves no video's file")
pid = lib.new_playlist("mixed", tracks=[songs[0]["id"], mid])
check(share.playlist(pid) == [songs[0]["id"]], "a shared playlist leaves its videos at home")

# ---------------------------------------------------------------- playing (C12-04, C12-05)
eng = player.Engine()
events = []
# "video" is recorded as whether a picture is showing (the tests' fakesink has no widget to pass)
eng.listen(lambda ev, v: events.append((ev, eng.showing_video if ev == "video" else v if not isinstance(v, dict) else v.get("title"))))


def spin(secs, until=None):
    ctx = GLib.MainContext.default()
    end = time.time() + secs
    while time.time() < end:
        while ctx.pending():
            ctx.iteration(False)
        if until and until():
            return True
        time.sleep(0.01)
    return bool(until and until())


def vitem(path, **kw):
    r = [x for x in lib.q("select * from tracks where path=?", (path,))][0]
    d = {"kind": "song", "uri": player.uri_of(path), "title": r["title"], "id": r["id"], "duration": r["duration"],
         "rg": None, "path": path, "video": (r["media"] or "song") != "song"}
    d.update(kw)
    return d


song = dict(vitem(songs[0]["path"]))
eng.play(vitem(V["episode"]))
spin(5, lambda: eng.state == "playing")
vids = [v for e_, v in events if e_ == "video"]
check(eng.state == "playing" and vids == [True], "a video plays and its picture is offered to the window", vids)
check(eng.cur.pb.get_property("n-video") == 1, "with its picture")
eng.stop()
check([v for e_, v in events if e_ == "video"][-1] is False, "stopping takes the picture away")
events.clear()
# a song, then a video, then a song: each change waits for the end, no gapless join
queue = [vitem(V["clip"]), song]
eng.play(song, lambda: queue.pop(0) if queue else None)
ok = spin(20, lambda: ("state", "stopped") in events)
tracks = [v for e_, v in events if e_ == "track"]
check(ok and tracks == [song["title"], "Loud Song", song["title"]], "song, music video, song: all three play", tracks)
vev = [v for e_, v in events if e_ == "video"]
check(len(vev) >= 2 and vev[0] is True and vev[-1] is False, "the picture comes for the video and goes after it", vev)
check([v for e_, v in events if e_ == "eos"] == tracks, "each end reported once")
# crossfade never blends into a picture
events.clear()
eng.crossfade = 0.8
queue = [vitem(V["clip"])]
eng.play(song, lambda: queue.pop(0) if queue else None)
ok = spin(20, lambda: ("state", "stopped") in events)
check(ok and [v for e_, v in events if e_ == "track"] == [song["title"], "Loud Song"], "crossfade waits for a video")
eng.crossfade = 0
# subtitles
events.clear()
eng.play(vitem(V["subs"]))
spin(5, lambda: eng.state == "playing")
spin(0.5)
check(eng.text_tracks() and eng.current_text() == 0, "subtitles from the .srt, on", (eng.text_tracks(), eng.current_text()))
eng.set_text(-1)
silent = []
it = eng.cur.pb.iterate_recurse()
while True:
    r_, el = it.next()
    if r_ != Gst.IteratorResult.OK:
        break
    if el.get_factory() and el.get_factory().get_name() in ("subtitleoverlay", "textoverlay"):
        silent.append(el.get_property("silent"))
check(eng.current_text() == -1 and silent and all(silent), "subtitles off hides them", silent)
eng.set_text(0)
check(eng.current_text() == 0 and eng.text_tracks(), "and on again")
check(len(eng.audio_tracks()) == 1, "one sound track", eng.audio_tracks())
eng.stop()
print("%d checks, %d failed" % (N[0], len(FAILS)))
print("all passed" if not FAILS else "FAILS: " + "; ".join(FAILS))
sys.stdout.flush()
os._exit(1 if FAILS else 0)
