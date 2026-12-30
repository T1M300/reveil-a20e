"""Réveil A20e : alarme calée sur Pronote, briefing vocal et bouton météo.

Tourne dans Termux (avec Termux:API). Lancer : python reveil.py
Page des boutons : http://localhost:8080 sur le téléphone.
"""

import json
import math
import struct
import shutil
import socket
import subprocess
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import uuid as uuidlib
import wave
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
FICHIER_CONFIG = DOSSIER / "config.json"
FICHIER_IDENTIFIANTS = DOSSIER / "identifiants.json"  # jeton Pronote, jamais le mot de passe
FICHIER_SON = DOSSIER / "alarme.wav"
DUREE_SON = 4.0  # secondes
DUREE_MAX_ALARME = 30 * 60  # l'alarme s'arrête seule après 30 min

CONFIG = json.loads(FICHIER_CONFIG.read_text(encoding="utf-8"))


def journal(*morceaux):
    print(datetime.now().strftime("%H:%M:%S"), *morceaux, flush=True)


# ---------- Commandes du téléphone (Termux:API) ----------

def termux(*args, attendre=True):
    """Lance une commande Termux:API. Sur PC (tests), affiche juste la commande."""
    try:
        if attendre:
            subprocess.run(args, timeout=120, check=False)
        else:
            subprocess.Popen(args)
    except FileNotFoundError:
        journal("[simulation]", " ".join(args))


def dire(texte):
    """Pas de voix (choix du 06/12) : le texte s'affiche sur la page et dans le journal."""
    journal("AFFICHE :", texte.replace(chr(10), " "))


def notifier(titre, texte, ident="info", boutons=()):
    args = ["termux-notification", "--id", ident, "--title", titre, "--content", texte,
            "--priority", "max"]
    for i, (nom, chemin) in enumerate(boutons, start=1):
        commande = f"curl -s -X POST http://localhost:{CONFIG['port']}{chemin}"
        args += [f"--button{i}", nom, f"--button{i}-action", commande]
    if ident == "alarme":
        args += ["--ongoing"]
    termux(*args)


def creer_son():
    """Bips montants, sans rien télécharger."""
    if FICHIER_SON.exists():
        return
    taux = 22050
    echantillons = []
    for n in range(int(DUREE_SON * taux)):
        t = n / taux
        bip = (t % 0.5) < 0.3
        freq = 880 + 440 * (t / DUREE_SON)
        valeur = 0.8 * math.sin(2 * math.pi * freq * t) if bip else 0.0
        echantillons.append(struct.pack("<h", int(valeur * 32767)))
    with wave.open(str(FICHIER_SON), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(taux)
        f.writeframes(b"".join(echantillons))


# ---------- Alarme ----------

def recuperer_musique():
    """Si un fichier du même nom est dans Téléchargements du téléphone, on le prend (rien à taper)."""
    nom = CONFIG.get("musique", "")
    source = Path.home() / "storage" / "downloads" / nom
    cible = DOSSIER / nom
    try:
        if nom and source.is_file() and (not cible.is_file() or source.stat().st_size != cible.stat().st_size):
            cible.write_bytes(source.read_bytes())
            journal("Nouvelle musique d'alarme copiée")
    except OSError as erreur:
        journal("Musique illisible dans Téléchargements :", erreur)


def son_adouci(preparer=True):
    """Copie de la musique avec le son multiplié par « gain_musique » (0.5 = moitié).
    Faite une fois avec ffmpeg (installé tout seul) ; sans ffmpeg, on garde l'original."""
    musique = DOSSIER / CONFIG.get("musique", "")
    gain = CONFIG.get("gain_musique", 1)
    if not musique.is_file() or gain == 1:
        return musique
    cible = DOSSIER / f"{musique.stem}_gain{gain}.mp3"
    if cible.is_file() and cible.stat().st_mtime >= musique.stat().st_mtime:
        return cible
    if not preparer:
        return musique  # pendant l'alarme : on ne fait pas attendre, on prend l'original
    try:
        if not shutil.which("ffmpeg") and shutil.which("apt"):
            journal("Installation de ffmpeg…")
            subprocess.run(["apt", "install", "-y", "ffmpeg"], capture_output=True, timeout=1800)
        if shutil.which("ffmpeg"):
            temp = cible.with_name("en_cours_" + cible.name)  # renommé à la fin : jamais de fichier à moitié fait
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(musique),
                            "-af", f"volume={gain}", str(temp)], capture_output=True, timeout=600)
            if temp.is_file() and temp.stat().st_size > 0:
                temp.replace(cible)
                journal("Musique adoucie prête :", cible.name)
                return cible
    except (OSError, subprocess.TimeoutExpired) as erreur:
        journal("Musique adoucie impossible :", erreur)
    return musique


