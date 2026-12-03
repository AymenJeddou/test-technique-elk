#!/usr/bin/env bash
# Question 2 : vue de donnees et tableau de bord Kibana sur l'index enrichi.
set -euo pipefail

SECRETS="$HOME/.elk-identifiants"
KIBANA=http://localhost:5601

# shellcheck source=/dev/null
source "$SECRETS"

api() {
    curl -sf -u "elastic:${ELASTIC_MDP}" -H 'kbn-xsrf: true' \
        -H 'Content-Type: application/json' "$@"
}

echo "==> Modele d'index : le sentiment doit etre agregeable"
curl -sf -u "elastic:${ELASTIC_MDP}" -X PUT \
    "http://localhost:9200/_index_template/publications-sentiment" \
    -H 'Content-Type: application/json' -d '{
  "index_patterns": ["publications-sentiment*"],
  "template": {
    "mappings": {
      "properties": {
        "texte":        {"type": "text"},
        "type":         {"type": "keyword"},
        "plateforme":   {"type": "keyword"},
        "sujet":        {"type": "keyword"},
        "auteur":       {"type": "keyword"},
        "id_source":    {"type": "keyword"},
        "permalien":    {"type": "keyword", "index": false},
        "nombre_jaime": {"type": "integer"},
        "publie_le":    {"type": "date"},
        "sentiment": {
          "properties": {
            "etiquette": {"type": "keyword"},
            "score":     {"type": "float"},
            "positif":   {"type": "float"},
            "neutre":    {"type": "float"},
            "negatif":   {"type": "float"},
            "statut":    {"type": "keyword"}
          }
        }
      }
    }
  }
}' > /dev/null
echo "    modele publications-sentiment cree"

echo "==> Vue de donnees Kibana"
api -X POST "$KIBANA/api/data_views/data_view" -d '{
  "data_view": {
    "id": "publications-sentiment",
    "title": "publications-sentiment",
    "name": "Publications et sentiment",
    "timeFieldName": "@timestamp"
  },
  "override": true
}' > /dev/null
echo "    vue de donnees creee"

echo "OK: objets Kibana en place"
