"""Tests du collecteur Facebook : normalisation, filtrage, pagination."""
from __future__ import annotations

from typing import Any, Dict, Iterator, List

import pytest

from connecteur_social.collecteurs.facebook import (
    CollecteurFacebook,
    correspond,
    images_de,
    termes_du_sujet,
)
from connecteur_social.modeles import Plateforme


class ClientFactice:
    """Remplace ClientGraph : rend des reponses figees et enregistre les appels."""

    def __init__(self, pages: Dict[str, List[Dict[str, Any]]]) -> None:
        self._pages = pages
        self.appels: List[str] = []

    def parcourir(self, chemin: str, limite: int, **_: Any) -> Iterator[Dict[str, Any]]:
        self.appels.append(chemin)
        for element in self._pages.get(chemin, [])[:limite]:
            yield element

    def obtenir(self, chemin: str, **_: Any) -> Dict[str, Any]:
        self.appels.append(chemin)
        return {"data": self._pages.get(chemin, [])}


PUBLICATION_BRUTE = {
    "id": "page_1",
    "message": "Jacques Chirac has died at 86",
    "created_time": "2019-09-26T10:30:00+0000",
    "permalink_url": "https://www.facebook.com/exemple/posts/1",
    "full_picture": "https://example.test/une.jpg",
    "reactions": {"summary": {"total_count": 1500}},
    "comments": {"summary": {"total_count": 2}},
}
HORS_SUJET = {"id": "page_2", "message": "Weather forecast for the weekend"}
COMMENTAIRE_BRUT = {
    "id": "page_1_c1",
    "message": "A great statesman",
    "created_time": "2019-09-26T11:02:00+0000",
    "like_count": 12,
    "from": {"name": "Marie L."},
}


@pytest.fixture
def client() -> ClientFactice:
    return ClientFactice(
        {
            "exemple/posts": [PUBLICATION_BRUTE, HORS_SUJET],
            "page_1/comments": [COMMENTAIRE_BRUT],
        }
    )


def test_ne_retient_que_les_publications_du_sujet(client: ClientFactice) -> None:
    collecteur = CollecteurFacebook(client, page="exemple")

    publications = list(collecteur.collecter("le deces de Jacques Chirac"))

    assert [p.id for p in publications] == ["page_1"]


def test_normalise_les_champs_de_la_publication(client: ClientFactice) -> None:
    collecteur = CollecteurFacebook(client, page="exemple")

    publication = next(iter(collecteur.collecter("Jacques Chirac")))

    assert publication.plateforme is Plateforme.FACEBOOK
    assert publication.texte == "Jacques Chirac has died at 86"
    assert publication.nombre_jaime == 1500
    assert publication.nombre_commentaires == 2
    assert publication.cle == "facebook:page_1"
    assert [str(image.url) for image in publication.images] == [
        "https://example.test/une.jpg"
    ]


def test_rattache_les_commentaires(client: ClientFactice) -> None:
    collecteur = CollecteurFacebook(client, page="exemple")

    publication = next(iter(collecteur.collecter("Jacques Chirac")))

    assert len(publication.commentaires) == 1
    assert publication.commentaires[0].auteur == "Marie L."
    assert publication.commentaires[0].nombre_jaime == 12


def test_ne_demande_pas_les_commentaires_si_la_limite_est_nulle(
    client: ClientFactice,
) -> None:
    collecteur = CollecteurFacebook(client, page="exemple", limite_commentaires=0)

    publication = next(iter(collecteur.collecter("Jacques Chirac")))

    assert publication.commentaires == []
    assert "page_1/comments" not in client.appels


def test_les_mots_courts_du_sujet_sont_ignores() -> None:
    assert termes_du_sujet("le deces du president Jacques Chirac") == [
        "deces",
        "president",
        "jacques",
        "chirac",
    ]


def test_un_sujet_vide_laisse_tout_passer() -> None:
    assert correspond("n importe quoi", termes_du_sujet("de la"))


def test_les_images_sont_dedupliquees() -> None:
    brute = {
        "full_picture": "https://example.test/a.jpg",
        "attachments": {
            "data": [
                {"media": {"image": {"src": "https://example.test/a.jpg"}}},
                {
                    "subattachments": {
                        "data": [
                            {"media": {"image": {"src": "https://example.test/b.jpg"}}}
                        ]
                    }
                },
            ]
        },
    }

    assert [str(image.url) for image in images_de(brute)] == [
        "https://example.test/a.jpg",
        "https://example.test/b.jpg",
    ]


def test_une_publication_sans_media_ne_produit_aucune_image() -> None:
    assert images_de({"id": "x", "attachments": {"data": []}}) == []
