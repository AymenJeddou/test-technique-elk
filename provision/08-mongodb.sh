#!/usr/bin/env bash
# Question 3 : base MongoDB de destination du connecteur.
#
# Ubuntu 22.10 ne fournit plus de paquet mongodb-server et MongoDB n'edite pas
# de depot pour cette version : le conteneur officiel est la voie la plus
# simple et la plus reproductible. Les donnees vivent dans un volume nomme,
# donc survivent au conteneur.
set -euo pipefail

IMAGE="${IMAGE:-mongo:7}"
CONTENEUR=mongodb-veille

echo "==> Acces Docker sans sudo pour l'utilisateur courant"
sudo usermod -aG docker "$USER" || true

echo "==> Recuperation de l'image $IMAGE"
sudo docker pull "$IMAGE"

echo "==> Demarrage du conteneur"
sudo docker rm -f "$CONTENEUR" 2>/dev/null || true
sudo docker volume create donnees-mongo > /dev/null
sudo docker run -d \
    --name "$CONTENEUR" \
    --restart unless-stopped \
    -p 127.0.0.1:27017:27017 \
    -v donnees-mongo:/data/db \
    "$IMAGE"

echo "==> Attente de la disponibilite"
for _ in $(seq 1 60); do
    sudo docker exec "$CONTENEUR" mongosh --quiet --eval 'db.adminCommand("ping")' \
        > /dev/null 2>&1 && break
    sleep 3
done

sudo docker exec "$CONTENEUR" mongosh --quiet --eval 'db.version()'
echo "OK: MongoDB accessible sur mongodb://localhost:27017"
