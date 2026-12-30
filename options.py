"""Finestra delle opzioni."""
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

import i18n  # noqa: E402
import settings  # noqa: E402
import sync_tool  # noqa: E402
from i18n import T  # noqa: E402


class OptionsWindow(Gtk.Window):
    def __init__(self, parent):
        super().__init__(title=T("Opzioni"), transient_for=parent, modal=True, default_width=460)
        self.main = parent
        self.release = None
        saved = settings.load()
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                       margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
        self.set_child(root)

        line = Gtk.Box(spacing=8)
        line.append(Gtk.Label(label=T("Lingua"), hexpand=True, xalign=0))
        codes = list(i18n.LANGUAGES)
        language = Gtk.DropDown.new_from_strings(list(i18n.LANGUAGES.values()))
        language.set_selected(codes.index(i18n.language()))
        language.connect("notify::selected", lambda d, _: self.change_language(codes[d.get_selected()]))
        language.set_sensitive(not parent.running)
        line.append(language)
        root.append(line)

        root.append(Gtk.Separator(margin_top=6, margin_bottom=6))
        root.append(Gtk.Label(label="echo-sync", xalign=0, css_classes=["heading"]))
        for key, text in (("check_updates", "Controlla gli aggiornamenti all'avvio (una volta al giorno)"),
                          ("auto_update", "Scarica da solo le nuove versioni")):
            box = Gtk.CheckButton(label=T(text), active=saved[key])
            box.connect("toggled", lambda b, k=key: settings.save(**{k: b.get_active()}))
            root.append(box)
        self.status = Gtk.Label(xalign=0, wrap=True, selectable=True)
        root.append(self.status)
        root.append(Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"],
                              label=T("Usa la stessa versione del firmware EchoPod installato sul lettore.")))
        buttons = Gtk.Box(spacing=6)
        check = Gtk.Button(label=T("Controlla ora"))
        check.connect("clicked", lambda _: self.check())
        buttons.append(check)
        self.download = Gtk.Button(label=T("Scarica"), sensitive=False)
        self.download.connect("clicked", lambda _: self.install())
        buttons.append(self.download)
        root.append(buttons)
        self.describe()

    def describe(self, extra=""):
        version = sync_tool.installed_version()
        if version:
            text = T("Versione scaricata: {version}", version=version)
        elif path := sync_tool.find():
            text = T("In uso: {path} (versione sconosciuta)", path=path)
        else:
            text = T("echo-sync non è installato.")
        self.status.set_label(f"{text}\n{extra}".strip())

    def check(self):
        self.describe(T("Controllo in corso…"))

        def found(release, error):
            self.release = release
            if error:
                self.describe(T("Controllo non riuscito: {error}", error=error))
            elif release["tag"] == sync_tool.installed_version():
                self.describe(T("È l'ultima versione."))
            else:
                self.describe(T("Disponibile: {version}", version=release["tag"]))
            self.download.set_sensitive(bool(release) and sync_tool.SUPPORTED
                                        and release["tag"] != sync_tool.installed_version())

        self.main.check_release(found)

    def install(self):
        self.download.set_sensitive(False)
        self.main.install_tool(self.release, self.describe)

    def change_language(self, code):
        self.destroy()
        self.main.change_language(code)
