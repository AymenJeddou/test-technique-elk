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

echo "==> Collecte de demonstration (source fichier, hors ligne)"
.venv/bin/collecter \
    --sujet "$SUJET" \
    --source fichier \
    --fichier donnees/exemple-chirac.json \
    --exporter-elk

echo "==> Contenu de MongoDB"
sudo docker exec mongodb-veille mongosh --quiet reseaux_sociaux --eval '
  print("publications : " + db.publications.countDocuments({}));
  print("images GridFS : " + db.images.files.countDocuments({}));
  db.publications.find({}, {texte: 1, plateforme: 1, nombre_jaime: 1}).forEach(printjson);
'

echo "OK: connecteur installe et collecte effectuee"
