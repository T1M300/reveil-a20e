# Réveil A20e — cahier des charges

Ancien Samsung A20e transformé en réveil intelligent (Termux + Python).

## Matériel
- A20e dans la pièce juste après la porte de la chambre, branché en permanence (prise programmable conseillée pour la batterie).
- Enceinte Bluetooth sous le lit.

## Le matin
1. L'alarme sonne sur l'enceinte.
2. Pour la couper : se lever, aller au téléphone, gros bouton « Je suis levé ».
3. Briefing vocal :
   - heure du premier cours ;
   - profs absents (et prévenir si un prof devient absent dans la journée) ;
   - « prends ta blouse » / « prends ton ordi » si c'est marqué dans les devoirs ;
   - physique → cahier de physique ; maths ou maths expertes → cahier de maths ; sinon → juste le trieur.

## À tout moment
- Bouton « Météo » : pluie, neige, températures de la journée.

## Technique
- Termux + Termux:API (installés depuis F-Droid).
- pronotepy, connexion par QR code Pronote (pas de mot de passe stocké).
- Open-Meteo pour la météo (gratuit, sans clé).
- Synthèse vocale du téléphone.

## Heure d'alarme
- Calée sur le premier vrai cours (pas annulé) : 8 h → 6 h 45, 9 h → 7 h, 10 h → 7 h 45, 11 h et après → 8 h. Début arrondi à l'heure la plus proche, demi-heure pile vers le bas (9 h 30 → 9 h, 9 h 50 → 10 h). Avant 8 h : 1 h 15 avant.
- Si Pronote ne répond pas : `heure_secours` du lundi au vendredi.
