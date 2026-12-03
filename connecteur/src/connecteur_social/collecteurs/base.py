"""Contrat commun a toutes les sources de publications."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterator

from ..modeles import Publication


class Collecteur(ABC):
    """Source de publications normalisees.

    Toute source (Graph API Facebook, Graph API Instagram, jeu de donnees
    local) implemente cette interface. Le pipeline ne connait qu'elle, ce qui
    permet de tester la chaine complete sans appeler le reseau.
    """

    @property
    @abstractmethod
    def nom(self) -> str:
        """Nom lisible de la source, utilise dans les journaux."""

    @abstractmethod
    def collecter(self, sujet: str) -> Iterator[Publication]:
        """Produit les publications correspondant au sujet demande."""
