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

# Le telechargement peut durer des heures : on le relance jusqu'a reussite.
until etape telechargement "$PROVISION/01-telecharger-elk.sh"; do
    journaliser "Telechargement interrompu, nouvelle tentative dans 60 s"
    sleep 60
done

etape paquets        "$PROVISION/02-installer-paquets.sh"      || exit 1
etape elasticsearch  "$PROVISION/03-configurer-elasticsearch.sh" || exit 1
etape kibana         "$PROVISION/04-configurer-kibana.sh"      || exit 1
etape sentiment      "$PROVISION/05-service-sentiment.sh"      || exit 1
etape logstash       "$PROVISION/06-pipeline-logstash.sh"      || exit 1
etape objets_kibana  "$PROVISION/07-kibana-objets.sh"          || exit 1

# MongoDB et le connecteur ne bloquent pas la stack ELK : un echec ici ne doit
# pas remettre en cause les etapes precedentes.
until etape mongodb "$PROVISION/08-mongodb.sh"; do
    journaliser "MongoDB indisponible, nouvelle tentative dans 60 s"
    sleep 60
done
etape connecteur "$PROVISION/09-connecteur.sh" || journaliser "Connecteur en echec"

journaliser "=== AUTOMATISATION_TERMINEE ==="
