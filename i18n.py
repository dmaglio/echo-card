"""Traduzioni di Echo Card. Le frasi italiane nel codice fanno da chiave.

Per aggiungere una lingua: un nome in LANGUAGES e un dizionario in TRANSLATIONS.
"""
import os
import subprocess
import sys

import settings

LANGUAGES = {"it": "Italiano", "en": "English"}
_language = None

EN = {
    # sezioni e finestra principale
    "Musica": "Music", "Audiolibri": "Audiobooks", "Podcast": "Podcasts",
    "Equalizzatore": "Equalizer", "Temi": "Themes", "Registro": "Log",
    "Apri scheda…": "Open card…", "Espelli": "Eject", "Aggiungi file…": "Add files…",
    "Aggiungi cartella…": "Add folder…", "Tag e copertine…": "Tags and covers…",
    "Editor grafico…": "Graphical editor…", "Editor temi…": "Theme editor…",
    "Importa l'ultimo tema": "Import latest theme", "Segui": "Follow",
    "Non seguire": "Unfollow",
    "Annulla download": "Cancel download", "Elimina": "Delete", "Annulla": "Cancel",
    "Sostituisci": "Replace", "Nessuna scheda aperta": "No card open",
    "Scegli la scheda": "Choose the card", "Scegli cosa copiare": "Choose what to copy",
    "URL del feed RSS": "RSS feed URL",
    "Solo titoli con… (facoltativo)": "Only titles containing… (optional)",
    "Vuoto. Trascina qui i file.": "Empty. Drop files here.",
    "Una sottocartella vale come un solo libro: gli .m4b con capitoli vanno aggiunti come file singoli.":
        "A subfolder counts as one book: add .m4b files with chapters as single files.",
    "{card}  ·  liberi {free} di {total}": "{card}  ·  {free} free of {total}",
    "ultimi {keep}": "latest {keep}", ", solo “{match}”": ", only “{match}”",
    "Eliminare “{name}” dalla scheda?": "Delete “{name}” from the card?",
    "Sostituire “{name}” sulla scheda?": "Replace “{name}” on the card?",
    "L'operazione non si può annullare.": "This cannot be undone.",
    # messaggi del registro
    "Prima apri una scheda.\n": "Open a card first.\n",
    "Fatto.": "Done.", "Errore: {error}\n": "Error: {error}\n",
    "C'è già un'operazione in corso.\n": "Another operation is already running.\n",
    "Aspetta la fine dell'operazione prima di chiudere.\n":
        "Wait for the operation to finish before closing.\n",
    "Annullamento in corso…\n": "Cancelling…\n",
    "Download annullato. Gli episodi già completati restano sulla scheda.":
        "Download cancelled. Completed episodes stay on the card.",
    "Non disponibile: cartella vuota o operazione in corso.\n":
        "Not available: empty folder or operation in progress.\n",
    "Manca mutagen: sudo dnf install python3-mutagen\n":
        "mutagen is missing: sudo dnf install python3-mutagen\n",
    "Editor EQ non disponibile: {error}\n": "EQ editor not available: {error}\n",
    "Elenco podcast illeggibile: {error}\n": "Cannot read the podcast list: {error}\n",
    "c'è già: {name}": "already there: {name}", "copio: {name}": "copying: {name}",
    "copio e sistemo i capitoli: {name}": "copying and fixing chapters: {name}",
    "attenzione: {count} capitoli, EchoPod ne mostra al massimo 160":
        "warning: {count} chapters, EchoPod shows 160 at most",
    "ffmpeg/ffprobe non trovati: non controllo i capitoli":
        "ffmpeg/ffprobe not found: chapters not checked",
    "{tool} non trovato: scaricalo in ~/Downloads": "{tool} not found: download it to ~/Downloads",
    "echo-sync non è eseguibile: chmod +x '{tool}'": "echo-sync is not executable: chmod +x '{tool}'",
    "echo-sync ha segnalato un errore": "echo-sync reported an error",
    "espulso {path}": "ejected {path}", "NON espulso {path}: {message}": "NOT ejected {path}: {message}",
    "importato: {name}": "imported: {name}",
    "attenzione: EchoPod mostra al massimo {count} temi": "warning: EchoPod shows {count} themes at most",
    "Nessun file .echotheme in {saved} o in {downloads}\n":
        "No .echotheme file in {saved} or {downloads}\n",
    # podcast
    "Scheda non trovata: {card}": "Card not found: {card}",
    "Non riesco a scegliere la scheda: indicala con --card /run/media/utente/NOME":
        "Cannot pick the card: pass it with --card /run/media/user/NAME",
    "indirizzo non valido: {url}": "invalid address: {url}",
    "non sembra un feed RSS di un podcast": "this does not look like a podcast RSS feed",
    "download incompleto": "incomplete download",
    "Aggiornato: {title}": "Updated: {title}", "Feed non leggibile: {error}": "Cannot read feed: {error}",
    "Aggiunto: {title} ({count} episodi nel feed, ne tengo {keep})":
        "Added: {title} ({count} episodes in the feed, keeping {keep})",
    "Nessun podcast. Aggiungine uno.": "No podcasts. Add one.", "Numero non valido.": "Invalid number.",
    "ultimi {keep}, {count} sulla scheda": "latest {keep}, {count} on the card",
    "Non seguo più {title}. I file scaricati restano nella sua cartella.":
        "Stopped following {title}. Downloaded files stay in its folder.",
    "salto, feed non leggibile: {error}": "skipping, cannot read feed: {error}",
    "nessun episodio corrisponde al filtro": "no episode matches the filter",
    "scarico {name}": "downloading {name}", "errore: {error}": "error: {error}",
    "tolgo {name}": "removing {name}",
    "{tool} non trovato: mettilo in ~/Downloads. Il player rifarà la scansione da sé.":
        "{tool} not found: put it in ~/Downloads. The player will rescan by itself.",
    "echo-sync ha segnalato un errore.": "echo-sync reported an error.",
    "non è un disco montato": "not a mounted disk",
    "[a]ggiungi  [r]imuovi  [s]incronizza  [e]spelli  [q] esci > ":
        "[a]dd  [r]emove  [s]ync  [e]ject  [q]uit > ",
    "Quanti episodi tenere [3]: ": "How many episodes to keep [3]: ", "Numero: ": "Number: ",
    "argomenti mancanti o non validi": "missing or invalid arguments",
    # OPML e impostazioni dei feed
    "Importa OPML…": "Import OPML…", "Importa OPML": "Import OPML", "Importa": "Import",
    "Impostazioni…": "Settings…", "Scegli il file OPML": "Choose the OPML file",
    "Episodi da tenere": "Episodes to keep", "Salva": "Save",
    "Scarica le novità di questo podcast": "Download new episodes of this podcast",
    "{new} podcast nuovi, {known} già seguiti.": "{new} new podcasts, {known} already followed.",
    "Valgono per tutti i selezionati; poi ogni podcast si regola da solo.":
        "Applied to all selected ones; afterwards each podcast has its own settings.",
    "Importati {count} podcast.": "Imported {count} podcasts.",
    "OPML non leggibile: {error}": "Cannot read OPML: {error}",
    "nessun feed in questo file OPML": "no feeds in this OPML file",
    "Leggo i nomi di {count} podcast…": "Reading the names of {count} podcasts…",
    "nome non disponibile per {url}: {error}": "no name available for {url}: {error}",
    "Scarica spuntati": "Download ticked",
    "Tutti": "All",
    "Nessuno": "None",
    "Includi in “Scarica spuntati”": "Include in “Download ticked”",
    "Create le cartelle mancanti: {folders}\n": "Created the missing folders: {folders}\n",
    "Aggiungi file (nei podcast: nuovo feed)": "Add files (in Podcasts: new feed)",
    "Aggiorna l'elenco": "Refresh the list",
    "Scarica i podcast spuntati": "Download ticked podcasts",
    "Lancia echo-sync": "Run echo-sync",
    "Chiudi": "Close",
    "Cambia sezione": "Switch section",
    "Generali": "General",
    "Informazioni": "About",
    "Scorciatoie da tastiera": "Keyboard shortcuts",
    "Gestione della scheda di un lettore con firmware EchoPod.": "Card manager for players running the EchoPod firmware.",
    "EchoPod, echo-sync e l'editor dei temi sono di BasilSkyWalk.": "EchoPod, echo-sync and the theme editor are by BasilSkyWalk.",
    "Software libero, licenza GPL-3.0.": "Free software, GPL-3.0 licence.",
    "Apri scheda": "Open card",
    "Tag e copertine": "Tags and covers",
    "Annulla il download": "Cancel the download",
    "Vista a elenco": "List view",
    "Vista a icone": "Icon view",
    "Elenco o icone": "List or icons",
    # tag e copertine
    "Tag e copertine di questa cartella…": "Tags and covers of this folder…",
    "Tag e copertina di questo file…": "Tags and cover of this file…",
    "Titolo": "Title", "Artista": "Artist", "Artista album": "Album artist", "Genere": "Genre",
    "Anno": "Year", "Traccia": "Track", "Disco": "Disc",
    "Tag e copertine · {name}": "Tags and covers · {name}",
    "Filtra per cartella o nome": "Filter by folder or name", "Seleziona tutti": "Select all",
    "I campi lasciati vuoti non cambiano.": "Empty fields are left unchanged.",
    "Applica ai selezionati": "Apply to selected",
    "Titolo e traccia dal nome file": "Title and track from file name",
    "Numera tracce in ordine": "Number tracks in order", "Scegli copertina…": "Choose cover…",
    "Salva anche cover.jpg nella cartella": "Also save cover.jpg in the folder",
    "Togli copertina": "Remove cover", "Immagini": "Images", "Scegli la copertina": "Choose the cover",
    "{count} selezionati (Ctrl o Maiusc per sceglierne più di uno)":
        "{count} selected (Ctrl or Shift to pick more than one)",
    "(diversi)": "(various)", "Seleziona almeno un file.\n": "Select at least one file.\n",
    "cover.jpg non salvata nella cartella principale": "cover.jpg not saved in the top folder",
    "formato non riconosciuto: {name}": "unrecognised format: {name}",
    "immagine non convertibile": "cannot convert image",
    "ERRORE {name}: {error}": "ERROR {name}: {error}",
    "{count} file non modificati": "{count} files not modified",
    # equalizzatore
    "Campana": "Peak", "Bassi (shelf)": "Low shelf", "Alti (shelf)": "High shelf", "Piatto": "Flat",
    "Editor equalizzatore": "Equalizer editor", "Parti da": "Start from",
    "Confronta con (tratteggio)": "Compare with (dashed)", "nessuno": "none",
    "Aggiungi filtro": "Add filter", "Togli filtro": "Remove filter", "Nome": "Name",
    "Salva sulla scheda": "Save to card",
    "{used}/{total} filtri · il volume generale scende di {db} dB per non distorcere":
        "{used}/{total} filters · overall volume drops by {db} dB to avoid distortion",
    "Serve un nome e almeno un filtro.": "A name and at least one filter are required.",
    "EchoPod legge al massimo {count} file: eliminane uno.":
        "EchoPod reads {count} files at most: delete one.",
    "Salvato EQ/{name}": "Saved EQ/{name}", "Sovrascrivere “{name}”?": "Overwrite “{name}”?",
    "Sovrascrivi": "Overwrite",
    # opzioni ed echo-sync
    "Opzioni…": "Options…", "Opzioni": "Options", "Lingua": "Language",
    "Controlla gli aggiornamenti all'avvio (una volta al giorno)": "Check for updates at startup (once a day)",
    "Scarica da solo le nuove versioni": "Download new versions automatically",
    "Usa la stessa versione del firmware EchoPod installato sul lettore.":
        "Use the same version as the EchoPod firmware on your player.",
    "Controlla ora": "Check now", "Scarica": "Download",
    "Versione scaricata: {version}": "Downloaded version: {version}",
    "In uso: {path} (versione sconosciuta)": "In use: {path} (unknown version)",
    "echo-sync non è installato.": "echo-sync is not installed.",
    "Controllo in corso…": "Checking…", "Controllo non riuscito: {error}": "Check failed: {error}",
    "È l'ultima versione.": "This is the latest version.",
    "Disponibile: {version}": "Available: {version}",
    "Disponibile echo-sync {version}: scaricalo da Opzioni.\n":
        "echo-sync {version} is available: download it from Options.\n",
    "scarico echo-sync {version}…": "downloading echo-sync {version}…",
    "echo-sync {version} installato": "echo-sync {version} installed",
    "Scaricare echo-sync?": "Download echo-sync?",
    "Dalle release ufficiali di EchoPod su GitHub, con verifica del checksum.":
        "From the official EchoPod releases on GitHub, checksum verified.",
    "echo-sync non trovato. Questo computer non ha una versione pronta.\n":
        "echo-sync not found. There is no prebuilt version for this computer.\n",
    # editor temi
    "Editor temi": "Theme editor",
    "Salvato in: ": "Saved to: ",
    "Salvataggio non riuscito: controlla che Echo Card sia aperta.":
        "Save failed: check that Echo Card is running.",
    "salvato: {path}\n": "saved: {path}\n",
    "Cartella web-editor non trovata (o porta 8770 occupata): apro l'editor online.\n":
        "web-editor folder not found (or port 8770 busy): opening the online editor.\n",
    "Editor aperto nel browser. Salva il tema, poi usa “Importa l'ultimo tema”.\n":
        "Editor opened in the browser. Save the theme, then use “Import latest theme”.\n",
}
TRANSLATIONS = {"en": EN}


def _system_language():
    value = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or ""
    if sys.platform == "darwin":
        # la lingua scelta nelle Impostazioni di Sistema conta più di quella del terminale
        result = subprocess.run(["defaults", "read", "-g", "AppleLanguages"],
                                capture_output=True, text=True)
        first = result.stdout.replace("(", "").strip().strip('"')
        value = first or value
    return "it" if value.lower().startswith("it") else "en"


def language():
    """Scelta: variabile ECHOCARD_LANG, poi quella salvata, poi quella del sistema."""
    global _language
    if _language is None:
        chosen = os.environ.get("ECHOCARD_LANG")
        if chosen not in LANGUAGES:
            chosen = settings.load()["language"]
        _language = chosen if chosen in LANGUAGES else _system_language()
    return _language


def set_language(code):
    global _language
    _language = code
    settings.save(language=code)


def T(text, **values):
    text = TRANSLATIONS.get(language(), {}).get(text, text)
    return text.format(**values) if values else text
