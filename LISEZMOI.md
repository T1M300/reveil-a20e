# Installer le réveil sur le A20e

## 1. Les applis (depuis F-Droid, pas le Play Store)
Installe **F-Droid** depuis f-droid.org, puis dans F-Droid : **Termux**, **Termux:API**, **Termux:Boot**.
Ouvre Termux:Boot une fois, puis ferme-le.

## 2. Réglages Android
- Paramètres > Applications > Termux > Batterie : **Non restreint** (idem pour Termux:API et Termux:Boot).
- Paramètres > Écran de verrouillage : **Aucun** (pour appuyer sur le bouton sans code).
- Associe l'enceinte Bluetooth et laisse le Bluetooth allumé.

## 3. Copier le projet
Branche le A20e au PC en USB (mode « Transfert de fichiers ») et copie le dossier `reveil-a20e` dans `Download`.
Dans Termux :
```
termux-setup-storage
cp -r ~/storage/downloads/reveil-a20e ~/reveil
nano ~/reveil/config.json
```
Dans `config.json`, mets ta ville dans `"ville"` (Ctrl+O, Entrée, Ctrl+X pour enregistrer).

## 4. Installer et lancer
```
bash ~/reveil/installer.sh
bash ~/.termux/boot/reveil.sh
```
Laisse Termux ouvert en arrière-plan. Au prochain redémarrage, ça se relance tout seul.

## 5. Connecter Pronote
1. Dans Chrome sur le A20e, ouvre `http://localhost:8080` et ajoute la page à l'écran d'accueil.
2. Touche « Connexion Pronote ».
3. Sur le PC, dans Pronote : icône QR code, choisis un code à 4 chiffres.
4. Scanne le QR code avec Google Lens sur le A20e, copie le texte et colle-le dans la page avec le code.
5. La page d'accueil affiche alors l'heure de la prochaine alarme.

## Réglages (`config.json`)
- `horaires` : début du premier cours → heure d'alarme (8 h → 6 h 45, 9 h → 7 h, 10 h → 7 h 45, 11 h et après → 8 h).
- `avance_si_tres_tot_minutes` : si le cours commence avant 8 h, alarme 1 h 15 avant.
- `heure_secours` : heure de l'alarme si Pronote ne répond pas (lundi à vendredi).
- `mots_blouse`, `mots_ordi` : mots cherchés dans les devoirs.
- `pc_mac` : adresse MAC du PC pour le bouton « 💻 PC » (voir `TUTO-PC.md`).
- `ecoute` : `"0.0.0.0"` pour ouvrir la page depuis un autre téléphone (Wi-Fi ou Tailscale), `"127.0.0.1"` pour le A20e seul.

Après une modif : redémarre le téléphone, ou tape `pkill -f reveil.py` puis `bash ~/.termux/boot/reveil.sh`.
