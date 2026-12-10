"""
Alerte Crous DIRECTE (sans le groupe Telegram, donc sans les 10 min de retard)

Toutes les 60 secondes, le script lit la page de recherche du Crous sur Nancy.
Si un logement de Cu Saurupt ou Cu Monplaisir apparait :
  1. message Telegram avec le lien (CallMeBot)
  2. appel Telegram (CallMeBot) pour te réveiller

Tourne tout seul sur GitHub Actions, toutes les heures (ton PC peut être éteint).
"""

import html
import os
import json
import random
import re
import time
from pathlib import Path

import requests

# ====== A REMPLIR ======
# Les 3 valeurs sont dans les "Secrets" GitHub du dépôt (Settings > Secrets > Actions)
MON_USERNAME = os.environ["MON_USERNAME"]  # ton @pseudo Telegram (CallMeBot : message + appel)
DUREE_MAX = 57 * 60  # chaque exécution GitHub tourne 57 min, puis la suivante prend le relais
# =======================

RESIDENCES = ["SAURUPT", "MONPLAISIR"]
INTERVALLE = 60  # secondes entre deux vérifications

# Zone de Nancy + Vandoeuvre (la recherche du site par carte)
URL_RECHERCHE = ("https://trouverunlogement.lescrous.fr/tools/48/search"
                 "?bounds=6.0939_48.7378_6.2392_48.6463")
BASE = "https://trouverunlogement.lescrous.fr"
FICHIER_VUS = Path("offres_deja_vues.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (alerte perso logement etudiant)"}

# Chaque logement est une carte : <h3 class="fr-card__title"><a href="/tools/48/accommodations/467">CU SAURUPT</a>
MOTIF = re.compile(r'fr-card__title"><a href="(/tools/\d+/accommodations/(\d+))">([^<]+)</a>')


def lire_offres():
    """Renvoie la liste (id, nom, lien) de tous les logements affichés, toutes pages."""
    offres, vus_page = [], set()
    for page in range(1, 6):
        url = URL_RECHERCHE + (f"&page={page}" if page > 1 else "")
        r = requests.get(url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        nouvelles = [(i, html.unescape(n).strip(), BASE + l)
                     for l, i, n in MOTIF.findall(r.text) if i not in vus_page]
        if not nouvelles:
            break
        for o in nouvelles:
            vus_page.add(o[0])
        offres += nouvelles
    return offres


def envoyer_message(texte):
    try:
        requests.get("https://api.callmebot.com/text.php",
                     params={"user": MON_USERNAME, "text": texte}, timeout=60)
    except Exception as e:
        print("Message échoué :", e)


def appeler(texte):
    try:
        requests.get("http://api.callmebot.com/start.php",
                     params={"user": MON_USERNAME, "text": texte,
                             "lang": "fr-FR-Standard-A", "rpt": 2},
                     timeout=90)
    except Exception as e:
        print("Appel échoué :", e)


def main():
    FICHIER_VUS.touch(exist_ok=True) if not FICHIER_VUS.exists() else None
    deja_vues = set(json.loads(FICHIER_VUS.read_text() or "[]"))
    if os.environ.get("PREMIER_TEST") == "1":
        envoyer_message("✅ Surveillance Crous lancée (Saurupt + Monplaisir)")
    print("Surveillance lancée...")
    debut = time.time()

    while time.time() - debut < DUREE_MAX:
        try:
            offres = lire_offres()
            ciblees = [o for o in offres
                       if any(r in o[1].upper() for r in RESIDENCES) and o[0] not in deja_vues]

            if ciblees:
                texte = "🚨 OFFRE CROUS 🚨\n\n" + "\n\n".join(f"{nom}\n{lien}" for _, nom, lien in ciblees)
                print(texte)
                envoyer_message(texte)
                noms = " et ".join(nom for _, nom, _ in ciblees)
                appeler(f"Nouvelle offre Crous : {noms}. Va vite réserver.")
                deja_vues |= {o[0] for o in ciblees}
                FICHIER_VUS.write_text(json.dumps(sorted(deja_vues)))
            else:
                print(time.strftime("%H:%M:%S"), f"- {len(offres)} logements, rien de ciblé")

            # Si un logement disparait (pris), on l'oublie : s'il revient, nouvelle alerte
            ids_actuels = {o[0] for o in offres}
            deja_vues &= ids_actuels
            FICHIER_VUS.write_text(json.dumps(sorted(deja_vues)))

        except Exception as e:
            print("Erreur (on réessaie) :", e)

        time.sleep(INTERVALLE + random.randint(0, 15))


if __name__ == "__main__":
    main()
