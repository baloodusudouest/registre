"""0.7.0, tranches 3 et 4 : séjours passés, frise, chambres, personnes, Souvenirs (API). Chaque source répond seule."""
from datetime import date

import dataclasses

import pytest

from app import main
from tests.faux_carnet import mot

WEBP = b"RIFF\x08\x00\x00\x00WEBPVP8 "


def _passe(reg, chambre, a, d, noms, lit_pid=None, **kw):
    n = kw.pop("n", a)
    invites = [{"nom": nom, "personne_id": (lit_pid or {}).get(nom, "")} for nom in noms]
    s = reg.reprendre(chambre, date.fromisoformat(a), date.fromisoformat(d), invites,
                      (f"calendar.chambre_{chambre}", f"u-{chambre}-{n}-{noms[0]}", a))
    return s["id"]


@pytest.fixture
def peuple(maison_essai):
    reg = maison_essai["registre"]
    ids = {
        "alice1": _passe(reg, "bleue", "2026-08-10", "2026-08-14", ["Alice Martin"], {"Alice Martin": "p-alice"}),
        "bruno1": _passe(reg, "bleue", "2026-08-10", "2026-08-14", ["Bruno Petit"], {"Bruno Petit": "p-bruno"}),
        "alice2": _passe(reg, "verte", "2025-05-01", "2025-05-03", ["Alice Martin"], {"Alice Martin": "p-alice"}),
        "lea": _passe(reg, "verte", "2026-12-20", "2026-12-23", ["Léa Morel"]),
    }
    ids["futur"] = reg.creer("bleue", "2027-03-12", "2027-03-14", [{"nom": "Alice Martin", "personne_id": "p-alice"}],
                             "maitre")["id"]
    ids["encours"] = reg.creer("verte", "2027-03-09", "2027-03-11", [{"nom": "Hugo F"}], "maitre")["id"]
    return {**maison_essai, "ids": ids}


def test_passes_filtres_chambre_annee_et_recherche(maitre, peuple):
    r = maitre.get("/api/sejours/recherche?portee=passes").json()
    assert [s["id"] for s in r["sejours"]][0] == peuple["ids"]["lea"]            # du plus récent au plus ancien
    assert r["total"] == 4 and r["annees"] == [2026, 2025]
    assert all(s["etat"] == "termine" for s in r["sejours"])
    assert maitre.get("/api/sejours/recherche?portee=passes&chambre=verte").json()["total"] == 2
    assert maitre.get("/api/sejours/recherche?portee=passes&annee=2025").json()["total"] == 1
    # recherche par invité : sans accents ni casse, tous les états
    t = maitre.get("/api/sejours/recherche?q=ALICE").json()
    assert t["total"] == 3 and {s["etat"] for s in t["sejours"]} == {"termine", "reserve"}
    assert maitre.get("/api/sejours/recherche?q=lea").json()["total"] == 1
    assert maitre.get("/api/sejours/recherche?q=personne").json()["total"] == 0


def test_la_frise_recule(maitre, peuple):
    f = maitre.get("/api/frise").json()
    assert f["debut"] == "2027-03-09" and {s["id"] for s in f["sejours"]} == {peuple["ids"]["encours"], peuple["ids"]["futur"]}
    f2 = maitre.get("/api/frise?debut=2026-12-01&jours=29").json()
    assert [s["id"] for s in f2["sejours"]] == [peuple["ids"]["lea"]] and f2["sejours"][0]["etat"] == "termine"
    assert maitre.get("/api/frise?debut=n").status_code == 400


def test_tableau_des_chambres_une_ligne_par_sejour_lits_regroupes(maitre, peuple):
    t = {c["cle"]: c for c in maitre.get("/api/chambres/tableau?portee=passes").json()["chambres"]}
    bleue = t["bleue"]
    assert bleue["total"] == 1 and bleue["lits"] == 2
    ligne = bleue["lignes"][0]
    assert ligne["arrivee"] == "2026-08-10" and ligne["jours"] == 5
    assert ligne["lits"]["1"]["invites"][0]["nom"] == "Alice Martin" and ligne["lits"]["2"]["invites"][0]["nom"] == "Bruno Petit"
    verte = t["verte"]
    assert [l["arrivee"] for l in verte["lignes"]] == ["2026-12-20", "2025-05-01"]
    assert verte["lignes"][0]["lits"] == {"1": {**verte["lignes"][0]["lits"]["1"]}} and verte["lits"] == 1
    venir = {c["cle"]: c for c in maitre.get("/api/chambres/tableau?portee=venir").json()["chambres"]}
    assert venir["bleue"]["lignes"][0]["lits"]["2"] is None and venir["verte"]["lignes"][0]["lits"]["1"]["etat"] == "en_cours"
    maitre.post(f"/api/sejours/{peuple['ids']['alice1']}/test", json={"test": True})
    marque = maitre.get("/api/chambres/tableau?portee=passes").json()["chambres"][0]["lignes"][0]["lits"]["1"]
    assert marque["test"] is True and marque["repris"] is True


