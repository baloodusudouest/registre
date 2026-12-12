"""0.7.0, tranches 1 et 2 : reprise des calendriers de HA, marqueur, rattachement, « test », annonces repris/test,
lecture seule (critères 1 à 4 et 8 du dossier, 10)."""
import json

import pytest
from fastapi.testclient import TestClient

from app import main
from app.annonces import EN_ATTENTE_VERSION
from app.ha import poser_marqueur
from app.reprise import Evenement, classer, evenements_a_verifier, invites_a_rattacher
from app.sejours import Chevauchement
from tests.conftest import CHAMBRES, MDP, _assembler

CAL = {"bleue": "calendar.chambre_bleue", "verte": "calendar.chambre_verte", "jaune": "calendar.chambre_jaune"}
TROIS = CHAMBRES + [{"cle": "jaune", "nom": "Chambre jaune", "lits": 1, "calendrier": "calendar.chambre_jaune",
                     "tableau": "invites/jaune"}]


@pytest.fixture
def trois(tmp_path):
    (tmp_path / "chambres.json").write_text(json.dumps(TROIS), encoding="utf-8")
    return _assembler(tmp_path)


def _faux_ha(ha):
    """Trois chambres, 22 évènements d'avant Registre : doublons « un par personne », un répété, un à heure donnée,
    un titre vide, un de cinq noms. Rend le nombre d'évènements qui doivent devenir des séjours."""
    b, v, j = CAL["bleue"], CAL["verte"], CAL["jaune"]
    # bleue (2 lits) : le même séjour noté une fois par personne
    ha.ajouter_evenement(b, "Alice Martin (10-14/02)", "2027-02-10", "2027-02-15", description="Chez Alice\nbaignoire")
    ha.ajouter_evenement(b, "Bruno Petit (10-14/02)", "2027-02-10", "2027-02-15")
    ha.ajouter_evenement(b, "Chloé Durand", "2027-01-05", "2027-01-09")
    ha.ajouter_evenement(b, "Alice Martin & Bruno Petit (08-12/03)", "2027-03-08", "2027-03-13")       # en cours
    ha.ajouter_evenement(b, "Dora Lenoir", "2027-02-10", "2027-02-15")                  # 3e sur 2 lits : chevauche
    ha.ajouter_evenement(b, "Eli Roux (20/03)", "2027-03-20", "2027-03-22")             # à venir
    ha.ajouter_evenement(b, "Fanny Gil", "2027-04-02", "2027-04-05", rrule="FREQ=WEEKLY")   # répété
    ha.ajouter_evenement(b, "Gus Noir", "2027-04-10", "2027-04-11", heure=True)         # à heure donnée
    ha.ajouter_evenement(b, "  ", "2027-04-12", "2027-04-13")                            # titre vide
    ha.ajouter_evenement(b, "A1 & B2 & C3 & D4 & E5", "2027-04-14", "2027-04-16")       # cinq noms
    # verte (1 lit)
    for i, (a, f) in enumerate((("2026-06-01", "2026-06-04"), ("2026-07-10", "2026-07-13"), ("2026-12-20", "2026-12-23"),
                                ("2027-03-09", "2027-03-12"), ("2027-05-01", "2027-05-04"))):
        ha.ajouter_evenement(v, f"Léa Morel {i} ({a[8:]}/{a[5:7]})", a, f)
    ha.ajouter_evenement(v, "Inès Bonnet", "2026-06-02", "2026-06-03")                   # chevauche le 1er : 1 seul lit
    # jaune (1 lit)
    for i, (a, f) in enumerate((("2025-08-01", "2025-08-05"), ("2025-09-01", "2025-09-02"), ("2026-01-10", "2026-01-12"),
                                ("2027-06-01", "2027-06-08"))):
        ha.ajouter_evenement(j, f"Noé Garnier {i}", a, f)
    ha.ajouter_evenement(j, "Ouvert  ", "2027-07-01", "2027-07-02", heure=True)         # à heure donnée
    return 16        # séjours attendus (bleue 5 + verte 5 + jaune 4 + 2 : voir test)


def _sejours(reg):
    return reg.base.lignes("SELECT * FROM sejours ORDER BY chambre, arrivee, lit")


def test_reprise_cree_les_bons_sejours_et_classe_les_douteux(trois):
    reg, ha, rep = trois["registre"], trois["ha"], main.ETAT["reprise"]
    _faux_ha(ha)
    r = rep.executer()
    ss = {(s["chambre"], s["arrivee"], s["lit"]) for s in _sejours(reg)}
    # les deux évènements « un par personne » : lit 1 puis lit 2
    assert ("bleue", "2027-02-10", 1) in ss and ("bleue", "2027-02-10", 2) in ss
    alice = reg.base.ligne("SELECT id FROM sejours WHERE chambre = 'bleue' AND arrivee = '2027-02-10' AND lit = 1")
    s = reg.sejour(alice["id"], complet=True)
    assert s["repris"] is True and s["etat"] == "termine" and s["historique"][0]["auteur"] == "reprise"
    assert s["invites"] == [{"nom": "Alice Martin", "personne_id": "p-alice"}]           # suffixe retiré, relié à carnet
    # un évènement à deux noms = un séjour à deux invités
    deux = reg.base.ligne("SELECT id, etat FROM sejours WHERE chambre = 'bleue' AND arrivee = '2027-03-08'")
    assert deux["etat"] == "en_cours" and [i["nom"] for i in reg.sejour(deux["id"])["invites"]] == ["Alice Martin", "Bruno Petit"]
    futur = reg.base.ligne("SELECT etat FROM sejours WHERE arrivee = '2027-03-20'")
    assert futur["etat"] == "reserve"
    # les douteux ne deviennent jamais des séjours
    raisons = {v["titre"].strip(): v["raison"] for v in evenements_a_verifier(trois["registre"].base)}
    assert "répété" in raisons["Fanny Gil"] and "heure donnée" in raisons["Gus Noir"]
    assert raisons[""].startswith("Titre vide") and "Plus de 4 noms" in raisons["A1 & B2 & C3 & D4 & E5"]
    assert raisons["Dora Lenoir"].startswith("Chevauchement") and raisons["Inès Bonnet"].startswith("Chevauchement")
    assert reg.base.ligne("SELECT 1 FROM sejours WHERE ha_uid IS NULL") is None          # tous repris
    assert r["crees"] == 14 and r["chevauchements"] == 2 and r["a_verifier"] == 7
    assert len(_sejours(reg)) == 14
    # carnet : Alice et Bruno reliés ; les autres noms sont à rattacher
    noms_a_rattacher = {i["nom"] for i in invites_a_rattacher(reg.base)}
    assert "Alice Martin" not in noms_a_rattacher and "Chloé Durand" in noms_a_rattacher


