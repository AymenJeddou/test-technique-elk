# Test technique ELK — Scraping

Réponse aux trois questions du test technique : installation d'ELK sur une VM
Linux, sécurisation et intégration d'une analyse de sentiment, connecteur
Facebook / Instagram vers MongoDB.

Le rapport détaillé est rédigé en LaTeX : source dans
[`rapport/rapport.tex`](rapport/rapport.tex), PDF compilé dans
`rapport/rapport.pdf` (produit par l'étape 11 de l'installation).

## Contenu

| Dossier | Rôle |
|---|---|
| `provision/` | Scripts d'installation et de configuration, du téléchargement à la collecte de démonstration |
| `services/sentiment/` | Service FastAPI de classification de sentiment en anglais (VADER) |
| `logstash/` | Pipeline d'ingestion appelant le service de sentiment |
| `marque/` | Logo *Veille Sociale* substitué à celui de Kibana |
| `connecteur/` | Connecteur Python Facebook / Instagram vers MongoDB, avec ses tests |
| `outils/` | Utilitaires d'automatisation de la VM |
| `rapport/` | Rapport LaTeX, ses captures d'écran et ses relevés |

## Installation complète

Sur une VM Ubuntu disposant de Docker, Java et Python 3 :

```bash
scp -r provision services logstash marque connecteur utilisateur@vm:~/
ssh utilisateur@vm 'bash ~/provision/00-tout-automatiser.sh'
```

L'orchestrateur est idempotent : une exécution interrompue reprend là où elle
s'était arrêtée, téléchargements compris.

## Services exposés après installation

| Service | Adresse | Authentification |
|---|---|---|
| Elasticsearch | `http://<vm>:9200` | `elastic` + mot de passe généré |
| Kibana | `http://<vm>:5601` | page de connexion |
| Logstash (entrée HTTP) | `http://<vm>:8080` | — (interface locale) |
| Service de sentiment | `http://127.0.0.1:8000` | — (interface locale) |
| MongoDB | `mongodb://127.0.0.1:27017` | — (interface locale) |

Les mots de passe générés sont écrits dans `~/.elk-identifiants` sur la VM,
en mode 600, et ne sont pas versionnés.

## Connecteur : utilisation

```bash
cd connecteur
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -q

# Démonstration hors ligne, avec export vers ELK
.venv/bin/collecter --sujet "le décès du président Jacques Chirac" \
    --source fichier --fichier donnees/exemple-chirac.json --exporter-elk
```

Pour une collecte réelle, renseigner un jeton Graph API :

```bash
export CONNECTEUR_JETON_META="EAAG..."
export CONNECTEUR_PAGE_FACEBOOK="123456789"
export CONNECTEUR_COMPTE_INSTAGRAM="178414..."
.venv/bin/collecter --sujet "le décès du président Jacques Chirac"
```
