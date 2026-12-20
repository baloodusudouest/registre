"""0.8.0 : ranger le livre d'or depuis Registre (contrat de carnet 3.14.0, simulé par tests/faux_carnet.py).

Maître ET hôte rangent ; SUPPRIMER est réservé au maître ; lecture seule de Registre ou capacité absente chez carnet :
409 sans rien envoyer ; un refus de carnet remonte tel quel ; le 404 d'un DELETE est un succès ; le cache est vidé.
Personnes et mots inventés."""
from __future__ import annotations

import io
import json
import urllib.error
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import main
from app.carnet import Carnet
from tests.conftest import CODE, MDP
from tests.faux_carnet import mot

TEXTE = "Un texte secret du livre d'or, jamais dans le journal."


def _passe(reg, chambre, a, d, noms, pids=None):
    invites = [{"nom": n, "personne_id": (pids or {}).get(n, "")} for n in noms]
    return reg.reprendre(chambre, date.fromisoformat(a), date.fromisoformat(d), invites,
                         (f"calendar.chambre_{chambre}", f"u-{chambre}-{a}-{noms[0]}", a))["id"]


@pytest.fixture
def livre(maison_essai):
    """Quatre séjours dont carnet a accusé réception (Alice, Bruno, Léa, un à venir), un séjour NON annoncé, un annulé."""
    reg, ann = maison_essai["registre"], maison_essai["annonces"]
    ids = {
        "alice": _passe(reg, "bleue", "2026-08-10", "2026-08-14", ["Alice Martin"], {"Alice Martin": "p-alice"}),
        "bruno": _passe(reg, "bleue", "2026-03-01", "2026-03-04", ["Bruno Petit"], {"Bruno Petit": "p-bruno"}),
        "lea": _passe(reg, "verte", "2026-08-12", "2026-08-13", ["Léa Morel"]),
        "avenir": reg.creer("bleue", "2027-03-12", "2027-03-14", [{"nom": "Hugo Marais"}], "maitre")["id"],
    }
    ann.tour(tout=True)
    ids["annule"] = reg.creer("verte", "2027-04-01", "2027-04-03", [{"nom": "Zoé Lacroix"}], "maitre")["id"]
    ann.tour(tout=True)
    reg.annuler(ids["annule"], "maitre")
    ids["non_annonce"] = _passe(reg, "bleue", "2026-10-01", "2026-10-03", ["Paul Dubois"])      # reprise : pas encore tour()
    return {**maison_essai, "ids": ids}


@pytest.fixture
def maitre(livre):
    with TestClient(main.app) as c:
        assert c.post("/api/connexion", json={"mot_de_passe": MDP}).status_code == 200
        yield c


@pytest.fixture
def hote(livre):
    with TestClient(main.app) as c:
        assert c.post("/api/connexion", json={"mot_de_passe": CODE}).status_code == 200
        yield c


def _mots(carnet, sans=None, sejour=None, hors=None):
    carnet.mots_sans_sejour = sans if sans is not None else []
    if sejour:
        carnet.livres_or.update(sejour)
    carnet.hors_sejour = hors or []


def _journal(maitre):
    """Les lignes du Journal commun (la plus récente d'abord)."""
    return maitre.get("/api/journal").json()["lignes"]


# ---------------------------------------------------------------- lecture : un mot = un groupe

def test_un_mot_a_deux_signataires_est_affiche_une_fois(maitre, livre):
    sid = livre["ids"]["alice"]
    groupe = mot("g1", TEXTE, [("p-alice", "Alice Martin"), ("p-bruno", "Bruno Petit")], cles=["g1", "g2"], place="main")
    livre["carnet"].livres_or[sid] = [groupe, mot("c2", "Seul", [("p-alice", "Alice Martin")])]
    r = maitre.get(f"/api/sejours/{sid}/livre-or").json()
    assert [m["cle"] for m in r["mots"]] == ["g1", "c2"]
    assert r["mots"][0]["cles"] == ["g1", "g2"] and r["mots"][0]["place"] == "main"
    assert [x["nom"] for x in r["mots"][0]["signataires"]] == ["Alice Martin", "Bruno Petit"]
    assert r["mots"][1]["place"] == "auto"
    assert r["rangement"] == {"possible": True, "message": ""}


