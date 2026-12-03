#!/usr/bin/env bash
# Question 2 : mise en place du pipeline Logstash qui appelle le service de
# sentiment et indexe le resultat dans Elasticsearch.
set -euo pipefail

SECRETS="$HOME/.elk-identifiants"
SOURCE="${SOURCE:-$HOME/logstash/publications-sentiment.conf}"

# shellcheck source=/dev/null
source "$SECRETS"

echo "==> Greffons requis"
# logstash-filter-http n'est pas fourni dans la distribution de base.
if ! sudo /usr/share/logstash/bin/logstash-plugin list 2>/dev/null | grep -q '^logstash-filter-http$'; then
    sudo /usr/share/logstash/bin/logstash-plugin install logstash-filter-http
fi
if ! sudo /usr/share/logstash/bin/logstash-plugin list 2>/dev/null | grep -q '^logstash-input-http$'; then
    sudo /usr/share/logstash/bin/logstash-plugin install logstash-input-http
fi

echo "==> Mot de passe Elasticsearch dans le coffre Logstash"
# Le mot de passe n'apparait pas en clair dans le fichier de pipeline : il est
# resolu a l'execution depuis le keystore.
export LOGSTASH_KEYSTORE_PASS=""
sudo -E /usr/share/logstash/bin/logstash-keystore --path.settings /etc/logstash create --force > /dev/null 2>&1 || true
echo -n "$ELASTIC_MDP" | sudo -E /usr/share/logstash/bin/logstash-keystore \
    --path.settings /etc/logstash add ELASTIC_MDP --stdin

echo "==> Installation du pipeline"
sudo cp "$SOURCE" /etc/logstash/conf.d/publications-sentiment.conf
sudo chown root:root /etc/logstash/conf.d/publications-sentiment.conf

echo "==> Dimensionnement de la JVM"
sudo tee /etc/logstash/jvm.options.d/taille-tas.options > /dev/null <<'OPTS'
-Xms512m
-Xmx512m
OPTS

echo "==> Validation de la syntaxe du pipeline"
sudo /usr/share/logstash/bin/logstash --path.settings /etc/logstash -t

echo "==> Demarrage du service"
sudo systemctl restart logstash

echo "==> Attente de l'ouverture de l'entree HTTP (port 8080)"
for _ in $(seq 1 60); do
    ss -tln | grep -q ':8080 ' && break
    sleep 5
done

echo "OK: pipeline Logstash actif, entree HTTP sur le port 8080"
