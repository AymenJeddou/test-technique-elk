"""Pont entre MongoDB (question 3) et la stack ELK (question 2).

Les publications collectees sont poussees vers l'entree HTTP de Logstash, qui
appelle le service de sentiment puis indexe le resultat dans Elasticsearch. Le
texte de la publication et celui de chaque commentaire sont envoyes comme des
documents distincts : un commentaire porte son propre sentiment, souvent
oppose a celui de la publication.
"""
from __future__ import annotations

import logging
from typing import Dict, Iterator, List

import requests
from pymongo.database import Database

from .configuration import Configuration

journal = logging.getLogger(__name__)


def documents_a_indexer(base: Database, configuration: Configuration, sujet: str) -> Iterator[Dict]:
    collection = base[configuration.collection_publications]
    for publication in collection.find({"sujet": sujet}):
        if publication.get("texte"):
            yield {
                "id_source": publication["_id"],
                "type": "publication",
                "plateforme": publication["plateforme"],
                "sujet": publication["sujet"],
                "auteur": publication.get("auteur"),
                "texte": publication["texte"],
                "publie_le": publication.get("publie_le"),
                "nombre_jaime": publication.get("nombre_jaime", 0),
                "nombre_images": len(publication.get("images", [])),
                "permalien": publication.get("permalien"),
            }
        for commentaire in publication.get("commentaires", []):
            if not commentaire.get("texte"):
                continue
            yield {
                "id_source": f"{publication['_id']}#{commentaire['id']}",
                "type": "commentaire",
                "plateforme": publication["plateforme"],
                "sujet": publication["sujet"],
                "auteur": commentaire.get("auteur"),
                "texte": commentaire["texte"],
                "publie_le": commentaire.get("publie_le"),
                "nombre_jaime": commentaire.get("nombre_jaime", 0),
                "publication_parente": publication["_id"],
            }


def exporter_vers_logstash(
    base: Database,
    configuration: Configuration,
    sujet: str,
    url_logstash: str = "http://localhost:8080",
    taille_lot: int = 50,
) -> int:
    """Envoie les documents a Logstash par lots ; renvoie le nombre envoye."""
    session = requests.Session()
    envoyes = 0
    lot: List[Dict] = []

    for document in documents_a_indexer(base, configuration, sujet):
        lot.append(document)
        if len(lot) >= taille_lot:
            envoyes += _envoyer(session, url_logstash, lot)
            lot = []

    if lot:
        envoyes += _envoyer(session, url_logstash, lot)
    return envoyes


def _envoyer(session: requests.Session, url: str, lot: List[Dict]) -> int:
    try:
        reponse = session.post(url, json=lot, timeout=30)
        reponse.raise_for_status()
    except requests.RequestException as erreur:
        journal.error("Lot refuse par Logstash : %s", erreur)
        return 0
    return len(lot)
