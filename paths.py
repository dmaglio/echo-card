"""Cartelle usate da Echo Card, da sorgente o impacchettata (Flatpak, .app)."""
import sys
from pathlib import Path

from gi.repository import GLib

APP = Path(__file__).resolve().parent
FLATPAK = Path("/.flatpak-info").exists()
PACKAGED = FLATPAK or getattr(sys, "frozen", False)


def downloads():
    return Path(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
                or Path.home() / "Downloads")


def saved_themes():
    # dentro un pacchetto l'app è in sola lettura: si scrive in Download/EchoCard
    return (downloads() / "EchoCard" if PACKAGED else APP) / "download"
