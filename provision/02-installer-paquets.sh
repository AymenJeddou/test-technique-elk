#!/usr/bin/env bash
# Installation des paquets ELK telecharges par 01-telecharger-elk.sh.
set -euo pipefail

PAQUETS="${PAQUETS:-$HOME/paquets-elk}"

echo "==> Verification de la presence des trois paquets"
for composant in elasticsearch kibana logstash; do
    fichier=$(ls "$PAQUETS"/${composant}-*.deb 2>/dev/null | head -1 || true)
    [[ -n "$fichier" && -f "$fichier.ok" ]] || {
        echo "ERREUR: $composant absent ou incomplet dans $PAQUETS"
        exit 1
    }
done

echo "==> Installation"
sudo DEBIAN_FRONTEND=noninteractive dpkg -i \
    "$PAQUETS"/elasticsearch-*.deb \
    "$PAQUETS"/kibana-*.deb \
    "$PAQUETS"/logstash-*.deb
sudo apt-get install -f -y

echo "==> Activation des services au demarrage"
sudo systemctl daemon-reload
sudo systemctl enable elasticsearch kibana logstash

dpkg -l elasticsearch kibana logstash | grep ^ii
echo "OK: paquets ELK installes"
