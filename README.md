# Folio Chord

A music player in the manner of the classic iTunes, for Zorin OS and Ubuntu: your music library,
internet radio and podcasts. Part of Folio Studio.

- **Library**: watches your music folders (MP3, AAC/M4A, Apple Lossless, FLAC, Ogg Vorbis, Opus,
  WAV, AIFF, WMA, WavPack, MP2 and Matroska audio), following songs that are renamed
  or moved and linked folders. The column browser (Genres, Artists, Albums), list, album list and grid views, search,
  ratings, play counts, Get Info (tags and artwork written into the files).
- **Playlists**: playlists and folders, Smart Playlists with rules, limits and live updating
  (iTunes' own six to start with), M3U import and export.
- **Playback**: gapless, crossfade, Sound Check (ReplayGain), the 10-band equalizer with iTunes'
  presets, shuffle by songs or albums, repeat, Up Next, the status display, Mini Player,
  visualizer, media keys and the desktop's player controls (MPRIS).
- **Internet radio**: the community directory radio-browser.info (the one MusicPod uses): most
  popular, by genre, country and language, search, favourites, the song playing on the station.
- **Podcasts**: Apple's public podcast directory (no sign-in; search, and the charts by country and
  category), or Podcast Index with your own free API key. Subscriptions, automatic downloads,
  played marks, resume, show notes, OPML import and export.
- **Home Sharing**: share your library with the other Folio Chords on your own network, under a
  name and an optional passcode, and play from theirs — their playlists included. No account, and
  nothing leaves your network. A shared library can be listened to, not changed.
- **Network speakers**: play to a UPnP/DLNA speaker or receiver on your own network. The speakers
  that answer are listed under the volume control; the song is served from this computer and the
  play, pause, seek and volume controls drive the speaker. "This computer" brings the sound back.
- **CDs**: import as AAC, Apple Lossless, MP3, FLAC or WAV with track names from MusicBrainz; burn
  a playlist to an audio or data CD (wodim). Album covers from the Cover Art Archive.

The Store, sign-in, Match and device sync aren't part of it; their menu items say so. Nothing is
sent anywhere except the requests to the directories above when you use them.

## What's new in 0.5

- Runs on Windows as part of Folio Studio's MSI: passcodes in Windows' Credential Manager, the file shown in Explorer, light or dark as Windows is set. Discs stay a Linux feature.

## What's new in 0.4.1

- Songs whose file names came from an older computer (not valid text) are no longer left out: Chord
  offers to rename them as that computer wrote them, and adds them.

## What's new in 0.4

- A shared library makes a computer wait after five wrong passcodes; new passcodes need six characters.
- Speakers are sent the song at an address only they can use.
- Long titles in Japanese, Chinese or Korean no longer stop Organize or CD import.
- An unplugged music folder is named, with Check Again, instead of "Your library is empty".
- The song list is filled as soon as the window opens.
- Searches and Smart Playlists ignore accents: "test" finds "Tëst". The column browser follows the search.
- Matroska (.mka) keeps track, disc and compilation; WMA keeps the number of tracks.
- Get Info points out a year or number that isn't one instead of dropping it.
- A song linked into two folders is listed once. Files named for the wrong kind still come in; files
  that can't be read are named.
- Shift+Ctrl+M leaves the Mini Player; Escape closes the Equalizer.
- Playlist export says which songs it left out (a line break in the name).

## What's new in 0.3.1

- Folio Chord is now under the MIT License, like the rest of Folio Studio.
- Monkey's Audio is left out.

## What's new in 0.3

- Menus can be read again when opened from the menu bar.
- Songs renamed or moved in Files keep their ratings, plays and playlists; a damaged library file
  is replaced by the copy kept each time Chord starts.
- Big libraries: ratings and plays redraw one row, and 40,000 songs show in about a second and a half.
- WMA, WavPack, MP2 and Matroska audio. Changing Matroska details needs mkvtoolnix.
- Up Next songs can be reordered and taken out.
- Remove Duplicate Items moves files to the Trash and offers exact duplicates first.
- Files, folders and playlists can be dragged in from Files; stations that drop out are tried
  again; passcodes go in the desktop's keyring.

## Running and testing

    cd app && python3 -m folio_chord
    python3 tests/test_engine.py; python3 tests/test_net.py        # engine, radio and podcasts
    python3 tests/test_sharing.py                                  # Home Sharing
    python3 tests/test_cast.py                                     # network speakers
    python3 tests/test_backlog8.py                                 # Backlog 8 (files, feeds, formats)
    sh tests/run_ui.sh ui_library.py                               # UI tests, on an X display
    sh tests/theme_run.sh                                          # desktop themes (X2-01)
    sh build-deb.sh out/                                           # the package
    XD=95 tools/release.sh                                         # everything, on the three test machines

Needs python3-gi, GTK 3, GStreamer (base, good, libav) and python3-mutagen.
