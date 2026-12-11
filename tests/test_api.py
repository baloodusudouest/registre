"""API : connexion maître / hôte (critère 10), adresses de HA (critère 2), /health (critère 12)."""
from fastapi.testclient import TestClient

from app import main
from tests.conftest import CODE, JETON_HA, MDP

INV = [{"nom": "Alice Martin", "personne_id": "p-alice"}]
HA = {"Authorization": f"Bearer {JETON_HA}"}


def test_tout_est_ferme_sans_session(client):
    for chemin in ("/api/sejours", "/api/chambres", "/api/a-traiter", "/api/journal", "/api/maison/services"):
        assert client.get(chemin).status_code == 401, chemin
    assert client.post("/api/sejours", json={}).status_code == 401
    s = client.get("/api/session").json()
    assert s["connecte"] is False and s["role"] is None


def test_maitre_cree_et_suit_un_sejour(maitre):
    r = maitre.post("/api/sejours", json={"chambre": "bleue", "arrivee": "2027-03-12", "depart": "2027-03-14",
                                          "invites": INV})
    assert r.status_code == 200, r.text
    f = r.json()
    assert f["historique"][0]["auteur_nom"] == "Maître d'essai"
    assert {e["abonne"] for e in f["envois"]} == {"calendrier", "jetons", "gazette", "sillage", "carnet"}
    sid = f["id"]
    assert maitre.post(f"/api/sejours/{sid}/dates", json={"depart": "2027-03-13", "version": 1}).json()["version"] == 2
    assert maitre.post(f"/api/sejours/{sid}/dates", json={"depart": "2027-03-12", "version": 1}).status_code == 409
    liste = maitre.get("/api/sejours").json()
    assert [s["id"] for s in liste["sejours"]] == [sid] and liste["aujourdhui"] == "2027-03-10"
    assert maitre.post(f"/api/sejours/{sid}/annuler").json()["etat"] == "annule"
    assert maitre.get("/api/sejours").json()["sejours"] == []
    assert maitre.get("/api/sejours/inconnu").status_code == 404
    assert maitre.post("/api/sejours", json={"chambre": "bleue", "arrivee": "x", "depart": "y",
                                             "invites": INV}).status_code == 400


def test_hote_fait_les_gestes_mais_pas_les_reglages(client):
    r = client.post("/api/connexion", json={"mot_de_passe": CODE})
    assert r.status_code == 200 and r.json()["role"] == "hote"
    s = client.get("/api/session").json()
    assert s["role"] == "hote" and s["nom"] == "Hôte d'essai"
    f = client.post("/api/sejours", json={"chambre": "verte", "arrivee": "2027-03-12", "depart": "2027-03-14",
                                          "invites": INV}).json()
    assert f["historique"][0]["auteur"] == "hote" and f["historique"][0]["auteur_nom"] == "Hôte d'essai"
    assert client.post(f"/api/sejours/{f['id']}/annuler").status_code == 200
    for methode, chemin in (("put", "/api/reglages"), ("get", "/api/journal"), ("post", "/api/terminer-tous"),
                            ("post", "/api/chambres/recharger")):
        assert getattr(client, methode)(chemin, **({"json": {}} if methode != "get" else {})).status_code == 403
    assert client.get("/api/reglages").status_code == 200
    assert client.get("/api/maison/services").status_code == 200


def test_hote_bloque_apres_cinq_codes_faux(client):
    for _ in range(4):
        assert client.post("/api/connexion", json={"mot_de_passe": "faux-faux-faux"}).status_code == 401
    assert client.post("/api/connexion", json={"mot_de_passe": "faux-faux-faux"}).status_code == 429
    r = client.post("/api/connexion", json={"mot_de_passe": CODE})
    assert r.status_code == 429
    # le maître, lui, entre toujours
    assert client.post("/api/connexion", json={"mot_de_passe": MDP}).status_code == 200


def test_cookie_hote_ne_vaut_pas_maitre(client):
    client.post("/api/connexion", json={"mot_de_passe": CODE})
    jeton = client.cookies.get("registre_hote")
    morceaux = jeton.split(".")
    client.cookies.set("registre_hote", ".".join(["maitre", *morceaux[1:]]))
    assert client.get("/api/session").json()["role"] is None


def test_deconnexion_hote(client):
    client.post("/api/connexion", json={"mot_de_passe": CODE})
    vieux = client.cookies.get("registre_hote")
    client.post("/api/deconnexion")
    client.cookies.set("registre_hote", vieux)
    assert client.get("/api/session").json()["connecte"] is False


