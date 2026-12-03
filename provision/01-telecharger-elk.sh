#!/usr/bin/env bash
# Telechargement des paquets Debian de la stack ELK.
#
# Contexte reseau : la liaison plafonne autour de 20 a 80 ko/s et coupe
# regulierement. Trois decisions en decoulent, toutes mesurees :
#
#   1. Le depot APT d'Elastic (/packages/.../pool/) tombe a 0 o/s. Inutilisable.
#   2. Le parallelisme degrade le debit total (26 ko/s cumules sur six
#      connexions contre 66 ko/s sur une seule) : la liaison est saturee
#      globalement, pas bridee par connexion. On telecharge en sequentiel.
#   3. Les miroirs Aliyun et Tsinghua servent les memes octets deux fois plus
#      vite que le CDN d'Elastic depuis ce reseau. Ils passent donc en premier,
#      le CDN officiel restant le dernier recours.
#
# Chaque transfert est repris a l'octet pres apres coupure, puis valide par
# l'empreinte SHA-512 publiee par Elastic : c'est la seule garantie qu'une
# reprise multiple, ou un changement de miroir en cours de route, n'a pas
# corrompu le fichier.
set -uo pipefail

VERSION="${VERSION:-8.19.26}"
DESTINATION="${DESTINATION:-$HOME/paquets-elk}"
ETAT="$DESTINATION/avancement.txt"

# Par ordre de debit constate depuis cette machine.
MIROIRS=(
    "https://mirrors.aliyun.com/elasticstack/8.x/apt/pool/main"
    "https://mirrors.tuna.tsinghua.edu.cn/elasticstack/8.x/apt/pool/main"
)
CDN_ELASTIC="https://artifacts.elastic.co/downloads"

COMPOSANTS=(elasticsearch kibana logstash)

mkdir -p "$DESTINATION"
cd "$DESTINATION"

# Un verrou bloquant : deux instances qui reprennent (-C -) le meme fichier
# ecriraient en parallele au-dela de la meme position et le corrompraient
# silencieusement. La seconde attend son tour et trouvera le fichier complet.
exec 9> "$DESTINATION/.verrou"
flock 9

journaliser() {
    echo "[$(date +%H:%M:%S)] $*" | tee -a "$ETAT"
}

# Les miroirs suivent l'arborescence APT (pool/main/<initiale>/<paquet>/),
# le CDN d'Elastic une arborescence par produit.
sources_de() {
    local composant="$1" fichier="$2"
    for miroir in "${MIROIRS[@]}"; do
        echo "$miroir/${composant:0:1}/$composant/$fichier"
    done
    echo "$CDN_ELASTIC/$composant/$fichier"
}

telecharger() {
    local fichier="$1"
    shift
    local sources=("$@")

    # On tourne entre les sources : un miroir en panne ne bloque pas, et une
    # reprise peut tres bien changer de source en cours de fichier puisque
    # les octets sont identiques.
    for tour in $(seq 1 200); do
        for url in "${sources[@]}"; do
            # Pas de --retry ici : combine a --continue-at -, il relance la
            # requete depuis la position de depart et jette les octets deja
            # ecrits pour revenir au bon offset (observe : 138 Mo perdus d'un
            # coup). La boucle ci-dessus rejoue le transfert en recalculant la
            # reprise sur la taille reelle du fichier, sans rien gaspiller.
            if curl --fail --location --continue-at - --no-progress-meter \
                    --speed-limit 512 --speed-time 90 \
                    --output "$fichier" "$url"; then
                return 0
            fi
            local recus
            recus=$(stat -c %s "$fichier" 2>/dev/null || echo 0)
            journaliser "  coupure sur $fichier ($((recus / 1048576)) Mo) via $(echo "$url" | cut -d/ -f3)"
            sleep 5
        done
    done
    return 1
}

verifier() {
    local fichier="$1" url_sha="$2"
    curl --fail --silent --location --retry 3 -o "$fichier.sha512" "$url_sha" || return 1
    sha512sum -c "$fichier.sha512" > /dev/null 2>&1
}

for composant in "${COMPOSANTS[@]}"; do
    fichier="${composant}-${VERSION}-amd64.deb"

    if [[ -f "$fichier.ok" ]]; then
        journaliser "$fichier deja complet, ignore"
        continue
    fi

    journaliser "debut $fichier"
    mapfile -t sources < <(sources_de "$composant" "$fichier")

    if ! telecharger "$fichier" "${sources[@]}"; then
        journaliser "$fichier : echec apres epuisement des sources"
        exit 1
    fi

    # L'empreinte n'est publiee que par Elastic, pas par les miroirs.
    if verifier "$fichier" "$CDN_ELASTIC/$composant/$fichier.sha512"; then
        touch "$fichier.ok"
        journaliser "$fichier complet et verifie ($(du -h "$fichier" | cut -f1))"
    else
        journaliser "$fichier : empreinte INVALIDE, le fichier est repris de zero"
        rm -f "$fichier"
        exit 1
    fi
done

journaliser "TELECHARGEMENT_TERMINE"
