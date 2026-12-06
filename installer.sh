#!/data/data/com.termux/files/usr/bin/bash
# Installation du réveil dans Termux. Lancer : bash installer.sh
set -e
cd "$(dirname "$0")"

apt update
apt install -y python clang termux-api curl espeak
pip install pronotepy

# Démarrage automatique quand le téléphone s'allume (appli Termux:Boot)
mkdir -p ~/.termux/boot
cat > ~/.termux/boot/reveil.sh <<EOF
#!/data/data/com.termux/files/usr/bin/bash
termux-wake-lock
cd "$(pwd)"
python reveil.py >> reveil.log 2>&1
EOF
chmod +x ~/.termux/boot/reveil.sh

echo "Installé. Lance maintenant : bash ~/.termux/boot/reveil.sh"
