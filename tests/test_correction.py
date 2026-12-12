"""0.7.1 : « Corriger » un séjour REPRIS (dates, ou « n'a pas eu lieu »), l'évènement de HA d'origine qui suit,
séries jamais touchées, lecture seule."""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import main
from tests.conftest import MDP
from tests.test_reprise import CAL, TROIS, _evs

CODE_HOTE = "code-hote-essai"


def _reprendre(maison):
    """Deux séjours passés repris sur la chambre bleue (lit 1 : janvier, lit 2 : février), plus un vrai séjour."""
    ha, ann, reg = maison["ha"], maison["annonces"], maison["registre"]
    u1 = ha.ajouter_evenement(CAL["bleue"], "Chloé Durand", "2027-01-05", "2027-01-09", description="Note perso",
                              location="Chez nous")
    u2 = ha.ajouter_evenement(CAL["bleue"], "Bruno Petit", "2027-02-10", "2027-02-15")
    main.ETAT["reprise"].executer()
    ann.tour(tout=True)
    ids = {r["ha_uid"]: r["id"] for r in reg.base.lignes("SELECT id, ha_uid FROM sejours")}
    return ha, ann, reg, ids[u1], ids[u2], u1, u2


def test_corriger_les_dates_d_un_sejour_repris(maison_essai):
    ha, ann, reg, sid, autre, u1, _ = _reprendre(maison_essai)
    ap = maison_essai["applis"]
    v0 = reg.sejour(sid)["version"]
    s = reg.corriger_dates_repris(sid, "maitre", "2027-01-06", "2027-01-10")
    assert (s["arrivee"], s["depart"], s["etat"]) == ("2027-01-06", "2027-01-10", "termine")      # reste terminé
    assert s["version"] == v0 + 1 and s["repris"] is True
    h = reg.sejour(sid, complet=True)["historique"][-1]
    assert h["quoi"] == "dates_corrigees" and h["auteur"] == "maitre"
    ann.tour(tout=True)
    for nom in ("gazette", "sillage", "carnet"):
        r = ap[nom].recus[sid]
        assert r["version"] == v0 + 1 and r["arrivee"] == "2027-01-06" and r["repris"] is True
    e = _evs(ha)[u1]                                                    # l'évènement d'origine a suivi
    assert (e["start"], e["end"]) == ({"date": "2027-01-06"}, {"date": "2027-01-11"})
    assert e["summary"] == "Chloé Durand" and e["location"] == "Chez nous" and e["description"].startswith("Note perso")
    assert len(ha.evenements_de(CAL["bleue"])) == 2
    envois = {x["abonne"]: x for x in maison_essai["annonces"].etat_sejour(sid)}
    assert envois["calendrier"]["non_concerne"] is False and envois["calendrier"]["a_jour"] is True
    assert envois["jetons"]["non_concerne"] is True                     # jamais de jeton pour un séjour repris
    assert reg.base.ligne("SELECT 1 FROM jetons WHERE sejour_id = ?", (sid,)) is None


def test_corriger_sans_changement_n_ecrit_rien_et_l_hote_peut(maison_essai):
    ha, ann, reg, sid, *_ = _reprendre(maison_essai)
    v0 = reg.sejour(sid)["version"]
    assert reg.corriger_dates_repris(sid, "hote", "2027-01-05", "2027-01-08")["version"] == v0
    reg.corriger_dates_repris(sid, "hote", "2027-01-04", "2027-01-09")
    assert reg.sejour(sid, complet=True)["historique"][-1]["auteur"] == "hote"


def test_refus_hors_repris_et_dates_impossibles(maison_essai):
    ha, ann, reg, sid, *_ = _reprendre(maison_essai)
    vrai = reg.creer("verte", "2027-04-01", "2027-04-03", [{"nom": "Zoé"}], "maitre")
    from app.sejours import Refus
    with pytest.raises(Refus) as e:
        reg.corriger_dates_repris(vrai["id"], "maitre", "2027-04-02", "2027-04-03")
    assert e.value.statut == 409
    with pytest.raises(Refus) as e:
        reg.n_a_pas_eu_lieu(vrai["id"], "maitre")
    assert e.value.statut == 409
    with pytest.raises(Refus) as e:
        reg.corriger_dates_repris(sid, "maitre", "2027-01-09", "2027-01-05")                 # départ avant arrivée
    assert e.value.statut == 400
    with pytest.raises(Refus) as e:                                                          # plus un séjour passé
        reg.corriger_dates_repris(sid, "maitre", "2027-01-05", "2027-03-10")
    assert "avant aujourd'hui" in str(e.value)
    with pytest.raises(Refus) as e:
        reg.corriger_dates_repris("inconnu", "maitre", "2027-01-05", "2027-01-06")
    assert e.value.statut == 404


