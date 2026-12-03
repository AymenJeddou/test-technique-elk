"""Configuration applicative, lue depuis l'environnement ou un fichier .env."""
from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuration(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="CONNECTEUR_", extra="ignore"
    )

    # --- Acces aux API Meta -------------------------------------------------
    jeton_meta: str = Field(
        default="",
        description="Jeton d'acces Graph API. Vide = seule la source fichier est utilisable.",
    )
    version_graph: str = "v21.0"
    page_facebook: str = Field(
        default="",
        description="Identifiant de la page Facebook a interroger",
    )
    compte_instagram: str = Field(
        default="",
        description="Identifiant du compte Instagram Business a interroger",
    )

    # --- Stockage -----------------------------------------------------------
    uri_mongo: str = "mongodb://localhost:27017"
    base_mongo: str = "reseaux_sociaux"
    collection_publications: str = "publications"

    # --- Comportement de collecte ------------------------------------------
    limite_publications: int = 50
    limite_commentaires: int = 50
    telecharger_images: bool = True
    delai_requete_s: float = 20.0