def test_adresses_ha(client, maison_essai):
    assert client.get("/ha/etat").status_code == 401
    assert client.get("/ha/etat", headers={"Authorization": "Bearer faux"}).status_code == 401
    r = client.post("/ha/sejours", headers=HA, json={"chambre": "bleue", "arrivee": "2027-03-10",
                                                      "depart": "2027-03-11", "invites": INV})
    assert r.status_code == 200 and r.json()["etat"] == "en_cours"
    sid = r.json()["id"]
    assert client.post(f"/ha/sejours/{sid}/arrivee", headers=HA).json()["version"] == 2
    e = client.get("/ha/etat", headers=HA).json()
    assert e["chambres"]["bleue"]["etat"] == "occupee" and e["maison_hote"] is True
    assert e["chambres"]["bleue"]["sejour"]["id"] == sid
    assert client.patch(f"/ha/sejours/{sid}", headers=HA, json={"depart": "2027-03-12"}).json()["version"] == 3
    assert client.post(f"/ha/sejours/{sid}/inconnu", headers=HA).status_code == 404
    assert client.post(f"/ha/sejours/{sid}/terminer", headers=HA).json()["etat"] == "termine"
    hist = maison_essai["registre"].sejour(sid, complet=True)["historique"]
    assert {h["auteur"] for h in hist} == {"carte_ha"}
    # l'adresse de HA ne donne pas le reste de l'API
    assert client.get("/api/sejours", headers=HA).status_code == 401


def test_porte_ha_fermee_sans_jeton(tmp_path, monkeypatch):
    import json
    from tests.conftest import CHAMBRES, _assembler
    (tmp_path / "chambres.json").write_text(json.dumps(CHAMBRES))
    _assembler(tmp_path)
    main.ETAT["cfg"] = main.ETAT["cfg"].__class__(**{**main.ETAT["cfg"].__dict__, "jeton_ha": ""})
    with TestClient(main.app) as c:
        assert c.get("/ha/etat", headers={"Authorization": "Bearer "}).status_code == 404


def test_health_sans_nombres_sans_session(client, maison_essai, monkeypatch):
    maison_essai["registre"].creer("bleue", "2027-03-12", "2027-03-14", INV, "maitre")
    h = client.get("/health").json()
    assert h["ok"] and h["version"] and "nombres" not in h
    monkeypatch.setenv("ANNEAU_CLE", "cle-anneau-essai")
    h = client.get("/health", headers={"Authorization": "Bearer cle-anneau-essai"}).json()
    assert h["nombres"]["sejours_a_venir"] == 1
    assert "nombres" not in client.get("/health", headers={"Authorization": "Bearer faux"}).json()
    client.post("/api/connexion", json={"mot_de_passe": MDP})
    assert client.get("/health").json()["nombres"]["sejours_a_venir"] == 1


def test_a_traiter_et_jetons(maitre, maison_essai):
    reg, ann = maison_essai["registre"], maison_essai["annonces"]
    maison_essai["ha"].admin = False          # pas de REGISTRE_HA_TOKEN_ADMIN : suppression à la main
    s = reg.creer("bleue", "2027-03-12", "2027-03-14", INV, "maitre")
    ann.tour()
    reg.annuler(s["id"], "maitre")
    ann.tour()
    tuiles = {t["id"]: t for t in maitre.get("/api/a-traiter").json()["tuiles"]}
    assert tuiles["jetons"]["nombre"] == 1 and tuiles["annonces"]["nombre"] == 0
    jid = tuiles["jetons"]["elements"][0]["id"]
    assert maitre.post(f"/api/jetons/{jid}/supprime").json()["ok"]
    assert maitre.post(f"/api/jetons/{jid}/supprime").status_code == 404
    assert {t["id"]: t for t in maitre.get("/api/a-traiter").json()["tuiles"]}["jetons"]["nombre"] == 0


def test_chambres_absentes(tmp_path):
    from tests.conftest import _assembler
    _assembler(tmp_path)
    with TestClient(main.app) as c:
        c.post("/api/connexion", json={"mot_de_passe": MDP})
        t = c.get("/api/a-traiter").json()["tuiles"]
        assert t[0]["id"] == "chambres" and "absent" in t[0]["elements"][0]["message"]


def test_api_inconnue_et_interface(maitre):
    assert maitre.get("/api/nexiste-pas").status_code == 404
    assert maitre.get("/ha/nexiste-pas").status_code in (404, 405)