def lecture_en_cours():
    try:
        sortie = subprocess.run(["termux-media-player", "info"], capture_output=True,
                                text=True, timeout=20).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return True  # PC (tests) ou pas de réponse : on ne relance pas
    return "Playing" in sortie


class Alarme:
    def __init__(self):
        self.arret = threading.Event()
        self.en_cours = False

    def sonner(self):
        if self.en_cours:
            return
        self.en_cours = True
        self.arret.clear()
        threading.Thread(target=self._boucle, daemon=True).start()

    def _boucle(self):
        """Musique (config « musique ») en boucle, sinon les bips. Volume progressif :
        part de « volume_depart » et monte d'un cran toutes les « secondes_par_cran » jusqu'à « volume »."""
        journal("ALARME")
        recuperer_musique()
        musique = son_adouci(preparer=False)
        son = musique if musique.is_file() else FICHIER_SON
        volume = CONFIG.get("volume_depart", 4)
        termux("termux-volume", "music", str(volume))
        notifier("Debout !", "Lève-toi pour couper l'alarme.", "alarme",
                 [("Je suis levé", "/stop")])
        debut = dernier_cran = time.time()
        termux("termux-media-player", "play", str(son))
        rappel = DOSSIER / CONFIG.get("rappel", "rappel.mp3")
        while not self.arret.wait(2) and time.time() - debut < DUREE_MAX_ALARME:
            # Pas levé au bout de « rappel_apres_secondes » : on passe au son de rappel
            if son != rappel and rappel.is_file() and time.time() - debut >= CONFIG.get("rappel_apres_secondes", 180):
                son = rappel
                journal("Rappel : toujours pas levé")
                termux("termux-media-player", "play", str(son))
            if volume < CONFIG["volume"] and time.time() - dernier_cran >= CONFIG.get("secondes_par_cran", 20):
                volume += 1
                dernier_cran = time.time()
                termux("termux-volume", "music", str(volume))
            if not lecture_en_cours():
                termux("termux-media-player", "play", str(son))  # fin du morceau : on reprend
        termux("termux-media-player", "stop")
        termux("termux-notification-remove", "alarme")
        self.en_cours = False

    def couper(self):
        if not self.en_cours:
            return False
        self.arret.set()
        return True


ALARME = Alarme()


# ---------- Pronote ----------

VERROU_PRONOTE = threading.Lock()
_client = None


def _sauver_identifiants(client):
    FICHIER_IDENTIFIANTS.write_text(json.dumps(client.export_credentials()), encoding="utf-8")


def connexion_qr(contenu_qr, pin):
    """Première connexion : contenu du QR code Pronote + code à 4 chiffres choisi sur le PC."""
    import pronotepy
    global _client
    qr = json.loads(contenu_qr)
    with VERROU_PRONOTE:
        client = pronotepy.Client.qrcode_login(qr, pin, str(uuidlib.uuid4()))
        _sauver_identifiants(client)
        _client = client
    journal("Connecté à Pronote :", client.info.name)
    return client.info.name


def client_pronote():
    """Client connecté (se reconnecte avec le jeton si besoin). Appeler sous VERROU_PRONOTE."""
    import pronotepy
    global _client
    if _client is not None:
        try:
            if _client.session_check():
                _sauver_identifiants(_client)
        except Exception:
            _client = None
    if _client is None:
        if not FICHIER_IDENTIFIANTS.exists():
            raise RuntimeError("Pronote pas encore connecté")
        identifiants = json.loads(FICHIER_IDENTIFIANTS.read_text(encoding="utf-8"))
        _client = pronotepy.Client.token_login(**identifiants)
        # Le jeton change à chaque connexion : on garde le nouveau tout de suite.
        _sauver_identifiants(_client)
    return _client


def cours_du_jour(jour):
    with VERROU_PRONOTE:
        cours = client_pronote().lessons(jour)
    return sorted(cours, key=lambda c: c.start)


def devoirs_du_jour(jour):
    with VERROU_PRONOTE:
        return client_pronote().homework(jour, jour)


# ---------- Analyse ----------