def test_chevauchement_compte_les_termines_mais_pas_soi_meme(maison_essai):
    ha, ann, reg, sid, autre, *_ = _reprendre(maison_essai)
    # lits : Chloé (janvier) et Bruno (février) sont sur le lit 1 de la chambre bleue (2 lits) : ils ne se chevauchent pas
    lit = reg.sejour(sid)["lit"]
    assert reg.sejour(autre)["lit"] == lit
    from app.sejours import Chevauchement
    with pytest.raises(Chevauchement) as e:
        reg.corriger_dates_repris(sid, "maitre", "2027-01-20", "2027-02-11")
    assert "chevauchent" in str(e.value) and "2027-02-10" in str(e.value)
    ap = reg.apercu_correction(sid, "2027-01-20", "2027-02-11")
    assert ap["conflit"] and ap["avant"] == {"arrivee": "2027-01-05", "depart": "2027-01-08"}
    # ses propres dates ne comptent jamais comme un conflit
    assert reg.apercu_correction(sid, "2027-01-04", "2027-01-10")["conflit"] == ""
    assert reg.sejour(sid)["arrivee"] == "2027-01-05"                                           # l'aperçu n'écrit rien


def test_n_a_pas_eu_lieu(maison_essai):
    ha, ann, reg, sid, autre, u1, u2 = _reprendre(maison_essai)
    ap = maison_essai["applis"]
    v0 = reg.sejour(sid)["version"]
    s = reg.n_a_pas_eu_lieu(sid, "hote", "  Annulé \n par l'invité ")
    assert s["etat"] == "annule" and s["version"] == v0 + 1 and s["repris"] is True
    h = reg.sejour(sid, complet=True)["historique"][-1]
    assert h["quoi"] == "n_a_pas_eu_lieu" and h["auteur"] == "hote" and h["apres"]["motif"] == "Annulé par l'invité"
    ann.tour(tout=True)
    assert u1 not in _evs(ha) and u2 in _evs(ha)                        # l'évènement d'origine est supprimé
    assert ap["gazette"].recus[sid]["etat"] == "annule" and ap["gazette"].recus[sid]["repris"] is True
    from app.sejours import Refus
    with pytest.raises(Refus):
        reg.n_a_pas_eu_lieu(sid, "maitre")                              # une seule fois
    with pytest.raises(Refus):
        reg.corriger_dates_repris(sid, "maitre", "2027-01-05", "2027-01-06")
    # le lit se libère : une autre correction peut maintenant prendre ces dates
    assert reg.corriger_dates_repris(autre, "maitre", "2027-01-06", "2027-01-08")["arrivee"] == "2027-01-06"


def test_n_a_pas_eu_lieu_sans_motif(maison_essai):
    ha, ann, reg, sid, *_ = _reprendre(maison_essai)
    reg.n_a_pas_eu_lieu(sid, "maitre")
    assert "motif" not in reg.sejour(sid, complet=True)["historique"][-1]["apres"]


def test_serie_repetee_jamais_touchee_et_tuile_a_corriger_a_la_main(maitre, maison_essai):
    ha, ann, reg = maison_essai["ha"], maison_essai["annonces"], maison_essai["registre"]
    serie = ha.ajouter_evenement(CAL["bleue"], "Fanny Gil", "2027-01-05", "2027-01-08", rrule="FREQ=WEEKLY")
    s = reg.reprendre("bleue", date(2027, 1, 5), date(2027, 1, 7), [{"nom": "Fanny Gil", "personne_id": ""}],
                      (CAL["bleue"], serie, "2027-01-05"))
    ha.appels.clear()
    maitre.post(f"/api/sejours/{s['id']}/corriger-dates", json={"arrivee": "2027-01-06", "depart": "2027-01-07"})
    ann.tour(tout=True)
    assert not [a for a in ha.appels if a[0] in ("supprimer_evenement", "modifier_evenement", "creer_evenement")]
    assert _evs(ha)[serie]["start"] == {"date": "2027-01-05"}
    t = {x["id"]: x for x in maitre.get("/api/a-traiter").json()["tuiles"]}["ha_a_corriger"]
    assert t["nom"] == "Évènement HA à corriger à la main" and t["nombre"] == 1
    assert t["elements"][0]["sejour_id"] == s["id"] and "série répétée" in t["elements"][0]["raison"]
    assert main._nombre_a_traiter() >= 1
    # « n'a pas eu lieu » : la série reste, la tuile reste (à supprimer à la main)
    maitre.post(f"/api/sejours/{s['id']}/n-a-pas-eu-lieu", json={})
    ann.tour(tout=True)
    assert serie in _evs(ha)
    t = {x["id"]: x for x in maitre.get("/api/a-traiter").json()["tuiles"]}["ha_a_corriger"]
    assert t["nombre"] == 1 and "à supprimer" in t["elements"][0]["raison"]
    assert maitre.post(f"/api/sejours/{s['id']}/evenement-corrige").status_code == 200
    assert maitre.post(f"/api/sejours/{s['id']}/evenement-corrige").status_code == 404
    assert {x["id"]: x["nombre"] for x in maitre.get("/api/a-traiter").json()["tuiles"]}["ha_a_corriger"] == 0


