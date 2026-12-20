"""0.11.0 : fiche Personne, reprise des séjours avec le livre d'or et les photos de chacun (lecture seule)."""
from tests.faux_carnet import mot
from tests.test_souvenirs import _passe, peuple  # noqa: F401  (fixture partagée)


def _photos(n, prefixe="x"):
    return {"page": "/invite/bleue", "photos": [{"id": f"{prefixe}{i}", "date": f"2026-08-1{i % 10}T10:00:00",
                                                 "personnes": [], "miniature": f"/registre/photos/{prefixe}{i}/miniature"}
                                                for i in range(n)]}


def test_reprise_des_souvenirs_par_sejour_et_resume(maitre, peuple):
    ids, sil, cn = peuple["ids"], peuple["applis"]["sillage"], peuple["carnet"]
    cn.livres_or[ids["alice1"]] = [mot("c1", "Merci !", [("p-alice", "Alice Martin")], le="2026-08-14"),
                                   mot("c2", "Super séjour", [("p-bruno", "Bruno Petit")], le="2026-08-14")]
    cn.livres_or[ids["alice2"]] = [mot("c3", "À bientôt", [("p-alice", "Alice Martin")], le="2025-05-03")]
    sil.pages[f"/registre/sejours/{ids['alice1']}/photos?limite=24"] = _photos(9, "a")
    sil.pages[f"/registre/sejours/{ids['alice2']}/photos?limite=24"] = _photos(24, "b")
    r = maitre.get("/api/annuaire/souvenirs?cle=p:p-alice")
    assert r.status_code == 200
    r = r.json()
    par_id = {s["id"]: s for s in r["sejours"]}
    a1 = par_id[ids["alice1"]]
    # tous les mots du séjour (même ceux d'un autre signataire), 6 photos sur 9, page Sillage annoncée
    assert [m["message"] for m in a1["mots"]] == ["Merci !", "Super séjour"]
    assert len(a1["photos"]) == 6 and a1["photos_total"] == 9 and a1["photos_plus"] is False and a1["page"] is True
    assert a1["photos"][0]["miniature"] == "/api/photos/a0" and a1["nuits"] == 4
    assert par_id[ids["alice2"]]["photos_plus"] is True                     # 24 lues : peut-être davantage
    # le séjour à venir n'est pas lu (pas de souvenirs), mais il est listé
    futur = par_id[ids["futur"]]
    assert futur["quand"] == "a_venir" and futur["mots"] == [] and futur["photos"] == []
    assert r["resume"] == {"sejours": 3, "nuits": 4 + 2 + 2, "mots": 3, "photos": 33, "photos_plus": True,
                           "premier": "2025-05-01", "dernier": "2026-08-10", "prochain": "2027-03-12"}
    # aucune adresse de Sillage ni d'Immich dans la réponse
    assert "registre/photos" not in str(r) and "invite/bleue" not in str(r)
    assert maitre.get("/api/annuaire/souvenirs?cle=p:inconnu").status_code == 404


def test_un_sejour_test_ne_compte_pas(maitre, peuple):
    ids = peuple["ids"]
    peuple["carnet"].livres_or[ids["alice2"]] = [mot("c3", "Essai", [("p-alice", "Alice Martin")])]
    assert maitre.post(f"/api/sejours/{ids['alice2']}/test", json={"test": True}).status_code == 200
    r = maitre.get("/api/annuaire/souvenirs?cle=p:p-alice").json()
    assert r["resume"]["sejours"] == 2 and r["resume"]["mots"] == 0 and r["resume"]["premier"] == "2026-08-10"
    assert next(s for s in r["sejours"] if s["id"] == ids["alice2"])["test"] is True          # toujours affiché


def test_nom_libre_aussi(maitre, peuple):
    lea = peuple["ids"]["lea"]
    peuple["carnet"].livres_or[lea] = [mot("c8", "Coucou", [("", "Léa Morel")])]
    r = maitre.get("/api/annuaire/souvenirs?cle=n:lea morel").json()
    assert [m["message"] for s in r["sejours"] for m in s["mots"]] == ["Coucou"]


def test_source_en_panne_coupee_pour_la_suite_de_la_fiche(maitre, peuple):
    reg = peuple["registre"]
    for k in range(10):                                                   # 11 séjours passés pour Alice
        _passe(reg, "verte", f"2024-0{1 + k % 9}-{10 + k}", f"2024-0{1 + k % 9}-{11 + k}", ["Alice Martin"],
               {"Alice Martin": "p-alice"}, n=f"k{k}")
    sil, cn = peuple["applis"]["sillage"], peuple["carnet"]
    appels = {"sillage": 0}
    lire = sil.lire

    def compter(chemin, **kw):
        appels["sillage"] += 1
        return lire(chemin, **kw)
    sil.lire = compter
    sil.panne = True
    cn.panne = True
    r = maitre.get("/api/annuaire/souvenirs?cle=p:p-alice").json()
    assert appels["sillage"] == 4                                          # un seul lot, puis plus d'appel
    assert "Sillage ne répond pas" in r["sillage_erreur"] and "carnet ne répond pas" in r["carnet_erreur"]
    assert all(s["photos"] == [] for s in r["sejours"])
    # une source qui répond « je n'ai pas ce séjour » n'est pas une panne : elle reste appelée
    sil.panne = False
    appels["sillage"] = 0
    r = maitre.get("/api/annuaire/souvenirs?cle=p:p-alice&rafraichir=true").json()
    assert appels["sillage"] == 12 and r["sillage_erreur"] == ""


def test_lecture_seule_rien_n_est_ecrit(maitre, peuple):
    peuple["carnet"].livres_or[peuple["ids"]["alice1"]] = [mot("c1", "Merci", [("p-alice", "Alice Martin")])]
    avant = maitre.get("/api/journal").json() if maitre.get("/api/journal").status_code == 200 else None
    maitre.get("/api/annuaire/souvenirs?cle=p:p-alice")
    apres = maitre.get("/api/journal").json() if avant is not None else None
    assert avant == apres
    assert all(not n.startswith("mot_") for n, *_ in getattr(peuple["carnet"], "ecritures", []))
