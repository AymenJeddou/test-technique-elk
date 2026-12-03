"""Service de classification de sentiment (anglais) expose en HTTP.

Question 2 : on reutilise un modele existant, sans aucun entrainement sur un
corpus. Le moteur retenu est VADER (NLTK / vaderSentiment), un analyseur a base
de lexique concu pour l'anglais : pas de poids a telecharger, latence de l'ordre
de la milliseconde, ce qui convient a un appel synchrone depuis Logstash pour
chaque document ingere.
"""
from typing import List, Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

# Seuils recommandes par les auteurs de VADER pour passer du score compose
# continu (-1..1) a une etiquette discrete.
SEUIL_POSITIF = 0.05
SEUIL_NEGATIF = -0.05

Etiquette = Literal["positive", "neutral", "negative"]

app = FastAPI(
    title="Service de sentiment",
    description="Classification de sentiment en anglais basee sur VADER.",
    version="1.0.0",
)
_analyseur = SentimentIntensityAnalyzer()


class DemandeAnalyse(BaseModel):
    texte: str = Field(..., alias="text", description="Texte en anglais a analyser")

    model_config = {"populate_by_name": True}


class DemandeLot(BaseModel):
    textes: List[str] = Field(..., alias="texts")

    model_config = {"populate_by_name": True}


class Resultat(BaseModel):
    label: Etiquette
    score: float = Field(..., description="Score compose VADER, entre -1 et 1")
    positive: float
    neutral: float
    negative: float


def etiqueter(score_compose: float) -> Etiquette:
    if score_compose >= SEUIL_POSITIF:
        return "positive"
    if score_compose <= SEUIL_NEGATIF:
        return "negative"
    return "neutral"


def analyser(texte: str) -> Resultat:
    scores = _analyseur.polarity_scores(texte or "")
    return Resultat(
        label=etiqueter(scores["compound"]),
        score=scores["compound"],
        positive=scores["pos"],
        neutral=scores["neu"],
        negative=scores["neg"],
    )


@app.get("/sante")
def sante() -> dict:
    """Sonde de disponibilite utilisee par systemd et par Logstash."""
    return {"statut": "ok", "moteur": "vader"}


@app.post("/sentiment", response_model=Resultat)
def sentiment(demande: DemandeAnalyse) -> Resultat:
    return analyser(demande.texte)


@app.post("/sentiment/lot", response_model=List[Resultat])
def sentiment_lot(demande: DemandeLot) -> List[Resultat]:
    return [analyser(texte) for texte in demande.textes]
