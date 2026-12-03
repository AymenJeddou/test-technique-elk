#!/usr/bin/env bash
# Compilation du rapport LaTeX en PDF.
#
# Installation volontairement minimale : les quatre paquets texlive demandes
# suffisent a ce document (babel francais, graphicx, listings, booktabs,
# longtable, hyperref, fancyhdr). La distribution complete pesant plusieurs
# giga-octets, elle serait hors de portee de cette liaison.
set -euo pipefail

RAPPORT="${RAPPORT:-$HOME/rapport}"

echo "==> Installation de LaTeX (jeu minimal)"
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    texlive-latex-base \
    texlive-latex-recommended \
    texlive-fonts-recommended \
    texlive-lang-french \
    lmodern

echo "==> Normalisation des fins de ligne"
# Un .tex edite sous Windows porte des CRLF que pdflatex signale en ^^M et qui
# cassent la lecture des arguments d'une commande en fin de ligne.
sed -i 's/$//' "$RAPPORT/rapport.tex"

echo "==> Compilation (deux passes pour la table des matieres et les renvois)"
cd "$RAPPORT"
for passe in 1 2; do
    echo "    passe $passe"
    pdflatex -interaction=nonstopmode -halt-on-error rapport.tex > "compilation-$passe.log" 2>&1 || {
        echo "ERREUR de compilation, 40 dernieres lignes :"
        tail -40 "compilation-$passe.log"
        exit 1
    }
done

echo "==> Resultat"
ls -la "$RAPPORT/rapport.pdf"
pdfinfo "$RAPPORT/rapport.pdf" 2>/dev/null | grep -E "^(Pages|Page size)" || true

echo "OK: rapport compile dans $RAPPORT/rapport.pdf"
