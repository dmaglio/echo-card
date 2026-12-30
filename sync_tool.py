"""Scarica echo-sync dalle release di EchoPod e controlla se ce n'è una più nuova."""
import hashlib
import json
import os
import platform
import shutil
import sys
import urllib.request
from pathlib import Path

API = "https://api.github.com/repos/BasilSkyWalk/echopod/releases/latest"
DOWNLOADS_URL = "https://github.com/BasilSkyWalk/echopod/releases/download/"
AGENT = {"User-Agent": "echocard"}
APP = Path(__file__).resolve().parent
FOLDER = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "echocard" / "tools"
NAME = "echo-sync-macos-arm64" if sys.platform == "darwin" else "echo-sync-linux-x64"
# le release hanno solo Mac con chip Apple e Linux a 64 bit Intel/AMD
SUPPORTED = platform.machine().lower() in (("arm64",) if sys.platform == "darwin" else ("x86_64", "amd64"))


def _open(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=30)


def installed_version():
    """Versione scaricata da qui, o None."""
    try:
        info = json.loads((FOLDER / "version.json").read_text("utf-8"))
        return info["tag"] if (FOLDER / NAME).is_file() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def find(extra_folders=()):
    """echo-sync da usare: prima quello gestito dall'app, poi quelli messi a mano."""
    places = [FOLDER / NAME, shutil.which(NAME), APP / NAME,
              *(Path(f) / NAME for f in extra_folders), Path.home() / "Downloads" / NAME]
    return next((str(p) for p in places if p and Path(p).is_file()), None)


def latest():
    """Ultima release: {'tag', 'url', 'sha256'}."""
    with _open(API) as response:
        release = json.load(response)
    asset = next((a for a in release.get("assets", []) if a.get("name") == NAME), None)
    if not asset:
        raise ValueError(f"{release.get('tag_name')}: {NAME} ?")
    kind, _, digest = (asset.get("digest") or "").partition(":")
    url = asset.get("browser_download_url", "")
    # niente si esegue senza indirizzo ufficiale e checksum
    if kind != "sha256" or len(digest) != 64 or not url.startswith(DOWNLOADS_URL):
        raise ValueError(f"{NAME}: checksum / URL ?")
    return {"tag": release["tag_name"], "url": url, "sha256": digest}


def install(release):
    FOLDER.mkdir(parents=True, exist_ok=True)
    part = FOLDER / ("." + NAME + ".part")
    try:
        check = hashlib.sha256()
        with _open(release["url"]) as response, open(part, "wb") as out:
            while chunk := response.read(1 << 16):
                check.update(chunk)
                out.write(chunk)
        if check.hexdigest() != release["sha256"]:
            raise ValueError("SHA-256 mismatch")
        part.chmod(0o755)
        part.replace(FOLDER / NAME)
        (FOLDER / "version.json").write_text(json.dumps({"tag": release["tag"]}), "utf-8")
    finally:
        part.unlink(missing_ok=True)
