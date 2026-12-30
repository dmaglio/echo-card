"""Finestre dei podcast: import OPML e impostazioni di un singolo feed."""
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

import podecho  # noqa: E402
import shortcuts  # noqa: E402
from i18n import T  # noqa: E402


class Dialog(Gtk.Window):
    def __init__(self, parent, title, **size):
        super().__init__(title=title, transient_for=parent, modal=True, **size)
        self.main = parent
        self.root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                            margin_top=14, margin_bottom=14, margin_start=14, margin_end=14)
        self.set_child(self.root)
        shortcuts.close_on_keys(self)

    def add_settings(self, keep, match):
        line = Gtk.Box(spacing=8)
        line.append(Gtk.Label(label=T("Episodi da tenere"), hexpand=True, xalign=0))
        self.keep = Gtk.SpinButton.new_with_range(1, 50, 1)
        self.keep.set_value(keep)
        line.append(self.keep)
        self.root.append(line)
        self.match = Gtk.Entry(text=match, placeholder_text=T("Solo titoli con… (facoltativo)"))
        self.root.append(self.match)

    def confirm(self, label, action):
        button = Gtk.Button(label=label, halign=Gtk.Align.END, css_classes=["suggested-action"])
        button.connect("clicked", lambda _: action())
        self.root.append(button)
        return button


class FeedWindow(Dialog):
    def __init__(self, parent, feed):
        super().__init__(parent, feed["title"], default_width=420)
        self.url = feed["url"]
        self.root.append(Gtk.Label(label=self.url, xalign=0, wrap=True, wrap_mode=2,
                                   selectable=True, max_width_chars=50, css_classes=["dim-label"]))
        self.add_settings(feed["keep"], feed.get("match", ""))
        self.active = Gtk.CheckButton(label=T("Scarica le novità di questo podcast"),
                                      active=not feed.get("paused"))
        self.root.append(self.active)
        self.confirm(T("Salva"), self.save)

    def save(self):
        card, url = self.main.card, self.url
        keep, match = self.keep.get_value_as_int(), self.match.get_text().strip()
        paused = not self.active.get_active()
        self.close()
        self.main.work(lambda: podecho.configure(card, url, keep, match, paused))


class ImportWindow(Dialog):
    def __init__(self, parent, entries):
        super().__init__(parent, T("Importa OPML"), default_width=480, default_height=560)
        followed = {feed["url"] for feed in podecho.load(parent.card)}
        self.entries = [e for e in entries if e[1] not in followed]
        self.root.append(Gtk.Label(xalign=0, wrap=True, label=T(
            "{new} podcast nuovi, {known} già seguiti.",
            new=len(self.entries), known=len(entries) - len(self.entries))))
        everything = Gtk.CheckButton(label=T("Seleziona tutti"), active=True)
        self.root.append(everything)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.checks = [Gtk.CheckButton(label=title, tooltip_text=url, active=True)
                       for title, url in self.entries]
        for check in self.checks:
            check.get_last_child().set_ellipsize(3)
            box.append(check)
        everything.connect("toggled", lambda b: [c.set_active(b.get_active()) for c in self.checks])
        self.root.append(Gtk.ScrolledWindow(vexpand=True, child=box))
        self.add_settings(1, "")
        self.root.append(Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"], label=T(
            "Valgono per tutti i selezionati; poi ogni podcast si regola da solo.")))
        self.confirm(T("Importa"), self.run).set_sensitive(bool(self.entries))

    def run(self):
        card = self.main.card
        chosen = [e for e, c in zip(self.entries, self.checks) if c.get_active()]
        keep, match = self.keep.get_value_as_int(), self.match.get_text().strip()
        self.close()
        if chosen:
            self.main.work(lambda: podecho.import_feeds(card, chosen, keep, match))