def test_evenement_horaire_a_corriger_a_la_main(maison_essai):
    ha, ann, reg = maison_essai["ha"], maison_essai["annonces"], maison_essai["registre"]
    u = ha.ajouter_evenement(CAL["bleue"], "Gus Noir", "2027-01-05", "2027-01-06", heure=True)
    s = reg.reprendre("bleue", date(2027, 1, 5), date(2027, 1, 5), [{"nom": "Gus Noir", "personne_id": ""}],
                      (CAL["bleue"], u, "2027-01-05"))
    reg.corriger_dates_repris(s["id"], "maitre", "2027-01-06", "2027-01-06")
    ann.tour(tout=True)
    assert _evs(ha)[u]["start"]["dateTime"].startswith("2027-01-05")
    assert main.ETAT["base"].lignes("SELECT * FROM evenements_ha_a_corriger")[0]["etat"] == "a_corriger"


def test_evenement_disparu_n_est_pas_recree_pour_un_repris(maison_essai):
    ha, ann, reg, sid, autre, u1, _ = _reprendre(maison_essai)
    del ha.calendriers[CAL["bleue"]][u1]
    reg.corriger_dates_repris(sid, "maitre", "2027-01-06", "2027-01-10")
    ann.tour(tout=True)
    assert u1 not in _evs(ha) and len(ha.evenements_de(CAL["bleue"])) == 1


def test_api_corriger_apercu_et_droits(maitre, maison_essai):
    ha, ann, reg, sid, autre, u1, _ = _reprendre(maison_essai)
    r = maitre.post(f"/api/sejours/{sid}/corriger-dates", json={"arrivee": "2027-01-20", "depart": "2027-02-11",
                                                                 "apercu": True})
    assert r.status_code == 200 and r.json()["conflit"] and reg.sejour(sid)["arrivee"] == "2027-01-05"
    r = maitre.post(f"/api/sejours/{sid}/corriger-dates", json={"arrivee": "2027-01-20", "depart": "2027-02-11"})
    assert r.status_code == 409 and "chevauchent" in r.json()["detail"]
    assert maitre.post(f"/api/sejours/{sid}/corriger-dates", json={"arrivee": "bof", "depart": "2027-02-11"}).status_code == 400
    r = maitre.post(f"/api/sejours/{sid}/corriger-dates", json={"arrivee": "2027-01-06", "depart": "2027-01-10"})
    assert r.status_code == 200 and reg.sejour(sid)["arrivee"] == "2027-01-06"
    r = maitre.post(f"/api/sejours/{autre}/n-a-pas-eu-lieu", json={"motif": "Malade"})
    assert r.status_code == 200
    assert maitre.post("/api/deconnexion").status_code in (200, 204)
    assert maitre.post(f"/api/sejours/{sid}/n-a-pas-eu-lieu", json={}).status_code == 401
    assert maitre.post("/api/connexion", json={"mot_de_passe": CODE_HOTE}).status_code == 200      # l'hôte aussi
    assert maitre.post(f"/api/sejours/{sid}/n-a-pas-eu-lieu", json={}).status_code == 200
    assert reg.sejour(sid, complet=True)["historique"][-1]["auteur"] == "hote"


def test_lecture_seule_aucune_ecriture_pour_corriger(lecture_seule):
    reg, ha, ap = lecture_seule["registre"], lecture_seule["ha"], lecture_seule["applis"]
    s = reg.reprendre("bleue", date(2027, 1, 5), date(2027, 1, 8), [{"nom": "Chloé Durand", "personne_id": ""}],
                      ("calendar.chambre_bleue", "u1", "2027-01-05"))
    sid = s["id"]
    base = main.ETAT["base"]
    base.executer("INSERT INTO evenements_ha_a_corriger (sejour_id, raison, maj_le) VALUES (?, 'x', 'x')", (sid,))

    def instantane():
        return (reg.base.lignes("SELECT * FROM sejours"), reg.base.lignes("SELECT * FROM historique"),
                reg.base.lignes("SELECT * FROM envois"), reg.base.lignes("SELECT * FROM journal_ecritures"),
                reg.base.lignes("SELECT * FROM evenements_ha_a_corriger"),
                json.dumps(ha.calendriers, sort_keys=True), [a.ecritures for a in ap.values()], list(ha.appels))
    avant = instantane()
    with TestClient(main.app) as c:
        assert c.post("/api/connexion", json={"mot_de_passe": MDP}).status_code == 200
        rep = [c.post(f"/api/sejours/{sid}/corriger-dates", json={"arrivee": "2027-01-06", "depart": "2027-01-08"}),
               c.post(f"/api/sejours/{sid}/n-a-pas-eu-lieu", json={"motif": "x"}),
               c.post(f"/api/sejours/{sid}/evenement-corrige")]
        assert [r.status_code for r in rep] == [409] * 3, [r.text for r in rep]
        assert all("lecture seule" in r.json()["detail"] for r in rep)
        # l'aperçu ne fait que lire : permis
        r = c.post(f"/api/sejours/{sid}/corriger-dates", json={"arrivee": "2027-01-06", "depart": "2027-01-08",
                                                                "apercu": True})
        assert r.status_code == 200 and r.json()["conflit"] == ""
    assert instantane() == avant
