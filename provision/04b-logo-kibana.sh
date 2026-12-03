#!/usr/bin/env bash
# Question 2 : remplacement du logo de Kibana par celui de Veille Sociale.
#
# Kibana 8.19 n'expose plus de fichiers SVG de marque a remplacer : l'icone
# affichee sur la page de connexion et dans l'en-tete est un composant EUI
# rendu en SVG en ligne, portant l'attribut `data-type="logoElastic"`. La
# fonction de marque blanche native est reservee aux licences payantes.
#
# On procede donc en deux temps, sans toucher aux bundles JavaScript minifies
# (qui changent a chaque version et seraient impossibles a maintenir) :
#   1. notre marque est deposee dans le repertoire des ressources statiques,
#      que Kibana sert sous /ui/ ;
#   2. une regle CSS ajoutee a la feuille servie sur toutes les pages masque
#      le trace d'origine et dessine la notre a la place.
#
# Les favicons, eux, sont de vrais fichiers : ils sont remplaces directement.
# Le script est idempotent et chaque fichier modifie est sauvegarde en
# .origine avant la premiere ecriture.
set -euo pipefail

MARQUE="${MARQUE:-$HOME/marque}"
ASSETS=/usr/share/kibana/node_modules/@kbn/core-apps-server-internal/assets
FEUILLE="$ASSETS/legacy_styles.css"
NOM_SERVI=marque-veille-sociale.svg
BALISE="/* --- Veille Sociale : logo personnalise --- */"

[[ -f "$MARQUE/marque.svg" ]] || { echo "ERREUR: $MARQUE/marque.svg introuvable"; exit 1; }
[[ -d "$ASSETS" ]] || { echo "ERREUR: repertoire de ressources Kibana introuvable: $ASSETS"; exit 1; }

echo "==> Depot de la marque dans les ressources servies"
sudo cp "$MARQUE/marque.svg" "$ASSETS/$NOM_SERVI"
sudo chmod 644 "$ASSETS/$NOM_SERVI"

echo "==> Remplacement des favicons SVG"
# Seules les variantes SVG sont remplacees : la VM ne dispose d'aucun
# rasteriseur, et les navigateurs actuels preferent le SVG quand il est
# propose. Les .png et .ico d'origine restent en place pour les clients
# anciens, ce qui est sans incidence sur la demonstration.
remplacees=0
for favicon in favicon.svg favicon.distribution.svg; do
    cible="$ASSETS/favicons/$favicon"
    [[ -f "$cible" ]] || continue
    sudo cp -n "$cible" "$cible.origine"
    sudo cp "$MARQUE/marque.svg" "$cible"
    remplacees=$((remplacees + 1))
    echo "    remplace : $favicon"
done
[[ "$remplacees" -gt 0 ]] || { echo "ERREUR: aucun favicon SVG trouve"; exit 1; }

echo "==> Surcharge CSS de l'icone de marque"
sudo cp -n "$FEUILLE" "$FEUILLE.origine"
# On repart systematiquement de la version d'origine : relancer le script ne
# empile pas les regles.
sudo cp "$FEUILLE.origine" "$FEUILLE"
sudo tee -a "$FEUILLE" > /dev/null <<CSS

$BALISE
/* L'icone EUI est un SVG en ligne : on masque son trace puis on dessine la
   marque en arriere-plan, ce qui preserve la taille et l'alignement calcules
   par Kibana sur chaque page (connexion, en-tete, ecran de chargement). */
svg[data-type="logoElastic"] > *,
svg[data-type="logoKibana"] > *,
svg[data-type="logoElasticStack"] > * {
  display: none !important;
}
svg[data-type="logoElastic"],
svg[data-type="logoKibana"],
svg[data-type="logoElasticStack"] {
  background-image: url("/ui/$NOM_SERVI") !important;
  background-repeat: no-repeat !important;
  background-position: center !important;
  background-size: contain !important;
}
CSS

echo "==> Redemarrage de Kibana"
sudo systemctl restart kibana

echo "==> Attente de la disponibilite"
for _ in $(seq 1 90); do
    etat=$(curl -s -o /dev/null -w '%{http_code}' http://localhost:5601/api/status || true)
    [[ "$etat" == "200" ]] && break
    sleep 5
done

echo "==> Verification"
curl -sf "http://localhost:5601/ui/$NOM_SERVI" > /dev/null \
    && echo "    marque servie sur /ui/$NOM_SERVI" \
    || { echo "ERREUR: la marque n'est pas servie"; exit 1; }
curl -sf http://localhost:5601/ui/legacy_styles.css | grep -q "logoElastic" \
    && echo "    surcharge CSS presente dans la feuille servie" \
    || { echo "ERREUR: la surcharge CSS n'est pas servie"; exit 1; }
curl -sf http://localhost:5601/ui/favicons/favicon.svg | grep -q "degradeMarque" \
    && echo "    favicon SVG remplace" \
    || { echo "ERREUR: le favicon n'a pas ete remplace"; exit 1; }

echo "OK: logo de Kibana remplace par Veille Sociale"
