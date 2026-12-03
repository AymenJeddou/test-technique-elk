#!/usr/bin/env bash
# Telechargement des paquets de la stack ELK + image MongoDB.
#
# Contexte reseau : la liaison plafonne autour de 50-80 ko/s et coupe
# regulierement. Deux consequences sur la strategie :
#   - le depot APT d'Elastic (/packages/.../pool/) tombe a 0 o/s ; on passe par
#     le CDN /downloads/, seul chemin qui tient un debit utile ;
#   - le parallelisme degrade le debit total (la liaison est saturee, pas
#     limitee par connexion) : on telecharge donc en sequentiel, avec reprise
#     a l'octet pres apres chaque coupure.
set -uo pipefail

VERSION="${VERSION:-8.19.26}"
DESTINATION="${DESTINATION:-$HOME/paquets-elk}"
ETAT="$DESTINATION/avancement.txt"
BASE="https://artifacts.elastic.co/downloads"

mkdir -p "$DESTINATION"
cd "$DESTINATION"

# Ordre volontaire : Elasticsearch d'abord, c'est le seul composant sans lequel
# rien d'autre ne peut demarrer.
FICHIERS=(
    "elasticsearch-${VERSION}-amd64.deb|$BASE/elasticsearch/elasticsearch-${VERSION}-amd64.deb"
    "kibana-${VERSION}-amd64.deb|$BASE/kibana/kibana-${VERSION}-amd64.deb"
    "logstash-${VERSION}-amd64.deb|$BASE/logstash/logstash-${VERSION}-amd64.deb"
)

journaliser() {
    echo "[$(date +%H:%M:%S)] $*" | tee -a "$ETAT"
}

for entree in "${FICHIERS[@]}"; do
    fichier="${entree%%|*}"
    url="${entree#*|}"

    if [[ -f "$fichier.ok" ]]; then
        journaliser "$fichier deja complet, ignore"
        continue
    fi

    journaliser "debut $fichier"
    for tentative in $(seq 1 500); do
        curl --fail --location --continue-at - --no-progress-meter \
             --retry 3 --retry-delay 5 --retry-all-errors \
             --speed-limit 512 --speed-time 90 \
             --output "$fichier" "$url" && break
        taille=$(stat -c %s "$fichier" 2>/dev/null || echo 0)
        journaliser "  coupure $tentative sur $fichier ($((taille / 1048576)) Mo recus), reprise"
        sleep 5
    done

    # L'empreinte publiee par Elastic est la seule garantie que la reprise
    # multiple n'a pas corrompu le fichier.
    if curl --fail --silent --location --retry 3 -o "$fichier.sha512" "$url.sha512" \
       && sha512sum -c "$fichier.sha512" > /dev/null 2>&1; then
        touch "$fichier.ok"
        journaliser "$fichier complet et verifie ($(du -h "$fichier" | cut -f1))"
    else
        journaliser "$fichier : empreinte INVALIDE, le fichier sera reessaye"
        rm -f "$fichier"
        exit 1
    fi
done

journaliser "TELECHARGEMENT_TERMINE"
