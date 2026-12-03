"""Persistance des publications dans MongoDB.

Deux responsabilites separees :
  - `DepotPublications` ecrit les documents (texte, metadonnees, commentaires) ;
  - `DepotImages` copie les binaires dans GridFS.

Les URL d'images servies par Meta sont signees et expirent en quelques jours :
conserver uniquement l'URL reviendrait a perdre l'image. On stocke donc le
binaire, et le document ne garde que la reference GridFS.
"""
from __future__ import annotations

import hashlib
import logging
from typing import Iterable, Optional

import gridfs
import requests
from pymongo import ASCENDING, MongoClient, UpdateOne
from pymongo.collection import Collection
from pymongo.database import Database

from ..modeles import Image, Publication

journal = logging.getLogger(__name__)


def ouvrir_base(uri: str, nom_base: str) -> Database:
    client: MongoClient = MongoClient(uri, serverSelectionTimeoutMS=5000)
    client.admin.command("ping")  # echoue tot si MongoDB est injoignable
    return client[nom_base]


class DepotPublications:
    """Ecriture idempotente des publications."""

    def __init__(self, base: Database, nom_collection: str = "publications") -> None:
        self._collection: Collection = base[nom_collection]
        self._preparer_index()

    def _preparer_index(self) -> None:
        # `_id` porte deja la cle metier ; les index suivants servent aux
        # requetes d'exploitation (par sujet, par date, par plateforme).
        self._collection.create_index([("sujet", ASCENDING)])
        self._collection.create_index([("plateforme", ASCENDING), ("publie_le", ASCENDING)])

    def enregistrer(self, publications: Iterable[Publication]) -> int:
        """Insere ou met a jour les publications ; renvoie le nombre traite.

        Une relance de la collecte sur le meme sujet ne cree pas de doublon :
        le document est identifie par `plateforme:id`, stable cote plateforme.
        """
        operations = []
        for publication in publications:
            document = publication.model_dump(mode="json")
            document["_id"] = publication.cle
            operations.append(
                UpdateOne({"_id": publication.cle}, {"$set": document}, upsert=True)
            )

        if not operations:
            return 0

        resultat = self._collection.bulk_write(operations, ordered=False)
        return resultat.upserted_count + resultat.modified_count

    def compter(self, sujet: Optional[str] = None) -> int:
        return self._collection.count_documents({"sujet": sujet} if sujet else {})


# Beaucoup d'hebergeurs d'images, dont Wikimedia, renvoient 403 aux clients
# qui ne s'identifient pas. Annoncer le connecteur et un contact est la regle
# de politesse attendue, et la condition pour obtenir une reponse.
AGENT_UTILISATEUR = (
    "ConnecteurSocial/1.0 (collecte de veille ; contact: job@smarte-conseil.fr)"
)


class DepotImages:
    """Copie des images dans GridFS, avec deduplication par empreinte."""

    def __init__(
        self,
        base: Database,
        session: Optional[requests.Session] = None,
        delai_s: float = 20.0,
    ) -> None:
        self._grille = gridfs.GridFS(base, collection="images")
        self._session = session or requests.Session()
        self._session.headers.setdefault("User-Agent", AGENT_UTILISATEUR)
        self._delai_s = delai_s

    def telecharger(self, image: Image) -> Image:
        """Telecharge l'image et renseigne `gridfs_id` et `sha256`.

        En cas d'echec reseau, l'image est renvoyee inchangee : perdre une
        illustration ne doit pas faire perdre la publication qui la porte.
        """
        try:
            reponse = self._session.get(str(image.url), timeout=self._delai_s)
            reponse.raise_for_status()
        except requests.RequestException as erreur:
            journal.warning("Image non recuperee (%s) : %s", image.url, erreur)
            return image

        contenu = reponse.content
        empreinte = hashlib.sha256(contenu).hexdigest()

        existant = self._grille.find_one({"sha256": empreinte})
        if existant is not None:
            return image.model_copy(
                update={"gridfs_id": str(existant._id), "sha256": empreinte}
            )

        identifiant = self._grille.put(
            contenu,
            sha256=empreinte,
            url_origine=str(image.url),
            content_type=reponse.headers.get("Content-Type"),
        )
        return image.model_copy(update={"gridfs_id": str(identifiant), "sha256": empreinte})