def test_tuile_mots_sans_sejour_avec_cle_motif_et_rangement(maitre, livre):
    _mots(livre["carnet"], sans=[mot("m1", "Mot A", [("p-alice", "Alice Martin")]),
                                 mot("m2", "Mot B", [("", "Passant")], motif="sejour_annule", place="auto")])
    t = {t["id"]: t for t in maitre.get("/api/a-traiter").json()["tuiles"]}["mots"]
    assert t["nombre"] == 2 and [e["cle"] for e in t["elements"]] == ["m1", "m2"]
    assert t["elements"][1]["motif"] == "sejour_annule" and t["elements"][0]["cles"] == ["m1"]
    assert t["rangement"]["possible"] is True and t["lecture_seule"] is False and t["hors_badge"] is True


# ---------------------------------------------------------------- rattacher, déplacer, détacher

def test_rattacher_un_mot_de_la_tuile_a_un_sejour(maitre, livre):
    c, sid = livre["carnet"], livre["ids"]["alice"]
    _mots(c, sans=[mot("m1", TEXTE, [("p-alice", "Alice Martin")], le="2026-08-12")])
    r = maitre.put("/api/livre-or/m1/sejour", json={"sejour_id": sid, "cles": ["m1"]})
    assert r.status_code == 200
    assert c.ecritures[-1] == ("mot_rattacher", "m1", sid, "maitre")
    assert c.mots_sans_sejour == [] and c.livres_or[sid][0]["place"] == "main"
    lu = maitre.get(f"/api/sejours/{sid}/livre-or").json()["mots"]
    assert lu[0]["cle"] == "m1" and lu[0]["place"] == "main"
    tuile = {t["id"]: t for t in maitre.get("/api/a-traiter").json()["tuiles"]}["mots"]
    assert tuile["nombre"] == 0


def test_rattacher_un_groupe_envoie_ses_cles_attendues(maitre, livre):
    c, sid = livre["carnet"], livre["ids"]["alice"]
    _mots(c, sans=[mot("g1", TEXTE, [("p-alice", "Alice Martin"), ("p-bruno", "Bruno Petit")], cles=["g1", "g2"])])
    assert maitre.put("/api/livre-or/g1/sejour", json={"sejour_id": sid, "cles": ["g1", "g2"]}).status_code == 200
    # le mot a changé chez carnet depuis l'affichage : 409 de carnet, affiché tel quel, rien ne bouge
    _mots(c, sans=[mot("h1", "Autre", [("p-alice", "Alice Martin")], cles=["h1", "h2"])])
    r = maitre.put("/api/livre-or/h1/sejour", json={"sejour_id": sid, "cles": ["h1"]})
    assert r.status_code == 409 and "a changé" in r.json()["detail"]
    assert [m["cle"] for m in c.mots_sans_sejour] == ["h1"]


def test_deplacer_puis_detacher_puis_retour_automatique(maitre, livre):
    c, a, b = livre["carnet"], livre["ids"]["alice"], livre["ids"]["bruno"]
    _mots(c, sejour={a: [mot("m1", TEXTE, [("p-alice", "Alice Martin")], place="main")]})
    c.livres_or[a][0]["_auto"] = a
    assert maitre.put("/api/livre-or/m1/sejour", json={"sejour_id": b, "cles": ["m1"]}).status_code == 200
    assert a not in c.livres_or or c.livres_or[a] == []
    assert c.livres_or[b][0]["cle"] == "m1"
    # détacher : hors séjour, choisi à la main (sejour_id null) ; il ne revient pas dans la tuile
    assert maitre.put("/api/livre-or/m1/sejour", json={"sejour_id": None, "cles": ["m1"]}).status_code == 200
    assert c.ecritures[-1] == ("mot_rattacher", "m1", None, "maitre")
    assert [m["cle"] for m in c.hors_sejour] == ["m1"] and c.mots_sans_sejour == []
    # effacer le choix à la main : le mot retombe sous la règle automatique
    assert maitre.delete("/api/livre-or/m1/sejour").status_code == 200
    assert c.hors_sejour == [] and c.livres_or[a][0]["place"] == "auto"


