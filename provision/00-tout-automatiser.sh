#!/usr/bin/env bash
# Orchestrateur : enchaine toutes les etapes du test technique sans
# intervention humaine, du telechargement des paquets a la collecte de
# demonstration.
#
# Concu pour tourner detache (setsid) sur une liaison lente et instable :
# chaque etape est journalisee, et le telechargement reprend la ou il s'est
# arrete apres une coupure.
set -uo pipefail

PROVISION="$HOME/provision"
JOURNAL="$PROVISION/automatisation.log"
ETAPES="$PROVISION/etapes-terminees"

mkdir -p "$ETAPES"

journaliser() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$JOURNAL"
}

# Relance une etape jusqu'a reussite, dans la limite d'un nombre d'essais.
# Utilise pour tout ce qui depend du reseau, instable sur cette liaison.
etape_obstinee() {
    local nom="$1" script="$2" essais="${3:-20}" delai="${4:-60}"
    for tentative in $(seq 1 "$essais"); do
        etape "$nom" "$script" && return 0
        journaliser "ETAPE $nom : tentative $tentative/$essais, nouvel essai dans ${delai}s"
        sleep "$delai"
    done
    journaliser "ETAPE $nom : abandon apres $essais tentatives"
    return 1
}

etape() {
    local nom="$1" script="$2"
    if [[ -f "$ETAPES/$nom" ]]; then
        journaliser "ETAPE $nom : deja faite, ignoree"
        return 0
    fi

    journaliser "ETAPE $nom : debut"
    if bash "$script" >> "$JOURNAL" 2>&1; then
        touch "$ETAPES/$nom"
        journaliser "ETAPE $nom : OK"
        return 0
    fi

    journaliser "ETAPE $nom : ECHEC (voir $JOURNAL)"
    return 1
}

journaliser "=== Demarrage de l'automatisation ==="

# Le telechargement peut durer des heures et subir de nombreuses coupures.
etape_obstinee telechargement "$PROVISION/01-telecharger-elk.sh" 200 60 || exit 1

# Chaque etape est relancee quelques fois : l'installation des greffons
# Logstash et les environnements Python passent par le reseau, et une coupure
# passagere ne doit pas faire echouer la nuit entiere.
etape_obstinee paquets       "$PROVISION/02-installer-paquets.sh"        5  30 || exit 1
etape_obstinee elasticsearch "$PROVISION/03-configurer-elasticsearch.sh" 5  30 || exit 1
etape_obstinee kibana        "$PROVISION/04-configurer-kibana.sh"        5  30 || exit 1
etape_obstinee logo          "$PROVISION/04b-logo-kibana.sh"             5  30 || exit 1
etape_obstinee sentiment     "$PROVISION/05-service-sentiment.sh"       20  60 || exit 1
etape_obstinee logstash      "$PROVISION/06-pipeline-logstash.sh"       20  60 || exit 1
etape_obstinee objets_kibana "$PROVISION/07-kibana-objets.sh"            5  30 || exit 1

# MongoDB et le connecteur ne bloquent pas la stack ELK : un echec ici ne doit
# pas remettre en cause les etapes precedentes.
etape_obstinee mongodb "$PROVISION/08-mongodb.sh" 30 120 \
    || journaliser "MongoDB indisponible, le connecteur sera ignore"
etape_obstinee connecteur "$PROVISION/09-connecteur.sh" 10 60 \
    || journaliser "Connecteur en echec"

# Captures et rapport : produits en dernier, une fois la stack peuplee, pour
# que les copies d'ecran montrent des donnees reelles et non des pages vides.
etape_obstinee captures "$PROVISION/10-captures.sh" 10 60 \
    || journaliser "Captures en echec"

etape_obstinee rapport "$PROVISION/11-rapport-latex.sh" 15 120 \
    || journaliser "Rapport PDF non produit, les sources LaTeX restent disponibles"

journaliser "=== AUTOMATISATION_TERMINEE ==="
