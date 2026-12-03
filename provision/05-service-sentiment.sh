#!/usr/bin/env bash
# Question 2 : deploiement du service de classification de sentiment.
#
# Le service est expose en HTTP et gere par systemd, afin que Logstash puisse
# l'appeler a chaque document ingere et qu'il redemarre avec la VM.
set -euo pipefail

RACINE=/opt/service-sentiment
SOURCE="${SOURCE:-$HOME/services/sentiment}"

echo "==> Environnement Python dedie"
sudo apt-get install -y python3-venv > /dev/null
sudo mkdir -p "$RACINE"
sudo cp "$SOURCE/app.py" "$SOURCE/requirements.txt" "$RACINE/"
sudo python3 -m venv "$RACINE/.venv"
sudo "$RACINE/.venv/bin/pip" install --quiet --upgrade pip
sudo "$RACINE/.venv/bin/pip" install --quiet -r "$RACINE/requirements.txt"

echo "==> Compte de service sans privileges"
id sentiment &>/dev/null || sudo useradd --system --no-create-home --shell /usr/sbin/nologin sentiment
sudo chown -R sentiment:sentiment "$RACINE"

echo "==> Unite systemd"
sudo tee /etc/systemd/system/service-sentiment.service > /dev/null <<'UNIT'
[Unit]
Description=Service de classification de sentiment (anglais)
After=network.target

[Service]
Type=simple
User=sentiment
WorkingDirectory=/opt/service-sentiment
ExecStart=/opt/service-sentiment/.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8000
Restart=on-failure
RestartSec=5

# Le service n'a besoin d'aucun acces en ecriture au systeme de fichiers.
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
UNIT

sudo systemctl daemon-reload
sudo systemctl enable --now service-sentiment

echo "==> Attente du demarrage"
for _ in $(seq 1 30); do
    curl -sf http://127.0.0.1:8000/sante > /dev/null && break
    sleep 2
done

echo "==> Verification sur trois phrases"
for phrase in \
    "A great statesman, he will be deeply missed." \
    "His record on corruption was terrible." \
    "The funeral will be held on Monday."
do
    printf '    %-55s -> ' "$phrase"
    curl -sf -X POST http://127.0.0.1:8000/sentiment \
        -H 'Content-Type: application/json' \
        -d "{\"text\": \"$phrase\"}"
    echo
done

echo "OK: service de sentiment actif sur http://127.0.0.1:8000"