def sans_accents(texte):
    texte = unicodedata.normalize("NFD", texte or "")
    return "".join(c for c in texte if unicodedata.category(c) != "Mn").lower()


def matiere(cours):
    return cours.subject.name.capitalize() if cours.subject else "un cours"


def est_annule(cours):
    statut = sans_accents(cours.status)
    return cours.canceled or "absent" in statut or "annul" in statut


def cours_reels(cours):
    return [c for c in cours if not est_annule(c)]


def heure_parlee(moment):
    if moment.minute == 0:
        return f"{moment.hour} heures"
    return f"{moment.hour} heures {moment.minute:02d}"


def contient(texte, mots):
    texte = sans_accents(texte)
    return any(sans_accents(m) in texte for m in mots)


def texte_briefing(cours, devoirs):
    reels = cours_reels(cours)
    if not reels:
        return "Bonjour ! Pas cours aujourd'hui, rendors-toi si tu veux."

    phrases = [f"Bonjour ! Tu commences à {heure_parlee(reels[0].start)} avec {matiere(reels[0])}."]

    annules = [c for c in cours if est_annule(c)]
    if annules:
        liste = ", ".join(f"{matiere(c)} à {heure_parlee(c.start)}" for c in annules)
        phrases.append(f"Attention, cours annulé ou prof absent : {liste}.")
    else:
        phrases.append("Aucun prof absent.")

    textes_devoirs = " ".join(d.description or "" for d in devoirs)
    if contient(textes_devoirs, CONFIG["mots_blouse"]):
        phrases.append("Prends ta blouse.")
    if contient(textes_devoirs, CONFIG["mots_ordi"]):
        phrases.append("Prends ton ordi.")

    noms = [sans_accents(matiere(c)) for c in reels]
    cahiers = []
    if any("physique" in n for n in noms):
        cahiers.append("le cahier de physique")
    if any("math" in n for n in noms):
        cahiers.append("le cahier de maths")
    if cahiers:
        phrases.append("Prends " + " et ".join(cahiers) + ", et ton trieur.")
    else:
        phrases.append("Juste le trieur.")
    return chr(10).join(phrases)


def briefing():
    jour = date.today()
    try:
        texte = texte_briefing(cours_du_jour(jour), devoirs_du_jour(jour))
    except Exception as erreur:
        journal("Erreur briefing :", erreur)
        texte = "Bonjour ! Je n'arrive pas à lire Pronote ce matin, vérifie sur ton téléphone."
    dire(texte)
    return texte


# ---------- Météo (Open-Meteo, gratuit, sans compte) ----------

CODES_METEO = {
    0: "grand soleil", 1: "plutôt beau", 2: "quelques nuages", 3: "couvert",
    45: "du brouillard", 48: "du brouillard givrant",
    51: "de la bruine", 53: "de la bruine", 55: "de la bruine forte",
    61: "de la pluie faible", 63: "de la pluie", 65: "de la forte pluie",
    66: "de la pluie verglaçante", 67: "de la pluie verglaçante",
    71: "un peu de neige", 73: "de la neige", 75: "beaucoup de neige", 77: "des grains de neige",
    80: "des averses", 81: "des averses", 82: "de violentes averses",
    85: "des averses de neige", 86: "de fortes averses de neige",
    95: "de l'orage", 96: "de l'orage avec grêle", 99: "de l'orage avec grêle",
}
_position = None


def lire_json(url):
    with urllib.request.urlopen(url, timeout=15) as reponse:
        return json.load(reponse)


def position():
    global _position
    if _position is None:
        if not CONFIG["ville"]:
            raise RuntimeError("ville non réglée dans config.json")
        url = ("https://geocoding-api.open-meteo.com/v1/search?count=1&language=fr&name="
               + urllib.parse.quote(CONFIG["ville"]))
        lieu = lire_json(url)["results"][0]
        _position = (lieu["latitude"], lieu["longitude"])
    return _position


def texte_meteo(donnees):
    jour = donnees["daily"]
    code = jour["weather_code"][0]
    tmin, tmax = round(jour["temperature_2m_min"][0]), round(jour["temperature_2m_max"][0])
    pluie = jour["precipitation_probability_max"][0] or 0
    neige = jour["snowfall_sum"][0] or 0
    phrases = [f"Aujourd'hui, {CODES_METEO.get(code, 'temps variable')}, de {tmin} à {tmax} degrés."]
    if neige > 0:
        phrases.append(f"Il va neiger, environ {round(neige)} centimètres.")
    if pluie >= 50:
        phrases.append(f"{pluie} % de risque de pluie, prends un parapluie.")
    elif pluie >= 20:
        phrases.append(f"Petit risque de pluie, {pluie} %.")
    elif code < 51 or code in (71, 73, 75, 77, 85, 86):
        phrases.append("Pas de pluie prévue.")
    if tmin <= 0:
        phrases.append("Il gèle, couvre-toi bien.")
    return chr(10).join(phrases)


