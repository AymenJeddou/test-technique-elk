#!/usr/bin/env bash
# Question 2 : configuration d'Elasticsearch avec authentification obligatoire.
#
# Choix assume pour cet environnement de demonstration : la securite (xpack)
# est ACTIVE, donc toute requete exige un identifiant et un mot de passe, mais
# le chiffrement TLS de la couche HTTP est desactive. Cela evite de distribuer
# une autorite de certification auto-signee a Kibana, Logstash, curl et au
# navigateur de l'hote, sans rien retirer a l'exigence demandee (login + mot
# de passe). En production, TLS serait active et les certificats geres par
# elasticsearch-certutil.
set -euo pipefail

CONFIGURATION=/etc/elasticsearch/elasticsearch.yml
SECRETS="$HOME/.elk-identifiants"

echo "==> Sauvegarde de la configuration d'origine"
sudo cp -n "$CONFIGURATION" "$CONFIGURATION.origine"

echo "==> Ecriture de la configuration"
sudo tee "$CONFIGURATION" > /dev/null <<'YAML'
# ---------------------------------------------------------------------------
# Elasticsearch - test technique ELK
# ---------------------------------------------------------------------------
cluster.name: elk-test-technique
node.name: noeud-1
path.data: /var/lib/elasticsearch
path.logs: /var/log/elasticsearch

# Ecoute sur toutes les interfaces pour que Kibana et l'hote puissent joindre
# le noeud ; en contrepartie l'authentification ci-dessous est obligatoire.
network.host: 0.0.0.0
http.port: 9200
discovery.type: single-node

# --- Securite (question 2) -------------------------------------------------
xpack.security.enabled: true
xpack.security.enrollment.enabled: false
xpack.security.http.ssl.enabled: false
xpack.security.transport.ssl.enabled: false
YAML

echo "==> Dimensionnement de la JVM (VM de 8 Gio)"
sudo tee /etc/elasticsearch/jvm.options.d/taille-tas.options > /dev/null <<'OPTS'
-Xms2g
-Xmx2g
OPTS

echo "==> Demarrage du service"
sudo systemctl restart elasticsearch

echo "==> Attente de la disponibilite du noeud"
for _ in $(seq 1 60); do
    if curl -s -o /dev/null http://localhost:9200; then break; fi
    sleep 5
done

echo "==> Definition des mots de passe des comptes integres"
mdp_elastic=$(sudo /usr/share/elasticsearch/bin/elasticsearch-reset-password \
    -u elastic -b -s 2>/dev/null | tail -1)
mdp_kibana=$(sudo /usr/share/elasticsearch/bin/elasticsearch-reset-password \
    -u kibana_system -b -s 2>/dev/null | tail -1)

# Les mots de passe generes contiennent des caracteres speciaux : on les
# echappe pour que le fichier reste sourcable sans surprise.
umask 077
{
    printf 'ELASTIC_MDP=%q\n' "$mdp_elastic"
    printf 'KIBANA_SYSTEM_MDP=%q\n' "$mdp_kibana"
} > "$SECRETS"

echo "==> Verification : requete non authentifiee puis authentifiee"
code_anonyme=$(curl -s -o /dev/null -w '%{http_code}' http://localhost:9200/)
echo "    sans identifiants : HTTP $code_anonyme (401 attendu)"
curl -s -u "elastic:$mdp_elastic" http://localhost:9200/ | head -12

[[ "$code_anonyme" == "401" ]] || {
    echo "ERREUR: l'acces anonyme n'est pas refuse"
    exit 1
}

echo "OK: Elasticsearch securise, identifiants dans $SECRETS"
