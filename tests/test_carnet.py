"""Tranche carnet (carnet ≥ 3.10) : personnes proposées, alimentation lue et écrite, ce que voit Home Assistant
(critère 11 ; avenant du 09/12/2026, point 2 : jamais les plaisirs ni la note d'hôte dans HA)."""
from tests.conftest import JETON_HA

ALICE = [{"nom": "Alice Martin", "personne_id": "p-alice"}]
LIBRE = [{"nom": "Zoé Sansfiche", "personne_id": ""}]
H = {"Authorization": f"Bearer {JETON_HA}"}


def test_personnes_proposees(maitre, maison_essai):
    r = maitre.get("/api/personnes").json()
    assert r["erreur"] == "" and {p["personne_id"] for p in r["personnes"]} == {"p-alice", "p-bruno"}
    maison_essai["carnet"].panne = True
    r = maitre.get("/api/personnes").json()
    assert r["personnes"] == [] and "injoignable" in r["erreur"]          # nom libre toujours permis


def test_aliments_de_la_fiche(maitre, maison_essai):
    s = maison_essai["registre"].creer("bleue", "2027-03-12", "2027-03-16", ALICE + LIBRE, "maitre")
    r = maitre.get(f"/api/sejours/{s['id']}/aliments").json()["invites"]
    assert r[0]["etat"] == "lu" and r[0]["aliments"]["allergies"] == ["arachide"]
    assert r[0]["aliments"]["plaisirs"] == ["chips au vinaigre"] and r[0]["aliments"]["note"] == "café serré"
    assert r[1]["etat"] == "sans_fiche" and r[1]["aliments"] is None


def test_modifier_aliments_ecrit_chez_carnet(maitre, maison_essai):
    fc = maison_essai["carnet"]
    r = maitre.post("/api/personnes/p-alice/aliments", json={"ajouts": {"allergies": ["kiwi"], "plaisirs": ["nougat"]}})
    assert r.status_code == 200 and r.json()["aliments"]["allergies"] == ["arachide", "kiwi"]
    assert fc.alim["p-alice"]["plaisirs"] == ["chips au vinaigre", "nougat"]
    # retirer une allergie : confirmation exigée par carnet, refus affiché tout de suite
    r = maitre.post("/api/personnes/p-alice/aliments", json={"retraits": {"allergies": ["kiwi"]}})
    assert r.status_code == 400 and "confirmation" in r.json()["detail"]
    r = maitre.post("/api/personnes/p-alice/aliments", json={"retraits": {"allergies": ["kiwi"]}, "confirme": True})
    assert r.status_code == 200 and r.json()["aliments"]["allergies"] == ["arachide"]
    assert maitre.post("/api/personnes/p-alice/aliments", json={}).status_code == 400
    assert maitre.post("/api/personnes/p-inconnu/aliments", json={"ajouts": {"allergies": ["x"]}}).status_code == 404
    fc.panne = True
    r = maitre.post("/api/personnes/p-alice/aliments", json={"ajouts": {"non_aimes": ["navet"]}})
    assert r.status_code == 502 and "injoignable" in r.json()["detail"]
    journal = str(maitre.get("/api/journal").json())
    assert "kiwi" not in journal and "Alice" not in journal and "Alimentation modifiée par Maître d'essai (carnet)" in journal


def test_un_foyer_se_lit_et_ne_se_modifie_pas(maitre, maison_essai):
    """carnet 3.27 : l'alimentation d'un foyer est la réunion de ses membres ; la modifier est refusé (409)."""
    fc = maison_essai["carnet"]
    fc.foyers["p-foyer"] = ["p-alice", "p-bruno"]
    s = maison_essai["registre"].creer("bleue", "2027-03-12", "2027-03-16",
                                       [{"nom": "Alice & Bruno", "personne_id": "p-foyer"}], "maitre")
    lu = maitre.get(f"/api/sejours/{s['id']}/aliments").json()["invites"][0]["aliments"]
    assert lu["foyer"] is True and lu["allergies"] == ["arachide"]
    r = maitre.post("/api/personnes/p-foyer/aliments", json={"ajouts": {"allergies": ["kiwi"]}})
    assert r.status_code == 409 and "est un foyer" in r.json()["detail"]     # l'écran : « Non enregistré : » puis la phrase
    journal = str(maitre.get("/api/journal").json())
    assert "Alimentation non modifiée" in journal and "kiwi" not in journal


def test_hote_peut_modifier_les_aliments(client, maison_essai):
    from tests.conftest import CODE
    assert client.post("/api/connexion", json={"mot_de_passe": CODE}).status_code == 200
    r = client.post("/api/personnes/p-alice/aliments", json={"ajouts": {"non_aimes": ["navet"]}})
    assert r.status_code == 200 and "navet" in r.json()["aliments"]["non_aimes"]


def test_lecture_seule_n_ecrit_pas_chez_carnet(lecture_seule):
    from fastapi.testclient import TestClient
    from app import main
    from tests.conftest import MDP
    with TestClient(main.app) as c:
        c.post("/api/connexion", json={"mot_de_passe": MDP})
        r = c.post("/api/personnes/p-alice/aliments", json={"ajouts": {"allergies": ["kiwi"]}})
        assert r.status_code == 409
    assert ("modifier", "p-alice") not in lecture_seule["carnet"].appels


def test_ha_voit_allergies_et_non_aimes_jamais_les_plaisirs(client, maison_essai):
    reg, h = maison_essai["registre"], maison_essai["horloge"]
    h.regler("2027-03-12")
    reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE, "maitre")
    etat = client.get("/ha/etat", headers=H)
    assert etat.status_code == 200
    ch = etat.json()["chambres"]["bleue"]
    assert ch["aliments"] == {"allergies": ["arachide"], "intolerances": [], "non_aimes": ["céleri"],
                              "statut": "connu", "a_jour": True}
    assert ch["invites"][0]["immich_id"] == "im-alice"
    assert "chips" not in etat.text and "café serré" not in etat.text and "plaisirs" not in etat.text
    assert client.get("/ha/etat", headers=H).json()["chambres"]["verte"]["aliments"]["statut"] == "vide"


def test_ha_invite_sans_fiche_jamais_rien_a_signaler(client, maison_essai):
    reg, h = maison_essai["registre"], maison_essai["horloge"]
    h.regler("2027-03-12")
    reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE, "maitre")
    reg.creer("bleue", "2027-03-12", "2027-03-16", LIBRE, "maitre")
    ch = client.get("/ha/etat", headers=H).json()["chambres"]["bleue"]
    assert ch["aliments"]["statut"] == "non_verifie" and ch["aliments"]["allergies"] == ["arachide"]


def test_ha_carnet_muet_garde_la_derniere_valeur(client, maison_essai):
    reg, h, fc = maison_essai["registre"], maison_essai["horloge"], maison_essai["carnet"]
    h.regler("2027-03-12")
    reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE, "maitre")
    client.get("/ha/etat", headers=H)
    fc.panne = True
    al = client.get("/ha/etat", headers=H).json()["chambres"]["bleue"]["aliments"]
    assert al["allergies"] == ["arachide"] and al["a_jour"] is False
