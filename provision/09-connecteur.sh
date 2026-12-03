#!/usr/bin/env bash
# Question 3 : installation du connecteur et execution d'une collecte de
# demonstration, suivie de l'export vers ELK (question 2).
set -euo pipefail

RACINE="${RACINE:-$HOME/connecteur}"
SUJET="${SUJET:-le deces du president Jacques Chirac}"

echo "==> Environnement Python du connecteur"
sudo apt-get install -y python3-venv > /dev/null
cd "$RACINE"
python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -e ".[dev]"

echo "==> Tests unitaires"
.venv/bin/pytest -q

echo "==> Service d'images local pour la demonstration"
# Les images du jeu de donnees pointaient a l'origine vers Wikimedia, qui
# refuse ces requetes (HTTP 403 puis 400 quel que soit l'en-tete annonce).
# Les servir depuis la VM rend la demonstration deterministe et entierement
# hors ligne, tout en exercant reellement le telechargement et l'ecriture
# dans GridFS.
python3 -m http.server 8081 --bind 127.0.0.1 --directory "$RACINE/donnees/images" \
    > /tmp/images-demo.log 2>&1 &
PID_IMAGES=$!
trap 'kill "$PID_IMAGES" 2>/dev/null || true' EXIT

for _ in $(seq 1 20); do
    curl -sf -o /dev/null http://127.0.0.1:8081/chirac.png && break
    sleep 1
done

echo "==> Collecte de demonstration (source fichier, hors ligne)"
.venv/bin/collecter \
    --sujet "$SUJET" \
    --source fichier \
    --fichier donnees/exemple-chirac.json \
    --exporter-elk

echo "==> Contenu de MongoDB"
sudo docker exec mongodb-veille mongo --quiet reseaux_sociaux --eval '
  print("publications : " + db.publications.countDocuments({}));
  print("images GridFS : " + db.images.files.countDocuments({}));
  db.images.files.find({}, {length: 1, contentType: 1}).forEach(printjson);
  db.publications.find({}, {texte: 1, plateforme: 1, nombre_jaime: 1}).forEach(printjson);
'

echo "OK: connecteur installe et collecte effectuee"