def test_un_sejour_que_carnet_n_a_pas_recu_ou_annule_est_refuse(maitre, livre):
    c = livre["carnet"]
    _mots(c, sans=[mot("m1", TEXTE, [("p-alice", "Alice Martin")])])
    for cle in ("non_annonce", "annule"):
        r = maitre.put("/api/livre-or/m1/sejour", json={"sejour_id": livre["ids"][cle], "cles": ["m1"]})
        assert r.status_code == 422 and "pas (encore) reçu" in r.json()["detail"]
    assert maitre.put("/api/livre-or/m1/sejour", json={"sejour_id": "inconnu", "cles": ["m1"]}).status_code == 422
    assert c.ecritures == []                                          # rien n'est parti vers carnet


def test_422_de_carnet_et_404_d_un_mot_inconnu_sont_affiches(maitre, livre):
    c, sid = livre["carnet"], livre["ids"]["alice"]
    _mots(c, sans=[mot("m1", TEXTE, [("p-alice", "Alice Martin")])])
    c.sejours_connus = {livre["ids"]["bruno"]}                        # carnet ne connaît pas encore ce séjour
    r = maitre.put("/api/livre-or/m1/sejour", json={"sejour_id": sid, "cles": ["m1"]})
    assert r.status_code == 422 and r.json()["detail"] == "Séjour inconnu de carnet."
    r = maitre.put("/api/livre-or/zzz/sejour", json={"sejour_id": None, "cles": []})
    assert r.status_code == 404 and r.json()["detail"] == "mot inconnu"
    assert [m["cle"] for m in c.mots_sans_sejour] == ["m1"]           # rien de changé


def test_sejour_annule_chez_carnet_422_affiche_et_anciens_champs_ignores(maitre, livre):
    c, sid = livre["carnet"], livre["ids"]["alice"]
    _mots(c, sans=[mot("m1", TEXTE, [("p-alice", "Alice Martin")])])
    c.sejours_annules = {sid}                                       # annulé chez carnet, pas encore chez Registre
    r = maitre.put("/api/livre-or/m1/sejour", json={"sejour_id": sid, "cles": ["m1"]})
    assert r.status_code == 422 and "annulé" in r.json()["detail"]
    t = {t["id"]: t for t in maitre.get("/api/a-traiter").json()["tuiles"]}["mots"]
    assert set(t["elements"][0]) == {"cle", "cles", "message", "signataires", "chambre", "le", "place", "motif"}
    assert set(t["elements"][0]["signataires"][0]) == {"personne_id", "nom", "cle"}


# ---------------------------------------------------------------- changer le signataire

def test_changer_le_signataire_hote_comme_maitre(hote, livre):
    c, sid = livre["carnet"], livre["ids"]["alice"]
    _mots(c, sejour={sid: [mot("m1", TEXTE, [("p-alice", "Alice Martin")])]})
    r = hote.put("/api/livre-or/m1/signataire", json={"ancienne_cle": "m1", "personne_id": "p-bruno"})
    assert r.status_code == 200
    assert c.ecritures[-1] == ("mot_changer_signataire", "m1", "m1", "p-bruno", "hote")
    assert c.livres_or[sid][0]["signataires"] == [{"personne_id": "p-bruno", "nom": "Bruno Petit", "cle": "m1"}]


def test_changer_le_signataire_validations(maitre, livre):
    c = livre["carnet"]
    _mots(c, sans=[mot("m1", TEXTE, [("p-alice", "Alice Martin")])])
    assert maitre.put("/api/livre-or/m1/signataire", json={"personne_id": "p-bruno"}).status_code == 400
    r = maitre.put("/api/livre-or/m1/signataire", json={"ancienne_cle": "m1", "personne_id": "p-inconnu"})
    assert r.status_code == 400 and "pas dans carnet" in r.json()["detail"]
    r = maitre.put("/api/livre-or/m1/signataire", json={"ancienne_cle": "autre", "personne_id": "p-alice"})
    assert r.status_code == 409 and "plus sur ce mot" in r.json()["detail"]       # l'ancien signataire a bougé
    c.panne = True
    r = maitre.put("/api/livre-or/m1/signataire", json={"ancienne_cle": "m1", "personne_id": "p-bruno"})
    assert r.status_code == 502
    assert c.mots_sans_sejour[0]["signataires"][0]["personne_id"] == "p-alice"


# ---------------------------------------------------------------- supprimer : maître seulement