def meteo():
    try:
        lat, lon = position()
        url = ("https://api.open-meteo.com/v1/forecast?timezone=auto&forecast_days=1"
               f"&latitude={lat}&longitude={lon}&daily=weather_code,temperature_2m_min,"
               "temperature_2m_max,precipitation_probability_max,snowfall_sum")
        texte = texte_meteo(lire_json(url))
    except Exception as erreur:
        journal("Erreur météo :", erreur)
        texte = "Je n'arrive pas à avoir la météo."
    dire(texte)
    return texte


# ---------- Planification ----------

ETAT = {"prochaine_alarme": None, "calculee": None, "forcee": False, "derniere_alarme": None, "annules_vus": set(), "erreur": ""}


def heure(texte):
    h, m = texte.split(":")
    return int(h), int(m)


def heure_alarme(debut_cours):
    """Table « horaires ». Le début du cours est arrondi à l'heure la plus proche,
    la demi-heure pile vers le bas : 9 h 05 -> 9 h, 9 h 30 -> 9 h, 9 h 50 -> 10 h.
    Puis on prend la ligne la plus tardive qui ne dépasse pas cette heure.
    Avant la 1re ligne : avance fixe."""
    arrondi = debut_cours.hour + (1 if debut_cours.minute > 30 else 0)
    choix = None
    for cours, alarme in sorted(CONFIG["horaires"].items()):
        if heure(cours) <= (arrondi, 0):
            choix = alarme
    if choix is None:
        return debut_cours - timedelta(minutes=CONFIG["avance_si_tres_tot_minutes"])
    h, m = heure(choix)
    return debut_cours.replace(hour=h, minute=m, second=0, microsecond=0)


def calculer_prochaine_alarme(maintenant):
    """Alarme d'après le premier vrai cours (pas annulé), sur les 14 prochains jours."""
    for decalage in range(15):
        jour = maintenant.date() + timedelta(days=decalage)
        reels = cours_reels(cours_du_jour(jour))
        if reels:
            moment = heure_alarme(reels[0].start)
            if moment > maintenant and ETAT["derniere_alarme"] != jour:
                return moment
    return None


def alarme_secours(maintenant):
    """Si Pronote ne répond pas : heure fixe, du lundi au vendredi."""
    h, m = heure(CONFIG["heure_secours"])
    for decalage in range(8):
        moment = (maintenant + timedelta(days=decalage)).replace(hour=h, minute=m, second=0, microsecond=0)
        if moment > maintenant and moment.weekday() < 5 and ETAT["derniere_alarme"] != moment.date():
            return moment
    return None


def surveiller_absences(maintenant):
    debut, fin = heure(CONFIG["surveillance_debut"]), heure(CONFIG["surveillance_fin"])
    if not (debut <= (maintenant.hour, maintenant.minute) <= fin):
        return
    for c in cours_du_jour(maintenant.date()):
        cle = (c.id, c.start.isoformat())
        if est_annule(c) and c.start > maintenant and cle not in ETAT["annules_vus"]:
            ETAT["annules_vus"].add(cle)
            texte = f"Cours annulé : {matiere(c)} à {heure_parlee(c.start)}."
            notifier("Prof absent", texte, f"absent-{c.id}")
            if ETAT["derniere_alarme"] == maintenant.date() and not ALARME.en_cours:
                dire(texte)


FICHIER_FORCE = DOSSIER / "alarme_forcee.txt"  # gardé sur disque : survit aux mises à jour


def lire_force():
    try:
        return datetime.fromisoformat(FICHIER_FORCE.read_text().strip())
    except (OSError, ValueError):
        return None


