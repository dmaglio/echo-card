#!/bin/bash
# Crea ../EchoCard.dmg. Va eseguito su un Mac.
set -e
cd "$(dirname "$0")"
brew install gtk4 pygobject3 py3cairo adwaita-icon-theme ffmpeg
"$(brew --prefix)/bin/python3" -m venv --system-site-packages build/venv
build/venv/bin/pip install mutagen pyinstaller
build/venv/bin/pyinstaller --noconfirm --workpath build/work --distpath build/dist echocard.spec
rm -rf build/dmg
mkdir build/dmg
cp -R "build/dist/Echo Card.app" build/dmg/
ln -s /Applications build/dmg/Applications
hdiutil create -volname "Echo Card" -srcfolder build/dmg -ov -format UDZO ../EchoCard.dmg
echo "Fatto: $(cd .. && pwd)/EchoCard.dmg"