def test_supprimer_est_reserve_au_maitre(maitre, hote, livre):
    c = livre["carnet"]
    _mots(c, sans=[mot("m1", TEXTE, [("p-alice", "Alice Martin")], cles=["m1", "m2"])])
    r = hote.delete("/api/livre-or/m1")
    assert r.status_code == 403 and c.ecritures == [] and len(c.mots_sans_sejour) == 1
    r = maitre.delete("/api/livre-or/m1?cles=m1,m2")
    assert r.status_code == 200
    assert c.ecritures[-1] == ("mot_supprimer", "m1", ("m1", "m2"), "maitre")
    assert r.json() == {"ok": True, "supprimes": 2, "message": c.message_suppression}     # message de carnet relayé
    assert c.mots_sans_sejour == [] and c.supprimes == ["m1", "m2"]


def test_le_404_d_un_delete_est_un_succes(maitre, livre):
    _mots(livre["carnet"], sans=[mot("m1", TEXTE, [("p-alice", "Alice Martin")])])
    assert maitre.delete("/api/livre-or/m1?cles=m1").status_code == 200
    r = maitre.delete("/api/livre-or/m1?cles=m1")                      # déjà supprimé (« mot inconnu ») : réussi
    assert r.status_code == 200 and r.json()["ok"] is True and "déjà supprimé" in r.json()["message"]
    lignes = [e for e in _journal(maitre) if e["phrase"].startswith("Mot du livre d'or supprimé")]
    assert len(lignes) == 2 and all("pas abouti" not in (e["detail"] or "") for e in lignes)


def test_un_autre_404_de_delete_est_une_erreur_et_le_409_dit_que_le_mot_a_change(maitre, livre):
    c = livre["carnet"]
    _mots(c, sans=[mot("m1", TEXTE, [("p-alice", "Alice Martin")], cles=["m1", "m2"])])
    r = maitre.delete("/api/livre-or/m1?cles=m1")                      # le groupe a un signataire de plus
    assert r.status_code == 409 and "a changé" in r.json()["detail"] and len(c.mots_sans_sejour) == 1
    from app.carnet import ErreurCarnet

    def route_absente(*a):
        raise ErreurCarnet("Not Found", statut=404)                    # autre 404 : mauvaise route, carnet trop ancien
    c.mot_supprimer = route_absente
    r = maitre.delete("/api/livre-or/m1?cles=m1,m2")
    assert r.status_code == 404 and r.json()["detail"] == "Not Found"
    assert "pas abouti" in _journal(maitre)[0]["detail"]


def test_changer_le_signataire_sans_fiche_et_retour_auto_porte_l_auteur(hote, livre):
    c, sid = livre["carnet"], livre["ids"]["alice"]
    _mots(c, sejour={sid: [mot("m1", TEXTE, [("", "Passant"), ("p-alice", "Alice Martin")], cles=["m1", "m2"], place="main")]})
    lu = hote.get(f"/api/sejours/{sid}/livre-or").json()["mots"][0]
    assert [x["cle"] for x in lu["signataires"]] == ["m1", "m2"] and lu["signataires"][0]["personne_id"] == ""
    r = hote.put("/api/livre-or/m1/signataire", json={"ancienne_cle": "m1", "personne_id": "p-bruno"})
    assert r.status_code == 200                                        # un signataire sans fiche se change aussi
    assert [x["personne_id"] for x in c.livres_or[sid][0]["signataires"]] == ["p-bruno", "p-alice"]
    assert hote.put("/api/livre-or/m1/signataire", json={"ancienne_cle": "", "personne_id": "p-bruno"}).status_code == 400
    assert hote.delete("/api/livre-or/m1/sejour").status_code == 200
    assert c.ecritures[-1] == ("mot_retour_automatique", "m1", "hote")


# ---------------------------------------------------------------- lecture seule, capacité absente, panne

def test_registre_en_lecture_seule_refuse_tout(lecture_seule):
    with TestClient(main.app) as c:
        assert c.post("/api/connexion", json={"mot_de_passe": MDP}).status_code == 200
        carnet = lecture_seule["carnet"]
        _mots(carnet, sans=[mot("m1", TEXTE, [("p-alice", "Alice Martin")])])
        for r in (c.put("/api/livre-or/m1/sejour", json={"sejour_id": None, "cles": ["m1"]}),
                  c.delete("/api/livre-or/m1/sejour"),
                  c.put("/api/livre-or/m1/signataire", json={"ancienne_cle": "m1", "personne_id": "p-bruno"}),
                  c.delete("/api/livre-or/m1")):
            assert r.status_code == 409 and "lecture seule" in r.json()["detail"]
        assert carnet.ecritures == []
        t = {t["id"]: t for t in c.get("/api/a-traiter").json()["tuiles"]}["mots"]
        assert t["rangement"]["possible"] is False and t["lecture_seule"] is True and "lecture seule" in t["rangement"]["message"]


