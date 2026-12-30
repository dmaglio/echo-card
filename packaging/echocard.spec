# Ricetta PyInstaller per "Echo Card.app" (usata da build-mac.sh)
import shutil

tools = [(shutil.which(name), ".") for name in ("ffmpeg", "ffprobe") if shutil.which(name)]

a = Analysis(
    ["../echocard.py"], pathex=[".."], binaries=tools,
    datas=[("../web-editor", "web-editor"), ("../assets", "assets")],
    hiddenimports=["gi._gi_cairo", "cairo"],
    hooksconfig={"gi": {"module-versions": {"Gtk": "4.0", "Gdk": "4.0"},
                        "icons": ["Adwaita"], "themes": ["Adwaita"], "languages": ["it", "en"]}},
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="echocard", console=False)
folder = COLLECT(exe, a.binaries, a.datas, name="echocard")
app = BUNDLE(folder, name="Echo Card.app", bundle_identifier="it.davide.echocard",
             icon="../assets/echocard.icns",
             info_plist={"NSHighResolutionCapable": True})