def regler_prochain(heure):
    """Choix du prochain réveil : « HH:MM » le jour de l'alarme calculée, ou « annuler »."""
    maintenant = datetime.now()
    if heure == "annuler":
        FICHIER_FORCE.unlink(missing_ok=True)
        mettre_a_jour(maintenant)
        return "Annulé : l'alarme reprend l'heure calculée." + chr(10) + texte_etat()
    try:
        h, m = (int(x) for x in heure.split(":"))
        base = ETAT["calculee"] or (maintenant + timedelta(days=1))
        moment = base.replace(hour=h, minute=m, second=0, microsecond=0)
    except ValueError:
        return "Heure pas comprise : " + heure
    if moment <= maintenant:
        moment += timedelta(days=1)
    FICHIER_FORCE.write_text(moment.isoformat())
    mettre_a_jour(maintenant)
    return "C'est noté." + chr(10) + texte_etat()


def page_accueil():
    boutons = "".join(
        f'<button onclick="regle(&quot;{alarme}&quot;)">Cours {int(cours[:2])} h<small>{alarme.replace(":", " h ")}</small></button>'
        for cours, alarme in sorted(CONFIG["horaires"].items()))
    return PAGE.replace("{{CHOIX}}", boutons)


def basculer_645():
    """Bouton « 6 h 45 » : met la prochaine alarme à 6 h 45 le même jour, ou annule si déjà fait."""
    maintenant = datetime.now()
    if lire_force():
        FICHIER_FORCE.unlink(missing_ok=True)
        mettre_a_jour(maintenant)
        return "Annulé : l'alarme reprend l'heure calculée.\n" + texte_etat()
    base = ETAT["calculee"] or (maintenant + timedelta(days=1))
    moment = base.replace(hour=6, minute=45, second=0, microsecond=0)
    if moment <= maintenant:
        moment += timedelta(days=1)
    FICHIER_FORCE.write_text(moment.isoformat())
    mettre_a_jour(maintenant)
    return "C'est noté.\n" + texte_etat()


def mettre_a_jour(maintenant):
    try:
        ETAT["calculee"] = calculer_prochaine_alarme(maintenant)
        surveiller_absences(maintenant)
        ETAT["erreur"] = ""
    except Exception as erreur:
        journal("Erreur Pronote :", erreur)
        ETAT["erreur"] = str(erreur)
        prevue = ETAT["calculee"]
        if prevue is None or prevue <= maintenant:
            ETAT["calculee"] = alarme_secours(maintenant)
    force = lire_force()
    if force and force <= maintenant - timedelta(hours=1):
        FICHIER_FORCE.unlink(missing_ok=True)  # oubliée (téléphone éteint à l'heure prévue)
        force = None
    # Réveil ponctuel réglé à distance (GitHub) : "reveil_unique": "2026-12-30T10:00" dans config.json
    try:
        unique = datetime.fromisoformat(CONFIG.get("reveil_unique") or "")
    except ValueError:
        unique = None
    if unique and unique > maintenant and not (force and force <= unique):
        force = unique
    ETAT["forcee"] = bool(force)
    ETAT["prochaine_alarme"] = force or ETAT["calculee"]
    journal("Prochaine alarme :", ETAT["prochaine_alarme"], "(à la main)" if force else "")


FICHIER_SILENCE = DOSSIER / "silence2.wav"


