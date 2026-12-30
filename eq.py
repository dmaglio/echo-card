"""Editor grafico dei preset EQ di EchoPod (file Equalizer APO in /EQ)."""
import cmath
import math
import re

import gi

gi.require_version("Gtk", "4.0")
gi.require_foreign("cairo")
from gi.repository import Gtk  # noqa: E402

import podecho  # noqa: E402
import shortcuts  # noqa: E402
from i18n import T  # noqa: E402

RATE = 44100
MAX_FILTERS, MAX_FILES = 10, 8
TYPES = ["PK", "LSC", "HSC"]
TYPE_NAMES = ["Campana", "Bassi (shelf)", "Alti (shelf)"]


def peaks(*bands):
    return [("PK", f, g, 1.4) for f, g in bands]


# valori dei preset di EchoPod (src/sound/equalizer_presets.c)
BUILTIN = {
    "Piatto": [],
    "Retro": peaks((100, 1), (315, 1), (1000, 1), (10000, -6)),
    "Bass": peaks((63, 5), (125, 3)),
    "Heavy": peaks((315, 3), (1000, 3), (3150, -3)),
    "Pop": peaks((100, 4), (3150, -3), (10000, 3)),
    "Jazz": peaks((100, 4), (315, -6), (1000, 4), (3150, 1), (10000, 6)),
    "Unique": peaks((100, 3), (1000, -3), (3150, 3)),
}

LINE = re.compile(r"^\s*filter\s*\d*\s*:\s*on\s+(\w+)\s+fc\s+([\d.]+)\s*hz\s+gain\s+(-?\+?[\d.]+)\s*db"
                  r"\s+q\s+([\d.]+)", re.I)
PREAMP = re.compile(r"^\s*preamp\s*:\s*\+?(-?[\d.]+)", re.I)
ALIASES = {"PK": "PK", "PEQ": "PK", "MODAL": "PK", "LSC": "LSC", "LS": "LSC", "HSC": "HSC", "HS": "HSC"}


def parse(text):
    """Ritorna (preamp, filtri, righe non capite)."""
    preamp, filters, skipped = 0.0, [], 0
    for line in text.lstrip("\ufeff").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if match := PREAMP.match(line):
            preamp = float(match[1])
        elif (match := LINE.match(line)) and match[1].upper() in ALIASES:
            filters.append((ALIASES[match[1].upper()], float(match[2]), float(match[3]), float(match[4])))
        elif not re.match(r"^\s*filter\s*\d*\s*:\s*off\b", line, re.I):
            skipped += 1
    return preamp, filters, skipped


def dump(preamp, filters):
    lines = [f"Preamp: {preamp:g} dB"]
    lines += [f"Filter {n}: ON {kind} Fc {freq:.0f} Hz Gain {gain:.1f} dB Q {q:.2f}"
              for n, (kind, freq, gain, q) in enumerate(filters, 1)]
    return "\n".join(lines) + "\n"


def auto_preamp(filters):
    return -max([0.0] + [gain for _, _, gain, _ in filters])


def response(filters, freq):
    """Guadagno in dB a una frequenza (formule RBJ, le stesse forme usate dal player)."""
    z = cmath.exp(-2j * math.pi * freq / RATE)
    total = 0.0
    for kind, f0, gain, q in filters:
        a_lin = 10 ** (gain / 40)
        w = 2 * math.pi * min(f0, RATE * 0.45) / RATE
        cos, alpha = math.cos(w), math.sin(w) / (2 * q)
        if kind == "PK":
            b = (1 + alpha * a_lin, -2 * cos, 1 - alpha * a_lin)
            a = (1 + alpha / a_lin, -2 * cos, 1 - alpha / a_lin)
        else:
            s = 1 if kind == "LSC" else -1
            r = 2 * math.sqrt(a_lin) * alpha
            plus, minus = a_lin + 1, a_lin - 1
            b = (a_lin * (plus - s * minus * cos + r), s * 2 * a_lin * (minus - s * plus * cos),
                 a_lin * (plus - s * minus * cos - r))
            a = (plus + s * minus * cos + r, -s * 2 * (minus + s * plus * cos), plus + s * minus * cos - r)
        h = (b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)
        total += 20 * math.log10(abs(h))
    return total


LOW, HIGH, TOP_DB = 20, 20000, 15
MARGIN_LEFT, MARGIN_BOTTOM, MARGIN = 34, 20, 8


