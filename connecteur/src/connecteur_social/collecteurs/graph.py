"""Client bas niveau de la Graph API Meta.

Isole dans son propre module pour que les collecteurs Facebook et Instagram
partagent la pagination, la gestion d'erreurs et les relances, et pour qu'ils
restent testables en remplacant ce seul objet.
"""
from __future__ import annotations

import logging
import time
from typing import Any, Dict, Iterator, Optional

import requests

journal = logging.getLogger(__name__)

# Codes pour lesquels une nouvelle tentative a du sens : limitation de debit
# cote Meta (613 / 4 / 17) ou indisponibilite passagere.
CODES_RELANCABLES = {4, 17, 32, 613}
STATUTS_RELANCABLES = {429, 500, 502, 503, 504}


class ErreurGraph(RuntimeError):
    """Erreur renvoyee par la Graph API et non relancable."""


class ClientGraph:
    def __init__(
        self,
        jeton: str,
        version: str = "v21.0",
        delai_s: float = 20.0,
        tentatives: int = 3,
        session: Optional[requests.Session] = None,
    ) -> None:
        if not jeton:
            raise ValueError(
                "Un jeton d'acces Graph API est requis. "
                "Utilisez le collecteur fichier pour travailler hors ligne."
            )
        self._jeton = jeton
        self._racine = f"https://graph.facebook.com/{version}"
        self._delai_s = delai_s
        self._tentatives = tentatives
        self._session = session or requests.Session()

    def obtenir(self, chemin: str, **parametres: Any) -> Dict[str, Any]:
        """Appelle un point d'entree et renvoie la reponse JSON."""
        url = f"{self._racine}/{chemin.lstrip('/')}"
        parametres["access_token"] = self._jeton

        for tentative in range(1, self._tentatives + 1):
            reponse = self._session.get(url, params=parametres, timeout=self._delai_s)
            if reponse.ok:
                return reponse.json()

            corps = _json_sans_echec(reponse)
            code = corps.get("error", {}).get("code")
            relancable = (
                reponse.status_code in STATUTS_RELANCABLES or code in CODES_RELANCABLES
            )
            if not relancable or tentative == self._tentatives:
                message = corps.get("error", {}).get("message", reponse.text[:200])
                raise ErreurGraph(
                    f"{reponse.status_code} sur {chemin} : {message}"
                )

            attente = 2 ** tentative
            journal.warning(
                "Appel %s relancable (%s), nouvelle tentative dans %ss",
                chemin, reponse.status_code, attente,
            )
            time.sleep(attente)

        raise ErreurGraph(f"Echec apres {self._tentatives} tentatives sur {chemin}")

    def parcourir(self, chemin: str, limite: int, **parametres: Any) -> Iterator[Dict[str, Any]]:
        """Parcourt une collection paginee et s'arrete a `limite` elements."""
        parametres.setdefault("limit", min(limite, 100))
        rendus = 0

        while chemin and rendus < limite:
            page = self.obtenir(chemin, **parametres)
            for element in page.get("data", []):
                yield element
                rendus += 1
                if rendus >= limite:
                    return

            suivant = page.get("paging", {}).get("cursors", {}).get("after")
            if not suivant:
                return
            parametres["after"] = suivant


def _json_sans_echec(reponse: requests.Response) -> Dict[str, Any]:
    try:
        return reponse.json()
    except ValueError:
        return {}
