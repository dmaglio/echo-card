"""Finestra delle opzioni."""
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

import i18n  # noqa: E402
import paths  # noqa: E402
import settings  # noqa: E402
import shortcuts  # noqa: E402
import sync_tool  # noqa: E402
from i18n import T  # noqa: E402


class OptionsWindow(Gtk.Window):
    def __init__(self, parent, page=None):
        super().__init__(title=T("Opzioni"), transient_for=parent, modal=True, default_width=460)
        self.main = parent
        self.release = None
        saved = settings.load()
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                       margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
        stack = Gtk.Stack()
        stack.add_titled(root, "general", T("Generali"))
        stack.add_titled(self.about(), "about", T("Informazioni"))
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.append(Gtk.StackSwitcher(stack=stack, halign=Gtk.Align.CENTER, margin_top=12))
        outer.append(stack)
        self.set_child(outer)
        if page:
            stack.set_visible_child_name(page)
        shortcuts.close_on_keys(self)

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

    def about(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
        icon = Gtk.Image.new_from_file(str(paths.APP / "assets" / "it.davide.echocard.png"))
        icon.set_pixel_size(96)
        box.append(icon)
        box.append(Gtk.Label(label="Echo Card", css_classes=["title-2"]))
        for text in (T("Gestione della scheda di un lettore con firmware EchoPod."),
                     T("EchoPod, echo-sync e l'editor dei temi sono di BasilSkyWalk."),
                     T("Software libero, licenza GPL-3.0.")):
            box.append(Gtk.Label(label=text, wrap=True, justify=Gtk.Justification.CENTER,
                                 max_width_chars=48))
        links = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
        links.append(Gtk.LinkButton.new_with_label("https://github.com/dmaglio/echo-card", "Echo Card · GitHub"))
        links.append(Gtk.LinkButton.new_with_label("https://github.com/BasilSkyWalk/echopod", "EchoPod"))
        box.append(links)

        box.append(Gtk.Separator())
        box.append(Gtk.Label(label=T("Scorciatoie da tastiera"), xalign=0, css_classes=["heading"]))
        grid = Gtk.Grid(column_spacing=18, row_spacing=4)
        rows = [(" / ".join(shortcuts.label(a) for a in accels), T(text))
                for _, accels, text in shortcuts.WINDOW]
        rows.insert(1, (f"{shortcuts.label(shortcuts.MOD + '1')} … 5", T(shortcuts.SECTIONS_TEXT)))
        for number, (keys, text) in enumerate(rows):
            grid.attach(Gtk.Label(label=keys, xalign=0, css_classes=["monospace"]), 0, number, 1, 1)
            grid.attach(Gtk.Label(label=text, xalign=0, wrap=True), 1, number, 1, 1)
        box.append(grid)
        return box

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
