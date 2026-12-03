#!/usr/bin/env bash
# Raccourci SSH vers la VM Ubuntu (cle dediee, known_hosts isole).
BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec ssh -i "$BASE/.secrets/id_vm" \
    -o StrictHostKeyChecking=no \
    -o UserKnownHostsFile="$BASE/.secrets/known_hosts" \
    aymenjeddou@192.168.1.184 "$@"
