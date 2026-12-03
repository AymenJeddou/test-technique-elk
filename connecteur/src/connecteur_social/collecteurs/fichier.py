"""Source de publications lue depuis un fichier JSON local.

Sert deux usages concrets :
  - demontrer et tester la chaine complete sans jeton Meta ni acces reseau ;
  - rejouer une collecte archivee a l'identique.

Le fichier attendu est une liste d'objets au format deja normalise (voir
`donnees/exemple-chirac.json`).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator, List

from ..modeles import Publication
from .base import Collecteur
from .facebook import correspond, termes_du_sujet


class CollecteurFichier(Collecteur):
    def __init__(self, chemin: Path | str) -> None:
        self._chemin = Path(chemin)

    @property
    def nom(self) -> str:
        return f"fichier:{self._chemin.name}"

    def collecter(self, sujet: str) -> Iterator[Publication]:
        termes = termes_du_sujet(sujet)
        for brute in self._charger():
            publication = Publication.model_validate({**brute, "sujet": sujet})
            texte_indexe = " ".join(
                [publication.texte, *(c.texte for c in publication.commentaires)]
            )
            if correspond(texte_indexe, termes):
                yield publication

    def _charger(self) -> List[dict]:
        with self._chemin.open(encoding="utf-8") as flux:
            donnees = json.load(flux)
        if not isinstance(donnees, list):
            raise ValueError(
                f"{self._chemin} doit contenir une liste de publications"
            )
        return donnees
