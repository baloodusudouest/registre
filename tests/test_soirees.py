"""0.15.0 : les soirées de Douze points, montrées pour information (personnes inventées)."""
import dataclasses

import pytest

from app import main, soirees
from app.lectures import Cache
from tests.faux_abonne import FauxAbonne

CHEMIN = "/externe/calendrier"


def _soiree(i=1, jour="2027-03-12", invites=(("Alice", "p-alice"), ("Bruno", "")), **kw):
    return {"id": i, "nom": f"Soirée {i}", "date": jour, "heure": "21:00", "etat": "brouillon",
            "invites": [{"prenom": p, "personne_id": pid} for p, pid in invites], **kw}


@pytest.fixture
def douze(maison_essai):
    """Un faux Douze points relié, cache réglable (d["t"] : secondes)."""
    faux, temps = FauxAbonne("douze-points"), {"t": 0.0}
    faux.pages[CHEMIN] = {"soirees": [_soiree()]}
    main.ETAT["soirees"] = soirees.Soirees(faux, main.ETAT["base"], main.ETAT["chambres"],
                                           Cache(soirees.DUREE_S, horloge=lambda: temps["t"]))
    return {"faux": faux, "temps": temps, "reg": maison_essai["registre"]}


def _creer(reg, a, d, nom="Alice Martin", pid="p-alice", chambre="bleue"):
    return reg.creer(chambre, a, d, [{"nom": nom, "personne_id": pid}], "maitre")["id"]


def test_contenu_et_session(client, douze):
    assert client.get("/api/soirees").status_code == 401
    assert client.get("/api/soirees/1/ouvrir").status_code == 401


def test_nombre_prenoms_et_qui_dort(maitre, douze):
    _creer(douze["reg"], "2027-03-12", "2027-03-13")
    r = maitre.get("/api/soirees").json()
    assert r["relie"] and r["a_jour"] and r["erreur"] == "" and r["aujourdhui"] == "2027-03-10"
    assert r["soirees"] == [{"id": 1, "nom": "Soirée 1", "date": "2027-03-12", "heure": "21:00", "nombre": 2,
                             "prenoms": ["Alice", "Bruno"],
                             "dorment": [{"prenom": "Alice", "chambre": "Chambre bleue"}]}]


@pytest.mark.parametrize("a, d, dort", [("2027-03-11", "2027-03-12", False),        # part le jour de la soirée
                                        ("2027-03-13", "2027-03-14", False),        # arrive le lendemain
                                        ("2027-03-11", "2027-03-14", True)])
def test_la_nuit_de_la_soiree(maitre, douze, a, d, dort):
    _creer(douze["reg"], a, d)
    assert bool(maitre.get("/api/soirees").json()["soirees"][0]["dorment"]) is dort


def test_annule_test_et_nom_libre_ne_dorment_pas(maitre, douze):
    sid = _creer(douze["reg"], "2027-03-12", "2027-03-13")
    maitre.post(f"/api/sejours/{sid}/test", json={"test": True})
    _creer(douze["reg"], "2027-03-12", "2027-03-13", nom="Bruno", pid="", chambre="verte")    # jamais par le prénom
    autre = _creer(douze["reg"], "2027-03-12", "2027-03-13")
    maitre.post(f"/api/sejours/{autre}/annuler")
    assert maitre.get("/api/soirees").json()["soirees"][0]["dorment"] == []


def test_supprimee_la_bas_disparait_ici(maitre, douze):
    assert len(maitre.get("/api/soirees").json()["soirees"]) == 1
    douze["faux"].pages[CHEMIN] = {"soirees": []}
    douze["temps"]["t"] += soirees.DUREE_S + 1
    assert maitre.get("/api/soirees").json()["soirees"] == []


def test_panne_garde_la_derniere_lecture(maitre, douze):
    maitre.get("/api/soirees")
    douze["faux"].panne = True
    douze["temps"]["t"] += soirees.DUREE_S + 1
    r = maitre.get("/api/soirees").json()
    assert len(r["soirees"]) == 1 and r["a_jour"] is False and "injoignable" in r["erreur"]
    assert maitre.get("/api/sejours").status_code == 200


@pytest.mark.parametrize("reponse", [None, [], {"detail": "x"}, {"soirees": "x"}])
def test_douze_points_trop_ancien(maitre, douze, reponse):
    if reponse is None:
        del douze["faux"].pages[CHEMIN]                     # HTTP 404
    else:
        douze["faux"].pages[CHEMIN] = reponse
    r = maitre.get("/api/soirees").json()
    assert r["soirees"] == [] and r["erreur"] == soirees.TROP_ANCIEN


def test_une_page_au_lieu_de_donnees(maitre, douze):
    def page():
        raise ValueError("Expecting value")
    douze["faux"].pages[CHEMIN] = page
    assert maitre.get("/api/soirees").json()["erreur"] == soirees.TROP_ANCIEN


def test_une_ligne_abimee_n_enleve_pas_les_autres(maitre, douze):
    douze["faux"].pages[CHEMIN] = {"soirees": [None, {"id": "x"}, _soiree(2, "pas une date"), _soiree(5, invites=[]),
                                               {**_soiree(6), "invites": [None, {"prenom": ""}, {"prenom": "Zoé"}]}]}
    r = maitre.get("/api/soirees").json()["soirees"]
    assert [(s["id"], s["prenoms"]) for s in r] == [(5, []), (6, ["Zoé"])]


def test_pas_relie_ne_dit_rien(maitre):
    r = maitre.get("/api/soirees").json()                   # maison d'essai : aucune adresse de Douze points
    assert r["relie"] is False and r["soirees"] == [] and r["erreur"] == ""
    assert maitre.get("/api/soirees/1/ouvrir").status_code == 404


def test_ouvrir_dans_douze_points(maitre, douze):
    main.ETAT["cfg"] = dataclasses.replace(main.ETAT["cfg"], douze_points_url="http://192.0.2.10:8088/")
    r = maitre.get("/api/soirees/7/ouvrir", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "http://192.0.2.10:8088/#/soiree/7"
    assert "192.0.2.10" not in maitre.get("/api/soirees").text


def test_rien_n_est_ecrit_ni_annonce(maitre, douze):
    maitre.get("/api/soirees")
    assert douze["faux"].livraisons == 0 and douze["faux"].ecritures == []
    assert "douze-points" not in main.ETAT["abonnes"]
    assert main.ETAT["base"].ligne("SELECT COUNT(*) AS n FROM sejours")["n"] == 0


def test_fiche_de_connexion(maitre, douze):
    v = maitre.post("/api/maison/services/douze-points/verifier")
    assert v.status_code == 200 and "1 soirée datée" in v.text
