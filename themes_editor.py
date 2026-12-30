"""Editor temi di EchoPod servito in locale dalla cartella web-editor accanto all'app."""
import functools
import http.server
import json
import threading
import urllib.parse
import webbrowser
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

import paths  # noqa: E402
from i18n import T  # noqa: E402

ONLINE = "https://basilskywalk.github.io/echopod/"
FOLDER = Path(__file__).resolve().parent / "web-editor"
# porta fissa: "My themes" è salvato dal browser per indirizzo
PORT = 8770
SAVED = paths.saved_themes()
_server = None
_notify = print

# Il browser salverebbe in Download: questo script, aggiunto alla pagina,
# manda invece il file all'app, che lo scrive in SAVED.
HOOK = b"""<script>
(() => {
  const blobs = new Map();
  const create = URL.createObjectURL.bind(URL);
  URL.createObjectURL = (blob) => { const url = create(blob); blobs.set(url, blob); return url; };
  const click = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    const blob = blobs.get(this.href), name = this.download;
    if (!blob || !/\\.(echotheme|toml)$/i.test(name)) return click.call(this);
    fetch("/save?name=" + encodeURIComponent(name), { method: "POST", body: blob })
      .then((r) => { if (!r.ok) throw new Error(r.status); return r.text(); })
      .then((saved) => alert(SAVED_TEXT + saved))
      .catch(() => alert(FAILED_TEXT));
  };
})();
</script>
"""


def hook():
    texts = {b"SAVED_TEXT": T("Salvato in: "),
             b"FAILED_TEXT": T("Salvataggio non riuscito: controlla che Echo Card sia aperta.")}
    script = HOOK
    for name, text in texts.items():
        script = script.replace(b"(" + name, b"(" + json.dumps(text).encode())
    return script


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".wasm": "application/wasm"}

    def log_message(self, *args):
        pass

    def do_GET(self):
        if urllib.parse.urlparse(self.path).path not in ("/", "/index.html"):
            return super().do_GET()
        page = (FOLDER / "index.html").read_bytes().replace(b"<head>", b"<head>" + hook(), 1)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(page)

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        name = Path(urllib.parse.parse_qs(url.query).get("name", [""])[0]).name
        size = int(self.headers.get("Content-Length") or 0)
        # solo la pagina dell'editor può scrivere, non altri siti aperti nel browser
        if (url.path != "/save" or self.headers.get("Origin") != f"http://127.0.0.1:{PORT}"
                or Path(name).suffix.lower() not in (".echotheme", ".toml")
                or name.startswith(".") or not 0 < size <= 5_000_000):
            return self.send_error(403)
        SAVED.mkdir(parents=True, exist_ok=True)
        target = free_name(SAVED, name)
        target.write_bytes(self.rfile.read(size))
        _notify(T("salvato: {path}\n", path=target))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(str(target).encode())


def local_url():
    """Avvia il server (solo su 127.0.0.1) e ritorna l'indirizzo, o None se non si può."""
    global _server
    if not (FOLDER / "index.html").is_file():
        return None
    if _server is None:
        try:
            _server = http.server.ThreadingHTTPServer(
                ("127.0.0.1", PORT), functools.partial(Handler, directory=str(FOLDER)))
        except OSError:
            return None
        threading.Thread(target=_server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{PORT}/"


def free_name(folder, name):
    target = folder / Path(name).name
    number = 2
    while target.exists():
        target = folder / f"{Path(name).stem} {number}{Path(name).suffix}"
        number += 1
    return target


def open_editor(window):
    global _notify
    _notify = lambda text: GLib.idle_add(lambda: window.write(text) and False)
    url = local_url()
    if url is None:
        window.write(T("Cartella web-editor non trovata (o porta 8770 occupata): apro l'editor online.\n"))
        webbrowser.open(ONLINE)
        return None
    try:
        gi.require_version("WebKit", "6.0")
        from gi.repository import WebKit
    except (ImportError, ValueError):
        webbrowser.open(url)
        window.write(T("Editor aperto nel browser. Salva il tema, poi usa “Importa l'ultimo tema”.\n"))
        return None
    view = WebKit.WebView(vexpand=True, hexpand=True)
    editor = Gtk.Window(title=T("Editor temi"), transient_for=window, default_width=1200,
                        default_height=800, child=view)
    view.load_uri(url)
    editor.present()
    return view
