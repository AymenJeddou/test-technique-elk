"""Tests du client Graph : pagination, relances, erreurs."""
from __future__ import annotations

import pytest
import responses

from connecteur_social.collecteurs.graph import ClientGraph, ErreurGraph

RACINE = "https://graph.facebook.com/v21.0"


@pytest.fixture(autouse=True)
def sans_attente(monkeypatch: pytest.MonkeyPatch) -> None:
    """Neutralise les pauses entre relances pour garder les tests rapides."""
    monkeypatch.setattr("connecteur_social.collecteurs.graph.time.sleep", lambda _: None)


def test_un_jeton_vide_est_refuse_immediatement() -> None:
    with pytest.raises(ValueError, match="jeton"):
        ClientGraph(jeton="")


@responses.activate
def test_le_jeton_est_joint_a_chaque_appel() -> None:
    responses.add(responses.GET, f"{RACINE}/moi", json={"id": "1"})

    ClientGraph(jeton="secret").obtenir("moi")

    assert "access_token=secret" in responses.calls[0].request.url


@responses.activate
def test_la_pagination_suit_le_curseur_suivant() -> None:
    responses.add(
        responses.GET,
        f"{RACINE}/page/posts",
        json={"data": [{"id": "1"}, {"id": "2"}], "paging": {"cursors": {"after": "C2"}}},
    )
    responses.add(responses.GET, f"{RACINE}/page/posts", json={"data": [{"id": "3"}]})

    elements = list(ClientGraph(jeton="x").parcourir("page/posts", limite=10))

    assert [element["id"] for element in elements] == ["1", "2", "3"]


@responses.activate
def test_la_pagination_s_arrete_a_la_limite_demandee() -> None:
    responses.add(
        responses.GET,
        f"{RACINE}/page/posts",
        json={
            "data": [{"id": str(n)} for n in range(10)],
            "paging": {"cursors": {"after": "C2"}},
        },
    )

    elements = list(ClientGraph(jeton="x").parcourir("page/posts", limite=3))

    assert len(elements) == 3


@responses.activate
def test_une_limitation_de_debit_declenche_une_relance() -> None:
    responses.add(responses.GET, f"{RACINE}/moi", status=429, json={})
    responses.add(responses.GET, f"{RACINE}/moi", json={"id": "1"})

    assert ClientGraph(jeton="x").obtenir("moi") == {"id": "1"}
    assert len(responses.calls) == 2


@responses.activate
def test_une_erreur_definitive_n_est_pas_relancee() -> None:
    responses.add(
        responses.GET,
        f"{RACINE}/moi",
        status=400,
        json={"error": {"code": 190, "message": "Jeton invalide"}},
    )

    with pytest.raises(ErreurGraph, match="Jeton invalide"):
        ClientGraph(jeton="x").obtenir("moi")

    assert len(responses.calls) == 1


@responses.activate
def test_l_echec_persistant_finit_par_remonter() -> None:
    for _ in range(3):
        responses.add(responses.GET, f"{RACINE}/moi", status=503, json={})

    with pytest.raises(ErreurGraph):
        ClientGraph(jeton="x", tentatives=3).obtenir("moi")

    assert len(responses.calls) == 3
