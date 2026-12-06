#!/data/data/com.termux/files/usr/bin/bash
# Installation du réveil dans Termux, depuis un clone git du dépôt :
#   git clone https://github.com/T1M300/reveil-a20e ~/reveil-git && bash ~/reveil-git/installer.sh
set -e
cd "$(dirname "$0")"

apt update
apt install -y python clang termux-api curl git
pip install pronotepy

# Contournement du bug --el de termux-api 0.60.1 (voir reparer-api.sh)
bash reparer-api.sh || true

# Démarrage automatique (Termux:Boot) + mises à jour automatiques depuis GitHub
bash activer-maj-auto.sh
