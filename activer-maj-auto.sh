#!/data/data/com.termux/files/usr/bin/bash
# À lancer une seule fois : le réveil tournera depuis ~/reveil-git et se mettra à jour tout seul.
set -e
cd "$(dirname "$0")"
DOSSIER="$(pwd)"

# Garde la connexion Pronote de l'ancienne installation
if [ -f ~/reveil/identifiants.json ] && [ ! -f identifiants.json ]; then
  cp ~/reveil/identifiants.json .
fi

mkdir -p ~/.termux/boot
cat > ~/.termux/boot/reveil.sh <<EOF
#!/data/data/com.termux/files/usr/bin/bash
bash "$DOSSIER/demarrer.sh"
EOF
chmod +x ~/.termux/boot/reveil.sh

pkill -f demarrer.sh || true
pkill -f reveil.py || true
echo "C'est bon. Le réveil se met maintenant à jour tout seul."
nohup bash "$DOSSIER/demarrer.sh" > /dev/null 2>&1 &
