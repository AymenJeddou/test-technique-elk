#!/usr/bin/env bash
# Question 2 : pipeline Logstash appelant le service de sentiment et indexant
# le resultat dans Elasticsearch.
set -euo pipefail

SECRETS="$HOME/.elk-identifiants"
SOURCE="${SOURCE:-$HOME/logstash/publications-sentiment.conf}"
DEFAUTS=/etc/default/logstash
DEBUT_BLOC="# --- debut bloc test technique ---"
FIN_BLOC="# --- fin bloc test technique ---"

# shellcheck source=/dev/null
source "$SECRETS"

echo "==> Greffons requis"
# La resolution des dependances par Bundler depasse le plafond de 1 Gio que
# logstash-plugin s'impose par defaut (OutOfMemoryError observe). On releve le
# tas pour la duree de l'installation seulement.
greffon_present() {
    sudo /usr/share/logstash/bin/logstash-plugin list 2>/dev/null | grep -q "^$1\$"
}

for greffon in logstash-filter-http logstash-input-http; do
    if greffon_present "$greffon"; then
        echo "    $greffon deja installe"
        continue
    fi
    echo "    installation de $greffon"
    sudo LS_JAVA_OPTS="-Xmx2g" /usr/share/logstash/bin/logstash-plugin install "$greffon"
done

# Les vidages de tas laisses par un echec precedent pesent plus d'un Gio.
sudo find / -maxdepth 3 -name 'java_pid*.hprof' -delete 2>/dev/null || true

echo "==> Variables d'environnement du service"
# Deux besoins sont couverts par le meme fichier, lu par l'unite systemd :
#
#   - le mot de passe Elasticsearch. Logstash resout ${ELASTIC_MDP} dans les
#     fichiers de pipeline depuis l'environnement aussi bien que depuis son
#     keystore ; le keystore refuse les mots de passe vides et imposerait de
#     fournir LOGSTASH_KEYSTORE_PASS a chaque demarrage, pour un gain nul ici.
#     Le mot de passe n'apparait donc pas en clair dans le pipeline, et ce
#     fichier est lisible par le seul root.
#   - le dimensionnement de la JVM. Logstash ne lit pas de repertoire
#     jvm.options.d (contrairement a Elasticsearch) : LS_JAVA_OPTS est la voie
#     prevue pour surcharger le tas sans modifier le fichier du paquet.
sudo touch "$DEFAUTS"
sudo cp -n "$DEFAUTS" "$DEFAUTS.origine"
# On repart de la version d'origine : relancer le script n'empile pas les blocs.
sudo cp "$DEFAUTS.origine" "$DEFAUTS"
sudo tee -a "$DEFAUTS" > /dev/null <<EOF
$DEBUT_BLOC
LS_JAVA_OPTS="-Xms512m -Xmx512m"
ELASTIC_MDP=$(printf '%q' "$ELASTIC_MDP")
$FIN_BLOC
EOF
sudo chmod 600 "$DEFAUTS"
sudo chown root:root "$DEFAUTS"

echo "==> Installation du pipeline"
sudo cp "$SOURCE" /etc/logstash/conf.d/publications-sentiment.conf
sudo chown root:root /etc/logstash/conf.d/publications-sentiment.conf
# Le fichier d'exemple livre par le paquet n'est pas un pipeline valide a
# charger : il resterait inerte mais pollue la validation.
sudo rm -f /etc/logstash/conf.d/logstash-sample.conf

echo "==> Validation de la syntaxe du pipeline"
# La validation est lancee sous le compte `logstash`, et non sous root : au
# premier appel, Logstash cree /var/lib/logstash/queue et dead_letter_queue.
# Lances en root, ces repertoires appartiennent a root et le service, qui
# tourne sous `logstash`, refuse ensuite de demarrer avec
# « Path "/var/lib/logstash/queue" must be a writable directory ».
sudo -u logstash env \
    ELASTIC_MDP="$ELASTIC_MDP" \
    LS_JAVA_OPTS="-Xms512m -Xmx512m" \
    /usr/share/logstash/bin/logstash --path.settings /etc/logstash -t

echo "==> Reprise des droits sur les repertoires de travail"
# Filet de securite : l'installation des greffons et toute commande passee en
# root ont pu laisser des fichiers inaccessibles au service.
sudo chown -R logstash:logstash /var/lib/logstash /var/log/logstash

echo "==> Demarrage du service"
sudo systemctl restart logstash

echo "==> Attente de l'ouverture de l'entree HTTP (port 8080)"
ouvert=0
for _ in $(seq 1 60); do
    if ss -tln | grep -q ':8080 '; then ouvert=1; break; fi
    sleep 5
done

[[ "$ouvert" == "1" ]] || {
    echo "ERREUR: le port 8080 ne s'est pas ouvert ; dernieres lignes du journal :"
    sudo tail -30 /var/log/logstash/logstash-plain.log 2>/dev/null
    exit 1
}

echo "==> Verification de bout en bout"
curl -sf -X POST http://localhost:8080 \
    -H 'Content-Type: application/json' \
    -d '[{"id_source":"verification:1","type":"publication","plateforme":"facebook","sujet":"verification","texte":"This is a wonderful and deeply moving tribute."}]' \
    && echo "    document de verification accepte par Logstash"

echo "OK: pipeline Logstash actif, entree HTTP sur le port 8080"
