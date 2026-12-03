"""Tests de bout en bout du pipeline, sur une base MongoDB simulee."""
from __future__ import annotations

from pathlib import Path
from typing import Iterator, List

import mongomock
import pytest

from connecteur_social.collecteurs.base import Collecteur
from connecteur_social.collecteurs.fichier import CollecteurFichier
from connecteur_social.modeles import Image, Plateforme, Publication
from connecteur_social.pipeline import Pipeline
from connecteur_social.stockage.mongo import DepotPublications

DONNEES = Path(__file__).resolve().parents[1] / "donnees" / "exemple-chirac.json"


class CollecteurEnMemoire(Collecteur):
    def __init__(self, publications: List[Publication]) -> None:
        self._publications = publications

    @property
    def nom(self) -> str:
        return "memoire"

    def collecter(self, sujet: str) -> Iterator[Publication]:
        yield from self._publications


class DepotImagesFactice:
    """Simule GridFS : marque l'image comme stockee sans toucher au reseau."""

    def __init__(self) -> None:
        self.telechargees: List[str] = []

    def telecharger(self, image: Image) -> Image:
        self.telechargees.append(str(image.url))
        return image.model_copy(update={"gridfs_id": "faux", "sha256": "abc"})


@pytest.fixture
def base() -> mongomock.Database:
    return mongomock.MongoClient()["test"]


def publication(identifiant: str = "1", texte: str = "Jacques Chirac") -> Publication:
    return Publication(
        id=identifiant,
        plateforme=Plateforme.FACEBOOK,
        sujet="Jacques Chirac",
        texte=texte,
        images=[Image(url="https://example.test/a.jpg")],
    )


def test_le_pipeline_enregistre_les_publications(base: mongomock.Database) -> None:
    depot = DepotPublications(base)
    pipeline = Pipeline([CollecteurEnMemoire([publication()])], depot)

    bilan = pipeline.executer("Jacques Chirac")

    assert bilan.publications == 1
    assert depot.compter("Jacques Chirac") == 1


def test_relancer_la_collecte_ne_cree_pas_de_doublon(base: mongomock.Database) -> None:
    depot = DepotPublications(base)
    pipeline = Pipeline([CollecteurEnMemoire([publication()])], depot)

    pipeline.executer("Jacques Chirac")
    pipeline.executer("Jacques Chirac")

    assert depot.compter() == 1


def test_les_images_sont_confiees_au_depot_dedie(base: mongomock.Database) -> None:
    depot_images = DepotImagesFactice()
    pipeline = Pipeline(
        [CollecteurEnMemoire([publication()])], DepotPublications(base), depot_images
    )

    bilan = pipeline.executer("Jacques Chirac")

    assert depot_images.telechargees == ["https://example.test/a.jpg"]
    assert bilan.images_stockees == 1


def test_sans_depot_d_images_aucun_telechargement(base: mongomock.Database) -> None:
    pipeline = Pipeline([CollecteurEnMemoire([publication()])], DepotPublications(base))

    bilan = pipeline.executer("Jacques Chirac")

    assert bilan.images == 1
    assert bilan.images_stockees == 0


def test_le_jeu_de_donnees_local_traverse_toute_la_chaine(
    base: mongomock.Database,
) -> None:
    depot = DepotPublications(base)
    pipeline = Pipeline([CollecteurFichier(DONNEES)], depot)

    bilan = pipeline.executer("le deces du president Jacques Chirac")

    # Le jeu contient 3 publications dont une sur la meteo, hors sujet.
    assert bilan.publications == 2
    assert bilan.commentaires == 5
    assert "fichier:exemple-chirac.json" in bilan.sources
