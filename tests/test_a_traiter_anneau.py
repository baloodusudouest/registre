"""Contrat 4 (socle 0.12.0) : GET /api/maison/a-traiter, les nombres « À traiter » lus par l'Anneau."""

import pytest

from app import main

INV = [{"nom": "Zéphyrine Quartz", "personne_id": "p-zephyrine"}]
CLE = {"Authorization": "Bearer cle-anneau-essai"}
IDS = {"annonces", "jetons", "evenements", "jetons-rattacher", "ha-a-corriger", "rattacher"}


@pytest.fixture(autouse=True)
def _cache_vide():
    """Le calcul est gardé 60 s dans le module : chaque essai repart d'un cache vide."""
    main.A_TRAITER.oublier()
    yield
    main.A_TRAITER.oublier()


def _lire(client, entetes=None):
    return client.get("/api/maison/a-traiter", headers=entetes or {})


def test_acces_cle_anneau_ou_session(client, monkeypatch):
    monkeypatch.setenv("ANNEAU_CLE", "cle-anneau-essai")
    monkeypatch.setenv("MAISON_JETON", "jeton-commun-essai")
    assert _lire(client).status_code == 401
    assert _lire(client, {"Authorization": "Bearer jeton-commun-essai"}).status_code == 401
    r = _lire(client, CLE)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert r.json()["contrat"] and r.json()["lien"] == "#/a-traiter"
    assert client.post("/api/maison/a-traiter", headers=CLE).status_code == 405


def test_ids_et_nombres_egaux_a_ceux_de_l_ecran(maitre, maison_essai, monkeypatch):
    monkeypatch.setenv("ANNEAU_CLE", "cle-anneau-essai")
    maison_essai["ha"].admin = False
    reg, ann = maison_essai["registre"], maison_essai["annonces"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-14", INV, "maitre")
    ann.tour()
    reg.annuler(s["id"], "maitre")
    ann.tour()
    ecran = {t["id"].replace("_", "-"): t["nombre"] for t in maitre.get("/api/a-traiter").json()["tuiles"]}
    r = _lire(maitre, CLE).json()
    lues = {t["id"]: t for t in r["tuiles"]}
    assert IDS <= set(lues) and "version" not in lues and "mots" not in lues     # tuiles hors badge écartées
    # le total de l'Anneau est celui de /health et de /ha/etat
    assert sum(t["nombre"] for t in lues.values()) == main._nombre_a_traiter()
    assert {i: lues[i]["nombre"] for i in lues} == {i: ecran[i] for i in lues}
    assert lues["jetons"]["nombre"] == 1 and lues["jetons"]["nom"] == "Jetons à supprimer"
    assert lues["jetons"]["lien"] == "#/a-traiter?tuile=jetons"
    assert lues["ha-a-corriger"]["lien"] == "#/a-traiter?tuile=ha-a-corriger"
    assert "Zéphyrine" not in str(r)                   # aucun nom de personne


def test_un_geste_change_le_nombre_a_la_lecture_suivante(maitre, maison_essai, monkeypatch):
    monkeypatch.setenv("ANNEAU_CLE", "cle-anneau-essai")
    maison_essai["ha"].admin = False
    reg, ann = maison_essai["registre"], maison_essai["annonces"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-14", INV, "maitre")
    ann.tour()
    reg.annuler(s["id"], "maitre")
    ann.tour()
    avant = {t["id"]: t["nombre"] for t in _lire(maitre, CLE).json()["tuiles"]}
    assert avant["jetons"] == 1
    jid = maitre.get("/api/a-traiter").json()["tuiles"][1]["elements"][0]["id"]
    assert maitre.post(f"/api/jetons/{jid}/supprime").json()["ok"]
    apres = {t["id"]: t["nombre"] for t in _lire(maitre, CLE).json()["tuiles"]}      # sans attendre les 60 s
    assert apres["jetons"] == 0


def test_chambres_a_regler_publiee(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app import main
    from tests.conftest import _assembler
    monkeypatch.setenv("ANNEAU_CLE", "cle-anneau-essai")
    _assembler(tmp_path)                                    # pas de chambres.json
    with TestClient(main.app) as c:
        lues = {t["id"]: t for t in _lire(c, CLE).json()["tuiles"]}
        assert lues["chambres"]["nombre"] == 1 and lues["chambres"]["nom"] == "Chambres à régler"
