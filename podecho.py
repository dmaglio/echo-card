#!/usr/bin/env python3
"""podecho: gestisce la cartella Podcasts di una scheda EchoPod e lancia echo-sync.

Uso:
  podecho.py                 menu interattivo
  podecho.py add URL [N]     aggiunge un feed RSS (tiene gli ultimi N episodi, default 3)
  podecho.py opml FILE [N]    importa un elenco OPML (N episodi ciascuno, predefinito 1)
  podecho.py list            elenca i podcast
  podecho.py rm NUMERO       smette di seguire un podcast (i file restano)
  podecho.py sync            scarica le novità, fa pulizia e lancia echo-sync
  podecho.py eject           smonta la scheda e la memoria interna
Opzione: --card /percorso/scheda   (altrimenti cerca in /run/media/$USER, su Mac in /Volumes)
"""
import argparse
import concurrent.futures
import email.utils
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import sync_tool
from i18n import T, language

HELP_EN = """podecho: manages the Podcasts folder of an EchoPod card and runs echo-sync.

Usage:
  podecho.py                 interactive menu
  podecho.py add URL [N]     adds an RSS feed (keeps the latest N episodes, default 3)
  podecho.py opml FILE [N]   imports an OPML list (N episodes each, default 1)
  podecho.py list            lists the podcasts
  podecho.py rm NUMBER       stops following a podcast (files stay)
  podecho.py sync            downloads new episodes, cleans up and runs echo-sync
  podecho.py eject           unmounts the card and the internal storage
Option: --card /path/to/card   (otherwise looks in /run/media/$USER, on Mac in /Volumes)
"""

AGENT = {"User-Agent": "podecho/1.0"}
INTERNAL = "ECHO MINI"
MAC = sys.platform == "darwin"
SYNC_TOOL = "echo-sync-macos-arm64" if MAC else "echo-sync-linux-x64"
AUDIO = {".mp3", ".m4a", ".m4b", ".aac", ".ogg", ".opus", ".flac", ".wav"}
TYPES = {"audio/mpeg": ".mp3", "audio/mp4": ".m4a", "audio/x-m4a": ".m4a",
         "audio/aac": ".aac", "audio/ogg": ".ogg", "audio/opus": ".opus"}


CANCEL = threading.Event()


class Cancelled(Exception):
    """Download interrotto dall'utente."""


def check_cancel():
    if CANCEL.is_set():
        raise Cancelled


def mounts():
    base = Path("/Volumes") if MAC else Path("/run/media") / getpass.getuser()
    return sorted(p for p in base.glob("*") if p.is_mount()) if base.is_dir() else []


def find_card(given):
    if given:
        card = Path(given)
        if not card.is_dir():
            sys.exit(T("Scheda non trovata: {card}", card=card))
        return card
    found = [p for p in mounts() if (p / ".echo").is_dir() and p.name != INTERNAL]
    if len(found) != 1:
        sys.exit(T("Non riesco a scegliere la scheda: indicala con --card /run/media/utente/NOME"))
    return found[0]


def state_file(card):
    # nascosto: il player ignora i file che iniziano con un punto
    return card / "Podcasts" / ".podecho.json"


def load(card):
    path = state_file(card)
    return json.loads(path.read_text("utf-8")) if path.exists() else []


