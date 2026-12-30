"""Miniature delle copertine per la vista a icone."""
import base64

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib  # noqa: E402

import podecho  # noqa: E402

SIZE = 224  # il doppio dei 112 punti a video, per gli schermi HiDPI
IMAGES = {".jpg", ".jpeg", ".png"}
NAMES = ("cover", "folder", "front", "copertina")
_cache = {}


def embedded(path):
    """I byte della copertina incorporata, oppure None."""
    try:
        import mutagen
        from mutagen.flac import Picture

        audio = mutagen.File(path)
        if audio is None:
            return None
        if getattr(audio, "pictures", None):  # FLAC
            return audio.pictures[0].data
        tags = audio.tags
        if tags is None:
            return None
        if hasattr(tags, "getall") and tags.getall("APIC"):  # MP3
            return tags.getall("APIC")[0].data
        if "covr" in tags:  # MP4
            return bytes(tags["covr"][0])
        if "metadata_block_picture" in tags:  # Ogg
            return Picture(base64.b64decode(tags["metadata_block_picture"][0])).data
    except Exception:  # un file rotto ha semplicemente l'icona generica
        return None
    return None


def pixbuf_from(data):
    loader = GdkPixbuf.PixbufLoader()

    def fit(_loader, width, height):
        scale = min(1, SIZE / max(width, height, 1))
        loader.set_size(max(1, round(width * scale)), max(1, round(height * scale)))

    loader.connect("size-prepared", fit)
    try:
        loader.write(data)
        loader.close()
    except GLib.Error:
        return None
    return loader.get_pixbuf()


def candidates(path, files):
    """Dove cercare la copertina, in ordine di preferenza."""
    if not path.is_dir():
        yield path
        return
    images = [f for f in files if f.suffix.lower() in IMAGES]
    yield from sorted((f for f in images if f.stem.lower() in NAMES), key=lambda f: len(f.parts))
    yield from [f for f in files if f.suffix.lower() in podecho.AUDIO][:5]
    yield from images[:1]


def thumbnail(path):
    """GdkPixbuf della copertina di un file o di una cartella, None se non c'è."""
    try:
        files = (sorted(f for f in path.rglob("*") if f.is_file() and not f.name.startswith("."))
                 if path.is_dir() else [path])
        key = (str(path), max((f.stat().st_mtime_ns for f in files), default=0), len(files))
        if key not in _cache:
            found = None
            for source in candidates(path, files):
                data = source.read_bytes() if source.suffix.lower() in IMAGES else embedded(source)
                found = pixbuf_from(data) if data else None
                if found:
                    break
            _cache[key] = found
        return _cache[key]
    except OSError:  # file sparito o scheda tolta nel frattempo
        return None
