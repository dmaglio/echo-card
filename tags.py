"""Editor di tag e copertine per Echo Card. Richiede mutagen."""
import base64
import contextlib
import re
from pathlib import Path

import gi
import mutagen
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, ID3NoHeaderError
from mutagen.mp4 import MP4, MP4Cover

import shortcuts  # noqa: E402
from i18n import T

gi.require_version("Gtk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib, Gtk  # noqa: E402

TAGGABLE = {".mp3", ".m4a", ".m4b", ".flac", ".ogg", ".opus"}
FIELDS = [("title", "Titolo"), ("artist", "Artista"), ("albumartist", "Artista album"),
          ("album", "Album"), ("genre", "Genere"), ("date", "Anno"),
          ("tracknumber", "Traccia"), ("discnumber", "Disco")]
COVER_SIZE = 600


def open_audio(path):
    audio = mutagen.File(path, easy=True)
    if audio is None:
        raise ValueError(T("formato non riconosciuto: {name}", name=path.name))
    return audio


def read_tags(path):
    audio = open_audio(path)
    return {key: (audio.get(key) or [""])[0] for key, _ in FIELDS}


def write_tags(path, values):
    audio = open_audio(path)
    if audio.tags is None:
        audio.add_tags()
    for key, value in values.items():
        audio[key] = [value]
    audio.save()


def from_filename(path):
    """'03 - Titolo' o '03. Titolo' -> traccia 3, titolo."""
    match = re.match(r"^(\d{1,3})\s*[-._)]*\s+(.+)$", path.stem)
    if not match:
        return {"title": path.stem}
    return {"tracknumber": str(int(match[1])), "title": match[2]}


def prepare_cover(image):
    """JPEG non progressivo, lato massimo 600 px: leggero per il player."""
    pixbuf = GdkPixbuf.Pixbuf.new_from_file(str(image))
    scale = min(1, COVER_SIZE / max(pixbuf.get_width(), pixbuf.get_height()))
    if scale < 1:
        pixbuf = pixbuf.scale_simple(max(1, round(pixbuf.get_width() * scale)),
                                     max(1, round(pixbuf.get_height() * scale)),
                                     GdkPixbuf.InterpType.BILINEAR)
    ok, data = pixbuf.save_to_bufferv("jpeg", ["quality"], ["90"])
    if not ok:
        raise ValueError(T("immagine non convertibile"))
    return bytes(data)


def set_cover(path, data):
    """data=None toglie la copertina incorporata."""
    suffix = path.suffix.lower()
    if suffix == ".mp3":
        try:
            tags = ID3(path)
        except ID3NoHeaderError:
            tags = ID3()
        tags.delall("APIC")
        if data:
            tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=data))
        tags.save(path)
        return
    if suffix in (".m4a", ".m4b"):
        audio = MP4(path)
        if audio.tags is None:
            audio.add_tags()
        audio.tags.pop("covr", None)
        if data:
            audio.tags["covr"] = [MP4Cover(data, imageformat=MP4Cover.FORMAT_JPEG)]
    else:
        picture = Picture()
        if data:
            picture.type, picture.mime, picture.data = 3, "image/jpeg", data
        if suffix == ".flac":
            audio = FLAC(path)
            audio.clear_pictures()
            if data:
                audio.add_picture(picture)
        else:
            audio = mutagen.File(path)
            if audio.tags is None:
                audio.add_tags()
            audio.pop("metadata_block_picture", None)
            if data:
                audio["metadata_block_picture"] = [base64.b64encode(picture.write()).decode("ascii")]
    audio.save()


def for_each(paths, action):
    failed = 0
    for path in paths:
        try:
            action(path)
            print(f"ok: {path.name}")
        except Exception as error:  # un file rotto non ferma gli altri
            failed += 1
            print(T("ERRORE {name}: {error}", name=path.name, error=error))
    if failed:
        print(T("{count} file non modificati", count=failed))