def test_annuaire_et_fiche_personne(maitre, peuple):
    gens = {p["nom"]: p for p in maitre.get("/api/annuaire").json()["personnes"]}
    assert gens["Alice Martin"]["relie"] and gens["Alice Martin"]["sejours"] == 3
    assert gens["Léa Morel"]["relie"] is False and gens["Léa Morel"]["cle"] == "n:lea morel"
    assert [p["nom"] for p in maitre.get("/api/annuaire?q=lea").json()["personnes"]] == ["Léa Morel"]
    f = maitre.get("/api/annuaire/fiche?cle=p:p-alice").json()
    assert sorted(s["quand"] for s in f["sejours"]) == ["a_venir", "passe", "passe"]
    assert maitre.get("/api/annuaire/fiche?cle=p:inconnu").status_code == 404
    assert maitre.get("/api/annuaire/fiche?cle=n:lea morel").json()["relie"] is False


def test_prochain_journal_lu_corrige_puis_relu(maitre, peuple):
    g = peuple["applis"]["gazette"]
    chemin = "/registre/personnes/p-alice/prochain"
    g.pages[chemin] = {"journal": "recidive", "numero": 5, "force": False}
    r = maitre.get("/api/personnes/p-alice/prochain").json()
    assert r["prochain"]["numero"] == 5 and r["erreur"] == "" and r["lu_le"]
    g.pages[chemin] = {"journal": "gazette", "numero": None, "force": False}
    assert maitre.get("/api/personnes/p-alice/prochain").json()["prochain"]["numero"] == 5            # cache de 10 min
    assert maitre.get("/api/personnes/p-alice/prochain?rafraichir=true").json()["prochain"]["journal"] == "gazette"
    for corps in ({"journal": "recidive", "numero": 1}, {"journal": "recidive", "numero": 100}, {"journal": "recidive"},
                  {"journal": "autre"}, {"journal": "recidive", "numero": True}):
        assert maitre.put("/api/personnes/p-alice/prochain", json=corps).status_code == 400, corps
    g.pages[chemin] = {"journal": "recidive", "numero": 7, "force": True}
    assert maitre.put("/api/personnes/p-alice/prochain", json={"journal": "recidive", "numero": 7}).status_code == 200
    assert g.ecritures == [("PUT", chemin, {"journal": "recidive", "numero": 7})]
    assert maitre.get("/api/personnes/p-alice/prochain").json()["prochain"]["numero"] == 7          # cache oublié
    assert maitre.put("/api/personnes/p-alice/prochain", json={"journal": None}).status_code == 200
    assert g.ecritures[-1][2] == {"journal": None}
    ecr = [e for e in peuple["registre"].base.lignes("SELECT * FROM journal_ecritures") if e["service"] == "gazette"]
    assert len(ecr) == 2 and all("Alice" not in e["quoi"] + e["detail"] for e in ecr)
    g.panne = True
    assert maitre.put("/api/personnes/p-alice/prochain", json={"journal": "gazette"}).status_code == 502


def test_hote_corrige_aussi_le_numero(client, peuple):
    assert client.post("/api/connexion", json={"mot_de_passe": "code-hote-essai"}).status_code == 200
    assert client.put("/api/personnes/p-alice/prochain", json={"journal": "gazette"}).status_code == 200
    assert client.post(f"/api/sejours/{peuple['ids']['alice1']}/test", json={"test": True}).status_code == 200
    assert client.get("/api/chambres/tableau").status_code == 200