def test_carnet_sans_la_capacite_tuile_et_menus_en_lecture_seule(maitre, livre):
    c, sid = livre["carnet"], livre["ids"]["alice"]
    c.capacites_annoncees = []                                          # carnet 3.13 : pas de rangement
    _mots(c, sans=[mot("m1", TEXTE, [("p-alice", "Alice Martin")])], sejour={sid: [mot("m2", "Autre", [("p-alice", "Alice Martin")])]})
    t = {t["id"]: t for t in maitre.get("/api/a-traiter").json()["tuiles"]}["mots"]
    assert t["nombre"] == 1 and t["lecture_seule"] is True
    assert "3.14.0" in t["rangement"]["message"] and t["rangement"]["possible"] is False
    r = maitre.get(f"/api/sejours/{sid}/livre-or").json()
    assert r["mots"][0]["cle"] == "m2" and r["rangement"]["possible"] is False and "3.14.0" in r["rangement"]["message"]
    for r in (maitre.put("/api/livre-or/m1/sejour", json={"sejour_id": sid, "cles": ["m1"]}),
              maitre.delete("/api/livre-or/m1")):
        assert r.status_code == 409 and "3.14.0" in r.json()["detail"]
    assert c.ecritures == []


def test_carnet_en_lecture_seule_409_affiche_et_journalise(maitre, livre):
    c = livre["carnet"]
    c.lecture_seule = True
    _mots(c, sans=[mot("m1", TEXTE, [("p-alice", "Alice Martin")])])
    r = maitre.delete("/api/livre-or/m1")
    assert r.status_code == 409 and "lecture seule" in r.json()["detail"].lower() and "CARNET_" not in r.json()["detail"]
    assert len(c.mots_sans_sejour) == 1
    ligne = _journal(maitre)[0]
    assert "pas abouti" in ligne["detail"] and "refusé" in ligne["phrase"] and "CARNET_" not in str(ligne)


def test_carnet_en_panne_rien_n_est_garde(maitre, livre):
    c = livre["carnet"]
    _mots(c, sans=[mot("m1", TEXTE, [("p-alice", "Alice Martin")])])
    c.panne = True
    r = maitre.put("/api/livre-or/m1/sejour", json={"sejour_id": None, "cles": ["m1"]})
    assert r.status_code == 502 and "injoignable" in r.json()["detail"]
    c.panne = False
    assert [m["cle"] for m in c.mots_sans_sejour] == ["m1"] and c.hors_sejour == []


def test_cle_et_corps_invalides(maitre, livre):
    assert maitre.put("/api/livre-or/a%20b/sejour", json={"sejour_id": None, "cles": []}).status_code == 400
    assert maitre.put("/api/livre-or/m1/sejour", json={"sejour_id": None, "cles": "x"}).status_code == 400
    assert maitre.put("/api/livre-or/m1/sejour", json={"sejour_id": None, "cles": ["a/b"]}).status_code == 400
    assert livre["carnet"].ecritures == []


# ---------------------------------------------------------------- cache et journal

