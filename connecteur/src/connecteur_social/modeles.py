"""Modeles de donnees partages par les collecteurs et le stockage.

Le modele est volontairement commun a Facebook et Instagram : les deux
plateformes exposent la meme structure logique (une publication, des medias,
des commentaires), seuls les noms de champs de l'API different. La
normalisation est faite par chaque collecteur, pas par le stockage.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, HttpUrl


class Plateforme(str, Enum):
    FACEBOOK = "facebook"
    INSTAGRAM = "instagram"


class Image(BaseModel):
    """Une image rattachee a une publication.

    `url` est l'adresse d'origine (souvent signee et donc perissable),
    `gridfs_id` est renseigne une fois le binaire copie dans MongoDB.
    """

    url: HttpUrl
    largeur: Optional[int] = None
    hauteur: Optional[int] = None
    gridfs_id: Optional[str] = None
    sha256: Optional[str] = None


class Commentaire(BaseModel):
    id: str
    texte: str = ""
    auteur: Optional[str] = None
    publie_le: Optional[datetime] = None
    nombre_jaime: int = 0


class Publication(BaseModel):
    """Publication normalisee, telle que stockee dans MongoDB.

    L'identifiant documentaire est `(plateforme, id)` : il est stable cote
    plateforme, ce qui rend la collecte idempotente et permet de relancer un
    import sans creer de doublon.
    """

    id: str
    plateforme: Plateforme
    sujet: str = Field(..., description="Sujet de recherche a l'origine de la collecte")
    texte: str = ""
    permalien: Optional[HttpUrl] = None
    auteur: Optional[str] = None
    publie_le: Optional[datetime] = None
    nombre_jaime: int = 0
    nombre_commentaires: int = 0
    images: List[Image] = Field(default_factory=list)
    commentaires: List[Commentaire] = Field(default_factory=list)
    collecte_le: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @property
    def cle(self) -> str:
        """Cle documentaire MongoDB, unique toutes plateformes confondues."""
        return f"{self.plateforme.value}:{self.id}"
