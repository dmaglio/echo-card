#!/bin/sh
# Crea ../EchoCard.flatpak. Va eseguito su Linux con flatpak installato.
set -e
cd "$(dirname "$0")"
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user -y flathub org.flatpak.Builder org.gnome.Platform//50 org.gnome.Sdk//50
flatpak run org.flatpak.Builder --user --force-clean --repo=build/repo build/app it.davide.echocard.yml
flatpak build-bundle --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
    build/repo ../EchoCard.flatpak it.davide.echocard
echo "Fatto. Installa con: flatpak install --user EchoCard.flatpak"