def test_apres_chaque_geste_les_lectures_sont_oubliees(maitre, livre):
    c, a, b = livre["carnet"], livre["ids"]["alice"], livre["ids"]["bruno"]
    _mots(c, sans=[mot("m1", TEXTE, [("p-alice", "Alice Martin")])], sejour={a: [], b: []})
    lectures = main.ETAT["lectures"]

    def amorcer():
        maitre.get(f"/api/sejours/{a}/livre-or")
        maitre.get(f"/api/sejours/{b}/livre-or")
        maitre.get("/api/a-traiter")
        lectures.lire(("prochain", "p-alice"), lambda: {"journal": "gazette"})
        lectures.lire(("journaux", "p-alice"), lambda: [])
        for cle in (("livre-or", a), ("livre-or", b), ("mots-sans-sejour",), ("prochain", "p-alice"), ("journaux", "p-alice")):
            assert lectures.deja_lu(cle) is not None, cle

    gestes = [lambda: maitre.put("/api/livre-or/m1/sejour", json={"sejour_id": a, "cles": ["m1"]}),
              lambda: maitre.put("/api/livre-or/m1/sejour", json={"sejour_id": None, "cles": ["m1"]}),
              lambda: maitre.delete("/api/livre-or/m1/sejour"),
              lambda: maitre.put("/api/livre-or/m1/signataire", json={"ancienne_cle": "m1", "personne_id": "p-bruno"}),
              lambda: maitre.delete("/api/livre-or/m1")]
    for geste in gestes:
        amorcer()
        assert geste().status_code == 200
        for cle in (("livre-or", a), ("livre-or", b), ("mots-sans-sejour",), ("prochain", "p-alice"), ("journaux", "p-alice")):
            assert lectures.deja_lu(cle) is None, cle
    # le séjour est relu frais : le mot rattaché y est
    _mots(c, sejour={a: [mot("m9", "Neuf", [("p-alice", "Alice Martin")], place="main")]})
    assert maitre.get(f"/api/sejours/{a}/livre-or").json()["mots"][0]["cle"] == "m9"


def test_le_journal_dit_le_geste_et_jamais_le_texte_du_mot(maitre, hote, livre):
    c, sid = livre["carnet"], livre["ids"]["alice"]
    _mots(c, sans=[mot("abcdef0123456789", TEXTE, [("p-alice", "Alice Martin")])])
    assert hote.put("/api/livre-or/abcdef0123456789/sejour", json={"sejour_id": sid, "cles": []}).status_code == 200
    ligne = _journal(maitre)[0]
    assert ligne["service"] == "carnet" and ligne["origine"] == "ecran"
    assert "rattaché" in ligne["phrase"] and "par Hôte d'essai" in ligne["phrase"] and "hote" not in ligne["phrase"]
    assert "abcdef0123" in ligne["detail"] and f"Séjour n° {sid[-6:]}" in ligne["detail"]       # le repère, replié dans le détail
    assert "Chambre bleue" in ligne["phrase"] and sid not in ligne["phrase"]                   # le séjour se reconnaît par sa chambre
    assert all("secret" not in str(e) and "Alice" not in str(e) for e in _journal(maitre))


# ---------------------------------------------------------------- propositions de séjours

def _prop(client, **q):
    params = [(k, v) for k, valeurs in q.items() for v in (valeurs if isinstance(valeurs, list) else [valeurs])]
    return client.get("/api/livre-or/propositions", params=params).json()["sejours"]


def test_propositions_seulement_les_sejours_accuses_signataire_puis_chambre(maitre, livre):
    ids = livre["ids"]
    r = _prop(maitre, personne="p-alice", nom="Alice Martin", chambre="bleue", le="2026-08-12")
    # Alice invitée (août) d'abord ; puis la chambre bleue : le séjour de mars (Bruno) puis le séjour à venir
    assert [s["id"] for s in r] == [ids["alice"], ids["bruno"], ids["avenir"]]
    assert r[0]["raison"] == "signataire invité" and r[1]["raison"] == "même chambre"
    assert r[0]["chambre_nom"] == "Chambre bleue" and r[0]["invites"] == ["Alice Martin"]
    tous = {s["id"] for s in _prop(maitre, q="2026")}
    assert ids["non_annonce"] not in tous and ids["annule"] not in tous       # ni non reçu par carnet, ni annulé
    assert ids["lea"] in tous


def test_propositions_chambre_aux_dates_les_plus_proches(maitre, livre):
    ids, reg, ann = livre["ids"], livre["registre"], livre["annonces"]
    proche = _passe(reg, "bleue", "2026-09-01", "2026-09-03", ["Yann Roux"])
    ann.tour(tout=True)
    r = _prop(maitre, chambre="bleue", le="2026-09-05")
    assert [s["id"] for s in r][:2] == [proche, ids["alice"]]               # 2 jours du départ, puis 22 jours
    assert ids["lea"] not in [s["id"] for s in r]                           # autre chambre, sans recherche : absente


