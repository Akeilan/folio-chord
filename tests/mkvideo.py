"""Short test videos for the app's video checks (C12): made once into a folder and reused.

  make(folder)  {name: path}:
    movie        Big Test Movie (2019).mkv          3 s, red, a tone, no tags: a movie by its name
    episode      Testing Show S02E05 The Pilot.mp4   3 s, green: a TV episode by its name
    tagged       tagged.m4v                         3 s, blue, iTunes tags: TV Show "Tagged Show",
                                                    season 1, episode 3, "Atoms Episode", a cover
    clip         Music Videos/Some Band - Loud Song.mp4   2 s: a music video by its folder
    season       Folder Show/Season 3/07 Deep Dive.webm   2 s: an episode by its folders
    subs         Subtitled Film.mkv + Subtitled Film.srt  4 s, with a subtitle file beside it
    audio        a song (MP3), which the video folders leave alone
"""
import os

COLOURS = {"movie": "red", "episode": "green", "tagged": "blue", "clip": "white", "season": "yellow", "subs": "black"}


def _gst(desc):
    """Run a pipeline to its end (paths in it are quoted, so they may hold spaces)."""
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
    Gst.init(None)
    p = Gst.parse_launch(desc)
    p.set_state(Gst.State.PLAYING)
    msg = p.get_bus().timed_pop_filtered(120 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
    p.set_state(Gst.State.NULL)
    if msg is None or msg.type == Gst.MessageType.ERROR:
        raise RuntimeError("couldn't make a test file: %s" % (msg.parse_error()[0].message if msg else "timed out"))


def _q(path):
    return '"%s"' % path.replace('"', '\\"')


def _video(path, secs, colour, mux):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    frames = int(secs * 25)
    if mux == "webm":
        enc, mux_el, aenc = "vp8enc deadline=1", "webmmux", "vorbisenc"
    else:
        enc, mux_el, aenc = "x264enc speed-preset=ultrafast ! h264parse", "mp4mux" if mux == "mp4" else "matroskamux", \
            "avenc_aac" if mux == "mp4" else "vorbisenc"
    _gst("videotestsrc num-buffers=%d pattern=solid-color foreground-color=%s ! video/x-raw,width=320,height=180,framerate=25/1 "
         "! videoconvert ! %s ! queue ! %s name=m ! filesink location=%s "
         "audiotestsrc num-buffers=%d freq=440 ! audio/x-raw,rate=44100,channels=2 ! audioconvert ! %s ! queue ! m."
         % (frames, {"red": "0xffff0000", "green": "0xff00ff00", "blue": "0xff0000ff", "white": "0xffffffff",
                     "yellow": "0xffffff00", "black": "0xff000000"}[colour], enc, mux_el, _q(path),
            int(secs * 44100 / 1024), aenc))


def make(folder):
    os.makedirs(folder, exist_ok=True)
    out = {"movie": os.path.join(folder, "Big Test Movie (2019).mkv"),
           "episode": os.path.join(folder, "Testing Show S02E05 The Pilot.mp4"),
           "tagged": os.path.join(folder, "tagged.m4v"),
           "clip": os.path.join(folder, "Music Videos", "Some Band - Loud Song.mp4"),
           "season": os.path.join(folder, "Folder Show", "Season 3", "07 Deep Dive.webm"),
           "subs": os.path.join(folder, "Subtitled Film.mkv"),
           "audio": os.path.join(folder, "a song.mp3")}
    for k, secs, mux in (("movie", 3, "mkv"), ("episode", 3, "mp4"), ("tagged", 3, "mp4"), ("clip", 2, "mp4"),
                         ("season", 2, "webm"), ("subs", 4, "mkv")):
        if not os.path.exists(out[k]):
            _video(out[k] + ".part" + os.path.splitext(out[k])[1], secs, COLOURS[k], mux)
            os.replace(out[k] + ".part" + os.path.splitext(out[k])[1], out[k])
    srt = os.path.splitext(out["subs"])[0] + ".srt"
    if not os.path.exists(srt):
        with open(srt, "w") as fh:      # several cues: GStreamer needs more than one short line to know an .srt
            fh.write("1\n00:00:00,200 --> 00:00:01,500\nHello from the subtitles\n\n"
                     "2\n00:00:01,600 --> 00:00:02,800\nA second line of them\n\n"
                     "3\n00:00:02,900 --> 00:00:03,900\nAnd the last one, at the end\n")
    if not os.path.exists(out["audio"]):
        _gst("audiotestsrc num-buffers=80 ! audioconvert ! lamemp3enc ! id3v2mux ! filesink location=%s" % _q(out["audio"]))
    from mutagen.mp4 import MP4, MP4Cover
    f = MP4(out["tagged"])
    if f.tags is None or "tvsh" not in f.tags:
        if f.tags is None:
            f.add_tags()
        f.tags["\xa9nam"] = ["Atoms Episode"]
        f.tags["tvsh"] = ["Tagged Show"]
        f.tags["tvsn"] = [1]
        f.tags["tves"] = [3]
        f.tags["stik"] = [10]
        f.tags["ldes"] = ["An episode described in its own tags."]
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "art.png"), "rb") as fh:
            f.tags["covr"] = [MP4Cover(fh.read(), imageformat=MP4Cover.FORMAT_PNG)]
        f.save()
    return out
