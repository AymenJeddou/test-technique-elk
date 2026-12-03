"""Point d'entree en ligne de commande du connecteur.

    collecter --sujet "le deces du president Jacques Chirac"
    collecter --sujet "Jacques Chirac" --source fichier --fichier donnees/exemple-chirac.json
    collecter --sujet "Jacques Chirac" --exporter-elk
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import List

from .collecteurs.base import Collecteur
from .collecteurs.facebook import CollecteurFacebook
from .collecteurs.fichier import CollecteurFichier
from .collecteurs.graph import ClientGraph
from .collecteurs.instagram import CollecteurInstagram
from .configuration import Configuration
from .export_elk import exporter_vers_logstash
from .pipeline import Pipeline
from .stockage.mongo import DepotImages, DepotPublications, ouvrir_base

journal = logging.getLogger("connecteur_social")


def analyser_arguments(argv: List[str] | None = None) -> argparse.Namespace:
    analyseur = argparse.ArgumentParser(
        prog="collecter",
        description="Collecte des publications Facebook / Instagram vers MongoDB.",
    )
    analyseur.add_argument("--sujet", required=True, help="Sujet a rechercher")
    analyseur.add_argument(
        "--source",
        choices=["facebook", "instagram", "fichier", "toutes"],
        default="toutes",
        help="Source a interroger (defaut : toutes celles qui sont configurees)",
    )
    analyseur.add_argument(
        "--fichier",
        type=Path,
        help="Jeu de donnees local, requis pour la source 'fichier'",
    )
    analyseur.add_argument(
        "--sans-images",
        action="store_true",
        help="Ne pas telecharger les binaires des images",
    )
    analyseur.add_argument(
        "--exporter-elk",
        action="store_true",
        help="Envoyer aussi les publications a Logstash pour analyse de sentiment",
    )
    analyseur.add_argument(
        "--verbeux", action="store_true", help="Journalisation detaillee"
    )
    return analyseur.parse_args(argv)


def construire_collecteurs(
    arguments: argparse.Namespace, configuration: Configuration
) -> List[Collecteur]:
    """Instancie les sources demandees, en ignorant celles qui ne sont pas configurees."""
    demandees = (
        {"facebook", "instagram", "fichier"}
        if arguments.source == "toutes"
        else {arguments.source}
    )
    collecteurs: List[Collecteur] = []

    if "fichier" in demandees and arguments.fichier:
        collecteurs.append(CollecteurFichier(arguments.fichier))

    besoin_graph = demandees & {"facebook", "instagram"}
    if besoin_graph and configuration.jeton_meta:
        client = ClientGraph(
            jeton=configuration.jeton_meta,
            version=configuration.version_graph,
            delai_s=configuration.delai_requete_s,
        )
        if "facebook" in demandees and configuration.page_facebook:
            collecteurs.append(
                CollecteurFacebook(
                    client,
                    configuration.page_facebook,
                    configuration.limite_publications,
                    configuration.limite_commentaires,
                )
            )
        if "instagram" in demandees and configuration.compte_instagram:
            collecteurs.append(
                CollecteurInstagram(
                    client,
                    configuration.compte_instagram,
                    configuration.limite_publications,
                    configuration.limite_commentaires,
                )
            )
    elif besoin_graph:
        journal.warning(
            "CONNECTEUR_JETON_META absent : les sources Meta sont ignorees. "
            "Utilisez --source fichier pour une execution hors ligne."
        )

    return collecteurs


def main(argv: List[str] | None = None) -> int:
    arguments = analyser_arguments(argv)
    logging.basicConfig(
        level=logging.DEBUG if arguments.verbeux else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s : %(message)s",
    )

    configuration = Configuration()
    collecteurs = construire_collecteurs(arguments, configuration)
    if not collecteurs:
        journal.error(
            "Aucune source utilisable. Renseignez un jeton Meta ou passez "
            "--source fichier --fichier <chemin>."
        )
        return 2

    base = ouvrir_base(configuration.uri_mongo, configuration.base_mongo)
    pipeline = Pipeline(
        collecteurs=collecteurs,
        depot=DepotPublications(base, configuration.collection_publications),
        depot_images=(
            None
            if arguments.sans_images or not configuration.telecharger_images
            else DepotImages(base, delai_s=configuration.delai_requete_s)
        ),
    )

    bilan = pipeline.executer(arguments.sujet)
    print(bilan.resume())

    if arguments.exporter_elk:
        envoyees = exporter_vers_logstash(base, configuration, arguments.sujet)
        print(f"{envoyees} document(s) envoye(s) a Logstash pour analyse de sentiment")

    return 0


if __name__ == "__main__":
    sys.exit(main())
