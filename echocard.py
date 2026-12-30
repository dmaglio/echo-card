#!/usr/bin/env python3
"""Echo Card: gestione di una scheda EchoPod (GTK4). Richiede podecho.py nella stessa cartella."""
import contextlib
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

import covers  # noqa: E402
import i18n  # noqa: E402
import paths  # noqa: E402
import podecho  # noqa: E402
import settings  # noqa: E402
import shortcuts  # noqa: E402
import sync_tool  # noqa: E402
from i18n import T  # noqa: E402

AUDIO = podecho.AUDIO
MAX_THEMES = 8
IMAGES = {".jpg", ".jpeg", ".png"}
# nome scheda: (titolo, cartella, estensioni accettate)
SECTIONS = {
    "music": ("Musica", "Music", AUDIO | IMAGES | {".m3u", ".m3u8", ".lrc"}),
    "books": ("Audiolibri", "Audiobooks", AUDIO | IMAGES),
    "podcasts": ("Podcast", "Podcasts", AUDIO | IMAGES),
    "eq": ("Equalizzatore", "EQ", {".txt"}),
    "themes": ("Temi", "Themes", {".echotheme"}),
}


def human(size):
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit in ("B", "KB") else f"{size:.1f} {unit}"
        size /= 1024


def visible(folder):
    if not folder.is_dir():
        return []
    return sorted((p for p in folder.iterdir() if not p.name.startswith(".")),
                  key=lambda p: (not p.is_dir(), p.name.lower()))


def total_size(path):
    if path.is_file():
        return path.stat().st_size
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def has_chpl(path):
    size = path.stat().st_size
    with open(path, "rb") as f:
        pos = 0
        while pos + 8 <= size:
            f.seek(pos)
            length, kind = struct.unpack(">I4s", f.read(8))
            if length == 1:
                length = struct.unpack(">Q", f.read(8))[0]
            if length < 8:
                break
            if kind == b"moov":
                return b"chpl" in f.read(length - 8)
            pos += length
    return False


def chapter_count(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_chapters", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return len(json.loads(out).get("chapters", []))


def copy_file(source, target):
    """Copia senza sovrascrivere; aggiunge i capitoli chpl agli m4b/m4a che ne sono privi."""
    if target.exists():
        print(T("c'è già: {name}", name=target.name))
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name("." + target.name + ".part")
    try:
        remux = False
        if source.suffix.lower() in (".m4b", ".m4a") and not has_chpl(source):
            if shutil.which("ffmpeg") and shutil.which("ffprobe"):
                count = chapter_count(source)
                remux = count > 0
                if count > 160:
                    print(T("attenzione: {count} capitoli, EchoPod ne mostra al massimo 160", count=count))
            else:
                print(T("ffmpeg/ffprobe non trovati: non controllo i capitoli"))
        if remux:
            print(T("copio e sistemo i capitoli: {name}", name=source.name))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-map", "0:a",
                            "-map", "0:v?", "-c", "copy", "-disposition:v:0", "attached_pic",
                            "-map_chapters", "0", "-f", "mp4", str(part)], check=True)
        else:
            print(T("copio: {name}", name=source.name))
            shutil.copyfile(source, part)
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)


def import_paths(sources, destination, allowed):
    for source in sources:
        if source.is_dir():
            files = [f for f in sorted(source.rglob("*")) if f.is_file()]
            pairs = [(f, destination / podecho.clean(source.name) / f.relative_to(source)) for f in files]
        else:
            pairs = [(source, destination / source.name)]
        for origin, target in pairs:
            if origin.suffix.lower() in allowed and not origin.name.startswith("."):
                copy_file(origin, target)


def run_echo_sync(card):
    tool = sync_tool.find([paths.downloads()])
    if not tool:
        print(T("echo-sync non trovato. Questo computer non ha una versione pronta.\n"))
        return
    if not os.access(tool, os.X_OK):
        print(T("echo-sync non è eseguibile: chmod +x '{tool}'", tool=tool))
        return
    result = subprocess.run([tool, str(card)], input="\n", capture_output=True, text=True)
    print(result.stdout + result.stderr)
    if result.returncode:
        print(T("echo-sync ha segnalato un errore"))


