"""Engine tests for Backlog 11: passcode guessing, long names, Matroska and WMA numbers, ranges
asked of the shared library and the speaker server, accents in searches, linked and mislabelled
files, playlists with line breaks in names."""
import http.client
import os
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
sys.path.insert(0, HERE)
os.environ.setdefault("FOLIO_CHORD_AUDIOSINK", "fakesink")
os.environ["FOLIO_CHORD_NO_KEYRING"] = "1"
TMP = tempfile.mkdtemp(prefix="chord-b11-")
os.environ["XDG_CONFIG_HOME"] = os.path.join(TMP, "config")
import gi  # noqa: E402
gi.require_version("Gst", "1.0")
from gi.repository import Gst  # noqa: E402
Gst.init(None)
import mkaudio  # noqa: E402
from folio_chord import cast, cd, library as L, organize, sharing, tags  # noqa: E402

FAILS = []
N = [0]


def check(ok, what, info=None):
    N[0] += 1
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or info is None else "  -- %r" % (info,)))
    sys.stdout.flush()
    if not ok:
        FAILS.append(what)


def gst_make(path, enc, secs=2.0):
    n = int(secs * 44100 / 1024) + 1
    p = Gst.parse_launch("audiotestsrc num-buffers=%d samplesperbuffer=1024 volume=0.3 ! audio/x-raw,rate=44100,channels=2 ! "
                         "audioconvert ! audioresample ! %s ! filesink name=out" % (n, enc))
    p.get_by_name("out").set_property("location", path)
    p.set_state(Gst.State.PLAYING)
    m = p.get_bus().timed_pop_filtered(30 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
    p.set_state(Gst.State.NULL)
    return m is not None and m.type == Gst.MessageType.EOS


def raw(port, path, headers=None, method="GET"):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request(method, path, headers=headers or {})
    r = c.getresponse()
    body = r.read()
    c.close()
    return r.status, dict((k.lower(), v) for k, v in r.getheaders()), body


music = os.path.join(TMP, "music")
songs = mkaudio.make(music, 2.0)
lib = L.Library(os.path.join(TMP, "lib", "library.db"))
lib.add_folder(music)
lib.scan()
rows = lib.q("select * from tracks order by id")

# ---------------------------------------------------------------- C11-01 passcode guessing
share = sharing.Share(lib, name="Locked", passcode="right-code", port=0, host="127.0.0.1")
port = share.start()
codes = []
for i in range(8):
    try:
        sharing.Remote("127.0.0.1", port, passcode="wrong%d" % i).tracks()
        codes.append(200)
    except urllib.error.HTTPError as e:
        codes.append(e.code)
check(codes[:5] == [403] * 5 and 429 in codes[5:], "C11-01: after five wrong passcodes the library makes you wait", codes)
st, hd, _ = raw(port, "/folio/tracks", {sharing.PASS_HEADER: "right-code"})
check(st == 429 and int(hd.get("retry-after", "0")) >= 1, "C11-01: even the right one waits its turn, and says how long", (st, hd.get("retry-after")))
share.doorman.right("127.0.0.1")
check(len(sharing.Remote("127.0.0.1", port, passcode="right-code").tracks()) == len(rows),
      "C11-01: once the wait is over the right passcode opens it")
d = sharing.Doorman()
for _ in range(20):
    d.wrong("x")
check(0 < d.wait_left("x") <= sharing.MAX_WAIT, "C11-01: the wait grows but never past five minutes", d.wait_left("x"))
check(sharing.MIN_PASSCODE == 6, "C11-01: a passcode is at least six characters")
share.stop()

# ---------------------------------------------------------------- C11-07 ranges and odd requests
share = sharing.Share(lib, name="Open", port=0, host="127.0.0.1")
port = share.start()
tid = rows[0]["id"]
size = os.path.getsize(rows[0]["path"])
whole = open(rows[0]["path"], "rb").read()
st, hd, body = raw(port, "/folio/stream/%d" % tid, {"Range": "bytes=-100"})
check(st == 206 and body == whole[-100:] and hd.get("content-range") == "bytes %d-%d/%d" % (size - 100, size - 1, size),
      "C11-07: “the last 100 bytes” gives the last 100 bytes", (st, len(body), hd.get("content-range")))
st, hd, body = raw(port, "/folio/stream/%d" % tid, {"Range": "bytes=10-19"})
check(st == 206 and body == whole[10:20], "C11-07: a middle piece is that piece", (st, len(body)))
st, hd, body = raw(port, "/folio/stream/%d" % tid, {"Range": "bytes=%d-" % (size + 5)})
check(st == 416 and hd.get("content-range") == "bytes */%d" % size and hd.get("content-length") == "0",
      "C11-07: a range past the end is refused with the size, and no body", (st, hd))
st, hd, body = raw(port, "/folio/stream/%d" % tid, {"Range": "bytes=abc"})
check(st == 200 and body == whole, "C11-07: a range that makes no sense gets the whole song, not an error", (st, len(body)))
st, _h, _b = raw(port, "/folio/stream/99999999999999999999999")
check(st == 404, "C11-07: a song number too big for the library is just not found", st)
st, hd, body = raw(port, "/folio/tracks", method="HEAD")
check(st == 200 and body == b"", "C11-07: HEAD asks without getting a body", (st, len(body)))
check(sharing.parse_range("bytes=-0", 100) == "bad" and sharing.parse_range("bytes=5-2", 100) == "bad"
      and sharing.parse_range("bytes=90-500", 100) == (90, 99) and sharing.parse_range(None, 100) is None,
      "C11-07: ranges are read the way HTTP means them")
share.stop()

# ---------------------------------------------------------------- C11-12 the speaker server
srv = cast.Server(port=0)
srv.port = 0
from http.server import ThreadingHTTPServer  # noqa: E402,F401
srv.start()
srv.port = srv.httpd.server_address[1] if srv.httpd else 0
url = srv.serve(rows[0]["path"])
token = url.rsplit("/", 1)[1]
st, _h, body = raw(srv.port, "/" + token)
check(st == 200 and body == whole, "C11-12: the speaker's address gives the song", st)
st, _h, _b = raw(srv.port, "/song")
check(st == 404, "C11-12: a guessed address gives nothing", st)
st, _h, _b = raw(srv.port, "/" + token.replace(token[6:10], "0000"))
check(st == 404, "C11-12: nor does a near miss", st)
srv.serve(rows[1]["path"])
st, _h, _b = raw(srv.port, "/" + token)
check(st == 404, "C11-12: the last song's address stops working when the next one starts", st)
st, hd, body = raw(srv.port, "/" + srv.token, {"Range": "bytes=-50"})
check(st == 206 and len(body) == 50, "C11-12: speakers can ask for a piece too", (st, len(body)))
srv.allowed = {"192.0.2.55"}
st, _h, _b = raw(srv.port, "/" + srv.token)
check(st == 403, "C11-12: another computer can't fetch the song", st)
check("127.0.0.1" in (cast.speaker_addresses("http://127.0.0.1:1400/desc.xml") or ()),
      "C11-12: a speaker's own address is the one allowed")
srv.stop()

# ---------------------------------------------------------------- C11-02 long names
src = os.path.join(TMP, "long")
os.makedirs(src)
p = os.path.join(src, "a.flac")
shutil.copy(songs["Blue Train"], p)
jp = "長い曲名" * 30         # 120 letters, 360 bytes
info = {"title": jp, "artist": "歌手" * 70, "album": "アルバム" * 40, "track_no": 3}
dest = organize.place(os.path.join(TMP, "org"), info, ".flac")
check(all(len(x.encode()) <= 255 for x in dest.split("/")), "C11-02: every part of a long Japanese name fits the disk",
      [len(x.encode()) for x in dest.split("/")])
check(os.path.basename(dest).startswith("03 長い") and dest.endswith(".flac"), "C11-02: the number and ending are kept", os.path.basename(dest))
organize._move(p, dest)
check(os.path.exists(dest), "C11-02: the song moves to its long name")
blocked = os.path.join(TMP, "org2", "Artist", "Album", "x" * 300 + ".flac")
try:
    organize._move(dest, blocked)
    check(False, "C11-02: a name the disk refuses fails", "moved")
except OSError:
    check(not os.path.exists(os.path.join(TMP, "org2")), "C11-02: a move that fails leaves no empty folders")
check(organize.fit("é" * 200, 255).encode() == ("é" * 127).encode(), "C11-02: names are cut between letters, never inside one")
cdp = cd.dest_path(TMP, {"artist": "x", "album": "y", "tracks": [{"title": "曲" * 200}]}, 1, "AAC")
check(len((os.path.basename(cdp) + ".part").encode()) <= 255, "C11-02: an imported CD track's name fits, with its .part while it's made",
      len(os.path.basename(cdp).encode()))

# ---------------------------------------------------------------- C11-05 Matroska numbers
fmt = os.path.join(TMP, "fmt")
os.makedirs(fmt)
mka = os.path.join(fmt, "t.mka")
if gst_make(mka, "vorbisenc ! matroskamux") and shutil.which("mkvpropedit"):
    tags.write(mka, {"title": "M", "track_no": 3, "track_count": 12, "disc_no": 2, "disc_count": 2, "compilation": True})
    t = tags.read(mka)
    got = {k: t[k] for k in ("track_no", "track_count", "disc_no", "disc_count", "compilation")}
    check(got == {"track_no": 3, "track_count": 12, "disc_no": 2, "disc_count": 2, "compilation": True},
          "C11-05: a .mka keeps track, disc and compilation", got)
    info = tags._discover(mka)["tags"]
    check(info.get("track_no") == 3, "C11-05: other players (GStreamer) read the track number as the track", info)
    for what, call in (("artwork", lambda: tags.set_artwork(mka, b"x", "image/png")), ("lyrics", lambda: tags.set_lyrics(mka, "la"))):
        try:
            call()
            said = ""
        except ValueError as e:
            said = str(e)
        check("Matroska" in said, "C11-05: %s on a .mka is refused with the reason" % what, said)
else:
    check(False, "C11-05: a Matroska test file and mkvtoolnix are here")

# ---------------------------------------------------------------- C11-06 WMA track count
wma = os.path.join(fmt, "t.wma")
if gst_make(wma, "avenc_wmav2 ! asfmux"):
    tags.write(wma, {"track_no": 4, "track_count": 11})
    t = tags.read(wma)
    check((t["track_no"], t["track_count"]) == (4, 11), "C11-06: a .wma keeps the number of tracks", (t["track_no"], t["track_count"]))
    tags.write(wma, {"track_count": 0})
    check(tags.read(wma)["track_count"] == 0, "C11-06: and can lose it again")
else:
    check(False, "C11-06: a WMA test file was made")

# ---------------------------------------------------------------- C11-08 accents
tid0 = rows[0]["id"]
lib.update([tid0], title="Tëst Sông")
check(L.fold("Tëst") == L.fold("TEST") == "test", "C11-08: accents and case don't matter in a search")
sp = {"rules": [["title", "contains", "test song"]], "match": "all"}
check([r["id"] for r in lib.smart_tracks(sp)] == [tid0], "C11-08: a Smart Playlist rule finds “Tëst Sông” from “test song”",
      [r["title"] for r in lib.smart_tracks(sp)])
sp = {"rules": [["title", "is", "Tëst Sông"]], "match": "all"}
check([r["id"] for r in lib.smart_tracks(sp)] == [tid0], "C11-08: “is” still means exactly")
sp = {"rules": [["title", "begins with", "TËST"]], "match": "all"}
check([r["id"] for r in lib.smart_tracks(sp)] == [tid0], "C11-08: “begins with” folds too")

# ---------------------------------------------------------------- C11-10 linked files
lm = os.path.join(TMP, "linked")
os.makedirs(os.path.join(lm, "real"))
real = os.path.join(lm, "real", "song.flac")
shutil.copy(songs["Blue Train"], real)
os.symlink(real, os.path.join(lm, "link.flac"))
os.symlink(os.path.join(lm, "real"), os.path.join(lm, "also-real"))
llib = L.Library(os.path.join(TMP, "lib-l", "library.db"))
llib.add_folder(lm)
llib.scan()
got = [r["path"] for r in llib.q("select path from tracks")]
check(got == [real], "C11-10: a song reached through links is in the library once, under its real name", got)
llib.scan()
check(llib.q("select count(*) n from tracks")[0]["n"] == 1, "C11-10: and stays once after checking again")
l2 = L.Library(os.path.join(TMP, "lib-l2", "library.db"))
l2.add_file(os.path.join(lm, "link.flac"))
l2.add_file(real)
got = [r["path"] for r in l2.q("select path from tracks")]
check(got == [real], "C11-10: a link added first gives way to the real name", got)
cp = os.path.join(lm, "copy.flac")
shutil.copy2(real, cp)
l2.add_file(cp)
check(l2.q("select count(*) n from tracks")[0]["n"] == 2, "C11-10: a real copy is still a song of its own")

# ---------------------------------------------------------------- C11-11 mislabelled and unreadable files
mm = os.path.join(TMP, "mislabelled")
os.makedirs(mm)
shutil.copy(songs["Blue Train"], os.path.join(mm, "really_flac.mp3"))
shutil.copy(songs["Moment's Notice"], os.path.join(mm, "really_mp3.flac"))
shutil.copy(songs["Locomotion"], os.path.join(mm, "really_ogg.m4a"))
with open(os.path.join(mm, "broken.mp3"), "wb") as f:
    f.write(b"\0" * 3000)
with open(os.path.join(mm, "notes.flac"), "wb") as f:
    f.write(b"just some words, not a song\n" * 50)
mlib = L.Library(os.path.join(TMP, "lib-m", "library.db"))
mlib.add_folder(mm)
mlib.scan()
names = sorted(os.path.basename(r["path"]) for r in mlib.q("select path from tracks"))
check(names == ["really_flac.mp3", "really_mp3.flac", "really_ogg.m4a"], "C11-11: songs whose names say the wrong kind still come in", names)
t = tags.read(os.path.join(mm, "really_flac.mp3"))
check(t["title"] == "Blue Train" and t["duration"] > 1.5, "C11-11: and their details are read", (t["title"], t["duration"]))
bad = sorted(os.path.basename(p) for p in mlib.unreadable)
check(bad == ["broken.mp3", "notes.flac"], "C11-11: files that can't be read are named, not dropped silently", bad)

# ---------------------------------------------------------------- C11-14 playlists and line breaks
nl = os.path.join(TMP, "nl")
os.makedirs(nl)
odd = os.path.join(nl, "two\nlines.flac")
shutil.copy(songs["Blue Train"], odd)
plain = os.path.join(nl, "plain.flac")
shutil.copy(songs["Sonata in C"], plain)
plib = L.Library(os.path.join(TMP, "lib-p", "library.db"))
plib.add_file(odd)
plib.add_file(plain)
out = os.path.join(TMP, "out.m3u")
left = plib.export_m3u(plib.q("select * from tracks order by id"), out)
text = open(out, encoding="utf-8").read()
check(left == [odd] and plain in text and "lines.flac" not in text,
      "C11-14: a name with a line break is left out of the playlist and reported", (left, text))
back = plib.import_m3u(out)
check([r["path"] for r in plib.playlist_tracks(back)] == [plain], "C11-14: the playlist reads back with no broken entries")

# ---------------------------------------------------------------- C8-02 names from an older computer, fixed
od = os.path.join(TMP, "olddrive").encode()
os.makedirs(od + b"/Caf\xe9 Album")
shutil.copy(songs["Blue Train"], os.fsdecode(od + b"/Caf\xe9 Album/01 R\xe9sum\xe9.flac"))
shutil.copy(songs["Sonata in C"], os.fsdecode(od + b"/Caf\xe9 Album/02 Na\xefve.flac"))
olib = L.Library(os.path.join(TMP, "lib-o", "library.db"))
olib.add_folder(os.fsdecode(od))
olib.scan()
check(len(olib.bad_names) == 2 and not olib.q("select id from tracks"), "C8-02: names that aren't valid text are held back")
check(L.readable_name(olib.bad_names[0]).endswith("Café Album/01 Résumé.flac"), "C8-02: and read the way the older computer wrote them",
      L.readable_name(olib.bad_names[0]))
new = [L.fix_name(b) for b in list(olib.bad_names)]
for p in new:
    olib.add_file(p)
got = sorted(os.path.basename(r["path"]) for r in olib.q("select path from tracks"))
check(got == ["01 Résumé.flac", "02 Naïve.flac"] and all(os.path.exists(p) for p in new),
      "C8-02: fixing renames the files and their folder, and the songs come in", got)

print("%d checks, %d failed" % (N[0], len(FAILS)))
print("all passed" if not FAILS else "FAILED")
sys.stdout.flush()
sys.exit(1 if FAILS else 0)