def test_journaux_parus_et_pdf_relayes(maitre, peuple):
    g = peuple["applis"]["gazette"]
    g.pages["/registre/personnes/p-alice/journaux"] = [
        {"cle": "alice-gazette", "journal": "gazette", "numero": None, "sejour_id": "", "approuve_le": "2026-08-15", "pdf": "/registre/journaux/alice-gazette.pdf"},
        {"cle": "../x", "journal": "gazette", "numero": None, "sejour_id": "", "approuve_le": "", "pdf": "/y"}]
    g.pages["/registre/journaux/alice-gazette.pdf"] = (b"%PDF-1.4 essai", "application/pdf")
    r = maitre.get("/api/personnes/p-alice/journaux").json()
    assert [j["cle"] for j in r["journaux"]] == ["alice-gazette"] and r["journaux"][0]["pdf"] == "/api/journaux/alice-gazette.pdf"
    assert r["journaux"][0]["numero"] is None
    pdf = maitre.get("/api/journaux/alice-gazette.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and pdf.headers["content-type"] == "application/pdf"
    assert maitre.get("/api/journaux/..x.pdf").status_code == 404
    g.pages["/registre/journaux/alice-gazette.pdf"] = lambda: (_ for _ in ()).throw(RuntimeError("Gazette a répondu HTTP 503"))
    assert maitre.get("/api/journaux/alice-gazette.pdf").status_code == 502          # Chromium manque : bloc en panne
    g.panne = True
    r = maitre.get("/api/personnes/p-bruno/journaux").json()
    assert r["journaux"] == [] and "injoignable" in r["erreur"]


def test_alimentation_sans_plaisirs_ni_note(maitre, peuple):
    r = maitre.get("/api/personnes/p-alice/aliments").json()
    assert r["aliments"] == {"allergies": ["arachide"], "intolerances": [], "non_aimes": ["céleri"], "statut": "a_connaitre"}
    assert "chips" not in str(r) and "café" not in str(r)
    peuple["carnet"].panne = True
    assert maitre.get("/api/personnes/p-bruno/aliments").json()["aliments"] is None


# ---------------------------------------------------------------- Souvenirs

def test_souvenirs_livre_d_or_par_source(maitre, peuple):
    sid = peuple["ids"]["alice1"]
    peuple["carnet"].livres_or[sid] = [mot("c1", "Merci !", [("p-alice", "Alice Martin")], le="2026-08-10")]
    r = maitre.get(f"/api/sejours/{sid}/livre-or").json()
    assert r["mots"] == [{"cle": "c1", "cles": ["c1"], "message": "Merci !", "chambre": "", "le": "2026-08-10",
                          "signataires": [{"personne_id": "p-alice", "nom": "Alice Martin", "cle": "c1"}],
                          "place": "auto", "motif": ""}] and r["erreur"] == ""
    assert r["rangement"] == {"possible": True, "message": ""}
    # un séjour pas encore commencé n'a pas de souvenirs ; carnet qui ne connaît pas le séjour : message clair
    assert maitre.get(f"/api/sejours/{peuple['ids']['futur']}/livre-or").json()["mots"] == []
    inconnu = maitre.get(f"/api/sejours/{peuple['ids']['bruno1']}/livre-or").json()
    assert inconnu["mots"] == [] and "ne connaît pas ce séjour" in inconnu["erreur"]
    peuple["carnet"].panne = True
    r = maitre.get(f"/api/sejours/{sid}/livre-or").json()
    assert r["mots"] and r["a_jour"] is True                                                  # servi par le cache
    r = maitre.get(f"/api/sejours/{sid}/livre-or?rafraichir=true").json()
    assert r["mots"] and r["a_jour"] is False and "injoignable" in r["erreur"]               # dernière valeur gardée


def test_photos_relayees_sans_adresse_ni_jeton(maitre, peuple):
    sid = peuple["ids"]["alice1"]
    sil = peuple["applis"]["sillage"]
    sil.pages[f"/registre/sejours/{sid}/photos?limite=24"] = {"page": "/invite/bleue", "photos": [
        {"id": "a1-b2", "date": "2026-08-11T10:00:00", "personnes": ["Alice Martin"], "miniature": "/registre/photos/a1-b2/miniature"},
        {"id": "../mal", "date": "", "personnes": [], "miniature": "x"}]}
    sil.pages["/registre/photos/a1-b2/miniature"] = (WEBP, "image/webp")
    r = maitre.get(f"/api/sejours/{sid}/photos").json()
    assert r["photos"] == [{"id": "a1-b2", "date": "2026-08-11T10:00:00", "personnes": ["Alice Martin"],
                            "miniature": "/api/photos/a1-b2"}] and r["page"] is True
    assert "registre/photos" not in str(r) and "invite/bleue" not in str(r) and "Bearer" not in str(r)
    m = maitre.get("/api/photos/a1-b2")
    assert m.status_code == 200 and m.content == WEBP and m.headers["content-type"] == "image/webp"   # type d'origine
    assert "max-age" in m.headers["cache-control"]
    sil.pages["/registre/photos/a1-b2/miniature"] = lambda: (_ for _ in ()).throw(RuntimeError("ne doit pas être relu"))
    assert maitre.get("/api/photos/a1-b2").content == WEBP                                    # cache
    sil.pages["/registre/photos/zz/miniature"] = (b"<svg onload=alert(1)>", "image/svg+xml")
    assert maitre.get("/api/photos/zz").status_code == 502
    assert maitre.get("/api/photos/..%2Fx").status_code == 404 and maitre.get("/api/photos/pas.bon").status_code == 404
    assert maitre.get("/api/photos/inconnu").status_code == 404


def test_page_sillage_par_redirection_seulement(maitre, peuple):
    sid = peuple["ids"]["alice1"]
    sil = peuple["applis"]["sillage"]
    assert maitre.get(f"/api/sejours/{sid}/sillage", follow_redirects=False).status_code == 404       # rien lu encore
    sil.pages[f"/registre/sejours/{sid}/photos?limite=24"] = {"page": "", "photos": []}               # page vide : pas de lien
    assert maitre.get(f"/api/sejours/{sid}/photos").json()["page"] is False
    assert maitre.get(f"/api/sejours/{sid}/sillage", follow_redirects=False).status_code == 404
    sil.pages[f"/registre/sejours/{sid}/photos?limite=24"] = {"page": "/invite/bleue", "photos": []}
    maitre.get(f"/api/sejours/{sid}/photos?rafraichir=true")
    main.ETAT["cfg"] = dataclasses.replace(main.ETAT["cfg"], sillage_url="http://sillage.exemple.test")
    r = maitre.get(f"/api/sejours/{sid}/sillage", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "http://sillage.exemple.test/invite/bleue"
    main.ETAT["lectures"]._valeurs.clear()                              # cache purgé : la page est relue, pas perdue
    r = maitre.get(f"/api/sejours/{sid}/sillage", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].endswith("/invite/bleue")


def test_une_source_en_panne_n_eteint_que_son_bloc(maitre, peuple):
    sid = peuple["ids"]["alice1"]
    sil, g = peuple["applis"]["sillage"], peuple["applis"]["gazette"]
    peuple["carnet"].livres_or[sid] = [mot("c1", "Bravo", [("p-alice", "Alice Martin")])]
    g.pages[f"/registre/sejours/{sid}/journal"] = {"invites": [{"nom": "Alice Martin", "journal": "gazette", "etat": "approuve", "pdf": True}]}
    sil.panne = True
    p = maitre.get(f"/api/sejours/{sid}/photos").json()
    assert p["photos"] == [] and "injoignable" in p["erreur"]
    assert maitre.get(f"/api/sejours/{sid}/livre-or").json()["mots"][0]["message"] == "Bravo"
    assert maitre.get(f"/api/sejours/{sid}/gazette").json()["invites"][0]["nom"] == "Alice Martin"
    assert maitre.get(f"/api/sejours/{sid}").status_code == 200


def test_sillage_pas_relie_ou_sans_jeton_est_non_relie(maitre, peuple):
    sid = peuple["ids"]["alice1"]
    peuple["applis"]["sillage"]._relie = False
    r = maitre.get(f"/api/sejours/{sid}/photos").json()
    assert r["photos"] == [] and "pas relié" in r["erreur"]
    sil = peuple["applis"]["sillage"]
    sil._relie = True
    r = maitre.get(f"/api/sejours/{sid}/photos").json()                 # Sillage répond 404 : jeton vide chez lui
    assert "Sillage n'a pas ce séjour" in r["erreur"] and r["photos"] == []


def test_mots_sans_sejour_tuile_active_et_voyants(maitre, peuple):
    peuple["carnet"].mots_sans_sejour = [mot("c9", "Un mot orphelin", [("", "Quelqu'un")], le="2026-01-01")]
    t = {t["id"]: t for t in maitre.get("/api/a-traiter").json()["tuiles"]}["mots"]
    assert t["nombre"] == 1 and t["hors_badge"] and t["elements"][0]["message"] == "Un mot orphelin"
    assert t["elements"][0]["cle"] == "c9" and t["rangement"]["possible"] and not t["lecture_seule"]
    appels = len(peuple["carnet"].appels)
    maitre.get("/api/a-traiter?rapide=true")
    maitre.get("/health")
    assert len(peuple["carnet"].appels) == appels                        # le badge n'appelle jamais carnet
    svc = {s["id"]: s for s in maitre.get("/api/maison/services").json()["services"]}
    assert {"sillage-photos", "carnet-livre-or"} <= set(svc)
    v = maitre.post("/api/maison/services/sillage-photos/verifier").json()
    assert v["etat"] in ("repond", "ne_repond_pas", "relie")
