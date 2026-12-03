"""Collecte de publications Facebook via la Graph API.

La Graph API n'offre plus de recherche plein texte publique depuis la v2.x : on
interroge donc les publications d'une page autorisee, puis on filtre sur le
sujet. C'est la seule voie conforme aux conditions d'utilisation de Meta, le
scraping HTML du site etant a la fois interdit et techniquement bloque.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Iterator, List

from ..modeles import Commentaire, Image, Plateforme, Publication
from .base import Collecteur
from .graph import ClientGraph

journal = logging.getLogger(__name__)

CHAMPS_PUBLICATION = (
    "id,message,created_time,permalink_url,full_picture,"
    "attachments{media,subattachments},"
    "comments.limit(0).summary(true),"
    "reactions.limit(0).summary(true)"
)
CHAMPS_COMMENTAIRE = "id,message,created_time,like_count,from{name}"


class CollecteurFacebook(Collecteur):
    def __init__(
        self,
        client: ClientGraph,
        page: str,
        limite_publications: int = 50,
        limite_commentaires: int = 50,
    ) -> None:
        self._client = client
        self._page = page
        self._limite_publications = limite_publications
        self._limite_commentaires = limite_commentaires

    @property
    def nom(self) -> str:
        return f"facebook:{self._page}"

    def collecter(self, sujet: str) -> Iterator[Publication]:
        termes = termes_du_sujet(sujet)
        brutes = self._client.parcourir(
            f"{self._page}/posts",
            limite=self._limite_publications,
            fields=CHAMPS_PUBLICATION,
        )
        for brute in brutes:
            if not correspond(brute.get("message", ""), termes):
                continue
            yield self._normaliser(brute, sujet)

    # -- normalisation -------------------------------------------------------

    def _normaliser(self, brute: Dict[str, Any], sujet: str) -> Publication:
        identifiant = brute["id"]
        return Publication(
            id=identifiant,
            plateforme=Plateforme.FACEBOOK,
            sujet=sujet,
            texte=brute.get("message", ""),
            permalien=brute.get("permalink_url"),
            auteur=self._page,
            publie_le=brute.get("created_time"),
            nombre_jaime=_total(brute, "reactions"),
            nombre_commentaires=_total(brute, "comments"),
            images=images_de(brute),
            commentaires=self._commentaires(identifiant),
        )

    def _commentaires(self, identifiant: str) -> List[Commentaire]:
        if self._limite_commentaires <= 0:
            return []
        bruts = self._client.parcourir(
            f"{identifiant}/comments",
            limite=self._limite_commentaires,
            fields=CHAMPS_COMMENTAIRE,
        )
        return [
            Commentaire(
                id=brut["id"],
                texte=brut.get("message", ""),
                auteur=(brut.get("from") or {}).get("name"),
                publie_le=brut.get("created_time"),
                nombre_jaime=brut.get("like_count", 0),
            )
            for brut in bruts
        ]


def termes_du_sujet(sujet: str) -> List[str]:
    """Decoupe le sujet en mots significatifs : les mots de 1 a 2 lettres sont du bruit."""
    return [mot for mot in sujet.casefold().split() if len(mot) > 2]


def correspond(texte: str, termes: List[str]) -> bool:
    if not termes:
        return True
    minuscule = texte.casefold()
    return any(terme in minuscule for terme in termes)


def _total(brute: Dict[str, Any], champ: str) -> int:
    return ((brute.get(champ) or {}).get("summary") or {}).get("total_count", 0)


def images_de(brute: Dict[str, Any]) -> List[Image]:
    """Extrait les images de la publication, en dedupliquant sur l'URL.

    Une publication expose son image principale via full_picture et chacune de
    ses pieces jointes via attachments ; un album repete la meme image aux deux
    endroits, d'ou la deduplication.
    """
    urls: List[str] = []
    principale = brute.get("full_picture")
    if principale:
        urls.append(principale)

    for piece in (brute.get("attachments") or {}).get("data", []):
        sous_pieces = (piece.get("subattachments") or {}).get("data", [])
        for element in [piece, *sous_pieces]:
            source = ((element.get("media") or {}).get("image") or {}).get("src")
            if source:
                urls.append(source)

    return [Image(url=url) for url in dict.fromkeys(urls)]
