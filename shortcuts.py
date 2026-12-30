"""Scorciatoie da tastiera: ⌘ su Mac, Ctrl altrove."""
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

MAC = sys.platform == "darwin"
MOD = "<Meta>" if MAC else "<Control>"

# (nome dell'azione, tasti, descrizione da mostrare in Informazioni)
WINDOW = [
    ("open", [MOD + "o"], "Apri scheda"),
    ("add", [MOD + "n"], "Aggiungi file (nei podcast: nuovo feed)"),
    ("tags", [MOD + "t"], "Tag e copertine"),
    ("view", [MOD + "i"], "Elenco o icone"),
    ("refresh", [MOD + "r", "F5"], "Aggiorna l'elenco"),
    ("download", [MOD + "d"], "Scarica i podcast spuntati"),
    ("cancel", ["Escape"], "Annulla il download"),
    ("sync", [MOD + "y"], "Lancia echo-sync"),
    ("eject", [MOD + "e"], "Espelli"),
    ("options", [MOD + "comma"], "Opzioni"),
    ("about", ["F1"], "Informazioni"),
    ("close", [MOD + "w", MOD + "q"], "Chiudi"),
]
SECTIONS_TEXT = "Cambia sezione"


def label(accel):
    """Il tasto come lo scrive il sistema operativo in uso (⌘O, Ctrl+O)."""
    _, key, mods = Gtk.accelerator_parse(accel)
    return Gtk.accelerator_get_label(key, mods)


def close_on_keys(window, escape=True):
    """Le finestre secondarie si chiudono con ⌘W / Ctrl+W (ed Esc, se non c'è nulla da perdere)."""
    controller = Gtk.ShortcutController()
    for accel in [MOD + "w"] + (["Escape"] if escape else []):
        controller.add_shortcut(Gtk.Shortcut.new(
            Gtk.ShortcutTrigger.parse_string(accel),
            Gtk.CallbackAction.new(lambda *_: window.close() or True)))
    window.add_controller(controller)
