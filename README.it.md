# Echo Card

<img src="assets/it.davide.echocard.svg" width="96" alt="Echo Card">

Applicazione desktop (GTK 4) per gestire la scheda SD di uno Snowsky Echo Mini con il firmware
[EchoPod](https://github.com/BasilSkyWalk/echopod). Linux e macOS, in italiano e inglese.

*[Read in English](README.md)*

Strumento non ufficiale, non affiliato a EchoPod né a FiiO.

![Finestra principale](docs/screenshots/main.png)

## Cosa fa

- Musica, audiolibri, podcast, preset EQ e temi: aggiunta (anche trascinando), eliminazione, spazio libero, espulsione.
- Sistema i capitoli degli m4b/m4a durante la copia, senza ricodifica.
- Podcast da feed RSS o file OPML: per ciascuno numero di episodi e filtro sul titolo. Spunti quelli da scaricare, oppure ne prendi uno solo col suo pulsante Scarica.
- Vista a elenco o a icone, con le copertine, per musica, audiolibri e podcast.
- Scorciatoie da tastiera (⌘ su Mac, Ctrl su Linux): l'elenco è in Opzioni → Informazioni, oppure premi F1.
- Tag e copertine su più file insieme; con il tasto destro solo su una cartella o un file.
- Editor grafico dell'equalizzatore.
- Editor temi di EchoPod in locale.
- Scarica echo-sync dalle release ufficiali (con verifica SHA-256) e controlla gli aggiornamenti.

## Avvio dai sorgenti

Vedi i comandi per Fedora e macOS nel [README inglese](README.md#run-from-source).

## Compilare un file unico

Gli script non sono ancora stati eseguiti per intero; segnala gli errori.

- **Mac:** `bash packaging/build-mac.sh` crea `EchoCard.dmg` (app non firmata).
- **Linux:** `bash packaging/build-flatpak.sh` crea `EchoCard.flatpak`, da installare con
  `flatpak install --user EchoCard.flatpak`.

## Licenza

GPL-3.0. `web-editor/` è la build dell'editor temi di EchoPod (commit `9b5bbfa`).
