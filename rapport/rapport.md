# Test technique ELK — Scraping

**Auteur :** Aymen Jeddou
**Date :** 3 décembre 2026
**Environnement :** Ubuntu 22.10 sous VirtualBox 7.0.6 (5 vCPU, 8 Gio de RAM, disque 105 Gio)

---

## Sommaire

1. [Contexte et méthode](#1-contexte-et-méthode)
2. [Question 1 — Installation d'ELK sur une VM Linux](#2-question-1--installation-delk-sur-une-vm-linux)
3. [Question 2 — Authentification, logo et analyse de sentiment](#3-question-2--authentification-logo-et-analyse-de-sentiment)
4. [Question 3 — Connecteur Facebook / Instagram vers MongoDB](#4-question-3--connecteur-facebook--instagram-vers-mongodb)
5. [Choix assumés et limites](#5-choix-assumés-et-limites)
6. [Annexe A — Arborescence du livrable](#annexe-a--arborescence-du-livrable)
7. [Annexe B — Reproduire l'installation](#annexe-b--reproduire-linstallation)

---

## 1. Contexte et méthode

Le test comporte trois volets : installer la stack ELK sur une machine Linux,
la sécuriser et y intégrer un service d'analyse de sentiment, puis écrire un
connecteur Python de collecte de publications sociales vers MongoDB.

L'ensemble a été traité de façon **reproductible** : chaque étape est un script
versionné dans `provision/`, et un orchestrateur (`00-tout-automatiser.sh`)
les enchaîne sans intervention manuelle. Relancer l'installation sur une VM
neuve ne demande qu'une commande. Ce parti pris coûte un peu plus cher à
l'écriture qu'une suite de commandes tapées à la main, mais il rend le résultat
vérifiable et rejouable, ce qui est le propre d'une installation d'exploitation.

### 1.1 État initial de la machine

La VM Ubuntu était déjà provisionnée avec Java, Docker, Python 3 et Git, mais
sans serveur SSH ni aucun composant Elastic.

![État initial de la VM Ubuntu](captures/00-etat-initial.png)

*Figure 1 — La VM au démarrage : bureau GNOME, aucun composant Elastic installé.*

### 1.2 Mise en place d'un accès automatisable

Pour piloter la machine depuis l'extérieur, un serveur SSH a été installé et
une clé publique dédiée déposée dans `~/.ssh/authorized_keys`.

![Installation de la clé SSH](captures/08-cle-ssh.png)

*Figure 2 — Dépôt de la clé publique dédiée à l'automatisation ; le message
`CLE_OK` confirme l'écriture des droits 600 sur `authorized_keys`.*

![Installation du serveur OpenSSH](captures/09-install-ssh.png)

*Figure 3 — Installation d'`openssh-server` et activation du service.*

À partir de ce point, toutes les opérations sont menées par SSH depuis des
scripts, et non en tapant des commandes dans la fenêtre VirtualBox.

---

## 2. Question 1 — Installation d'ELK sur une VM Linux

### 2.1 Choix de la méthode d'installation

Trois voies étaient possibles : dépôt APT Elastic, paquets `.deb` autonomes,
ou conteneurs Docker. Le **dépôt APT** a été tenté en premier, car c'est la
méthode recommandée par Elastic et celle qui gère les mises à jour.

Elle s'est révélée inutilisable depuis ce réseau : le débit sur le chemin
`/packages/8.x/apt/pool/` tombe à **0 o/s**, alors que le même fichier servi
par le CDN `/downloads/` tient 50 à 80 ko/s. Mesure comparative :

| Chemin | Débit observé |
|---|---|
| `artifacts.elastic.co/packages/8.x/apt/pool/...` (dépôt APT) | 0 o/s |
| `artifacts.elastic.co/downloads/...` (CDN) | ~50 000 o/s |

L'installation se fait donc à partir des paquets `.deb` téléchargés
directement, puis posés avec `dpkg -i`.

### 2.2 Contrainte réseau et stratégie de téléchargement

La liaison plafonne autour de **20 à 80 ko/s** et coupe régulièrement. Deux
constats ont guidé la stratégie, l'un et l'autre mesurés plutôt que supposés :

- **Le parallélisme dégrade le débit total.** Six connexions simultanées
  cumulent ~26 ko/s, contre ~66 ko/s pour une connexion unique : la liaison
  est saturée globalement, elle n'est pas bridée par connexion. Le
  téléchargement est donc **séquentiel**.
- **Les coupures sont fréquentes.** Chaque transfert est repris à l'octet près
  (`curl --continue-at -`) dans une boucle de relance, et validé en fin de
  course par l'empreinte SHA-512 publiée par Elastic — seule garantie qu'une
  reprise multiple n'a pas corrompu le fichier.

Ces deux décisions sont implémentées dans `provision/01-telecharger-elk.sh`.

> **Note de transparence.** Le volume total à récupérer est d'environ 1,7 Gio
> (Elasticsearch 678 Mio, Kibana 380 Mio, Logstash ~380 Mio, image MongoDB
> ~280 Mio). Au débit constaté, le téléchargement s'étale sur plusieurs heures.
> L'orchestrateur a été lancé en tâche de fond détachée pour couvrir ce délai
> sans supervision.

### 2.3 Versions installées

| Composant | Version |
|---|---|
| Elasticsearch | 8.19.26 |
| Kibana | 8.19.26 |
| Logstash | 8.19.26 |
| MongoDB | 7 (conteneur officiel) |

> *Section à compléter : captures de `systemctl status` et de la réponse
> `GET /` d'Elasticsearch une fois l'installation terminée.*

---

## 3. Question 2 — Authentification, logo et analyse de sentiment

### 3.1 Authentification de connexion à ELK

La sécurité X-Pack est **activée** : toute requête vers Elasticsearch exige un
identifiant et un mot de passe, et Kibana présente une page de connexion.

```yaml
# /etc/elasticsearch/elasticsearch.yml
xpack.security.enabled: true
xpack.security.enrollment.enabled: false
xpack.security.http.ssl.enabled: false
xpack.security.transport.ssl.enabled: false
```

Les mots de passe des comptes intégrés `elastic` et `kibana_system` sont
générés par `elasticsearch-reset-password` et stockés hors du dépôt, dans
`~/.elk-identifiants` en mode 600.

Le script de configuration **vérifie lui-même** que la protection est
effective : il échoue si une requête anonyme sur `http://localhost:9200/`
renvoie autre chose qu'un `401 Unauthorized`.

### 3.2 Remplacement du logo Kibana

La fonctionnalité *custom branding* native de Kibana 8.x relève d'un
abonnement payant. Sur une licence gratuite, la voie praticable est le
remplacement des fichiers SVG servis par Kibana, dans
`/usr/share/kibana/src/core/server/core_app/assets/`.

Le script `04-configurer-kibana.sh` sauvegarde chaque fichier d'origine en
`.origine` avant de le remplacer, de sorte que l'opération est réversible.

Le logo retenu, **Veille Sociale**, est un visuel original créé pour ce test
(`marque/logo.svg` et `marque/marque.svg`) : trois nœuds reliés en chevron,
évoquant la convergence de plusieurs sources de collecte vers un point unique.

### 3.3 Classification de sentiment en anglais

L'énoncé demande un **package existant, sans entraînement sur un corpus**. Le
moteur retenu est **VADER** (*Valence Aware Dictionary and sEntiment
Reasoner*), un analyseur à base de lexique conçu pour l'anglais.

Justification du choix face à un modèle de type transformeur
(`distilbert-sst-2`) :

| Critère | VADER | DistilBERT SST-2 |
|---|---|---|
| Entraînement requis | aucun | aucun (pré-entraîné) |
| Poids à télécharger | 0 | ~250 Mio |
| Latence par document | < 1 ms | 30 à 100 ms sur CPU |
| Empreinte mémoire | négligeable | ~500 Mio |

Le service est appelé **de façon synchrone par Logstash pour chaque document
ingéré** : la latence est donc le critère dimensionnant. Sur une VM de 8 Gio
qui héberge déjà Elasticsearch, Kibana et Logstash, VADER est le choix
raisonnable. Le découpage du service isole le moteur derrière une interface
HTTP : le remplacer par un transformeur ne toucherait pas au reste de la
chaîne.

Le service est exposé par FastAPI et géré par systemd, sous un compte sans
privilèges et avec `ProtectSystem=strict` :

```
POST /sentiment        {"text": "..."}  -> {"label", "score", "positive", "neutral", "negative"}
POST /sentiment/lot    {"texts": [...]} -> [ ... ]
GET  /sante                             -> sonde de disponibilité
```

Les seuils de passage du score continu (−1 à +1) vers une étiquette discrète
sont ceux recommandés par les auteurs de VADER : `positive` au-dessus de
+0,05, `negative` en dessous de −0,05, `neutral` entre les deux.

### 3.4 Intégration du service dans ELK

L'enrichissement a lieu **à l'ingestion**, dans Logstash, et non à la lecture :
le sentiment devient un champ ordinaire de l'index, donc agrégeable et
filtrable dans Kibana sans retraitement.

```
Connecteur Python ──HTTP──▶ Logstash :8080
                                │
                                ├── filtre http ──▶ Service de sentiment :8000
                                │                      (VADER)
                                ▼
                         Elasticsearch :9200
                       index publications-sentiment
                                │
                                ▼
                            Kibana :5601
```

Deux détails de robustesse figurent dans `logstash/publications-sentiment.conf` :

- **Si le service de sentiment est injoignable, le document est tout de même
  indexé**, avec `sentiment.statut = "indisponible"`. Une donnée sans sentiment
  vaut mieux qu'une donnée perdue.
- **`document_id` reprend l'identifiant stable de la plateforme**, ce qui rend
  la réindexation idempotente.

Le mot de passe Elasticsearch n'apparaît pas en clair dans le fichier de
pipeline : il est résolu à l'exécution depuis le *keystore* Logstash.

> *Section à compléter : captures de la page de connexion Kibana avec le
> nouveau logo, du service de sentiment répondant sur trois phrases, et du
> tableau de bord affichant la répartition des sentiments.*

---

## 4. Question 3 — Connecteur Facebook / Instagram vers MongoDB

### 4.1 Positionnement : API officielle plutôt que scraping HTML

L'énoncé parle de « scraping ». Le connecteur s'appuie néanmoins sur la
**Graph API officielle de Meta**, pour trois raisons :

1. Le scraping HTML de Facebook et Instagram est **interdit** par les
   conditions d'utilisation des deux plateformes.
2. Il est **techniquement bloqué** : mur de connexion, rendu JavaScript,
   limitation par empreinte, rotation des sélecteurs.
3. Un connecteur fondé sur des sélecteurs CSS casse à la première refonte de
   page, ce qui en fait un mauvais objet d'évaluation de la qualité du code.

L'architecture n'enferme pas ce choix : toute source implémente l'interface
`Collecteur`, et ajouter une source fondée sur une autre technique
d'acquisition ne toucherait ni au pipeline ni au stockage.

### 4.2 Architecture

```
connecteur/src/connecteur_social/
├── modeles.py          Publication, Commentaire, Image (Pydantic)
├── configuration.py    Réglages lus dans l'environnement ou .env
├── collecteurs/
│   ├── base.py         Interface Collecteur (contrat commun)
│   ├── graph.py        Client Graph API : pagination, relances, erreurs
│   ├── facebook.py     Publications d'une page + commentaires + images
│   ├── instagram.py    Recherche par hashtag sur compte Business
│   └── fichier.py      Jeu de données local (démo et tests hors ligne)
├── stockage/
│   └── mongo.py        DepotPublications (upsert) + DepotImages (GridFS)
├── pipeline.py         Orchestration sources → images → MongoDB
├── export_elk.py       Pont MongoDB → Logstash (lien avec la question 2)
└── cli.py              Point d'entrée en ligne de commande
```

Le découpage suit une règle simple : **le pipeline ne connaît que des
interfaces**. Il ignore si les publications viennent de la Graph API ou d'un
fichier, ce qui permet de valider la chaîne complète sans appeler le réseau.

### 4.3 Décisions de conception

**Idempotence.** Le document MongoDB est identifié par `plateforme:id`, clé
stable côté plateforme. Relancer une collecte sur le même sujet met à jour les
documents existants au lieu d'en créer des doublons. Un test le vérifie
explicitement.

**Stockage des images dans GridFS.** Les URL d'images servies par Meta sont
signées et expirent en quelques jours : ne conserver que l'URL reviendrait à
perdre l'image. Le binaire est donc copié dans GridFS, dédupliqué par
empreinte SHA-256, et le document ne garde qu'une référence.

**Dégradation plutôt qu'échec.** Si une image n'est pas récupérable, la
publication qui la porte est tout de même enregistrée. Perdre une illustration
ne doit pas faire perdre la donnée.

**Relances ciblées.** Le client Graph distingue les erreurs relançables
(limitation de débit 429, codes Meta 4/17/32/613, indisponibilités 5xx) des
erreurs définitives (jeton invalide, permission manquante), qui remontent
immédiatement au lieu d'être réessayées en vain.

**Commentaires indexés séparément.** À l'export vers ELK, publication et
commentaires deviennent des documents distincts : un commentaire porte son
propre sentiment, souvent opposé à celui de la publication qu'il commente.

### 4.4 Tests

La suite compte **20 tests** et s'exécute sans réseau ni base de données
réelle : les appels HTTP sont simulés avec `responses`, MongoDB avec
`mongomock`.

```
$ pytest -q
....................                                                     [100%]
20 passed in 1.02s
```

Couverture fonctionnelle : normalisation des champs, filtrage par sujet,
déduplication des images, pagination et arrêt à la limite, relance sur
limitation de débit, non-relance sur erreur définitive, idempotence de
l'écriture, traversée complète de la chaîne sur le jeu de données local.

### 4.5 Utilisation

```bash
# Collecte réelle (nécessite un jeton Graph API)
export CONNECTEUR_JETON_META="EAAG..."
export CONNECTEUR_PAGE_FACEBOOK="123456789"
collecter --sujet "le décès du président Jacques Chirac"

# Démonstration hors ligne, puis export vers ELK pour analyse de sentiment
collecter --sujet "le décès du président Jacques Chirac" \
          --source fichier --fichier donnees/exemple-chirac.json \
          --exporter-elk
```

---

## 5. Choix assumés et limites

| Sujet | Décision | Raison |
|---|---|---|
| TLS sur la couche HTTP d'Elasticsearch | **Désactivé** | L'exigence de l'énoncé est un login et un mot de passe, ce que `xpack.security.enabled` fournit. Activer TLS imposerait de distribuer une autorité auto-signée à Kibana, Logstash, curl et au navigateur de l'hôte, sans rien ajouter à la démonstration. En production, TLS serait activé et les certificats gérés par `elasticsearch-certutil`. |
| Logo Kibana | Remplacement des fichiers SVG | Le *custom branding* natif est une fonction payante. Chaque fichier d'origine est sauvegardé. |
| Moteur de sentiment | VADER | Appel synchrone par document : la latence prime. Interface HTTP stable permettant de changer de moteur sans toucher à la chaîne. |
| Collecte Facebook / Instagram | Graph API, pas de scraping HTML | Interdit par les CGU, bloqué techniquement, et fragile à maintenir. |
| **Collecte sur données réelles** | **Non effectuée** | Elle requiert un jeton d'accès Meta (application + page ou compte Business), qui n'était pas disponible. Le connecteur est complet et testé ; la démonstration de bout en bout utilise le jeu de données local `donnees/exemple-chirac.json`, au format exact de l'API. Fournir un jeton dans `CONNECTEUR_JETON_META` suffit à passer en collecte réelle sans modifier une ligne de code. |

---

## Annexe A — Arborescence du livrable

```
test-technique-elk/
├── provision/          Scripts d'installation et de configuration (00 à 09)
├── services/sentiment/ Service FastAPI de classification de sentiment
├── logstash/           Pipeline d'ingestion avec enrichissement
├── marque/             Logo Veille Sociale (SVG)
├── connecteur/         Connecteur Python et sa suite de tests
├── outils/             Utilitaires d'automatisation
└── rapport/            Ce rapport et ses captures d'écran
```

## Annexe B — Reproduire l'installation

Sur une VM Ubuntu neuve disposant de Docker, Java et Python 3 :

```bash
git clone <dépôt> && cd test-technique-elk
scp -r provision services logstash marque connecteur utilisateur@vm:~/
ssh utilisateur@vm 'bash ~/provision/00-tout-automatiser.sh'
```

L'orchestrateur est **idempotent** : chaque étape réussie laisse une marque
dans `~/provision/etapes-terminees/` et n'est pas rejouée. Une exécution
interrompue reprend là où elle s'était arrêtée, téléchargements compris.

| Étape | Script | Rôle |
|---|---|---|
| 01 | `01-telecharger-elk.sh` | Téléchargement reprenable des paquets |
| 02 | `02-installer-paquets.sh` | Pose des `.deb` et activation des services |
| 03 | `03-configurer-elasticsearch.sh` | Sécurité X-Pack, mots de passe, vérification du 401 |
| 04 | `04-configurer-kibana.sh` | Connexion à Elasticsearch, logo personnalisé |
| 05 | `05-service-sentiment.sh` | Service VADER sous systemd |
| 06 | `06-pipeline-logstash.sh` | Greffons, keystore, pipeline d'enrichissement |
| 07 | `07-kibana-objets.sh` | Modèle d'index et vue de données |
| 08 | `08-mongodb.sh` | Conteneur MongoDB et volume persistant |
| 09 | `09-connecteur.sh` | Installation, tests et collecte de démonstration |