def garder_enceinte_eveillee():
    """Joue 2 s d'un souffle inaudible : l'enceinte Bluetooth croit recevoir du son
    et ne se met pas en veille toute seule."""
    if not FICHIER_SILENCE.exists():
        taux = 8000
        with wave.open(str(FICHIER_SILENCE), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(taux)
            f.writeframes(b"".join(struct.pack("<h", 1 if (n // 40) % 2 else -1) for n in range(2 * taux)))
    if not ALARME.en_cours:
        termux("termux-media-player", "play", str(FICHIER_SILENCE))


def bip_test(maintenant):
    """Bip unique réglé à distance ("bip_test": "2026-12-30T01:15" dans config.json),
    pour vérifier l'enceinte. Joué une fois, jusqu'à 15 min après l'heure."""
    try:
        moment = datetime.fromisoformat(CONFIG.get("bip_test") or "")
    except ValueError:
        return
    if ETAT.get("bip_fait") == moment or not (moment <= maintenant < moment + timedelta(minutes=15)):
        return
    ETAT["bip_fait"] = moment
    journal("Bip de test")
    termux("termux-volume", "music", str(CONFIG["volume"]))
    termux("termux-media-player", "play", str(FICHIER_SON))


def planificateur():
    derniere_maj = 0.0
    dernier_souffle = 0.0
    while True:
        minutes = CONFIG.get("garder_enceinte_eveillee_minutes", 5)
        if minutes and time.time() - dernier_souffle > minutes * 60:
            garder_enceinte_eveillee()
            dernier_souffle = time.time()
        maintenant = datetime.now()
        bip_test(maintenant)
        prevue = ETAT["prochaine_alarme"]
        if prevue and maintenant >= prevue:
            ETAT["derniere_alarme"] = prevue.date()
            ETAT["prochaine_alarme"] = None
            FICHIER_FORCE.unlink(missing_ok=True)
            ALARME.sonner()
            derniere_maj = 0.0
        # Mise à jour toutes les 15 min, et toutes les minutes dans l'heure qui précède l'alarme
        proche = prevue and (prevue - maintenant) < timedelta(hours=1)
        if time.time() - derniere_maj > (60 if proche else 900):
            mettre_a_jour(maintenant)
            derniere_maj = time.time()
        time.sleep(20)


# ---------- Allumer le PC (Wake-on-LAN) ----------

def allumer_pc():
    """Envoie le « paquet magique » qui réveille le PC branché en Ethernet sur la box."""
    mac = "".join(c for c in CONFIG.get("pc_mac", "") if c in "0123456789abcdefABCDEF")
    if len(mac) != 12:
        return "Adresse MAC du PC manquante : mets-la dans « pc_mac » de config.json."
    paquet = b"\xff" * 6 + bytes.fromhex(mac) * 16
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            for _ in range(3):
                for port in (9, 7):
                    s.sendto(paquet, (CONFIG.get("pc_broadcast", "255.255.255.255"), port))
                time.sleep(0.2)
    except OSError as erreur:
        journal("Wake-on-LAN :", erreur)
        return f"Impossible d'envoyer le signal au PC : {erreur}. Le Wi-Fi est bien allumé ?"
    journal("Wake-on-LAN envoyé à", mac)
    return "💻 Signal envoyé ! Le PC devrait s'allumer d'ici quelques secondes."


# ---------- Page des boutons ----------

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Réveil</title><link rel="manifest" href="/manifest.json">
<meta name="theme-color" content="#07090f"><style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;height:100vh;padding:5vw;display:flex;flex-direction:column;gap:4vw;
 background:radial-gradient(circle at 50% 0%,#1b2340 0%,#07090f 70%);color:#eef;
 font-family:system-ui,Roboto,sans-serif;user-select:none}
#horloge{text-align:center;margin-top:2vh}
#heure{font-size:24vw;font-weight:200;letter-spacing:-1vw;line-height:1}
#date{font-size:4.5vw;color:#8a93b8;text-transform:capitalize;margin-top:1vw}
#etat{align-self:center;padding:2vw 5vw;border-radius:99px;background:#ffffff14;font-size:4.2vw;color:#cfd6ff}
#message{min-height:14vh;padding:4vw;border-radius:5vw;background:#ffffff0d;font-size:4.6vw;line-height:1.35;white-space:pre-line;
 color:#dde;display:flex;align-items:center;justify-content:center;text-align:center}
#message:empty{display:none}
button{border:0;border-radius:7vw;color:#fff;font:inherit;font-weight:700;display:flex;flex-direction:column;
 align-items:center;justify-content:center;gap:1vw;box-shadow:0 2vw 6vw #0008;transition:transform .1s,filter .1s}
button:active{transform:scale(.96);filter:brightness(1.2)}
button span{font-size:12vw;line-height:1}
#stop{flex:1.3;font-size:8vw;background:linear-gradient(135deg,#ff7a45,#e8344e)}
#ligne{flex:1;display:flex;gap:4vw}#ligne button{flex:1;font-size:6vw}
#choix{padding:4vw;border-radius:6vw;background:linear-gradient(135deg,#8a5cf6,#5b3fd1);display:flex;flex-direction:column;gap:2.5vw}
#choix p{margin:0;font-size:4.4vw;font-weight:700;text-align:center}
#heures{display:flex;gap:2vw}#heures button{flex:1;padding:2.5vw 0;font-size:4vw;background:#ffffff22;box-shadow:none;border-radius:4vw}
#heures small{font-size:3.3vw;font-weight:400;opacity:.8}
#perso{display:flex;gap:2vw}#perso input{flex:1;font:inherit;font-size:5vw;border:0;border-radius:4vw;padding:2vw;background:#ffffff22;color:#fff;text-align:center}
#perso button{padding:2vw 5vw;font-size:4.5vw;background:#ffffff33;box-shadow:none;border-radius:4vw}
#annuler{display:none;padding:2.5vw;font-size:4.2vw;background:#0004;box-shadow:none;border-radius:4vw}
body.force #annuler{display:flex}
#meteo{background:linear-gradient(135deg,#3aa0ff,#4357e0)}#brief{background:linear-gradient(135deg,#34c27a,#11845b)}
#pc{background:linear-gradient(135deg,#f5b73b,#d9822b)}
body.sonne #stop{animation:pulse 1s infinite}
@keyframes pulse{50%{transform:scale(1.04);box-shadow:0 0 12vw #ff5a4a}}
a{color:#5c6488;font-size:3.6vw;text-align:center;text-decoration:none}
</style></head><body>
<div id="horloge"><div id="heure">--:--</div><div id="date"></div></div>
<div id="etat">…</div>
<button id="stop" onclick="go('/stop')"><span>☀️</span>Je suis levé</button>
<div id="ligne">
 <button id="meteo" onclick="go('/meteo')"><span>🌦️</span>Météo</button>
 <button id="brief" onclick="go('/briefing')"><span>🎒</span>Mon sac</button>
 <button id="pc" onclick="go('/pc')"><span>💻</span>PC</button>
</div>
<div id="choix"><p>⏰ Prochain réveil comme si…</p>
 <div id="heures">{{CHOIX}}</div>
 <div id="perso"><input id="hperso" type="time" value="07:00"><button onclick="regle(hperso.value)">OK</button></div>
 <button id="annuler" onclick="regle('annuler')">↩️ Revenir à l'heure calculée</button>
</div>
<div id="message"></div>
<a href="#" onclick="go('/test-alarme');return false">Tester l'alarme</a>
<a href="/connexion">Connexion Pronote</a>
<script>
function horloge(){const d=new Date();heure.textContent=d.toLocaleTimeString('fr-FR',{hour:'2-digit',minute:'2-digit'});
 date.textContent=d.toLocaleDateString('fr-FR',{weekday:'long',day:'numeric',month:'long'})}
async function go(u){message.textContent='…';try{const r=await fetch(u,{method:'POST'});message.textContent=await r.text()}
 catch(e){message.textContent='Le réveil ne répond pas'};etat_()}
function regle(h){if(h)go('/reveil?h='+encodeURIComponent(h))}
async function etat_(){try{const r=await fetch('/etat');const t=await r.text();etat.textContent=t;
 document.body.classList.toggle('sonne',t.includes('sonne'));const f=t.includes('à la main');
 document.body.classList.toggle('force',f)}catch(e){etat.textContent='Réveil arrêté'}}
horloge();etat_();setInterval(horloge,1000);setInterval(etat_,10000)
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js')
// Écran toujours allumé tant que la page est ouverte
async function eveil(){try{if('wakeLock' in navigator)await navigator.wakeLock.request('screen')}catch(e){}}
eveil();document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')eveil()})
document.addEventListener('click',eveil)
// Plein écran au premier toucher (si l'appli n'a pas pu être installée)
document.addEventListener('click',()=>{if(!document.fullscreenElement&&document.documentElement.requestFullscreen)document.documentElement.requestFullscreen().catch(()=>{})})
</script></body></html>"""

MANIFESTE = json.dumps({
    "name": "Réveil", "short_name": "Réveil", "start_url": "/", "scope": "/",
    "display": "fullscreen", "orientation": "portrait",
    "background_color": "#07090f", "theme_color": "#07090f",
    "icons": [{"src": "/icone192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "/icone512.png", "sizes": "512x512", "type": "image/png"}],
})


def icone_png(taille):
    """Icône de l'appli : rond orange sur fond sombre, dessinée sans bibliothèque."""
    import zlib
    lignes = []
    r = taille * 0.36
    for y in range(taille):
        ligne = bytearray([0])
        for x in range(taille):
            dedans = (x - taille / 2) ** 2 + (y - taille / 2) ** 2 <= r * r
            ligne += bytes((255, 122, 69) if dedans else (7, 9, 15))
        lignes.append(bytes(ligne))

    def bloc(type_, donnees):
        return (struct.pack(">I", len(donnees)) + type_ + donnees
                + struct.pack(">I", zlib.crc32(type_ + donnees) & 0xFFFFFFFF))
    return (bytes([137, 80, 78, 71, 13, 10, 26, 10]) + bloc(b"IHDR", struct.pack(">IIBBBBB", taille, taille, 8, 2, 0, 0, 0))
            + bloc(b"IDAT", zlib.compress(b"".join(lignes))) + bloc(b"IEND", b""))


PAGE_CONNEXION = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Connexion Pronote</title>
<style>body{background:#000;color:#eee;font-family:sans-serif;padding:5vw;font-size:5vw}
textarea,input,button{width:100%;font-size:5vw;margin:2vw 0;box-sizing:border-box}</style></head><body>
<p>Sur le PC, dans Pronote : icône QR code, choisis un code à 4 chiffres.
Scanne le QR code avec l'appareil photo du A20e (Google Lens), copie le texte et colle-le ici.</p>
<form method="post"><textarea name="qr" rows="6" placeholder='{"jeton":"…","login":"…","url":"…"}'></textarea>
<input name="pin" inputmode="numeric" placeholder="Code à 4 chiffres"><button>Connecter</button></form>
<p><a href="/" style="color:#888">Retour</a></p></body></html>"""


def texte_etat():
    prevue = ETAT["prochaine_alarme"]
    if ALARME.en_cours:
        return "L'alarme sonne !"
    if ETAT["erreur"] and not FICHIER_IDENTIFIANTS.exists() and not ETAT["forcee"]:
        return "Pronote pas connecté (lien en bas)"
    if prevue is None:
        return "Pas d'alarme prévue"
    jours = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
    texte = f"Alarme {jours[prevue.weekday()]} à {prevue:%H:%M}"
    if ETAT["forcee"]:
        texte += " (réglée à la main)"
    elif ETAT["erreur"]:
        texte += " (heure de secours, Pronote injoignable)"
    return texte


class Pages(BaseHTTPRequestHandler):
    def _repondre(self, texte, type_="text/plain"):
        corps = texte if isinstance(texte, bytes) else texte.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", type_ if isinstance(texte, bytes) else f"{type_}; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        if self.path == "/etat":
            self._repondre(texte_etat())
        elif self.path == "/connexion":
            self._repondre(PAGE_CONNEXION, "text/html")
        elif self.path == "/manifest.json":
            self._repondre(MANIFESTE, "application/manifest+json")
        elif self.path == "/sw.js":
            self._repondre("self.addEventListener('fetch', () => {});", "text/javascript")
        elif self.path.startswith("/icone"):
            self._repondre(icone_png(512 if "512" in self.path else 192), "image/png")
        else:
            self._repondre(page_accueil(), "text/html")

    def do_POST(self):
        if self.path == "/stop":
            if ALARME.couper():
                time.sleep(1)
            self._repondre(briefing())
        elif self.path == "/meteo":
            self._repondre(meteo())
        elif self.path == "/briefing":
            self._repondre(briefing())
        elif self.path.startswith("/reveil?"):
            h = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("h", [""])[0]
            self._repondre(regler_prochain(h))
        elif self.path == "/pc":
            self._repondre(allumer_pc())
        elif self.path == "/645":
            self._repondre(basculer_645())
        elif self.path == "/test-alarme":
            ALARME.sonner()
            self._repondre("Test : l'alarme sonne. Touche « Je suis levé » pour la couper.")
        elif self.path == "/connexion":
            longueur = int(self.headers.get("Content-Length", 0))
            champs = urllib.parse.parse_qs(self.rfile.read(longueur).decode("utf-8"))
            try:
                nom = connexion_qr(champs["qr"][0].strip(), champs["pin"][0].strip())
                mettre_a_jour(datetime.now())
                self._repondre(f"Connecté : {nom}. Tu peux revenir à la page d'accueil.")
            except Exception as erreur:
                self._repondre(f"Échec de la connexion : {erreur}. Refais un QR code et réessaie.")
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


def main():
    try:
        # "0.0.0.0" = page joignable depuis un autre téléphone (Wi-Fi maison ou Tailscale)
        serveur = ThreadingHTTPServer((CONFIG.get("ecoute", "127.0.0.1"), CONFIG["port"]), Pages)
    except OSError:
        # Un autre réveil tourne déjà : on attend au lieu de tout relancer (et de faire du bruit)
        journal("Port déjà pris, un autre réveil tourne : pause de 10 min")
        time.sleep(600)
        return
    creer_son()
    recuperer_musique()
    threading.Thread(target=son_adouci, daemon=True).start()  # prépare la musique adoucie à l'avance
    threading.Thread(target=planificateur, daemon=True).start()
    journal(f"Page des boutons : http://localhost:{CONFIG['port']}")
    serveur.serve_forever()


if __name__ == "__main__":
    main()