def save(card, feeds):
    path = state_file(card)
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(feeds, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(path)


def clean(name, limit=90):
    """Nome valido su FAT32/exFAT."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    return name[:limit].rstrip(" .") or "senza titolo"


def open_url(url):
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError(T("indirizzo non valido: {url}", url=url))
    return urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=30)


def read_feed(url):
    with open_url(url) as response:
        channel = ET.parse(response).getroot().find("channel")
    if channel is None:
        raise ValueError(T("non sembra un feed RSS di un podcast"))
    episodes = []
    for item in channel.findall("item"):
        enclosure = item.find("enclosure")
        if enclosure is None or not enclosure.get("url"):
            continue
        link = enclosure.get("url")
        ext = Path(link.split("?")[0]).suffix.lower()
        if ext not in AUDIO:
            ext = TYPES.get(enclosure.get("type", ""))
        if not ext:
            continue
        try:
            date = email.utils.parsedate_to_datetime(item.findtext("pubDate"))
            if date.tzinfo is None:
                date = date.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            date = datetime(1970, 1, 1, tzinfo=timezone.utc)
        title = clean(item.findtext("title") or "episodio")
        episodes.append((date, f"{date:%Y-%m-%d} - {title}{ext}", link))
    episodes.sort(key=lambda e: e[0], reverse=True)
    return clean(channel.findtext("title") or "Podcast", 60), episodes


def download(url, target):
    part = target.with_name("." + target.name + ".part")
    try:
        with open_url(url) as response, open(part, "wb") as out:
            expected = response.headers.get("Content-Length")
            while True:
                check_cancel()
                chunk = response.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
        if expected and part.stat().st_size != int(expected):
            raise OSError(T("download incompleto"))
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)


def matching(episodes, match):
    """Solo gli episodi il cui titolo contiene il testo (maiuscole indifferenti)."""
    if not match:
        return episodes
    needle = clean(match).lower()
    return [e for e in episodes if needle in e[1].lower()]


def add(card, url, keep, match=""):
    feeds = load(card)
    known = next((f for f in feeds if f["url"] == url), None)
    if known:
        known.update(keep=max(1, keep), match=match)
        save(card, feeds)
        print(T("Aggiornato: {title}", title=known["title"]))
        return
    try:
        title, episodes = read_feed(url)
    except (OSError, ValueError, ET.ParseError) as error:
        print(T("Feed non leggibile: {error}", error=error))
        return
    title = free_title(feeds, title)
    feeds.append({"title": title, "url": url, "keep": max(1, keep), "match": match, "files": []})
    save(card, feeds)
    print(T("Aggiunto: {title} ({count} episodi nel feed, ne tengo {keep})",
            title=title, count=len(episodes), keep=max(1, keep)))


def read_opml(path):
    """Elenco (titolo, indirizzo) dei feed di un file OPML, senza doppioni."""
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as error:
        raise ValueError(T("OPML non leggibile: {error}", error=error))
    entries, seen = [], set()
    for outline in root.iter("outline"):
        url = (outline.get("xmlUrl") or "").strip()
        if url.lower().startswith(("http://", "https://")) and url not in seen:
            seen.add(url)
            entries.append((outline.get("title") or outline.get("text") or url, url))
    if not entries:
        raise ValueError(T("nessun feed in questo file OPML"))
    return entries


def free_title(feeds, title):
    """Ogni podcast ha la sua cartella, anche se due feed hanno lo stesso titolo."""
    used = {feed["title"].lower() for feed in feeds}
    name, number = title, 2
    while name.lower() in used:
        name, number = f"{title} {number}", number + 1
    return name


def unnamed(feed):
    """Vero se come nome è rimasto l'indirizzo (OPML senza titoli)."""
    return re.match(r"https? ", feed["title"]) is not None


def fix_titles(card):
    """Chiede a ogni feed senza nome come si chiama e rinomina anche la sua cartella."""
    feeds = load(card)
    todo = [feed for feed in feeds if unnamed(feed)]
    if not todo:
        return
    print(T("Leggo i nomi di {count} podcast…", count=len(todo)))

    def title_of(feed):
        try:
            return read_feed(feed["url"])[0], None
        except Exception as error:  # un feed guasto non ferma gli altri
            return None, error

    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        results = list(pool.map(title_of, todo))
    for feed, (title, error) in zip(todo, results):
        if error:
            print("   " + T("nome non disponibile per {url}: {error}", url=feed["url"], error=error))
            continue
        title = free_title([f for f in feeds if f is not feed], title)
        old, new = card / "Podcasts" / feed["title"], card / "Podcasts" / title
        if old.is_dir() and not new.exists():
            old.rename(new)
        feed["title"] = title
        print("   " + title)
        save(card, feeds)


def import_feeds(card, entries, keep, match=""):
    """Aggiunge i feed senza scaricare episodi: quelli arrivano con "Scarica spuntati" o "Scarica"."""
    feeds = load(card)
    followed = {feed["url"] for feed in feeds}
    added = 0
    for title, url in entries:
        if url not in followed:
            feeds.append({"title": free_title(feeds, clean(title, 60)), "url": url,
                          "keep": max(1, keep), "match": match, "files": []})
            followed.add(url)
            added += 1
    save(card, feeds)
    print(T("Importati {count} podcast.", count=added))
    fix_titles(card)


def configure(card, url, keep, match, paused):
    feeds = load(card)
    for feed in feeds:
        if feed["url"] == url:
            feed.update(keep=max(1, keep), match=match, paused=paused)
            save(card, feeds)
            print(T("Aggiornato: {title}", title=feed["title"]))


def set_active(card, active, url=None):
    """Spunta (o no) un podcast, o tutti se url è None."""
    feeds = load(card)
    for feed in feeds:
        if url in (None, feed["url"]):
            feed["paused"] = not active
    save(card, feeds)


def show(card):
    feeds = load(card)
    if not feeds:
        print(T("Nessun podcast. Aggiungine uno."))
    for number, feed in enumerate(feeds, 1):
        print(f"{number}. {feed['title']}  ("
              + T("ultimi {keep}, {count} sulla scheda", keep=feed["keep"], count=len(feed["files"])) + ")")


def remove(card, number):
    feeds = load(card)
    if not 1 <= number <= len(feeds):
        print(T("Numero non valido."))
        return
    gone = feeds.pop(number - 1)
    save(card, feeds)
    print(T("Non seguo più {title}. I file scaricati restano nella sua cartella.", title=gone["title"]))


def update(card, only=None):
    """Scarica i podcast spuntati; con `only` (un indirizzo) solo quello, anche se non spuntato."""
    fix_titles(card)
    feeds = load(card)
    for feed in feeds:
        check_cancel()
        if (feed["url"] != only) if only else feed.get("paused"):
            continue
        print(f"== {feed['title']}")
        try:
            _, episodes = read_feed(feed["url"])
        except (OSError, ValueError, ET.ParseError) as error:
            print("   " + T("salto, feed non leggibile: {error}", error=error))
            continue
        folder = card / "Podcasts" / feed["title"]
        folder.mkdir(parents=True, exist_ok=True)
        wanted = matching(episodes, feed.get("match", ""))[: feed["keep"]]
        if not wanted:
            print("   " + T("nessun episodio corrisponde al filtro"))
        complete = True
        for _, name, link in wanted:
            check_cancel()
            target = folder / name
            if not target.exists():
                print("   " + T("scarico {name}", name=name))
                try:
                    download(link, target)
                except (OSError, ValueError) as error:
                    print("   " + T("errore: {error}", error=error))
                    complete = False
                    continue
            if name not in feed["files"]:
                feed["files"].append(name)
            save(card, feeds)
        # pulizia: solo file scaricati da qui, e solo se i nuovi sono arrivati tutti
        if complete and wanted:
            names = {name for _, name, _ in wanted}
            for old in [n for n in feed["files"] if n not in names]:
                print("   " + T("tolgo {name}", name=old))
                (folder / old).unlink(missing_ok=True)
                feed["files"].remove(old)
            save(card, feeds)


def echo_sync(card):
    tool = sync_tool.find()
    if not tool:
        print(T("{tool} non trovato: mettilo in ~/Downloads. Il player rifarà la scansione da sé.", tool=SYNC_TOOL))
        return
    if not os.access(tool, os.X_OK):
        print(T("echo-sync non è eseguibile: chmod +x '{tool}'", tool=tool))
        return
    if subprocess.run([tool, str(card)]).returncode != 0:
        print(T("echo-sync ha segnalato un errore."))


def unmount(path):
    """Ritorna (riuscito, messaggio di errore)."""
    # dentro Flatpak findmnt e udisksctl vanno chiamati sul sistema ospite
    host = ["flatpak-spawn", "--host"] if Path("/.flatpak-info").exists() else []
    if MAC:
        command = ["diskutil", "eject", str(path)]
    else:
        source = subprocess.run([*host, "findmnt", "-no", "SOURCE", "--mountpoint", str(path)],
                                capture_output=True, text=True).stdout.strip()
        if not source:
            return False, T("non è un disco montato")
        command = [*host, "udisksctl", "unmount", "-b", source]
    result = subprocess.run(command, capture_output=True, text=True)
    return result.returncode == 0, result.stderr.strip() or result.stdout.strip()


def eject(card):
    os.sync()
    targets = [card] + [p for p in mounts() if p.name == INTERNAL and p != card]
    for path in targets:
        ok, message = unmount(path)
        if not ok:
            print(T("NON espulso {path}: {message}", path=path, message=message))


def menu(card):
    while True:
        print(f"\n--- podecho · {card} ---")
        show(card)
        choice = input(T("[a]ggiungi  [r]imuovi  [s]incronizza  [e]spelli  [q] esci > ")).strip().lower()
        if choice == "a":
            url = input(T("URL del feed RSS") + ": ").strip()
            keep = input(T("Quanti episodi tenere [3]: ")).strip()
            add(card, url, int(keep) if keep.isdigit() else 3)
        elif choice == "r":
            number = input(T("Numero: ")).strip()
            if number.isdigit():
                remove(card, int(number))
        elif choice == "s":
            update(card)
            echo_sync(card)
        elif choice == "e":
            eject(card)
            return
        elif choice == "q":
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__ if language() == "it" else HELP_EN, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--card")
    parser.add_argument("command", nargs="?", choices=["add", "opml", "list", "rm", "sync", "eject"])
    parser.add_argument("args", nargs="*")
    options = parser.parse_args()
    card = find_card(options.card)
    if options.command is None:
        menu(card)
    elif options.command == "add" and options.args:
        keep = options.args[1] if len(options.args) > 1 else "3"
        add(card, options.args[0], int(keep) if keep.isdigit() else 3)
    elif options.command == "opml" and options.args:
        keep = options.args[1] if len(options.args) > 1 else "1"
        try:
            import_feeds(card, read_opml(options.args[0]), int(keep) if keep.isdigit() else 1)
        except (OSError, ValueError) as error:
            parser.error(str(error))
    elif options.command == "list":
        show(card)
    elif options.command == "rm" and options.args and options.args[0].isdigit():
        remove(card, int(options.args[0]))
    elif options.command == "sync":
        update(card)
        echo_sync(card)
    elif options.command == "eject":
        eject(card)
    else:
        parser.error(T("argomenti mancanti o non validi"))


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()
