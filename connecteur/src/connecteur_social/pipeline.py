"""Orchestration de la collecte : sources -> images -> MongoDB.

Le pipeline ne connait que l'interface `Collecteur` et les depots. Il est donc
identique que les publications viennent de la Graph API ou d'un jeu de donnees
local, ce qui permet de valider la chaine complete sans appeler le reseau.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Iterable, List, Optional

from .collecteurs.base import Collecteur
from .modeles import Publication
from .stockage.mongo import DepotImages, DepotPublications

journal = logging.getLogger(__name__)


@dataclass
class Bilan:
    """Resultat chiffre d'une execution, utilisable en sortie de CLI."""

    sujet: str
    publications: int = 0
    commentaires: int = 0
    images: int = 0
    images_stockees: int = 0
    sources: List[str] = field(default_factory=list)

    def resume(self) -> str:
        return (
            f"Sujet {self.sujet!r} : {self.publications} publication(s), "
            f"{self.commentaires} commentaire(s), "
            f"{self.images_stockees}/{self.images} image(s) stockee(s) "
            f"depuis {', '.join(self.sources) or 'aucune source'}"
        )


class Pipeline:
    def __init__(
        self,
        collecteurs: Iterable[Collecteur],
        depot: DepotPublications,
        depot_images: Optional[DepotImages] = None,
    ) -> None:
        self._collecteurs = list(collecteurs)
        self._depot = depot
        self._depot_images = depot_images

    def executer(self, sujet: str) -> Bilan:
        bilan = Bilan(sujet=sujet)
        publications: List[Publication] = []

        for collecteur in self._collecteurs:
            bilan.sources.append(collecteur.nom)
            for publication in collecteur.collecter(sujet):
                publications.append(self._traiter(publication, bilan))

        bilan.publications = self._depot.enregistrer(publications)
        journal.info(bilan.resume())
        return bilan

    def _traiter(self, publication: Publication, bilan: Bilan) -> Publication:
        bilan.commentaires += len(publication.commentaires)
        bilan.images += len(publication.images)

        if self._depot_images is None:
            return publication

        images = [self._depot_images.telecharger(image) for image in publication.images]
        bilan.images_stockees += sum(1 for image in images if image.gridfs_id)
        return publication.model_copy(update={"images": images})
