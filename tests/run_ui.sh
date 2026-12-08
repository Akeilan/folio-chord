#!/bin/sh
# Run a UI test script inside Music Player on an X display (Xvfb): run_ui.sh script.py
HERE="$(cd "$(dirname "$0")" && pwd)"
export BPSS_TEST_SCRIPT="$HERE/$1" BPSS_MUSIC_SHARE="${BPSS_MUSIC_SHARE:-$HERE/../share}"
export XDG_CONFIG_HOME="$(mktemp -d)" XDG_CACHE_HOME="$(mktemp -d)" BPSS_MUSIC_DATA="$(mktemp -d)" BPSS_TEST_DELAY=1200
export UI_OUT="${UI_OUT:-/tmp/ui_out}" BPSS_THEME="${BPSS_THEME:-light}" BPSS_MUSIC_NON_UNIQUE=1 BPSS_MUSIC_NO_SCAN=1
export BPSS_MUSIC_RADIO_API=http://127.0.0.1:9 BPSS_MUSIC_APPLE_API=http://127.0.0.1:9 BPSS_MUSIC_PODCASTINDEX_API=http://127.0.0.1:9 BPSS_MUSIC_MUSICBRAINZ=http://127.0.0.1:9 BPSS_MUSIC_COVERART=http://127.0.0.1:9
export BPSS_MUSIC_NO_KEYRING=1 BPSS_MUSIC_NO_AUTOSYNC=1 BPSS_MUSIC_AUDIOSINK=fakesink BPSS_TESTS="$HERE" LANG="${LANG:-C.UTF-8}"
cd "$HERE/../app"
exec timeout ${UI_TIMEOUT:-300} python3 -m bpss_music
