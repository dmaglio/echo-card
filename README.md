# Echo Card

<img src="assets/it.davide.echocard.svg" width="96" alt="Echo Card">

A desktop app (GTK 4) to manage the SD card of a Snowsky Echo Mini running the
[EchoPod](https://github.com/BasilSkyWalk/echopod) firmware. Linux and macOS, in English and Italian.

*[Leggi in italiano](README.it.md)*

This is an unofficial tool, not affiliated with EchoPod or FiiO.

![Main window](docs/screenshots/main.png)

## Features

- **Music, audiobooks, podcasts, EQ presets and themes**: add by button or drag and drop, delete, free space, eject.
- **Audiobook chapters**: m4b/m4a files without the `chpl` chapter list EchoPod reads are remuxed while copying (no re-encoding).
- **Podcasts**: follow RSS feeds or import an OPML list; each feed has its own episode count and title filter. Tick the ones you want to download, or grab a single one with its Download button.
- **List or icon view** for music, audiobooks and podcasts, with cover art.
- **Keyboard shortcuts** (⌘ on macOS, Ctrl on Linux): the full list is under Options → About, or press F1.
- **Tags and covers** for many files at once (mp3, m4a, m4b, flac, ogg, opus). Right-click a folder or file to edit only that.
- **Graphical equalizer editor** with draggable points and preset comparison.
- **Theme editor**: EchoPod's own editor, served locally, works offline.
- **echo-sync**: downloaded from the official EchoPod releases (SHA-256 verified), with update checks.

| Podcasts | Equalizer |
|---|---|
| ![Podcasts](docs/screenshots/podcasts.png) | ![Equalizer](docs/screenshots/equalizer.png) |
| **Tags and covers** | **Theme editor** |
| ![Tags](docs/screenshots/tags.png) | ![Themes](docs/screenshots/themes.png) |

![Options](docs/screenshots/options.png)

## Run from source

### Fedora

```bash
sudo dnf install python3-gobject python3-cairo gtk4 ffmpeg-free python3-mutagen webkitgtk6.0
python3 echocard.py
```

`webkitgtk6.0` is optional: without it the theme editor opens in your browser.

### macOS (Homebrew)

```bash
brew install gtk4 pygobject3 py3cairo adwaita-icon-theme ffmpeg
"$(brew --prefix)/bin/python3" -m venv --system-site-packages ~/.venvs/echocard
~/.venvs/echocard/bin/pip install mutagen
~/.venvs/echocard/bin/python echocard.py
```

The card path can be passed as an argument: `python3 echocard.py /run/media/$USER/CARD`.

## Build a single file

The build scripts have not been run end to end yet; please report failures.

| Target | Command (on that system) | Result |
|---|---|---|
| macOS | `bash packaging/build-mac.sh` | `EchoCard.dmg` (unsigned app) |
| Linux | `bash packaging/build-flatpak.sh` | `EchoCard.flatpak` |

Install the Flatpak with `flatpak install --user EchoCard.flatpak`. In packaged builds, themes
saved by the editor go to `Downloads/EchoCard/download/`.

## Command line (podcasts)

```bash
python3 podecho.py          # interactive menu
python3 podecho.py --help
```

## Notes

- Use the echo-sync version matching the EchoPod firmware on your player. Prebuilt echo-sync
  exists for Apple silicon Macs and x86-64 Linux.
- The update check asks `api.github.com` at most once a day and can be turned off in Options.
- The theme editor itself is in English.

## Licence and credits

GPL-3.0, see [LICENSE](LICENSE). `web-editor/` is a build of the theme editor from
[BasilSkyWalk/echopod](https://github.com/BasilSkyWalk/echopod) (GPL-3.0), commit `9b5bbfa`,
including its themes and fonts. To rebuild it, follow "Building the editor yourself" in
EchoPod's `docs/themes.md`.
