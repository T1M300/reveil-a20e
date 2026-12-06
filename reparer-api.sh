#!/data/data/com.termux/files/usr/bin/bash
# Répare « Unsupported argument type: --el api_server_starttime » (déc. 2026).
# Le paquet termux-api 0.60.1 envoie --el, que l'appli Termux:API 0.53.0 ne comprend pas.
# On recompile la version 0.60.0 (qui envoie --ei) et on bloque sa mise à jour.
# Quand une appli Termux:API plus récente que 0.53.0 sortira : apt-mark unhold termux-api && pkg upgrade
set -e

apt install -y git cmake clang make
cd "$TMPDIR"
rm -rf termux-api-package
git clone --depth 1 -b v0.60.0 https://github.com/termux/termux-api-package
cd termux-api-package
cmake . -DCMAKE_INSTALL_PREFIX="$PREFIX" -DCMAKE_POLICY_VERSION_MINIMUM=3.5
make
make install
apt-mark hold termux-api

echo "Réparé. Test (doit afficher la batterie) :"
termux-battery-status
