#!/usr/bin/env bash
# Captures d'ecran et relevés destinés au rapport.
#
# Firefox et geckodriver sont deja presents sur la VM : seule la bibliotheque
# selenium est a installer, ce qui tient en quelques mega-octets.
set -euo pipefail

SORTIE="${SORTIE:-$HOME/rapport/captures}"
RELEVES="${RELEVES:-$HOME/rapport/releves}"
SECRETS="$HOME/.elk-identifiants"

# shellcheck source=/dev/null
source "$SECRETS"

mkdir -p "$SORTIE" "$RELEVES"

echo "==> Environnement Python pour les captures"
sudo apt-get install -y python3-venv > /dev/null
python3 -m venv "$HOME/.venv-captures"
"$HOME/.venv-captures/bin/pip" install --quiet --upgrade pip
"$HOME/.venv-captures/bin/pip" install --quiet selenium

echo "==> Relevés texte (sortie des commandes, reprise en annexe du rapport)"

{
    echo "\$ systemctl is-active elasticsearch kibana logstash service-sentiment"
    systemctl is-active elasticsearch kibana logstash service-sentiment || true
} > "$RELEVES/services.txt" 2>&1

{
    echo "\$ curl -s http://localhost:9200/"
    echo "   (sans identifiants)"
    curl -s -o /dev/null -w "HTTP %{http_code}\n" http://localhost:9200/
    echo
    echo "\$ curl -s -u elastic:<mot-de-passe> http://localhost:9200/"
    curl -s -u "elastic:${ELASTIC_MDP}" http://localhost:9200/
} > "$RELEVES/elasticsearch.txt" 2>&1

{
    echo "\$ curl -X POST http://127.0.0.1:8000/sentiment -d '{\"text\": ...}'"
    for phrase in \
        "A great statesman, he will be deeply missed." \
        "His record on corruption was terrible and should not be forgotten." \
        "The funeral will be held at Saint-Sulpice on Monday."
    do
        printf '\n  %s\n  -> ' "$phrase"
        curl -sf -X POST http://127.0.0.1:8000/sentiment \
            -H 'Content-Type: application/json' \
            -d "{\"text\": \"$phrase\"}" || echo "service indisponible"
    done
    echo
} > "$RELEVES/sentiment.txt" 2>&1

{
    echo "\$ curl -u elastic:<mot-de-passe> 'localhost:9200/publications-sentiment/_search?size=3'"
    curl -s -u "elastic:${ELASTIC_MDP}" \
        "http://localhost:9200/publications-sentiment/_search?size=3&pretty" || true
    echo
    echo "\$ repartition des sentiments"
    curl -s -u "elastic:${ELASTIC_MDP}" \
        "http://localhost:9200/publications-sentiment/_search?size=0&pretty" \
        -H 'Content-Type: application/json' -d '{
          "aggs": {"par_etiquette": {"terms": {"field": "sentiment.etiquette"}}}
        }' || true
} > "$RELEVES/index-sentiment.txt" 2>&1

{
    echo "\$ mongosh reseaux_sociaux"
    sudo docker exec mongodb-veille mongosh --quiet reseaux_sociaux --eval '
      print("publications  : " + db.publications.countDocuments({}));
      print("images GridFS : " + db.images.files.countDocuments({}));
      db.publications.find({}, {texte: 1, plateforme: 1, nombre_jaime: 1}).forEach(printjson);
    ' || echo "MongoDB indisponible"
} > "$RELEVES/mongodb.txt" 2>&1

{
    echo "\$ pytest -q"
    cd "$HOME/connecteur" && .venv/bin/pytest -q 2>&1 | tail -5
} > "$RELEVES/tests.txt" 2>&1

echo "==> Captures d'ecran de Kibana"
"$HOME/.venv-captures/bin/python" "$HOME/outils/captures_kibana.py" "$SORTIE"

echo "==> Bilan"
ls -1 "$SORTIE" | sed 's/^/    /'
ls -1 "$RELEVES" | sed 's/^/    /'
echo "OK: captures et relevés produits"
