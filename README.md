# Music Player

A music player for Zorin OS and Linux Mint: your music library, your movies, TV shows and music
videos, internet radio and podcasts. Part of the Basic Productivity Software Suite (BPSS). The
package and command are `bpss-music`.

## What's new in 0.7

- New name: **Music Player** (`bpss-music`). The first start copies your settings, passcodes,
  library, skins and stations from the old folders, which are left as they were; file-type defaults
  made for the old name move to the new one.
- The small-player look is **Classic** (View > Look > Classic); Standard stays Standard. The album
  covers in a row are the **Carousel**, and sharing your library is **Library Sharing**.

- **Library**: watches your music folders (MP3, AAC/M4A, Apple Lossless, FLAC, Ogg Vorbis, Opus,
  WAV, AIFF, WMA, WavPack, MP2 and Matroska audio), following songs that are renamed
  or moved and linked folders. The column browser (Genres, Artists, Albums), list, album list and grid views, search,
  ratings, play counts, Get Info (tags and artwork written into the files).
- **Video**: Movies, TV Shows and Music Videos in the sidebar, from the video folders you add (MP4,
  M4V, MOV, MKV, WebM, AVI and more). Shows by season and episode, posters, Get Info for the kind,
  show, season, episode and description. Videos play in the window or full screen, with subtitles
  and a choice of sound track, and carry on where you left off.
- **Playlists**: playlists and folders, Smart Playlists with rules, limits and live updating
  (six to start with), M3U import and export.
- **Playback**: gapless, crossfade, Sound Check (ReplayGain), the 10-band equalizer with its
  presets, shuffle by songs or albums, repeat, Up Next, the status display, Mini Player,
  visualizer, media keys and the desktop's player controls (MPRIS).
- **Internet radio**: the community directory radio-browser.info (the one MusicPod uses): most
  popular, by genre, country and language, search, favourites, the song playing on the station.
- **Podcasts**: Apple's public podcast directory (no sign-in; search, and the charts by country and
  category), or Podcast Index with your own free API key. Subscriptions, automatic downloads,
  played marks, resume, show notes, OPML import and export.
- **Library Sharing**: share your library with the other Music Players on your own network, under a
  name and an optional passcode, and play from theirs — their playlists included. No account, and
  nothing leaves your network. A shared library can be listened to, not changed.
- **Network speakers**: play to a UPnP/DLNA speaker or receiver on your own network. The speakers
  that answer are listed under the volume control; the song is served from this computer and the
  play, pause, seek and volume controls drive the speaker. "This computer" brings the sound back.
- **CDs**: import as AAC, Apple Lossless, MP3, FLAC or WAV with track names from MusicBrainz; burn
  a playlist to an audio or data CD (wodim). Album covers from the Cover Art Archive.

Online stores, sign-in and device sync aren't part of it; their menu items say so. Nothing is
sent anywhere except the requests to the directories above when you use them.

## What's new in 0.6

Video:

- **Movies, TV Shows and Music Videos** under Library. **File > Add Video Folder** brings in the
  videos of a folder you choose, and the app watches it from then on. Music stays songs only, and
  videos in a music folder stay out, as before.
- A video's kind, show, season and episode come from its MP4 tags, else its name and folders:
  `Show S02E05 Title.mp4`, `Show/Season 3/07 Title.mkv`, `Film (2019).mkv`, a `Music Videos` folder.
- Posters (the cover, or a frame from the video), or the list; TV Shows one poster for each show,
  with the browser by show and season.
- **Playing**: in the Music Player window, with its own bar that steps aside while you watch. Double-click
  or press F for full screen, Esc to come back; Library goes back to your music while it plays on.
  In the Classic view the picture gets a window of its own.
- **Subtitles** from a `.srt` (or `.ass`, `.vtt`, `.sub`) beside the file or inside it, and a choice of sound
  track, on the video bar or under Controls.
- **Get Info** for videos: Media Kind, Show, Season, Episode, Description and artwork, written into
  MP4, M4V and MOV files and kept by the library for other kinds.
- A movie or an episode carries on where you left it. Smart Playlists stay music unless a rule asks
  for a Media Kind; Library Sharing shares music only; a video plays here even with a speaker chosen.

## What's new in 0.5

- Runs on Windows as part of the suite's MSI: passcodes in Windows' Credential Manager, the file shown in Explorer, light or dark as Windows is set. Discs stay a Linux feature.

## What's new in 0.4.1

- Songs whose file names came from an older computer (not valid text) are no longer left out: the app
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

- Music Player is now under the MIT License, like the rest of Basic Productivity Software Suite.
- Monkey's Audio is left out.

## What's new in 0.3

- Menus can be read again when opened from the menu bar.
- Songs renamed or moved in Files keep their ratings, plays and playlists; a damaged library file
  is replaced by the copy kept each time the app starts.
- Big libraries: ratings and plays redraw one row, and 40,000 songs show in about a second and a half.
- WMA, WavPack, MP2 and Matroska audio. Changing Matroska details needs mkvtoolnix.
- Up Next songs can be reordered and taken out.
- Remove Duplicate Items moves files to the Trash and offers exact duplicates first.
- Files, folders and playlists can be dragged in from Files; stations that drop out are tried
  again; passcodes go in the desktop's keyring.

## Running and testing

    cd app && python3 -m bpss_music
    python3 tests/test_engine.py; python3 tests/test_net.py        # engine, radio and podcasts
    python3 tests/test_sharing.py                                  # Library Sharing
    python3 tests/test_cast.py                                     # network speakers
    python3 tests/test_backlog8.py                                 # Backlog 8 (files, feeds, formats)
    sh tests/run_ui.sh ui_library.py                               # UI tests, on an X display
    sh tests/theme_run.sh                                          # desktop themes (X2-01)
    sh build-deb.sh out/                                           # the package
    XD=95 tools/release.sh                                         # everything, on the three test machines

Needs python3-gi, GTK 3, GStreamer (base, good, libav) and python3-mutagen.

## Licence

MIT; see `LICENSE`. Third-party material and its licences are listed in `NOTICE`.
