"""The BPSS rename (0.7): the first start copies the settings, passcodes and library kept under the
old name, leaves the old folders as they were, and moves file-type defaults to the new desktop id."""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
TMP = tempfile.mkdtemp(prefix="music-rename-")
os.environ["XDG_CONFIG_HOME"] = os.path.join(TMP, "config")
os.environ["XDG_DATA_HOME"] = os.path.join(TMP, "data")
os.environ.pop("BPSS_MUSIC_DATA", None)
OLD = "fol" + "io-chord"
for base, name, body in (("config", "settings.json", '{"look": "classic", "volume": 0.4}'),
                         ("config", "passcodes.json", '{"x": "y"}'), ("data", "library.db", "db"),
                         ("data", "skins/Mine.wsz", "skin")):
    p = os.path.join(TMP, base, OLD, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write(body)
with open(os.path.join(TMP, "config", "mimeapps.list"), "w") as fh:
    fh.write("[Default Applications]\naudio/mpeg=org.%s.Chord.desktop\naudio/flac=rhythmbox.desktop;org.%s.Chord.desktop;\n"
             % ("fol" + "io", "fol" + "io"))
from bpss_music import APP_ID, APP_NAME, app  # noqa: E402

FAILS, N = [], [0]


def check(ok, what, info=None):
    N[0] += 1
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or info is None else "  -- %r" % (info,)))
    if not ok:
        FAILS.append(what)


check((APP_NAME, APP_ID) == ("Music Player", "org.bpss.Music"), "the names", (APP_NAME, APP_ID))
app.migrate()
cfg, data = app.config_dir(), app.data_dir()
check(cfg.endswith("/config/bpss-music") and data.endswith("/data/bpss-music"), "the new folders", (cfg, data))
check(json.load(open(os.path.join(cfg, "settings.json"))) == {"look": "classic", "volume": 0.4}, "settings carried over")
check(os.path.isfile(os.path.join(cfg, "passcodes.json")), "passcodes carried over")
check(open(os.path.join(data, "library.db")).read() == "db", "the library carried over")
check(os.path.isfile(os.path.join(data, "skins", "Mine.wsz")), "skins carried over")
check(os.path.isfile(os.path.join(TMP, "config", OLD, "settings.json")), "the old folder kept")
m = open(os.path.join(TMP, "config", "mimeapps.list")).read()
check("audio/mpeg=org.bpss.Music.desktop;" in m and "audio/flac=rhythmbox.desktop;org.bpss.Music.desktop;" in m
      and OLD not in m and "fol" + "io" not in m, "file-type defaults moved", m)
json.dump({"look": "standard"}, open(os.path.join(cfg, "settings.json"), "w"))
app.migrate()
check(json.load(open(os.path.join(cfg, "settings.json"))) == {"look": "standard"}, "a second start leaves the new settings alone")
from bpss_music import classic  # noqa: E402
check(callable(classic.switch), "the Classic view is there")
print("%d checks, %d failed" % (N[0], len(FAILS)))
sys.exit(1 if FAILS else 0)