class TagWindow(Gtk.Window):
    def __init__(self, parent, top, only=None):
        """top è la cartella della sezione; only limita a una sua sottocartella o a un file."""
        super().__init__(title=T("Tag e copertine · {name}", name=(only or top).name), transient_for=parent,
                         modal=True, default_width=900, default_height=600)
        shortcuts.close_on_keys(self, escape=False)
        self.main = parent
        self.top = top
        self.only = only
        self.folder = top if only is None else only if only.is_dir() else only.parent

        root = Gtk.Box(spacing=10, margin_top=8, margin_bottom=8, margin_start=8, margin_end=8)
        self.set_child(root)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, hexpand=True)
        root.append(left)
        top = Gtk.Box(spacing=6)
        left.append(top)
        self.search = Gtk.SearchEntry(placeholder_text=T("Filtra per cartella o nome"), hexpand=True)
        self.search.connect("search-changed", lambda _: self.filter())
        top.append(self.search)
        top.append(self.button(T("Seleziona tutti"), self.select_visible))
        self.files = Gtk.ListBox(selection_mode=Gtk.SelectionMode.MULTIPLE)
        self.files.set_filter_func(self.matches)
        self.files.connect("selected-rows-changed", lambda _: self.show_selection())
        left.append(Gtk.ScrolledWindow(vexpand=True, child=self.files))
        self.count = Gtk.Label(xalign=0)
        left.append(self.count)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, width_request=300)
        root.append(right)
        grid = Gtk.Grid(row_spacing=4, column_spacing=6)
        right.append(grid)
        self.entries = {}
        for line, (key, label) in enumerate(FIELDS):
            grid.attach(Gtk.Label(label=T(label), xalign=0), 0, line, 1, 1)
            self.entries[key] = Gtk.Entry(hexpand=True)
            grid.attach(self.entries[key], 1, line, 1, 1)
        right.append(Gtk.Label(label=T("I campi lasciati vuoti non cambiano."), xalign=0))
        right.append(self.button(T("Applica ai selezionati"), self.apply))
        right.append(self.button(T("Titolo e traccia dal nome file"), self.names))
        right.append(self.button(T("Numera tracce in ordine"), self.number))
        right.append(Gtk.Separator(margin_top=6, margin_bottom=6))
        right.append(self.button(T("Scegli copertina…"), self.pick_cover))
        self.folder_cover = Gtk.CheckButton(label=T("Salva anche cover.jpg nella cartella"))
        right.append(self.folder_cover)
        right.append(self.button(T("Togli copertina"), lambda: self.run(
            lambda paths: for_each(paths, lambda p: set_cover(p, None)))))
        self.load()
        if only is not None:
            self.select_visible()

    def button(self, label, action):
        widget = Gtk.Button(label=label)
        widget.connect("clicked", lambda _: action())
        return widget

    def load(self):
        while (row := self.files.get_row_at_index(0)) is not None:
            self.files.remove(row)
        found = [self.only] if self.only and self.only.is_file() else self.folder.rglob("*")
        for path in sorted(found, key=lambda p: str(p).lower()):
            relative = path.relative_to(self.folder)
            hidden = any(part.startswith(".") for part in relative.parts)
            if hidden or path.suffix.lower() not in TAGGABLE or not path.is_file():
                continue
            row = Gtk.ListBoxRow(child=Gtk.Label(label=str(relative), xalign=0, ellipsize=1))
            row.path = path
            self.files.append(row)
        self.show_selection()

    def matches(self, row):
        return self.search.get_text().lower() in str(row.path.relative_to(self.folder)).lower()

    def filter(self):
        self.files.unselect_all()
        self.files.invalidate_filter()

    def select_visible(self):
        index = 0
        while (row := self.files.get_row_at_index(index)) is not None:
            if self.matches(row):
                self.files.select_row(row)
            index += 1

    def selected(self):
        return [row.path for row in sorted(self.files.get_selected_rows(), key=lambda r: r.get_index())]

    def show_selection(self):
        paths = self.selected()
        self.count.set_label(T("{count} selezionati (Ctrl o Maiusc per sceglierne più di uno)", count=len(paths)))
        values = []
        for path in paths:
            try:
                values.append(read_tags(path))
            except Exception as error:  # mostrato nel registro
                self.main.write(T("ERRORE {name}: {error}", name=path.name, error=error) + "\n")
        for key, entry in self.entries.items():
            found = {v[key] for v in values}
            entry.set_text("")
            entry.set_placeholder_text(found.pop() if len(found) == 1 else T("(diversi)") if found else "")
        single_only = len(paths) <= 1
        self.entries["title"].set_sensitive(single_only)
        self.entries["tracknumber"].set_sensitive(single_only)

    def run(self, job):
        paths = self.selected()
        if not paths:
            self.main.write(T("Seleziona almeno un file.\n"))
            return
        self.set_sensitive(False)

        def done():
            self.set_sensitive(True)
            self.show_selection()

        self.main.work(lambda: job(paths), done)

    def apply(self):
        values = {key: entry.get_text().strip() for key, entry in self.entries.items()
                  if entry.get_sensitive() and entry.get_text().strip()}
        if values:
            self.run(lambda paths: for_each(paths, lambda p: write_tags(p, values)))

    def names(self):
        self.run(lambda paths: for_each(paths, lambda p: write_tags(p, from_filename(p))))

    def number(self):
        def job(paths):
            counters = {}

            def one(path):
                counters[path.parent] = counters.get(path.parent, 0) + 1
                write_tags(path, {"tracknumber": str(counters[path.parent])})

            for_each(paths, one)

        self.run(job)

    def pick_cover(self):
        def chosen(dialog, result):
            with contextlib.suppress(GLib.Error):
                image = Path(dialog.open_finish(result).get_path())
                keep = self.folder_cover.get_active()

                def job(paths):
                    data = prepare_cover(image)
                    for_each(paths, lambda p: set_cover(p, data))
                    if keep:
                        for parent in {p.parent for p in paths}:
                            if parent == self.top:
                                print(T("cover.jpg non salvata nella cartella principale"))
                            else:
                                (parent / "cover.jpg").write_bytes(data)

                self.run(job)

        images = Gtk.FileFilter(name=T("Immagini"))
        images.add_pixbuf_formats()
        Gtk.FileDialog(title=T("Scegli la copertina"), default_filter=images).open(self, None, chosen)
