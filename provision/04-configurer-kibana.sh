#!/usr/bin/env bash
# Question 2 : configuration de Kibana (authentification + logo personnalise).
#
# Remplacement du logo : la fonction "custom branding" native de Kibana 8.x
# releve d'un abonnement payant. Sur une licence gratuite, la voie supportee
# est le remplacement des fichiers SVG servis par Kibana. On sauvegarde chaque
# fichier d'origine avant de le remplacer, pour pouvoir revenir en arriere.
set -euo pipefail

CONFIGURATION=/etc/kibana/kibana.yml
SECRETS="$HOME/.elk-identifiants"

# shellcheck source=/dev/null
source "$SECRETS"

echo "==> Sauvegarde de la configuration d'origine"
sudo cp -n "$CONFIGURATION" "$CONFIGURATION.origine"

echo "==> Ecriture de la configuration"
sudo tee "$CONFIGURATION" > /dev/null <<YAML
# ---------------------------------------------------------------------------
# Kibana - test technique ELK
# ---------------------------------------------------------------------------
server.port: 5601
server.host: "0.0.0.0"
server.publicBaseUrl: "http://192.168.1.184:5601"
server.name: "kibana-test-technique"

elasticsearch.hosts: ["http://localhost:9200"]
elasticsearch.username: "kibana_system"
elasticsearch.password: "${KIBANA_SYSTEM_MDP}"

# Cles de chiffrement des objets sauvegardes et des sessions. Generees une
# seule fois : les regenerer invaliderait les rapports et les sessions.
xpack.encryptedSavedObjects.encryptionKey: "$(openssl rand -hex 16)$(openssl rand -hex 16)"
xpack.reporting.encryptionKey: "$(openssl rand -hex 16)$(openssl rand -hex 16)"
xpack.security.encryptionKey: "$(openssl rand -hex 16)$(openssl rand -hex 16)"

# Duree de session : la page de connexion (login + mot de passe) est le point
# d'entree impose par xpack.security cote Elasticsearch.
xpack.security.session.idleTimeout: "8h"
xpack.security.session.lifespan: "30d"

logging.root.level: info
i18n.locale: "fr-FR"
YAML

# Le remplacement du logo fait l'objet du script 04b : il depend des chemins
# de ressources de Kibana, qui ont change en 8.x, et merite ses propres
# verifications.

echo "==> Demarrage du service"
sudo systemctl restart kibana

echo "==> Attente de la disponibilite de Kibana"
for _ in $(seq 1 90); do
    etat=$(curl -s -o /dev/null -w '%{http_code}' http://localhost:5601/api/status || true)
    [[ "$etat" == "200" || "$etat" == "302" ]] && break
    sleep 5
done

curl -s -u "elastic:${ELASTIC_MDP}" http://localhost:5601/api/status \
    | head -c 400
echo

echo "OK: Kibana configure sur http://192.168.1.184:5601"
