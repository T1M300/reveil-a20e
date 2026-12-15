# Allumer le PC depuis le téléphone (Wake-on-LAN)

⏱️ 10 minutes, une seule fois. Le PC doit être **branché à la box par câble Ethernet** (en Wi-Fi ça ne marche pas).

---

## Étape 1 — Récupérer l'adresse MAC du PC (1 min)

1. Sur le PC, touche **Windows**, tape `cmd`, Entrée.
2. Tape `ipconfig /all`, Entrée.
3. Cherche le bloc **« Carte Ethernet »** (pas « Wi-Fi ») et note la ligne **Adresse physique**,
   par exemple `A1-B2-C3-D4-E5-F6`. 📝

## Étape 2 — Réglages Windows (3 min)

**a) La carte réseau**
1. Clic droit sur le bouton Démarrer → **Gestionnaire de périphériques**.
2. Ouvre **Cartes réseau** → double-clic sur la carte Ethernet (Realtek, Intel…).
3. Onglet **Gestion de l'alimentation** : coche les 3 cases
   (« Autoriser l'ordinateur à éteindre… », « Autoriser ce périphérique à sortir l'ordinateur de la veille », « N'autoriser qu'un paquet magique… »).
4. Onglet **Avancé** : mets **Wake on Magic Packet** sur **Activé** (et **Wake on pattern match** aussi si présent). OK.

**b) Désactiver le démarrage rapide**
1. Touche Windows, tape `powercfg.cpl`, Entrée.
2. À gauche : **Choisir l'action des boutons d'alimentation**.
3. **Modifier des paramètres actuellement non disponibles**.
4. **Décoche** « Activer le démarrage rapide ». Enregistrer.

## Étape 3 — Réglage du BIOS (3 min)

1. Redémarre le PC et appuie plusieurs fois sur **Suppr** (ou **F2**) dès l'allumage.
2. Cherche dans les menus (souvent *Advanced* → *APM* / *Power Management*) :
   - **Wake on LAN** / **Power On by PCI-E** / **Resume by PCI-E Device** → **Enabled**
   - **ErP** / **EuP** / **Deep Sleep** → **Disabled**
3. **F10** pour enregistrer et quitter.

## Étape 4 — Mettre l'adresse MAC dans le réveil (1 min)

Le plus simple : **envoie-moi l'adresse MAC** et je la mets.

Ou toi-même : sur github.com, ouvre le dépôt `reveil-a20e` → `config.json` → ✏️ (crayon) →
remplace `"pc_mac": ""` par ton adresse, ex. `"pc_mac": "A1-B2-C3-D4-E5-F6"` → **Commit changes**.
Le A20e se met à jour tout seul en 5 minutes.

⚠️ Ne modifie pas `config.json` directement sur le A20e, sinon les mises à jour automatiques se bloquent.

## Étape 5 — Tester 🎉

1. **Éteins** le PC normalement (Démarrer → Arrêter).
2. Sur le A20e, page du réveil : touche le bouton orange **💻 PC**.
3. Le PC s'allume en quelques secondes.

### Depuis ton téléphone perso
Le bouton 💻 est sur la page du A20e. Pour ton propre téléphone, installe l'appli
**« Wake On Lan »** (Play Store ou F-Droid), ajoute un appareil avec la même adresse MAC,
et touche-le — en étant **connecté au Wi-Fi de la maison**.

---

## Depuis l'extérieur (4G, lycée…) avec la Livebox 🌍

On passe par le **A20e**, qui est toujours allumé à la maison : ton téléphone lui parle à distance,
et lui allume le PC. Pour ça on utilise **Tailscale** (gratuit), un « tunnel privé » entre tes deux téléphones.
Rien à toucher sur la Livebox.

1. **Sur le A20e** : installe **Tailscale** (Play Store), ouvre-le, connecte-toi avec ton compte Google,
   accepte la demande de VPN. Dans Paramètres > Applications > Tailscale > Batterie : **Non restreint**.
   Note l'adresse qui commence par **100.** (ex. `100.64.12.34`). 📝
2. **Sur ton téléphone perso** : installe **Tailscale**, connecte-toi avec **le même compte Google**.
3. Sur ton téléphone perso, ouvre Chrome à l'adresse `http://100.64.12.34:8080` (ton adresse en 100.)
   → la page du réveil s'affiche → **⋮ > Ajouter à l'écran d'accueil**.
4. Où que tu sois, ouvre cette icône et touche **💻 PC**. 🎉

ℹ️ À la maison sur le Wi-Fi, ça marche aussi avec l'adresse du A20e sur la box
(Livebox : `http://192.168.1.1` > Mon réseau > le A20e), ex. `http://192.168.1.20:8080`.

---

## Ça ne marche pas ?

| Problème | Solution |
|---|---|
| « Adresse MAC du PC manquante » | Étape 4 pas faite ou pas encore mise à jour (attends 5 min). |
| Rien ne se passe | Vérifie que la petite LED de la prise Ethernet du PC reste allumée quand le PC est éteint. Sinon → revoir l'étape 3 (BIOS, ErP désactivé). |
| Marche après une mise en veille mais pas après un arrêt | Démarrage rapide encore actif → étape 2b. |
| Page injoignable depuis l'extérieur | Tailscale doit être allumé sur les deux téléphones (même compte), et le réveil lancé sur le A20e. |
| Marche une fois puis plus | Le PC a été débranché de la prise : il faut l'allumer une fois au bouton après une coupure de courant. |