class Graph(Gtk.DrawingArea):
    def __init__(self, editor):
        super().__init__(hexpand=True, vexpand=True, content_width=640, content_height=300)
        self.editor = editor
        self.grabbed = None
        self.set_draw_func(self.draw)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self.begin)
        drag.connect("drag-update", self.update)
        self.add_controller(drag)

    def x_of(self, freq):
        span = self.get_width() - MARGIN_LEFT - MARGIN
        return MARGIN_LEFT + span * math.log(freq / LOW) / math.log(HIGH / LOW)

    def y_of(self, db):
        span = self.get_height() - MARGIN_BOTTOM - MARGIN
        return MARGIN + span * (TOP_DB - db) / (2 * TOP_DB)

    def draw(self, _area, cr, width, height):
        ink = self.get_color()
        cr.set_font_size(11)

        def paint(alpha, line=1):
            cr.set_source_rgba(ink.red, ink.green, ink.blue, alpha)
            cr.set_line_width(line)

        for db in range(-12, 13, 6):
            paint(0.5 if db == 0 else 0.15)
            cr.move_to(MARGIN_LEFT, self.y_of(db))
            cr.line_to(width - MARGIN, self.y_of(db))
            cr.stroke()
            paint(0.7)
            cr.move_to(4, self.y_of(db) + 4)
            cr.show_text(f"{db:+d}" if db else "0")
        for freq in (20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000):
            paint(0.15)
            cr.move_to(self.x_of(freq), MARGIN)
            cr.line_to(self.x_of(freq), height - MARGIN_BOTTOM)
            cr.stroke()
            paint(0.7)
            label = f"{freq // 1000}k" if freq >= 1000 else str(freq)
            cr.move_to(min(self.x_of(freq) - 8, width - 26), height - 6)
            cr.show_text(label)

        def curve(filters):
            steps = max(2, int(width / 3))
            for i in range(steps + 1):
                freq = LOW * (HIGH / LOW) ** (i / steps)
                db = max(-TOP_DB, min(TOP_DB, response(filters, freq)))
                (cr.line_to if i else cr.move_to)(self.x_of(freq), self.y_of(db))
            cr.stroke()

        other = self.editor.compare_filters()
        if other is not None:
            paint(0.45, 1.5)
            cr.set_dash([5, 4])
            curve(other)
            cr.set_dash([])
        cr.set_source_rgb(0.16, 0.47, 0.84)
        cr.set_line_width(2.5)
        curve(self.editor.filters())
        for number, (_, freq, gain, _) in enumerate(self.editor.filters(), 1):
            cr.set_source_rgb(0.16, 0.47, 0.84)
            cr.arc(self.x_of(freq), self.y_of(gain), 8, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgb(1, 1, 1)
            cr.move_to(self.x_of(freq) - 3.5 * len(str(number)), self.y_of(gain) + 4)
            cr.show_text(str(number))

    def begin(self, _gesture, x, y):
        points = [(math.hypot(x - self.x_of(f), y - self.y_of(g)), i)
                  for i, (_, f, g, _) in enumerate(self.editor.filters())]
        near = min(points, default=(99, None))
        self.grabbed = near[1] if near[0] < 16 else None
        self.start = (x, y)

    def update(self, _gesture, dx, dy):
        if self.grabbed is None:
            return
        x, y = self.start[0] + dx, self.start[1] + dy
        span_x = self.get_width() - MARGIN_LEFT - MARGIN
        span_y = self.get_height() - MARGIN_BOTTOM - MARGIN
        freq = LOW * (HIGH / LOW) ** ((x - MARGIN_LEFT) / span_x)
        gain = TOP_DB - (y - MARGIN) / span_y * 2 * TOP_DB
        row = self.editor.rows[self.grabbed]
        row.freq.set_value(freq)
        row.gain.set_value(gain)


class FilterRow(Gtk.Box):
    def __init__(self, editor, kind, freq, gain, q):
        super().__init__(spacing=6)
        self.number = Gtk.Label(width_chars=3)
        self.kind = Gtk.DropDown.new_from_strings([T(n) for n in TYPE_NAMES])
        self.kind.set_selected(TYPES.index(kind))
        self.freq = Gtk.SpinButton.new_with_range(20, 20000, 10)
        self.gain = Gtk.SpinButton.new_with_range(-12, 12, 0.5)
        self.q = Gtk.SpinButton.new_with_range(0.1, 10, 0.1)
        self.gain.set_digits(1)
        self.q.set_digits(2)
        self.freq.set_value(freq)
        self.gain.set_value(gain)
        self.q.set_value(q)
        self.append(self.number)
        self.append(self.kind)
        for label, widget in (("Hz", self.freq), ("dB", self.gain), ("Q", self.q)):
            self.append(widget)
            self.append(Gtk.Label(label=label))
        delete = Gtk.Button(label="✕", tooltip_text=T("Togli filtro"))
        delete.connect("clicked", lambda _: editor.remove_filter(self))
        self.append(delete)
        self.kind.connect("notify::selected", lambda *_: editor.changed())
        for widget in (self.freq, self.gain, self.q):
            widget.connect("value-changed", lambda _: editor.changed())

    def values(self):
        return (TYPES[self.kind.get_selected()], self.freq.get_value(),
                round(self.gain.get_value(), 1), round(self.q.get_value(), 2))


class EqWindow(Gtk.Window):
    def __init__(self, parent):
        super().__init__(title=T("Editor equalizzatore"), transient_for=parent, modal=True,
                         default_width=760, default_height=700)
        shortcuts.close_on_keys(self, escape=False)
        self.main = parent
        self.folder = parent.card / "EQ"
        self.rows = []

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                       margin_top=8, margin_bottom=8, margin_start=8, margin_end=8)
        self.set_child(root)

        self.presets = {T(name): filters for name, filters in BUILTIN.items()}
        for path in podecho_files(self.folder):
            preamp, filters, _ = parse(path.read_text("utf-8", errors="replace"))
            self.presets[f"EQ/{path.stem}"] = filters
        names = list(self.presets)
        top = Gtk.Box(spacing=6)
        root.append(top)
        top.append(Gtk.Label(label=T("Parti da")))
        self.source = Gtk.DropDown.new_from_strings(names)
        top.append(self.source)
        top.append(Gtk.Label(label=T("Confronta con (tratteggio)"), margin_start=12))
        self.compare = Gtk.DropDown.new_from_strings([T("nessuno"), *names])
        top.append(self.compare)

        self.graph = Graph(self)
        root.append(self.graph)

        self.filter_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        root.append(Gtk.ScrolledWindow(min_content_height=220, child=self.filter_box))

        controls = Gtk.Box(spacing=6)
        root.append(controls)
        self.add_button = Gtk.Button(label=T("Aggiungi filtro"))
        self.add_button.connect("clicked", lambda _: self.add_filter("PK", 1000, 0, 1.0))
        controls.append(self.add_button)
        self.info = Gtk.Label(hexpand=True, xalign=0)
        controls.append(self.info)

        bottom = Gtk.Box(spacing=6)
        root.append(bottom)
        bottom.append(Gtk.Label(label=T("Nome")))
        self.name = Gtk.Entry(hexpand=True, placeholder_text="Rock")
        bottom.append(self.name)
        save = Gtk.Button(label=T("Salva sulla scheda"))
        save.connect("clicked", lambda _: self.save())
        bottom.append(save)

        self.source.connect("notify::selected", lambda *_: self.load_source())
        self.compare.connect("notify::selected", lambda *_: self.graph.queue_draw())
        first = next((i for i, n in enumerate(names) if n.startswith("EQ/")), 0)
        self.source.set_selected(first)
        self.load_source()

    def load_source(self):
        name = self.source.get_selected_item().get_string()
        while self.rows:
            self.filter_box.remove(self.rows.pop())
        for values in self.presets[name][:MAX_FILTERS]:
            self.add_filter(*values)
        self.name.set_text(name[3:] if name.startswith("EQ/") else "")
        self.changed()

    def add_filter(self, kind, freq, gain, q):
        if len(self.rows) >= MAX_FILTERS:
            return
        row = FilterRow(self, kind, freq, gain, q)
        self.rows.append(row)
        self.filter_box.append(row)
        self.changed()

    def remove_filter(self, row):
        self.rows.remove(row)
        self.filter_box.remove(row)
        self.changed()

    def filters(self):
        return [row.values() for row in self.rows]

    def compare_filters(self):
        item = self.compare.get_selected_item()
        return self.presets.get(item.get_string()) if item else None

    def changed(self):
        if not hasattr(self, "info"):
            return
        for number, row in enumerate(self.rows, 1):
            row.number.set_label(str(number))
        self.add_button.set_sensitive(len(self.rows) < MAX_FILTERS)
        self.info.set_label(T("{used}/{total} filtri · il volume generale scende di {db} dB per non distorcere",
                              used=len(self.rows), total=MAX_FILTERS, db=f"{-auto_preamp(self.filters()):g}"))
        self.graph.queue_draw()

    def save(self):
        name = podecho.clean(self.name.get_text().strip() or "", 40)
        if not self.name.get_text().strip() or not self.rows:
            self.info.set_label(T("Serve un nome e almeno un filtro."))
            return
        target = self.folder / f"{name}.txt"
        if not target.exists() and len(podecho_files(self.folder)) >= MAX_FILES:
            self.info.set_label(T("EchoPod legge al massimo {count} file: eliminane uno.", count=MAX_FILES))
            return

        def write():
            self.folder.mkdir(exist_ok=True)
            target.write_text(dump(auto_preamp(self.filters()), self.filters()), "utf-8")
            self.presets[f"EQ/{name}"] = self.filters()
            self.info.set_label(T("Salvato EQ/{name}", name=target.name))
            self.main.refresh()

        if not target.exists():
            write()
            return
        dialog = Gtk.AlertDialog(message=T("Sovrascrivere “{name}”?", name=target.name),
                                 buttons=[T("Annulla"), T("Sovrascrivi")], cancel_button=0, default_button=0)

        def answered(d, result):
            if d.choose_finish(result) == 1:
                write()
        dialog.choose(self, None, answered)


def podecho_files(folder):
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.glob("*.txt") if not p.name.startswith("."))