def test_propositions_signataire_par_nom_quand_l_invite_est_en_nom_libre(maitre, livre):
    r = _prop(maitre, personne="p-lea", nom="Léa Morel", chambre="bleue", le="2026-08-12")
    assert r[0]["id"] == livre["ids"]["lea"] and r[0]["raison"] == "signataire invité"


def test_propositions_recherche_par_nom_ou_date_et_sauf(maitre, livre):
    ids = livre["ids"]
    assert [s["id"] for s in _prop(maitre, q="LEA")] == [ids["lea"]]               # sans accents ni casse
    assert [s["id"] for s in _prop(maitre, q="marais")] == [ids["avenir"]]
    assert {s["id"] for s in _prop(maitre, q="12/08/2026")} == {ids["alice"], ids["lea"]}   # un jour dans le séjour
    assert [s["id"] for s in _prop(maitre, q="2027-03-12")] == [ids["avenir"]]
    assert {s["id"] for s in _prop(maitre, q="03/2026")} == {ids["bruno"]}
    assert ids["alice"] not in [s["id"] for s in _prop(maitre, q="alice", sauf=ids["alice"])]
    assert _prop(maitre, q="personne-inconnue") == []


# ---------------------------------------------------------------- le vrai client de carnet

class Ouvreur:
    def __init__(self, caps=("livre-or-rangement",)):
        self.demandes, self.caps, self.refus = [], list(caps), None

    def __call__(self, req, timeout=0):
        self.demandes.append((req.get_method(), req.full_url, req.headers.get("Authorization"),
                              json.loads(req.data) if req.data else None))
        if self.refus:
            raise urllib.error.HTTPError(req.full_url, self.refus, "x", {}, io.BytesIO(b'{"detail": "Mot inconnu."}'))
        if req.full_url.endswith("/health"):
            return io.BytesIO(json.dumps({"ok": True, "capacites": self.caps}).encode())
        return io.BytesIO(json.dumps({"supprimes": 2, "message": "Supprimé."}).encode())


def test_vrai_client_adresses_corps_et_capacites():
    o = Ouvreur()
    t = [100.0]
    c = Carnet(lambda: "http://carnet.essai:8096/", lambda: "jeton-commun", ouvrir=o, horloge=lambda: t[0])
    assert c.capacites() == ["livre-or-rangement"] and c.capacites() == ["livre-or-rangement"]
    assert len(o.demandes) == 1                                                   # gardé une minute
    t[0] += 61
    o.caps = []
    assert c.capacites() == [] and len(o.demandes) == 2
    c.mot_rattacher("c-1", "sej-1", "hote", ["c-1", "c-2"])
    c.mot_rattacher("c-1", None, "maitre", [])
    c.mot_retour_automatique("c-1", "hote")
    c.mot_changer_signataire("c-1", "c-2", "p-b", "maitre")
    assert c.mot_supprimer("c-1", ["c-1", "c-2"], "maitre") == {"supprimes": 2, "message": "Supprimé."}
    base = "http://carnet.essai:8096/registre/livre-or/c-1"
    assert [(m, u, b) for m, u, _, b in o.demandes[2:]] == [
        ("PUT", base + "/sejour", {"sejour_id": "sej-1", "auteur": "hote", "cles_attendues": ["c-1", "c-2"]}),
        ("PUT", base + "/sejour", {"sejour_id": None, "auteur": "maitre", "cles_attendues": []}),
        ("DELETE", base + "/sejour?auteur=hote", None),
        ("PUT", base + "/signataire", {"ancienne_cle": "c-2", "personne_id": "p-b", "auteur": "maitre"}),
        ("DELETE", base + "?cles=c-1%2Cc-2&auteur=maitre", None)]
    assert all(d[2] == "Bearer jeton-commun" for d in o.demandes)


def test_vrai_client_la_cle_est_encodee_et_le_refus_porte_son_statut():
    from app.carnet import ErreurCarnet
    o = Ouvreur()
    c = Carnet(lambda: "http://carnet.essai:8096", lambda: "jeton", ouvrir=o)
    c.mot_supprimer("a/b c", [], "maitre")
    assert o.demandes[-1][1].startswith("http://carnet.essai:8096/registre/livre-or/a%2Fb%20c?")
    o.refus = 404
    with pytest.raises(ErreurCarnet) as e:
        c.mot_supprimer("c-1", ["c-1"], "maitre")
    assert e.value.statut == 404 and str(e.value) == "Mot inconnu."