def test_relancer_ne_double_rien_meme_apres_un_plantage(trois):
    reg, ha, rep = trois["registre"], trois["ha"], main.ETAT["reprise"]
    _faux_ha(ha)
    compte = []

    def plante(s):
        compte.append(s["id"])
        if len(compte) == 5:
            raise RuntimeError("plantage simulé")
    rep.apres_creation = plante
    with pytest.raises(RuntimeError):
        rep.executer()
    assert len(_sejours(reg)) == 5                       # le cinquième est créé, son marqueur pas encore posé
    rep.apres_creation = None
    rep.executer()
    assert len(_sejours(reg)) == 14
    rep.executer()                                       # relance à vide
    assert len(_sejours(reg)) == 14
    cles = reg.base.lignes("SELECT ha_calendrier, ha_uid, ha_debut FROM sejours")
    assert len({tuple(c.values()) for c in cles}) == 14
    # le séjour du plantage a reçu son marqueur à la relance
    assert all(any(l.strip() == f"registre:{s['id']}" for l in e["description"].splitlines())
               for s in _sejours(reg) for e in ha.evenements_de(s["ha_calendrier"]) if e["uid"] == s["ha_uid"])


def test_la_cle_unique_refuse_un_doublon_meme_en_direct(trois):
    import sqlite3
    reg = trois["registre"]
    cle = ("calendar.chambre_bleue", "u1", "2027-03-12")
    reg.reprendre("bleue", *map(__import__("datetime").date.fromisoformat, ("2027-03-12", "2027-03-13")),
                  [{"nom": "Zoé"}], cle)
    with pytest.raises(sqlite3.IntegrityError):
        reg.base.executer("INSERT INTO sejours (id, chambre, lit, arrivee, depart, etat, cree_par, cree_le, maj_le, "
                          "ha_calendrier, ha_uid, ha_debut) VALUES ('X', 'verte', 1, '2027-03-12', '2027-03-13', "
                          "'reserve', 'x', 'x', 'x', ?, ?, ?)", cle)


def test_marqueur_garde_le_titre_ajoute_une_ligne_et_ne_touche_pas_aux_series(trois):
    ha = trois["ha"]
    cal = CAL["bleue"]
    u1 = ha.ajouter_evenement(cal, "Alice Martin (10-14/02)", "2027-02-10", "2027-02-15", description="Chez Alice\nbaignoire")
    u2 = ha.ajouter_evenement(cal, "Série", "2027-04-02", "2027-04-05", rrule="FREQ=WEEKLY")
    u3 = ha.ajouter_evenement(cal, "À heure", "2027-04-10", "2027-04-11", heure=True)
    evs = {e["uid"]: e for e in ha.evenements_de(cal)}
    assert poser_marqueur(ha, cal, evs[u1], "SEJ1") == "pose"
    e = {e["uid"]: e for e in ha.evenements_de(cal)}[u1]
    assert e["summary"] == "Alice Martin (10-14/02)"                       # titre d'origine, suffixe compris
    assert e["description"] == "Chez Alice\nbaignoire\nregistre:SEJ1"      # une seule ligne ajoutée
    assert e["start"] == {"date": "2027-02-10"} and e["end"] == {"date": "2027-02-15"}
    assert poser_marqueur(ha, cal, e, "SEJ1") == "deja"
    assert poser_marqueur(ha, cal, evs[u2], "SEJ2") == "repete" and poser_marqueur(ha, cal, evs[u3], "SEJ3") == "heure"
    d = {e["uid"]: e for e in ha.evenements_de(cal)}
    assert d[u2]["description"] == "" and d[u3]["description"] == ""
    assert [a for a in ha.appels if a[0] == "modifier_evenement"] == [("modifier_evenement", cal, u1)]


