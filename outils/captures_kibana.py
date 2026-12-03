#!/usr/bin/env python3
"""Captures d'ecran automatiques de Kibana pour le rapport.

Pilote le Firefox deja installe sur la VM, en mode sans affichage, via
geckodriver. Le script se connecte a Kibana avec le compte `elastic`, puis
photographie les pages qui illustrent les reponses a la question 2 : la page
de connexion (qui porte le logo personnalise), l'accueil, et les donnees
enrichies par l'analyse de sentiment.

Usage:
    captures_kibana.py [repertoire_de_sortie]
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, List, Tuple

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.support import expected_conditions as attendu
from selenium.webdriver.support.ui import WebDriverWait

KIBANA = os.environ.get("KIBANA_URL", "http://localhost:5601")
UTILISATEUR = "elastic"
FENETRE = (1600, 1000)
DELAI = 60


def mot_de_passe() -> str:
    """Lit ELASTIC_MDP dans ~/.elk-identifiants, ecrit par le script 03."""
    fichier = Path.home() / ".elk-identifiants"
    for ligne in fichier.read_text(encoding="utf-8").splitlines():
        cle, _, valeur = ligne.partition("=")
        if cle == "ELASTIC_MDP":
            return valeur.strip().strip("'\"")
    raise SystemExit(f"ELASTIC_MDP introuvable dans {fichier}")


# Firefox est distribue par snap : /usr/bin/firefox n'est qu'un script
# d'enrobage que geckodriver refuse de lancer ("binary is not a Firefox
# executable"). Il faut lui designer le binaire reel.
BINAIRES_FIREFOX = (
    "/snap/firefox/current/usr/lib/firefox/firefox",
    "/usr/lib/firefox/firefox",
    "/usr/bin/firefox-esr",
)


def binaire_firefox() -> str | None:
    for chemin in BINAIRES_FIREFOX:
        if Path(chemin).is_file():
            return chemin
    return None


def ouvrir_navigateur(profil: Path) -> webdriver.Firefox:
    options = Options()
    options.add_argument("--headless")
    binaire = binaire_firefox()
    if binaire:
        options.binary_location = binaire
    # Firefox et geckodriver sont installes par snap : un profil sous $HOME
    # evite les refus d'acces du confinement sur /tmp.
    options.add_argument("-profile")
    options.add_argument(str(profil))
    options.set_preference("browser.aboutConfig.showWarning", False)
    navigateur = webdriver.Firefox(options=options)
    navigateur.set_window_size(*FENETRE)
    return navigateur


def patienter(navigateur: webdriver.Firefox, secondes: int = 4) -> None:
    """Laisse Kibana finir ses animations et ses chargements differes."""
    time.sleep(secondes)


def capturer(navigateur: webdriver.Firefox, sortie: Path, nom: str) -> None:
    chemin = sortie / nom
    navigateur.save_screenshot(str(chemin))
    print(f"    capture : {chemin.name}")


def page_connexion(navigateur: webdriver.Firefox, sortie: Path) -> None:
    navigateur.get(f"{KIBANA}/login")
    WebDriverWait(navigateur, DELAI).until(
        attendu.presence_of_element_located((By.NAME, "username"))
    )
    patienter(navigateur)
    capturer(navigateur, sortie, "10-kibana-connexion-logo.png")


def se_connecter(navigateur: webdriver.Firefox, motdepasse: str) -> None:
    navigateur.find_element(By.NAME, "username").send_keys(UTILISATEUR)
    navigateur.find_element(By.NAME, "password").send_keys(motdepasse)
    navigateur.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
    WebDriverWait(navigateur, DELAI).until_not(
        attendu.presence_of_element_located((By.NAME, "username"))
    )
    patienter(navigateur, 8)


def page(chemin: str, nom: str, attente: int = 10) -> Tuple[str, str, int]:
    return (chemin, nom, attente)


PAGES = [
    page("/app/home", "11-kibana-accueil.png", 8),
    page(
        "/app/discover#/?_g=(time:(from:now-20y,to:now))"
        "&_a=(index:'publications-sentiment')",
        "12-kibana-discover-sentiment.png",
        14,
    ),
    page("/app/management/security/users", "13-kibana-utilisateurs.png", 8),
    page("/app/management/data/index_management/indices", "14-kibana-index.png", 8),
]


def rendre_logo(navigateur: webdriver.Firefox, sortie: Path) -> None:
    """Produit un PNG du logo SVG, pour la page de titre du rapport LaTeX.

    Evite d'installer une chaine de rasterisation (inkscape, rsvg) pour un
    seul fichier : le navigateur deja pilote sait le faire.
    """
    # On rend la marque seule, faite de formes pleines, et non le logo complet
    # qui porte du texte : le rendu de ce texte depend des polices presentes
    # dans le navigateur et s'averait tronque. Le nom est compose par LaTeX sur
    # la page de titre, ce qui donne un resultat typographiquement plus propre.
    svg = Path.home() / "marque" / "marque.svg"
    if not svg.exists():
        print("    marque.svg absente, rendu ignore")
        return

    # Le SVG affiche seul est centre par Firefox sur un fond qui depend du
    # theme, d'ou l'enveloppe au fond blanc aux dimensions exactes du dessin.
    largeur, hauteur = 256, 256
    page = sortie / "_logo.html"
    page.write_text(
        "<!doctype html><meta charset='utf-8'>"
        "<style>html,body{margin:0;padding:0;background:#fff}"
        f"img{{display:block;width:{largeur}px;height:{hauteur}px}}</style>"
        f"<img src='{svg.as_uri()}' alt='Veille Sociale'>",
        encoding="utf-8",
    )

    navigateur.set_window_size(largeur, hauteur)
    navigateur.get(page.as_uri())
    patienter(navigateur, 2)
    navigateur.save_screenshot(str(sortie / "logo.png"))
    navigateur.set_window_size(*FENETRE)
    page.unlink(missing_ok=True)
    print("    capture : logo.png")


def main() -> int:
    sortie = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "rapport/captures")
    sortie.mkdir(parents=True, exist_ok=True)

    motdepasse = mot_de_passe()
    profil = Path(tempfile.mkdtemp(prefix="profil-firefox-", dir=Path.home()))

    navigateur = None
    try:
        navigateur = ouvrir_navigateur(profil)

        print("==> Rendu du logo pour la page de titre")
        rendre_logo(navigateur, sortie)

        print("==> Page de connexion (logo personnalise)")
        page_connexion(navigateur, sortie)

        print("==> Authentification")
        se_connecter(navigateur, motdepasse)

        for chemin, nom, attente in PAGES:
            print(f"==> {chemin}")
            try:
                navigateur.get(f"{KIBANA}{chemin}")
                patienter(navigateur, attente)
                capturer(navigateur, sortie, nom)
            except (TimeoutException, WebDriverException) as erreur:
                # Une page absente ne doit pas faire perdre les autres captures.
                print(f"    ignoree ({type(erreur).__name__})")
    finally:
        if navigateur is not None:
            navigateur.quit()
        shutil.rmtree(profil, ignore_errors=True)

    produites = sorted(p.name for p in sortie.glob("*.png"))
    print(f"==> {len(produites)} capture(s) dans {sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
