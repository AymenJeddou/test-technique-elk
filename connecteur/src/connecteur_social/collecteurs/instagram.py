"""Collecte de publications Instagram via la Graph API (compte Business).

Instagram expose la recherche par hashtag (ig_hashtag_search) : le sujet est
donc traduit en hashtag, ce qui correspond a l'usage reel de la plateforme.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, Iterator, List, Optional

from ..modeles import Commentaire, Image, Plateforme, Publication
from .base import Collecteur
from .graph import ClientGraph

journal = logging.getLogger(__name__)

CHAMPS_MEDIA = (
    "id,caption,media_type,media_url,permalink,timestamp,"
    "like_count,comments_count,username,children{media_url,media_type}"
)
CHAMPS_COMMENTAIRE = "id,text,timestamp,like_count,username"
TYPES_IMAGE = {"IMAGE", "CAROUSEL_ALBUM"}


class CollecteurInstagram(Collecteur):
    def __init__(
        self,
        client: ClientGraph,
        compte: str,
        limite_publications: int = 50,
        limite_commentaires: int = 50,
    ) -> None:
        self._client = client
        self._compte = compte
        self._limite_publications = limite_publications
        self._limite_commentaires = limite_commentaires

    @property
    def nom(self) -> str:
        return f"instagram:{self._compte}"

    def collecter(self, sujet: str) -> Iterator[Publication]:
        identifiant = self._identifiant_hashtag(hashtag(sujet))
        if identifiant is None:
            journal.warning("Aucun hashtag ne correspond au sujet %r", sujet)
            return

        medias = self._client.parcourir(
            f"{identifiant}/recent_media",
            limite=self._limite_publications,
            user_id=self._compte,
            fields=CHAMPS_MEDIA,
        )
        for media in medias:
            yield self._normaliser(media, sujet)

    def _identifiant_hashtag(self, mot_cle: str) -> Optional[str]:
        reponse = self._client.obtenir(
            "ig_hashtag_search", user_id=self._compte, q=mot_cle
        )
        donnees = reponse.get("data") or []
        return donnees[0]["id"] if donnees else None

    # -- normalisation -------------------------------------------------------

    def _normaliser(self, media: Dict[str, Any], sujet: str) -> Publication:
        identifiant = media["id"]
        return Publication(
            id=identifiant,
            plateforme=Plateforme.INSTAGRAM,
            sujet=sujet,
            texte=media.get("caption", ""),
            permalien=media.get("permalink"),
            auteur=media.get("username"),
            publie_le=media.get("timestamp"),
            nombre_jaime=media.get("like_count", 0),
            nombre_commentaires=media.get("comments_count", 0),
            images=images_de(media),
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
                texte=brut.get("text", ""),
                auteur=brut.get("username"),
                publie_le=brut.get("timestamp"),
                nombre_jaime=brut.get("like_count", 0),
            )
            for brut in bruts
        ]


def hashtag(sujet: str) -> str:
    """Transforme un sujet en hashtag : "Jacques Chirac" devient "jacqueschirac"."""
    return re.sub(r"[^0-9a-z]", "", sujet.casefold())


def images_de(media: Dict[str, Any]) -> List[Image]:
    sources: List[str] = []
    if media.get("media_type") in TYPES_IMAGE and media.get("media_url"):
        sources.append(media["media_url"])
    for enfant in (media.get("children") or {}).get("data", []):
        if enfant.get("media_type") in TYPES_IMAGE and enfant.get("media_url"):
            sources.append(enfant["media_url"])
    return [Image(url=url) for url in dict.fromkeys(sources)]