def test_evenement_au_marqueur_connu_n_est_pas_repris_deux_fois(trois):
    """Un évènement que Registre a écrit lui-même (marqueur d'un de ses séjours) n'est pas repris."""
    reg, ha, ann = trois["registre"], trois["ha"], trois["annonces"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-14", [{"nom": "Alice Martin", "personne_id": "p-alice"}], "maitre")
    ann.tour()
    assert len(ha.evenements_de(CAL["bleue"])) == 1
    main.ETAT["reprise"].executer()
    assert len(_sejours(reg)) == 1 and reg.sejour(s["id"])["repris"] is False
    ha.ajouter_evenement(CAL["bleue"], "Inconnu", "2027-05-01", "2027-05-03", description="registre:INCONNU")
    main.ETAT["reprise"].executer()
    assert any("ne connaît pas" in v["raison"] for v in evenements_a_verifier(reg.base))


def test_chevauchement_avec_un_sejour_termine_signale_jamais_fusionne(trois):
    reg, ha = trois["registre"], trois["ha"]
    vieux = reg.creer("verte", "2027-01-05", "2027-01-08", [{"nom": "Vieux Séjour"}], "maitre", etat_force="termine")
    ha.ajouter_evenement(CAL["verte"], "Nouveau Venu", "2027-01-07", "2027-01-10")
    r = main.ETAT["reprise"].executer()
    assert r["chevauchements"] == 1 and r["crees"] == 0
    assert len(_sejours(reg)) == 1 and reg.sejour(vieux["id"])["invites"][0]["nom"] == "Vieux Séjour"
    ev = evenements_a_verifier(reg.base)
    assert len(ev) == 1 and ev[0]["raison"].startswith("Chevauchement")
    with pytest.raises(Chevauchement):
        from datetime import date
        reg.reprendre("verte", date(2027, 1, 6), date(2027, 1, 7), [{"nom": "X"}], ("c", "u", "d"))


def test_ha_en_panne_une_chambre_ne_bloque_pas_les_autres(trois):
    ha = trois["ha"]
    ha.ajouter_evenement(CAL["verte"], "Léa Morel", "2026-06-01", "2026-06-04")
    vrai = ha.evenements

    def evenements(cal, d, f):
        if cal == CAL["bleue"]:
            from app.ha import ErreurHA
            raise ErreurHA("HA muet pour la bleue")
        return vrai(cal, d, f)
    ha.evenements = evenements
    r = main.ETAT["reprise"].executer()
    assert r["crees"] == 1 and r["erreurs"] and r["erreurs"][0]["chambre"] == "bleue"


def test_le_nom_n_est_relie_que_s_il_est_sur(trois):
    carnet = trois["carnet"]
    carnet.gens["p-alice2"] = {"nom": "Alice  MARTIN", "prenom": "Alice", "immich_id": ""}     # homonyme : ambigu
    trois["ha"].ajouter_evenement(CAL["verte"], "Alice Martin", "2026-06-01", "2026-06-04")
    trois["ha"].ajouter_evenement(CAL["jaune"], "bruno PETIT", "2026-06-01", "2026-06-04")
    main.ETAT["reprise"].executer()
    reg = trois["registre"]
    noms = {i["nom"]: i["personne_id"] for s in _sejours(reg) for i in reg.sejour(s["id"])["invites"]}
    assert noms == {"Alice Martin": "", "bruno PETIT": "p-bruno"}


def test_classement_directement():
    def ev(**kw):
        brut = {"uid": "u", "summary": "Alice", "start": {"date": "2027-03-01"}, "end": {"date": "2027-03-03"}, **kw}
        e = Evenement("calendar.x", "x", brut)
        classer(e, set())
        return e
    assert ev().raison == "" and ev().noms == ["Alice"]
    assert "Dates illisibles" in ev(end={"date": "2027-03-01"}).raison
    assert "identifiant" in ev(uid="").raison
    assert "répété" in ev(recurrence_id="x").raison
    assert "heure donnée" in ev(start={"dateTime": "2027-03-01T10:00:00"}, end={"dateTime": "2027-03-01T11:00:00"}).raison


# ---------------------------------------------------------------- rattacher, test, habitué, annonces

def _repris_termine(reg, nom="Chloé Durand", pid=""):
    from datetime import date
    s = reg.reprendre("bleue", date(2027, 1, 5), date(2027, 1, 8), [{"nom": nom, "personne_id": pid}],
                      ("calendar.chambre_bleue", "u-" + nom, "2027-01-05"))
    return reg.sejour(s["id"], complet=True)


def test_rattacher_un_invite_sur_un_sejour_termine(maison_essai):
    reg, ann, ap = maison_essai["registre"], maison_essai["annonces"], maison_essai["applis"]
    s = _repris_termine(reg)
    assert s["etat"] == "termine" and s["version"] == 1
    ann.tour(tout=True)
    r = reg.rattacher_invite(s["id"], "hote", 1, "p-bruno")
    assert r["version"] == 2 and r["invites"][0] == {"nom": "Chloé Durand", "personne_id": "p-bruno"}
    h = reg.sejour(s["id"], complet=True)["historique"][-1]
    assert h["quoi"] == "invite_rattache" and h["auteur"] == "hote"
    ann.tour(tout=True)
    for nom in ("gazette", "sillage", "carnet"):
        assert ap[nom].recus[s["id"]]["version"] == 2 and ap[nom].recus[s["id"]]["repris"] is True
    from app.sejours import Refus
    with pytest.raises(Refus):
        reg.rattacher_invite(s["id"], "hote", 1, "p-alice")        # déjà relié
    with pytest.raises(Refus):
        reg.rattacher_invite(s["id"], "hote", 9, "p-alice")


def test_repris_jamais_annonce_au_calendrier_ni_aux_jetons(maison_essai):
    reg, ann, ha = maison_essai["registre"], maison_essai["annonces"], maison_essai["ha"]
    s = _repris_termine(reg)
    ann.tour(tout=True)
    abonnes = {l["abonne"] for l in reg.base.lignes("SELECT abonne FROM envois WHERE sejour_id = ?", (s["id"],))}
    assert abonnes == {"gazette", "sillage", "carnet"}
    assert ha.appels == [] and ha.evenements_de("calendar.chambre_bleue") == []
    etat = {e["abonne"]: e for e in ann.etat_sejour(s["id"])}
    assert etat["calendrier"]["non_concerne"] and etat["jetons"]["non_concerne"] and etat["gazette"]["a_jour"]
    reg.rattacher_invite(s["id"], "maitre", 1, "p-bruno")
    assert {l["abonne"] for l in reg.base.lignes("SELECT abonne FROM envois WHERE sejour_id = ?", (s["id"],))} == abonnes


def test_marquer_test_et_inverse_sur_un_sejour_termine(maison_essai):
    reg, ann, ap = maison_essai["registre"], maison_essai["annonces"], maison_essai["applis"]
    s = _repris_termine(reg)
    ann.tour(tout=True)
    assert reg.annonce(s["id"])["test"] is False and reg.annonce(s["id"])["repris"] is True
    t = reg.marquer_test(s["id"], "maitre", True)
    assert t["test"] is True and t["version"] == 2 and t["etat"] == "termine"
    assert reg.marquer_test(s["id"], "maitre", True)["version"] == 2                  # sans effet
    ann.tour(tout=True)
    assert ap["gazette"].recus[s["id"]]["test"] is True and ap["gazette"].recus[s["id"]]["version"] == 2
    t = reg.marquer_test(s["id"], "hote", False)
    assert t["test"] is False and t["version"] == 3
    assert [h["quoi"] for h in reg.sejour(s["id"], complet=True)["historique"][-2:]] == ["test", "test_retire"]
    # drapeaux recopiés dans CHAQUE version
    assert reg.annonce(s["id"])["repris"] is True


def test_habitue_ne_compte_ni_repris_ni_test(maison_essai):
    reg = maison_essai["registre"]
    _repris_termine(reg, "Alice Martin", "p-alice")
    assert reg.habitue("p-alice") is False
    vrai = reg.creer("verte", "2027-01-05", "2027-01-08", [{"nom": "Alice Martin", "personne_id": "p-alice"}], "maitre",
                     etat_force="termine")
    assert reg.habitue("p-alice") is True
    reg.marquer_test(vrai["id"], "maitre", True)
    assert reg.habitue("p-alice") is False
    reg.marquer_test(vrai["id"], "maitre", False)
    assert reg.habitue("p-alice") is True


def test_abonne_trop_ancien_ne_recoit_aucune_annonce_repris_ou_test(maison_essai):
    reg, ann, ap = maison_essai["registre"], maison_essai["annonces"], maison_essai["applis"]
    t = [1_000_000.0]
    ann.horloge = lambda: t[0]
    for a in ap.values():
        a.capacites_annoncees = []                                        # applis pas encore à jour
    normal = reg.creer("verte", "2027-03-12", "2027-03-13", [{"nom": "Zoé"}], "maitre")
    s = _repris_termine(reg)
    ann.tour()
    assert normal["id"] in ap["gazette"].recus and s["id"] not in ap["gazette"].recus      # le vrai séjour passe
    assert all(s["id"] not in a.recus for a in ap.values()) and all(a.livraisons == 1 for a in ap.values())
    envoi = reg.base.ligne("SELECT * FROM envois WHERE abonne = 'gazette' AND sejour_id = ?", (s["id"],))
    assert envoi["derniere_erreur"] == EN_ATTENTE_VERSION and envoi["tentatives"] == 0
    t[0] += 7200                                                          # deux heures : toujours pas d'alerte
    assert ann.non_recues() == []
    attente = ann.en_attente_de_version()
    assert attente["nombre"] == 1 and {a["libelle"] for a in attente["abonnes"]} == {"Gazette", "Sillage", "Carnet"}
    # un séjour test attend aussi, sans bloquer les autres
    reg.marquer_test(normal["id"], "maitre", True)
    ann.tour()
    assert ap["gazette"].recus[normal["id"]]["version"] == 1
    for a in ap.values():
        a.capacites_annoncees = ["repris", "test"]
    t[0] += 600
    ann.tour()
    assert all(a.recus[s["id"]]["repris"] and a.recus[normal["id"]]["test"] for a in ap.values())
    assert ann.en_attente_de_version()["nombre"] == 0


def test_les_sejours_non_repris_passent_devant_et_les_repris_partent_par_lots(maison_essai):
    reg, ann, ap = maison_essai["registre"], maison_essai["annonces"], maison_essai["applis"]
    from datetime import date
    ann.lot_repris = 2
    for i in range(5):
        reg.reprendre("bleue", date(2026, 1, 1 + 2 * i), date(2026, 1, 2 + 2 * i), [{"nom": f"R{i}"}],
                      ("calendar.chambre_bleue", f"u{i}", f"2026-01-{1 + 2 * i:02d}"))
    vrai = reg.creer("verte", "2027-03-12", "2027-03-13", [{"nom": "Zoé"}], "maitre")
    assert ann.tour(tout=True) == {"livrees": 5 + 2, "ratees": 0}         # les 5 abonnés du vrai séjour, puis 2 repris
    assert all(vrai["id"] in a.recus for a in ap.values())
    assert sum(1 for a in ap.values() for _ in a.recus) == 3 + 2 and ap["gazette"].livraisons == 2
    for _ in range(20):
        ann.tour(tout=True)
    assert all(len(a.recus) == 6 for a in ap.values())


def test_sillage_ignore_le_chemin_d_un_sejour_repris_ou_test(maison_essai):
    reg, ann, ap = maison_essai["registre"], maison_essai["annonces"], maison_essai["applis"]
    ap["sillage"].apres = main._noter_page_sillage
    ap["sillage"].reponse = {"chemin": "/invite/bleue"}
    vrai = reg.creer("bleue", "2027-03-12", "2027-03-14", [{"nom": "Zoé"}], "maitre")
    ann.tour()
    assert main._page_sillage("bleue") == "/invite/bleue"
    ap["sillage"].reponse = {"chemin": ""}                                # l'accusé d'un séjour test ou repris
    s = _repris_termine(reg)
    reg.marquer_test(vrai["id"], "maitre", True)
    ann.tour(tout=True)
    assert main._page_sillage("bleue") == "/invite/bleue"
    assert s["repris"]


# ---------------------------------------------------------------- lecture seule : aucune écriture

def test_lecture_seule_aucune_ecriture(lecture_seule, tmp_path):
    reg, ha, ap = lecture_seule["registre"], lecture_seule["ha"], lecture_seule["applis"]
    ha.ajouter_evenement(CAL["bleue"], "Alice Martin", "2027-02-10", "2027-02-15")
    s = _repris_termine(reg, "Chloé Durand")                       # état de départ posé hors de l'API
    lecture_seule["annonces"].tour(tout=True)
    ap["gazette"].pages["/registre/personnes/p-alice/prochain"] = {"journal": "gazette", "numero": None, "force": False}

    def instantane():
        return (reg.base.lignes("SELECT * FROM sejours"), reg.base.lignes("SELECT * FROM historique"),
                reg.base.lignes("SELECT * FROM envois"), reg.base.lignes("SELECT * FROM journal_ecritures"),
                reg.base.lignes("SELECT * FROM invites"), reg.base.lignes("SELECT * FROM evenements_a_verifier"),
                json.dumps(ha.calendriers, sort_keys=True), [a.ecritures for a in ap.values()], list(ha.appels))
    avant = instantane()
    with TestClient(main.app) as c:
        assert c.post("/api/connexion", json={"mot_de_passe": MDP}).status_code == 200
        reponses = [c.post("/api/reprise", json={}), c.post(f"/api/sejours/{s['id']}/test", json={"test": True}),
                    c.post(f"/api/sejours/{s['id']}/rattacher", json={"rang": 1, "personne_id": "p-bruno"}),
                    c.put("/api/personnes/p-alice/prochain", json={"journal": "recidive", "numero": 5}),
                    c.post("/api/evenements-a-verifier/1/ecarter")]
        assert [r.status_code for r in reponses] == [409] * 5, [r.text for r in reponses]
        assert all("lecture seule" in r.json()["detail"] for r in reponses)
        # la lecture reste permise
        assert c.get("/api/reprise").status_code == 200 and c.get("/api/annuaire").status_code == 200
        assert c.get("/api/personnes/p-alice/prochain").json()["prochain"]["journal"] == "gazette"
    with pytest.raises(Exception):
        main.ETAT["reprise"].executer()
    assert instantane() == avant


def test_droits_de_la_reprise(client):
    assert client.post("/api/connexion", json={"mot_de_passe": "code-hote-essai"}).status_code == 200
    assert client.post("/api/reprise", json={}).status_code == 403 and client.get("/api/reprise").status_code == 403


def test_reprise_par_l_api_puis_a_traiter(maitre, maison_essai):
    ha = maison_essai["ha"]
    ha.ajouter_evenement(CAL["bleue"], "Chloé Durand", "2027-01-05", "2027-01-09")
    ha.ajouter_evenement(CAL["bleue"], "Fanny Gil", "2027-04-02", "2027-04-05", rrule="FREQ=WEEKLY")
    r = maitre.post("/api/reprise", json={"depuis": "2020-01-01"})
    assert r.status_code == 200 and r.json()["reprise"]["etat"] == "en_cours"
    assert maitre.post("/api/reprise", json={"depuis": "pas une date"}).status_code in (400, 409)
    main.ETAT["reprise"].attendre()
    etat = maitre.get("/api/reprise").json()["reprise"]
    assert etat["etat"] == "fini" and etat["rapport"]["crees"] == 1 and etat["rapport"]["a_verifier"] == 1
    tuiles = {t["id"]: t for t in maitre.get("/api/a-traiter").json()["tuiles"]}
    assert tuiles["evenements"]["nombre"] == 1 and tuiles["rattacher"]["nombre"] == 1
    assert tuiles["mots"]["lecture_seule"] is True
    badge = maitre.get("/health").json()["nombres"]["a_traiter"]
    assert badge == 2 + tuiles["version"]["nombre"]                  # la tuile en lecture seule ne compte pas
    eid = tuiles["evenements"]["elements"][0]["id"]
    assert maitre.post(f"/api/evenements-a-verifier/{eid}/ecarter").status_code == 200
    assert {t["id"]: t["nombre"] for t in maitre.get("/api/a-traiter").json()["tuiles"]}["evenements"] == 0
    main.ETAT["reprise"].executer()                                  # une relance ne ressort pas l'évènement écarté
    assert {t["id"]: t["nombre"] for t in maitre.get("/api/a-traiter").json()["tuiles"]}["evenements"] == 0


# ---------------------------------------------------------------- boucle pompier (12/12/2026) : décisions A, B, C et points d'Ultron

import sqlite3
from datetime import date

from app import dates
from app.abonnes import AbonneAppli
from app.lectures import Cache
from app.reprise import LectureSeuleEnCours


def _evs(ha, cal="bleue"):
    return {e["uid"]: e for e in ha.evenements_de(CAL[cal])}


def test_decision_a_un_sejour_en_cours_ou_a_venir_est_un_sejour_normal(trois):
    reg, ha, ann, ap = trois["registre"], trois["ha"], trois["annonces"], trois["applis"]
    passe = ha.ajouter_evenement(CAL["bleue"], "Chloé Durand", "2027-01-05", "2027-01-09")
    en_cours = ha.ajouter_evenement(CAL["bleue"], "Alice Martin", "2027-03-08", "2027-03-13", description="Chez Alice",
                                    location="Gîte du haut")
    futur = ha.ajouter_evenement(CAL["bleue"], "Eli Roux", "2027-04-20", "2027-04-22")
    main.ETAT["reprise"].executer()
    par_arrivee = {s["arrivee"]: reg.sejour(s["id"]) for s in _sejours(reg)}
    assert par_arrivee["2027-01-05"]["repris"] is True                        # arrivée ET départ passés seulement
    assert par_arrivee["2027-03-08"]["repris"] is False and par_arrivee["2027-03-08"]["etat"] == "en_cours"
    assert par_arrivee["2027-04-20"]["repris"] is False and par_arrivee["2027-04-20"]["etat"] == "reserve"
    nb_evenements = len(ha.evenements_de(CAL["bleue"]))
    ann.tour(tout=True)
    for sid in (par_arrivee["2027-03-08"]["id"], par_arrivee["2027-04-20"]["id"]):
        assert {l["abonne"] for l in reg.base.lignes("SELECT abonne FROM envois WHERE sejour_id = ?", (sid,))} == \
            {"calendrier", "jetons", "gazette", "sillage", "carnet"}
        assert all(a.recus[sid]["repris"] is False for a in ap.values())
    sid_passe = par_arrivee["2027-01-05"]["id"]
    assert {l["abonne"] for l in reg.base.lignes("SELECT abonne FROM envois WHERE sejour_id = ?", (sid_passe,))} == \
        {"gazette", "sillage", "carnet"}
    # l'abonné calendrier réutilise l'évènement d'origine : rien créé, rien recopié, description et lieu gardés
    assert len(ha.evenements_de(CAL["bleue"])) == nb_evenements
    assert not [a for a in ha.appels if a[0] == "creer_evenement"]
    e = _evs(ha)[en_cours]
    assert e["location"] == "Gîte du haut" and e["description"].splitlines()[0] == "Chez Alice"
    assert e["description"].splitlines()[-1] == f"registre:{par_arrivee['2027-03-08']['id']}"
    assert _evs(ha)[futur]["description"] == f"registre:{par_arrivee['2027-04-20']['id']}"      # marqueur sur les à venir
    assert _evs(ha)[passe]["description"].endswith(f"registre:{sid_passe}")                     # et sur les passés


def test_decision_a_jeton_existant_adopte_sinon_rien_cree_et_a_rattacher(trois):
    reg, ha, ann = trois["registre"], trois["ha"], trois["annonces"]
    ha.ajouter_evenement(CAL["bleue"], "Alice Martin", "2027-03-08", "2027-03-13")
    ha.ajouter_evenement(CAL["verte"], "Hugo Ferrand", "2027-03-20", "2027-03-22")
    # un jeton déjà présent dans HA pour la chambre bleue et exactement ces jours
    debut, fin = dates.periode_jeton(date(2027, 3, 8), date(2027, 3, 12))   # fin exclusive 13/03 = départ inclus 12/03
    ha.creer_jeton("Invités Bleue", "Chambre bleue 08-13/03 ancien", debut, fin, "invites/bleue", "uid-ancien-jeton")
    ha.appels.clear()
    main.ETAT["reprise"].executer()
    ann.tour(tout=True)
    bleue = reg.base.ligne("SELECT id FROM sejours WHERE chambre = 'bleue'")
    jetons = reg.sejour(bleue["id"], complet=True)["jetons"]
    assert [j["etat"] for j in jetons] == ["actif"] and len(ha.tokens) == 2          # adopté, pas recréé (l'ancien + celui de la verte)
    assert reg.base.ligne("SELECT uid FROM jetons WHERE sejour_id = ?", (bleue["id"],))["uid"] == "uid-ancien-jeton"
    # chambre verte : aucun jeton existant, jeton administrateur réglé → créé comme d'habitude
    verte = reg.base.ligne("SELECT id FROM sejours WHERE chambre = 'verte'")
    assert [j["etat"] for j in reg.sejour(verte["id"], complet=True)["jetons"]] == ["actif"] and len(ha.tokens) == 2


def test_decision_a_sans_jeton_administrateur_aucun_jeton_cree(trois):
    reg, ha, ann = trois["registre"], trois["ha"], trois["annonces"]
    ha.admin = False
    ha.ajouter_evenement(CAL["bleue"], "Alice Martin", "2027-03-08", "2027-03-13")
    main.ETAT["reprise"].executer()
    ann.tour(tout=True)
    assert ha.tokens == [] and not [a for a in ha.appels if a[0] == "creer_jeton"]
    assert reg.base.lignes("SELECT * FROM jetons") == []
    from app.reprise import jetons_a_rattacher
    assert len(jetons_a_rattacher(reg.base)) == 1
    ann.tour(tout=True)                                                           # rejouer ne change rien
    assert len(jetons_a_rattacher(reg.base)) == 1 and ha.tokens == []


def test_decision_b_deplacer_ou_annuler_suit_l_evenement_d_origine(trois):
    reg, ha, ann = trois["registre"], trois["ha"], trois["annonces"]
    u = ha.ajouter_evenement(CAL["bleue"], "Eli Roux (20/03)", "2027-03-20", "2027-03-23", description="Note perso",
                             location="Chez nous")
    serie = ha.ajouter_evenement(CAL["bleue"], "Série", "2027-05-01", "2027-05-03", rrule="FREQ=WEEKLY")
    main.ETAT["reprise"].executer()
    ann.tour(tout=True)
    s = reg.base.ligne("SELECT id FROM sejours WHERE chambre = 'bleue'")
    nb = len(ha.evenements_de(CAL["bleue"]))
    reg.modifier_dates(s["id"], "maitre", arrivee="2027-03-21", depart="2027-03-25")
    ann.tour(tout=True)
    e = _evs(ha)[u]
    assert (e["start"], e["end"]) == ({"date": "2027-03-21"}, {"date": "2027-03-26"})
    assert e["summary"] == "Eli Roux (20/03)" and e["location"] == "Chez nous"       # titre, lieu gardés
    assert e["description"].startswith("Note perso") and len(ha.evenements_de(CAL["bleue"])) == nb
    reg.annuler(s["id"], "hote")
    ann.tour(tout=True)
    assert u not in _evs(ha) and serie in _evs(ha)
    # une série répétée n'est jamais touchée, même rattachée par erreur à un séjour
    s2 = reg.creer("bleue", "2027-05-01", "2027-05-03", [{"nom": "Zoé"}], "maitre")
    reg.base.executer("UPDATE sejours SET ha_calendrier = ?, ha_uid = ?, ha_debut = '' WHERE id = ?",
                      (CAL["bleue"], serie, s2["id"]))
    ha.appels.clear()
    reg.annuler(s2["id"], "maitre")
    ann.tour(tout=True)
    assert serie in _evs(ha) and not [a for a in ha.appels if a[0] in ("supprimer_evenement", "modifier_evenement")]


def test_decision_b_evenement_d_origine_disparu_recree_une_fois(trois):
    reg, ha, ann = trois["registre"], trois["ha"], trois["annonces"]
    u = ha.ajouter_evenement(CAL["bleue"], "Eli Roux", "2027-03-20", "2027-03-23")
    main.ETAT["reprise"].executer()
    del ha.calendriers[CAL["bleue"]][u]
    ann.tour(tout=True)
    assert len(ha.evenements_de(CAL["bleue"])) == 1


def test_decision_c_copie_avant_la_reprise(trois):
    reg, ha = trois["registre"], trois["ha"]
    ha.ajouter_evenement(CAL["bleue"], "Chloé Durand", "2027-01-05", "2027-01-09")
    rapport = main.ETAT["reprise"].executer()
    copies = sorted(trois["cfg"].data.glob("registre-avant-reprise-*.db"))
    assert [c.name for c in copies] == [rapport["copie"]]
    cx = sqlite3.connect(copies[0])
    assert cx.execute("SELECT count(*) FROM sejours").fetchone()[0] == 0           # l'état d'AVANT la reprise
    assert cx.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    cx.close()
    assert len(_sejours(reg)) == 1


def test_decision_c_copie_ratee_la_reprise_est_refusee(maitre, maison_essai, tmp_path):
    ha = maison_essai["ha"]
    ha.ajouter_evenement(CAL["bleue"], "Chloé Durand", "2027-01-05", "2027-01-09")
    main.ETAT["reprise"].dossier = tmp_path / "dossier-absent"
    r = maitre.post("/api/reprise", json={})
    assert r.status_code == 409 and "Copie de registre.db impossible" in r.json()["detail"]
    assert main.ETAT["registre"].base.lignes("SELECT * FROM sejours") == [] and ha.appels == []
    with pytest.raises(Exception):
        main.ETAT["reprise"].executer()
    assert main.ETAT["registre"].base.lignes("SELECT * FROM sejours") == []


def test_point2_cle_unique_calendrier_uid_pour_un_evenement_non_repete(trois):
    reg, ha = trois["registre"], trois["ha"]
    u = ha.ajouter_evenement(CAL["bleue"], "Chloé Durand", "2027-01-05", "2027-01-09")
    main.ETAT["reprise"].executer()
    assert reg.base.ligne("SELECT ha_uid, ha_debut FROM sejours") == {"ha_uid": u, "ha_debut": ""}
    ha.calendriers[CAL["bleue"]][u]["start"] = {"date": "2027-01-06"}                # dates changées dans HA après coup
    ha.calendriers[CAL["bleue"]][u]["end"] = {"date": "2027-01-10"}
    main.ETAT["reprise"].executer()
    assert len(_sejours(reg)) == 1
    # une occurrence de série garde son début dans la clé
    occ = Evenement("calendar.x", "x", {"uid": "s", "summary": "S", "start": {"date": "2027-05-01"},
                                          "end": {"date": "2027-05-02"}, "recurrence_id": "r"})
    assert occ.cle == ("calendar.x", "s", "2027-05-01")


def test_point3_invite_deja_note_aux_memes_dates_jamais_un_doublon_sur_le_lit_2(trois):
    reg, ha = trois["registre"], trois["ha"]
    ha.ajouter_evenement(CAL["bleue"], "Alice Martin", "2027-01-05", "2027-01-09")
    ha.ajouter_evenement(CAL["bleue"], "ALICE  martin (5-8/01)", "2027-01-05", "2027-01-09")     # même nom normalisé
    ha.ajouter_evenement(CAL["bleue"], "Bruno Petit", "2027-01-05", "2027-01-09")                # autre personne : lit 2
    ha.ajouter_evenement(CAL["bleue"], "Alice Martin & Hugo", "2027-01-05", "2027-01-09")        # partage Alice
    r = main.ETAT["reprise"].executer()
    assert r["crees"] == 2 and r["doublons"] == 2 and {s["lit"] for s in _sejours(reg)} == {1, 2}
    assert [v["raison"][:15] for v in evenements_a_verifier(reg.base)] == ["Doublon probabl"] * 2
    # même personne_id sous un autre nom
    reg.creer("verte", "2027-02-01", "2027-02-03", [{"nom": "Mme M.", "personne_id": "p-alice"}], "maitre",
              etat_force="termine")
    ha.ajouter_evenement(CAL["verte"], "Alice Martin", "2027-02-01", "2027-02-04")
    r = main.ETAT["reprise"].executer()
    assert r["doublons"] == 3 and len([s for s in _sejours(reg) if s["chambre"] == "verte"]) == 1


def test_point4_le_lieu_est_recopie_par_le_marqueur(trois):
    ha = trois["ha"]
    u = ha.ajouter_evenement(CAL["bleue"], "Chloé Durand", "2027-01-05", "2027-01-09", location="Chez Chloé")
    main.ETAT["reprise"].executer()
    e = _evs(ha)[u]
    assert e["location"] == "Chez Chloé" and e["summary"] == "Chloé Durand" and e["description"].startswith("registre:")


def test_point7_un_echec_de_health_est_garde_soixante_secondes():
    appels = []
    t = [0.0]

    def ouvrir(req, timeout=0):
        appels.append(req.full_url)
        raise OSError("coupé")
    a = AbonneAppli("gazette", "Gazette", lambda: "http://gazette.exemple.test", lambda: "jeton", ouvrir=ouvrir,
                    horloge=lambda: t[0])
    for _ in range(3):
        with pytest.raises(RuntimeError):
            a.capacites()
    assert len(appels) == 1
    t[0] = 61
    with pytest.raises(RuntimeError):
        a.capacites()
    assert len(appels) == 2


def test_point8_lecture_seule_allumee_en_route_arrete_net(trois):
    ha = trois["ha"]
    for i in range(3):
        ha.ajouter_evenement(CAL["verte"], f"Léa Morel {i}", f"2026-0{i + 1}-01", f"2026-0{i + 1}-03")
    rep = main.ETAT["reprise"]
    drapeau = [False]
    rep.lecture_seule = lambda: drapeau[0]
    rep.apres_creation = lambda s: drapeau.__setitem__(0, True)
    ha.appels.clear()
    with pytest.raises(LectureSeuleEnCours):
        rep.executer()
    assert len(_sejours(trois["registre"])) == 1 and not [a for a in ha.appels if a[0] == "modifier_evenement"]


def test_point12_le_cache_purge_les_vieilles_entrees_a_chaque_ecriture():
    t = [0.0]
    c = Cache(duree_s=600, horloge=lambda: t[0])
    c.lire(("a",), lambda: 1)
    t[0] = 300
    c.lire(("b",), lambda: 2)
    assert c.deja_lu(("a",)) == 1
    t[0] = 700
    c.lire(("c",), lambda: 3)
    assert c.deja_lu(("a",)) is None and c.deja_lu(("b",)) == 2 and c.deja_lu(("c",)) == 3


def test_garder_en_nom_libre_sort_de_la_tuile(maitre, maison_essai):
    ha = maison_essai["ha"]
    ha.ajouter_evenement(CAL["bleue"], "Chloé Durand & Alice Martin", "2027-01-05", "2027-01-09")
    ha.ajouter_evenement(CAL["verte"], "Hugo Ferrand", "2027-03-20", "2027-03-22")
    main.ETAT["reprise"].executer()
    tuile = lambda: {t["id"]: t for t in maitre.get("/api/a-traiter").json()["tuiles"]}      # noqa: E731
    assert tuile()["rattacher"]["nombre"] == 2                                       # Chloé (passé) et Hugo (à venir)
    assert tuile()["jetons_rattacher"]["nombre"] == 0
    e = next(x for x in tuile()["rattacher"]["elements"] if x["nom"] == "Chloé Durand")
    assert maitre.post(f"/api/sejours/{e['sejour_id']}/nom-libre", json={"rang": e["rang"]}).status_code == 200
    assert tuile()["rattacher"]["nombre"] == 1
    assert maitre.post(f"/api/sejours/{e['sejour_id']}/nom-libre", json={"rang": e["rang"]}).status_code == 404
    assert maitre.get(f"/api/sejours/{e['sejour_id']}").json()["invites"][0]["personne_id"] == ""   # reste nom libre
    assert maitre.post(f"/api/sejours/{e['sejour_id']}/nom-libre", json={"rang": "x"}).status_code == 400


def test_jetons_a_rattacher_coche_et_lecture_seule(maitre, maison_essai):
    ha, ann = maison_essai["ha"], maison_essai["annonces"]
    ha.admin = False
    ha.ajouter_evenement(CAL["bleue"], "Alice Martin", "2027-03-08", "2027-03-13")
    main.ETAT["reprise"].executer()
    ann.tour(tout=True)
    t = {x["id"]: x for x in maitre.get("/api/a-traiter").json()["tuiles"]}["jetons_rattacher"]
    assert t["nombre"] == 1 and t["elements"][0]["noms"] == "Alice Martin"
    sid = t["elements"][0]["sejour_id"]
    assert maitre.post(f"/api/sejours/{sid}/jeton-rattache").status_code == 200
    assert maitre.post(f"/api/sejours/{sid}/jeton-rattache").status_code == 404
    assert {x["id"]: x["nombre"] for x in maitre.get("/api/a-traiter").json()["tuiles"]}["jetons_rattacher"] == 0


def test_lecture_seule_refuse_aussi_nom_libre_et_jeton_rattache(lecture_seule):
    with TestClient(main.app) as c:
        assert c.post("/api/connexion", json={"mot_de_passe": MDP}).status_code == 200
        assert c.post("/api/sejours/x/nom-libre", json={"rang": 1}).status_code == 409
        assert c.post("/api/sejours/x/jeton-rattache").status_code == 409