class LogWriter:
    def __init__(self, sink):
        self.sink = sink

    def write(self, text):
        GLib.idle_add(self.sink, text)

    def flush(self):
        pass


class Window(Gtk.ApplicationWindow):
    def __init__(self, app, card):
        super().__init__(application=app, title="Echo Card", default_width=860, default_height=640)
        self.card = card
        self.lists = {}
        self.grids = {}
        self.scrollers = {}
        self.view_buttons = []
        self.icons = settings.load()["icons"]
        self.generation = 0  # le miniature di un elenco già sostituito si scartano
        self.busy_widgets = []

        header = Gtk.HeaderBar()
        self.set_titlebar(header)
        header.pack_start(self.button(T("Apri scheda…"), self.choose_card))
        options = Gtk.Button(label=T("Opzioni…"))
        options.connect("clicked", lambda _: self.open_options())
        header.pack_start(options)
        header.pack_end(self.button(T("Espelli"), lambda: self.work(self.eject)))
        header.pack_end(self.button("echo-sync", self.sync))

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                       margin_top=8, margin_bottom=8, margin_start=8, margin_end=8)
        self.set_child(root)
        self.space = Gtk.Label(xalign=0)
        self.bar = Gtk.ProgressBar()
        root.append(self.space)
        root.append(self.bar)

        self.stack = Gtk.Stack(vexpand=True)
        root.append(Gtk.StackSwitcher(stack=self.stack, halign=Gtk.Align.CENTER))
        root.append(self.stack)
        for key, (title, _, _) in SECTIONS.items():
            self.stack.add_titled(self.section(key), key, T(title))

        self.spinner = Gtk.Spinner()
        root.append(self.spinner)
        self.log = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                left_margin=8, right_margin=8, top_margin=6, bottom_margin=6)
        scroll = Gtk.ScrolledWindow(min_content_height=130, child=self.log)
        frame = Gtk.Frame(child=scroll, margin_top=4)
        frame.set_label_widget(Gtk.Label(label=T("Registro"), margin_start=4, margin_end=4))
        root.append(frame)
        style = Gtk.CssProvider()
        style.load_from_data(b"frame.log { border: 1px solid alpha(currentColor, 0.35); border-radius: 8px; }"
                             b" frame.log scrolledwindow, frame.log textview { border-radius: 8px; }")
        frame.add_css_class("log")
        Gtk.StyleContext.add_provider_for_display(self.get_display(), style,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.add_shortcuts(app)
        self.connect("close-request", self.on_close)
        self.running = False
        self.refresh()

    def add_shortcuts(self, app):
        def needs_card(action):
            def run():
                if self.card:
                    action()
                else:
                    self.write(T("Prima apri una scheda.\n"))
            return run

        def add():
            key = self.stack.get_visible_child_name()
            if key == "podcasts":
                self.url.grab_focus()
            else:
                self.pick(key, folders=False)

        def tags():
            key = self.stack.get_visible_child_name()
            if key in ("music", "books", "podcasts") and not self.running:
                self.edit_tags(key)

        actions = {
            "open": lambda: None if self.running else self.choose_card(),
            "add": needs_card(lambda: None if self.running else add()),
            "tags": needs_card(tags),
            "view": self.toggle_view,
            "refresh": lambda: None if self.running else self.refresh(),
            "download": needs_card(self.download_news),
            "cancel": lambda: self.cancel.get_sensitive() and self.cancel_download(),
            "sync": needs_card(self.sync),
            "eject": needs_card(lambda: self.work(self.eject)),
            "options": self.open_options,
            "about": lambda: self.open_options("about"),
            "close": self.close,  # passa da on_close: non interrompe un'operazione
        }
        keys = {name: accels for name, accels, _ in shortcuts.WINDOW}
        for number, key in enumerate(SECTIONS, 1):
            actions[key] = lambda k=key: self.stack.set_visible_child_name(k)
            keys[key] = [f"{shortcuts.MOD}{number}"]
        for name, run in actions.items():
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda _a, _p, f=run: f())
            self.add_action(action)
            app.set_accels_for_action("win." + name, keys[name])

    def button(self, label, action, lockable=True):
        widget = Gtk.Button(label=label)
        widget.connect("clicked", lambda _: action() if self.card or action == self.choose_card
                       else self.write(T("Prima apri una scheda.\n")))
        if lockable:
            self.busy_widgets.append(widget)
        return widget

    def section(self, key):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        tools = Gtk.Box(spacing=6)
        box.append(tools)
        if key == "podcasts":
            self.url = Gtk.Entry(placeholder_text=T("URL del feed RSS"), hexpand=True)
            self.keep = Gtk.SpinButton.new_with_range(1, 50, 1)
            self.keep.set_value(3)
            self.match = Gtk.Entry(placeholder_text=T("Solo titoli con… (facoltativo)"))
            tools.append(self.url)
            tools.append(self.match)
            tools.append(self.keep)
            tools.append(self.button(T("Segui"), self.follow))
            actions = Gtk.Box(spacing=6)
            box.append(actions)
            actions.append(self.button(T("Importa OPML…"), self.import_opml))
            actions.append(self.button(T("Scarica spuntati"), self.download_news))
            actions.append(self.button(T("Tutti"), lambda: self.tick(True)))
            actions.append(self.button(T("Nessuno"), lambda: self.tick(False)))
            self.cancel = Gtk.Button(label=T("Annulla download"), sensitive=False)
            self.cancel.connect("clicked", lambda _: self.cancel_download())
            actions.append(self.cancel)
            self.feeds = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
            box.append(Gtk.ScrolledWindow(child=self.feeds, vexpand=True, min_content_height=180))
        else:
            tools.append(self.button(T("Aggiungi file…"), lambda: self.pick(key, folders=False)))
            if key in ("music", "books"):
                tools.append(self.button(T("Aggiungi cartella…"), lambda: self.pick(key, folders=True)))
        if key in ("music", "books", "podcasts"):
            tools_row = Gtk.Box(spacing=6)
            tools_row.append(self.button(T("Tag e copertine…"), lambda: self.edit_tags(key)))
            view = Gtk.Button()
            view.connect("clicked", lambda _: self.toggle_view())
            self.view_buttons.append(view)
            tools_row.append(view)
            box.append(tools_row)
        if key == "eq":
            tools.append(self.button(T("Editor grafico…"), self.edit_eq))
        if key == "themes":
            tools.append(self.button(T("Editor temi…"), self.edit_theme))
            tools.append(self.button(T("Importa l'ultimo tema"), self.import_theme))
        if key == "books":
            box.append(Gtk.Label(xalign=0, wrap=True,
                                 label=T("Una sottocartella vale come un solo libro: gli .m4b con capitoli "
                                         "vanno aggiunti come file singoli.")))
        listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        listbox.set_placeholder(Gtk.Label(label=T("Vuoto. Trascina qui i file."), margin_top=24))
        self.lists[key] = listbox
        self.scrollers[key] = Gtk.ScrolledWindow(vexpand=True, child=listbox)
        box.append(self.scrollers[key])
        if key in ("music", "books", "podcasts"):
            self.grids[key] = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                                          valign=Gtk.Align.START, max_children_per_line=12,
                                          row_spacing=10, column_spacing=10)
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", self.on_drop, key)
        box.add_controller(drop)
        return box

    def row(self, text, label, action):
        line = Gtk.Box(spacing=8, margin_top=3, margin_bottom=3, margin_start=6, margin_end=6)
        line.append(Gtk.Label(label=text, xalign=0, hexpand=True, ellipsize=3))
        widget = Gtk.Button(label=label)
        widget.connect("clicked", lambda _: action())
        widget.set_sensitive(not getattr(self, "running", False))
        line.append(widget)
        return line

    def add_menu(self, line, key, path, delete=False):
        """Tasto destro su una riga o icona: tag e copertine solo di quella cartella (o file)."""
        click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)

        def pressed(_gesture, _count, x, y):
            popover = Gtk.Popover(has_arrow=False, halign=Gtk.Align.START)
            popover.set_parent(line)
            spot = Gdk.Rectangle()
            spot.x, spot.y, spot.width, spot.height = int(x), int(y), 1, 1
            popover.set_pointing_to(spot)
            label = T("Tag e copertine di questa cartella…") if path.is_dir() else T("Tag e copertina di questo file…")
            item = Gtk.Button(label=label, has_frame=False, sensitive=not self.running)

            def chosen(_button):
                popover.popdown()
                self.edit_tags(key, path)

            item.connect("clicked", chosen)
            menu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            menu.append(item)
            if delete:  # le icone non hanno il pulsante Elimina delle righe
                remove = Gtk.Button(label=T("Elimina"), has_frame=False, sensitive=not self.running)
                remove.connect("clicked", lambda _: (popover.popdown(), self.confirm_delete(path)))
                menu.append(remove)
            popover.set_child(menu)
            popover.connect("closed", lambda p: GLib.idle_add(lambda: p.unparent() and False))
            popover.popup()

        click.connect("pressed", pressed)
        line.add_controller(click)

    @staticmethod
    def empty(listbox):
        while (child := listbox.get_row_at_index(0)) is not None:
            listbox.remove(child)

    def toggle_view(self):
        self.icons = not self.icons
        settings.save(icons=self.icons)
        self.refresh()

    def tile(self, key, path):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=4, margin_bottom=4,
                      tooltip_text=f"{path.name}  ({human(total_size(path))})")
        generic = "folder.png" if path.is_dir() else "audio.png"
        image = Gtk.Image.new_from_file(str(paths.APP / "assets" / generic))
        image.set_pixel_size(112)
        box.append(image)
        box.append(Gtk.Label(label=path.name, wrap=True, wrap_mode=2, lines=2, ellipsize=3,
                             justify=Gtk.Justification.CENTER, width_chars=14, max_width_chars=14))
        self.add_menu(box, key, path, delete=True)
        return box, image

    def load_covers(self, wanted, generation):
        for image, path in wanted:
            if generation != self.generation:
                return
            pixbuf = covers.thumbnail(path)
            if pixbuf:
                GLib.idle_add(self.show_cover, image, pixbuf, generation)

    def show_cover(self, image, pixbuf, generation):
        if generation == self.generation:
            image.set_from_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))
        return False

    def refresh(self):
        self.generation += 1
        for button in self.view_buttons:
            button.set_label(T("Vista a elenco") if self.icons else T("Vista a icone"))
        for grid in self.grids.values():
            grid.remove_all()
        for listbox in [*self.lists.values(), self.feeds]:
            self.empty(listbox)
        if not self.card or not self.card.is_dir():
            self.space.set_label(T("Nessuna scheda aperta"))
            self.bar.set_fraction(0)
            return
        usage = shutil.disk_usage(self.card)
        self.space.set_label(T("{card}  ·  liberi {free} di {total}", card=self.card,
                              free=human(usage.free), total=human(usage.total)))
        self.bar.set_fraction(usage.used / usage.total)
        wanted = []
        for key, (_, folder, _) in SECTIONS.items():
            paths_here = visible(self.card / folder)
            grid = self.grids.get(key)
            view = grid if grid and self.icons and paths_here else self.lists[key]
            shown = self.scrollers[key].get_child()
            if isinstance(shown, Gtk.Viewport):
                shown = shown.get_child()
            if shown is not view:
                self.scrollers[key].set_child(view)
            for path in paths_here:
                if view is grid:
                    box, image = self.tile(key, path)
                    grid.append(box)
                    wanted.append((image, path))
                    continue
                icon = "📁 " if path.is_dir() else ""
                line = self.row(f"{icon}{path.name}  ({human(total_size(path))})",
                                T("Elimina"), lambda p=path: self.confirm_delete(p))
                if key in ("music", "books", "podcasts"):
                    self.add_menu(line, key, path)
                self.lists[key].append(line)
        if wanted:  # leggere la scheda è lento: fuori dal filo dell'interfaccia
            threading.Thread(target=self.load_covers, args=(wanted, self.generation), daemon=True).start()
        try:
            for number, feed in enumerate(podecho.load(self.card), 1):
                line = self.row(f"{feed['title']}  (" + T("ultimi {keep}", keep=feed['keep'])
                                + (T(", solo “{match}”", match=feed['match']) if feed.get("match") else "")
                                + ")",
                                T("Non seguire"), lambda n=number: self.unfollow(n))
                settings_button = Gtk.Button(label=T("Impostazioni…"), sensitive=not self.running)
                settings_button.connect("clicked", lambda _, f=feed: self.edit_feed(f))
                line.insert_child_after(settings_button, line.get_first_child())
                download = Gtk.Button(label=T("Scarica"), sensitive=not self.running)
                download.connect("clicked", lambda _, u=feed["url"]: self.download_news(u))
                line.insert_child_after(download, line.get_first_child())
                check = Gtk.CheckButton(active=not feed.get("paused"), sensitive=not self.running,
                                        tooltip_text=T("Includi in “Scarica spuntati”"))
                check.connect("toggled", lambda b, u=feed["url"]: self.tick(b.get_active(), u))
                line.prepend(check)
                self.feeds.append(line)
        except (OSError, ValueError) as error:
            self.write(T("Elenco podcast illeggibile: {error}\n", error=error))

    def write(self, text):
        buffer = self.log.get_buffer()
        buffer.insert(buffer.get_end_iter(), text)
        self.log.scroll_to_iter(buffer.get_end_iter(), 0, False, 0, 0)
        return False

    def edit_tags(self, key, only=None):
        folder = self.card / SECTIONS[key][1]
        if self.running or not (only or folder).exists():
            self.write(T("Non disponibile: cartella vuota o operazione in corso.\n"))
            return
        try:
            import tags
        except ImportError:
            self.write(T("Manca mutagen: sudo dnf install python3-mutagen\n"))
            return
        tags.TagWindow(self, folder, only).present()

    def open_options(self, page=None):
        import options
        options.OptionsWindow(self, page).present()

    def check_release(self, on_done):
        """Chiede a GitHub l'ultima release senza bloccare la finestra."""
        def run():
            try:
                result = (sync_tool.latest(), None)
            except (OSError, ValueError, KeyError) as error:
                result = (None, error)
            GLib.idle_add(lambda: on_done(*result) and False)

        threading.Thread(target=run, daemon=True).start()

    def install_tool(self, release, on_done=None):
        def job():
            print(T("scarico echo-sync {version}…", version=release["tag"]))
            sync_tool.install(release)
            print(T("echo-sync {version} installato", version=release["tag"]))

        self.work(job, on_done)

    def check_at_startup(self):
        saved = settings.load()
        if not saved["check_updates"] or time.time() - saved["last_check"] < 86400:
            return

        def found(release, error):
            if error:
                return  # senza rete si riprova al prossimo avvio
            settings.save(last_check=time.time())
            if release["tag"] == sync_tool.installed_version():
                return
            if saved["auto_update"] and sync_tool.SUPPORTED and not self.running:
                self.install_tool(release)
            else:
                self.write(T("Disponibile echo-sync {version}: scaricalo da Opzioni.\n", version=release["tag"]))

        self.check_release(found)

    def sync(self):
        """Lancia echo-sync; se manca propone di scaricarlo."""
        def start():
            self.work(lambda: run_echo_sync(self.card))

        if sync_tool.find([paths.downloads()]) or not sync_tool.SUPPORTED:
            start()
            return
        dialog = Gtk.AlertDialog(message=T("Scaricare echo-sync?"),
                                 detail=T("Dalle release ufficiali di EchoPod su GitHub, con verifica del checksum."),
                                 buttons=[T("Annulla"), T("Scarica")], cancel_button=0, default_button=1)

        def found(release, error):
            if error:
                self.write(T("Controllo non riuscito: {error}", error=error) + "\n")
            else:
                self.install_tool(release, lambda: sync_tool.installed_version() and start())

        def answered(d, result):
            if d.choose_finish(result) == 1:
                self.check_release(found)

        dialog.choose(self, None, answered)

    def change_language(self, code):
        i18n.set_language(code)
        # la finestra si ricostruisce nella nuova lingua, con la stessa scheda e lo stesso registro
        buffer = self.log.get_buffer()
        window = Window(self.get_application(), self.card)
        window.write(buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False))
        window.stack.set_visible_child_name(self.stack.get_visible_child_name())
        window.set_default_size(self.get_width(), self.get_height())
        window.present()
        GLib.idle_add(self.destroy)

    def edit_theme(self):
        import themes_editor
        themes_editor.open_editor(self)

    def import_theme(self):
        downloads = paths.downloads()
        # prima i temi salvati dall'editor, poi quelli scaricati a mano (editor online, gallery)
        saved = paths.saved_themes()
        found = [p for folder in (saved, downloads) for p in folder.glob("*.echotheme")
                 if not p.name.startswith(".")]
        if not found:
            self.write(T("Nessun file .echotheme in {saved} o in {downloads}\n",
                         saved=saved, downloads=downloads))
            return
        source = max(found, key=lambda p: p.stat().st_mtime)
        folder = self.card / "Themes"
        target = folder / source.name

        def copy():
            def job():
                folder.mkdir(exist_ok=True)
                shutil.copyfile(source, target)
                print(T("importato: {name}", name=target.name))
                if len([p for p in folder.glob("*.echotheme") if not p.name.startswith(".")]) > MAX_THEMES:
                    print(T("attenzione: EchoPod mostra al massimo {count} temi", count=MAX_THEMES))
            self.work(job)

        if not target.exists():
            copy()
            return
        dialog = Gtk.AlertDialog(message=T("Sostituire “{name}” sulla scheda?", name=target.name),
                                 buttons=[T("Annulla"), T("Sostituisci")], cancel_button=0, default_button=0)

        def answered(d, result):
            if d.choose_finish(result) == 1:
                copy()
        dialog.choose(self, None, answered)

    def edit_eq(self):
        if self.running:
            self.write(T("C'è già un'operazione in corso.\n"))
            return
        try:
            import eq
        except (ImportError, ValueError) as error:
            self.write(T("Editor EQ non disponibile: {error}\n", error=error))
            return
        eq.EqWindow(self).present()

    def work(self, job, on_done=None):
        if self.running:
            self.write(T("C'è già un'operazione in corso.\n"))
            return
        self.running = True
        for widget in self.busy_widgets:
            widget.set_sensitive(False)
        self.refresh()
        self.spinner.start()

        def run():
            try:
                with contextlib.redirect_stdout(LogWriter(self.write)):
                    job()
                    print(T("Fatto."))
            except Exception as error:  # mostrato nel registro
                GLib.idle_add(self.write, T("Errore: {error}\n", error=error))
            GLib.idle_add(done)

        def done():
            self.running = False
            self.spinner.stop()
            for widget in self.busy_widgets:
                widget.set_sensitive(True)
            self.refresh()
            if on_done:
                on_done()
            return False

        threading.Thread(target=run, daemon=True).start()

    def on_close(self, _):
        if self.running:
            self.write(T("Aspetta la fine dell'operazione prima di chiudere.\n"))
        return self.running

    def choose_card(self):
        def chosen(dialog, result):
            with contextlib.suppress(GLib.Error):
                self.card = Path(dialog.select_folder_finish(result).get_path())
                self.refresh()
                self.make_folders()
                self.fix_names()
        Gtk.FileDialog(title=T("Scegli la scheda")).select_folder(self, None, chosen)

    def add_paths(self, key, paths):
        _, folder, allowed = SECTIONS[key]
        destination = self.card / folder
        if key == "podcasts":
            destination = destination / "Manuali"
        self.work(lambda: import_paths(paths, destination, allowed))

    def pick(self, key, folders):
        def chosen(dialog, result):
            with contextlib.suppress(GLib.Error):
                finish = dialog.select_multiple_folders_finish if folders else dialog.open_multiple_finish
                self.add_paths(key, [Path(f.get_path()) for f in finish(result)])
        dialog = Gtk.FileDialog(title=T("Scegli cosa copiare"))
        (dialog.select_multiple_folders if folders else dialog.open_multiple)(self, None, chosen)

    def on_drop(self, _target, value, _x, _y, key):
        if not self.card or self.running:
            return False
        self.add_paths(key, [Path(f.get_path()) for f in value.get_files() if f.get_path()])
        return True

    def confirm_delete(self, path):
        dialog = Gtk.AlertDialog(message=T("Eliminare “{name}” dalla scheda?", name=path.name),
                                 detail=T("L'operazione non si può annullare."),
                                 buttons=[T("Annulla"), T("Elimina")], cancel_button=0, default_button=0)

        def answered(d, result):
            if d.choose_finish(result) == 1:
                self.work(lambda: shutil.rmtree(path) if path.is_dir() else path.unlink())
        dialog.choose(self, None, answered)

    def tick(self, active, url=None):
        if self.running:
            return
        try:
            podecho.set_active(self.card, active, url)
        except (OSError, ValueError) as error:
            self.write(T("Errore: {error}\n", error=error))
            return
        if url is None:  # la spunta singola è già a video: non ricostruire l'elenco
            self.refresh()

    def download_news(self, only=None):
        if self.running:
            self.write(T("C'è già un'operazione in corso.\n"))
            return
        podecho.CANCEL.clear()

        def job():
            try:
                podecho.update(self.card, only)
            except podecho.Cancelled:
                print(T("Download annullato. Gli episodi già completati restano sulla scheda."))

        self.cancel.set_sensitive(True)
        self.work(job, lambda: self.cancel.set_sensitive(False))

    def cancel_download(self):
        podecho.CANCEL.set()
        self.cancel.set_sensitive(False)
        self.write(T("Annullamento in corso…\n"))

    def follow(self):
        url, keep = self.url.get_text().strip(), self.keep.get_value_as_int()
        match = self.match.get_text().strip()
        if url:
            self.url.set_text("")
            self.match.set_text("")
            self.work(lambda: podecho.add(self.card, url, keep, match))

    def make_folders(self):
        """Crea le cartelle principali mancanti, solo su una scheda: non in una cartella qualsiasi."""
        card = self.card
        if not card or card.name == podecho.INTERNAL or not ((card / ".echo").is_dir() or card.is_mount()):
            return
        made = []
        try:
            for _, folder, _ in SECTIONS.values():
                if not (card / folder).exists():
                    (card / folder).mkdir()
                    made.append(folder)
        except OSError as error:
            self.write(T("Errore: {error}\n", error=error))
        if made:
            self.write(T("Create le cartelle mancanti: {folders}\n", folders=", ".join(made)))
            self.refresh()

    def fix_names(self):
        """Completa i nomi dei podcast rimasti con l'indirizzo."""
        try:
            missing = self.card and any(map(podecho.unnamed, podecho.load(self.card)))
        except (OSError, ValueError, KeyError):
            return  # l'errore lo segnala già refresh()
        if missing:
            card = self.card
            self.work(lambda: podecho.fix_titles(card))

    def edit_feed(self, feed):
        import feeds
        feeds.FeedWindow(self, feed).present()

    def import_opml(self):
        def chosen(dialog, result):
            try:
                path = dialog.open_finish(result).get_path()
            except GLib.Error:
                return  # annullato
            import feeds
            try:
                feeds.ImportWindow(self, podecho.read_opml(path)).present()
            except (OSError, ValueError) as error:
                self.write(T("Errore: {error}\n", error=error))

        Gtk.FileDialog(title=T("Scegli il file OPML")).open(self, None, chosen)

    def unfollow(self, number):
        self.work(lambda: podecho.remove(self.card, number))

    def eject(self):
        os.sync()
        targets = [self.card] + [p for p in podecho.mounts()
                                 if p.name == podecho.INTERNAL and p != self.card]
        for path in targets:
            ok, message = podecho.unmount(path)
            print(T("espulso {path}", path=path) if ok else
                  T("NON espulso {path}: {message}", path=path, message=message))
            if ok and path == self.card:
                self.card = None


class App(Gtk.Application):
    def __init__(self, card):
        super().__init__(application_id="it.davide.echocard", flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.card = card

    def do_activate(self):
        # sul Mac l'icona nel Dock viene dal pacchetto .app, qui serve a finestre e Linux
        Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(str(paths.APP / "assets"))
        Gtk.Window.set_default_icon_name(self.get_application_id())
        window = Window(self, self.card)
        window.present()
        window.make_folders()
        window.fix_names()
        window.check_at_startup()


def main():
    if getattr(sys, "frozen", False):
        if sys.platform == "darwin":  # certificati per feed e GitHub anche su un Mac senza Homebrew
            os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/cert.pem")
        # ffmpeg è nel pacchetto; dal Finder il PATH non comprende Homebrew
        os.environ["PATH"] = os.pathsep.join([sys._MEIPASS, os.environ.get("PATH", ""),
                                              "/opt/homebrew/bin", "/usr/local/bin"])
    if len(sys.argv) > 1:
        card = Path(sys.argv[1])
    else:
        found = [p for p in podecho.mounts() if (p / ".echo").is_dir() and p.name != podecho.INTERNAL]
        card = found[0] if len(found) == 1 else None
    App(card).run([])


if __name__ == "__main__":
    main()
