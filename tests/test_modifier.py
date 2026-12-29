"""0.17.0 : « Modifier » un séjour (dates, chambre, invités) en un seul geste ; Home Assistant et Sillage suivent."""
import pytest

from app import main
from app.ha import evenement_du_marqueur
from app.sejours import Refus

ALICE = [{"nom": "Alice Martin", "personne_id": "p-alice"}]
BRUNO = [{"nom": "Bruno Petit", "personne_id": ""}]
BLEUE, VERTE = "calendar.chambre_bleue", "calendar.chambre_verte"


def _ev(ha, cal, sid):
    return evenement_du_marqueur(ha.evenements_de(cal), f"registre:{sid}")


def _trois(m):
    return m["registre"], m["annonces"], m["ha"]


def _etats(reg, sid):
    return [(j["etat"]) for j in reg.sejour(sid, complet=True)["jetons"]]


def test_tout_changer_une_seule_version(maison_essai):
    reg, ann, ha = _trois(maison_essai)
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE, "maitre")
    ann.tour()
    r = reg.modifier(s["id"], "hote", arrivee="2027-03-13", depart="2027-03-15", chambre="verte", invites=BRUNO,
                     version_attendue=1)
    assert (r["version"], r["chambre"], r["lit"], r["arrivee"], r["depart"]) == (2, "verte", 1, "2027-03-13", "2027-03-15")
    assert r["invites"] == BRUNO and r["id"] == s["id"]
    h = reg.sejour(s["id"], complet=True)["historique"]
    assert [x["quoi"] for x in h] == ["cree", "modifie"]
    assert h[-1]["avant"]["chambre"] == "bleue" and h[-1]["avant"]["invites"] == ALICE
    assert h[-1]["apres"]["chambre"] == "verte" and h[-1]["apres"]["invites"] == BRUNO
    assert ann.tour()["ratees"] == 0
    for a in maison_essai["applis"].values():
        assert a.recus[s["id"]]["chambre"] == "verte" and a.recus[s["id"]]["version"] == 2
    ev = _ev(ha, VERTE, s["id"])
    assert ev["summary"] == "Bruno Petit" and ev["start"]["date"] == "2027-03-13" and ha.evenements_de(BLEUE) == []


def test_chaque_changement_seul_a_son_nom(maison_essai):
    reg = maison_essai["registre"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE, "maitre")
    reg.modifier(s["id"], "maitre", depart="2027-03-15")
    reg.modifier(s["id"], "maitre", chambre="verte")
    reg.modifier(s["id"], "maitre", invites=BRUNO)
    n = reg.modifier(s["id"], "maitre", arrivee="2027-03-12", depart="2027-03-15", chambre="verte", invites=BRUNO)
    assert n["version"] == 4                                        # rien de changé : rien d'écrit
    assert [h["quoi"] for h in reg.sejour(s["id"], complet=True)["historique"]] == \
        ["cree", "raccourci", "chambre_changee", "invites_modifies"]


def test_chambre_prise_rien_ne_change(maison_essai):
    reg = maison_essai["registre"]
    reg.creer("verte", "2027-03-14", "2027-03-18", BRUNO, "maitre")
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE, "maitre")
    with pytest.raises(Refus, match="n'est pas libre"):
        reg.modifier(s["id"], "maitre", chambre="verte", invites=BRUNO)
    apres = reg.sejour(s["id"])
    assert apres["version"] == 1 and apres["chambre"] == "bleue" and apres["invites"] == ALICE
    with pytest.raises(Refus, match="Chambre inconnue"):
        reg.modifier(s["id"], "maitre", chambre="mauve")
    # la chambre prise devient possible avec d'autres dates, dans le même geste
    assert reg.modifier(s["id"], "maitre", chambre="verte", depart="2027-03-13")["chambre"] == "verte"


def test_refus_version_perimee_et_sejour_fini(maison_essai):
    reg = maison_essai["registre"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE, "maitre")
    reg.modifier(s["id"], "maitre", chambre="verte")
    with pytest.raises(Refus, match="entre-temps"):
        reg.modifier(s["id"], "maitre", chambre="bleue", version_attendue=1)
    reg.annuler(s["id"], "maitre")
    with pytest.raises(Refus, match="fini"):
        reg.modifier(s["id"], "maitre", chambre="bleue")


def test_pendant_le_sejour_le_jeton_suit_la_chambre(maison_essai):
    """Mêmes dates, autre chambre : nouveau jeton (autre tableau) d'abord, puis l'ancien supprimé."""
    reg, ann, ha = _trois(maison_essai)
    s = reg.creer("bleue", "2027-03-09", "2027-03-16", ALICE, "maitre")
    assert s["etat"] == "en_cours"
    ann.tour()
    ancien = ha.tokens[0]["uid"]
    with pytest.raises(Refus, match="arrivée ne bouge plus"):
        reg.modifier(s["id"], "maitre", chambre="verte", arrivee="2027-03-10")
    reg.modifier(s["id"], "maitre", chambre="verte")
    assert main._jeton_actif(s["id"]) == ""                        # jamais l'accès de l'ancienne chambre
    ann.tour()
    assert [(t["dashboard"], t["user"]) for t in ha.tokens] == [("invites/verte", "Invités Chambre verte")]
    assert ha.tokens[0]["uid"] == f"{ancien}-verte" and _etats(reg, s["id"]) == ["supprime", "actif"]
    assert [a[0] for a in ha.appels if a[0] in ("creer_jeton", "supprimer_jeton")][-2:] == ["creer_jeton", "supprimer_jeton"]
    assert main._jeton_actif(s["id"]) == ha.tokens[0]["uid"]
    n = len(ha.tokens)
    ann.renvoyer("jetons", s["id"])
    assert len(ha.tokens) == n


def test_aller_retour_puis_annulation(maison_essai):
    reg, ann, ha = _trois(maison_essai)
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE, "maitre")
    ann.tour()
    for ch, plein, vide in (("verte", VERTE, BLEUE), ("bleue", BLEUE, VERTE)):
        reg.modifier(s["id"], "maitre", chambre=ch)
        assert ann.tour()["ratees"] == 0
        assert len(ha.evenements_de(plein)) == 1 and ha.evenements_de(vide) == [] and len(ha.tokens) == 1
    reg.modifier(s["id"], "maitre", chambre="verte")               # pas encore annoncé…
    reg.annuler(s["id"], "maitre")                                  # …et déjà annulé
    ann.tour()
    assert ha.evenements_de(BLEUE) == [] and ha.evenements_de(VERTE) == [] and ha.tokens == []


def test_panne_au_milieu_du_calendrier_sans_doublon(maison_essai):
    reg, ann, ha = _trois(maison_essai)
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE, "maitre")
    ann.tour()
    reg.modifier(s["id"], "maitre", chambre="verte")
    vrai = ha.supprimer_evenement

    def rate(*a):
        raise main.ErreurHA("panne")
    ha.supprimer_evenement = rate
    assert ann.renvoyer("calendrier", s["id"]) is False
    ha.supprimer_evenement = vrai
    assert ann.renvoyer("calendrier", s["id"]) is True
    assert len(ha.evenements_de(VERTE)) == 1 and ha.evenements_de(BLEUE) == []


def _adopte(m, **options):
    """Séjour à venir issu d'un évènement de HA (reprise)."""
    reg, ann, ha = _trois(m)
    uid = ha.ajouter_evenement(BLEUE, "Eli Roux (20/03)", "2027-03-20", "2027-03-23", description="Note perso",
                               location="Chez nous")
    main.ETAT["reprise"].executer()
    ann.tour(tout=True)
    return reg, ann, ha, uid, reg.base.ligne("SELECT id FROM sejours WHERE ha_uid = ?", (uid,))["id"]


def test_evenement_d_origine_suit_la_chambre(maison_essai):
    reg, ann, ha, uid, sid = _adopte(maison_essai)
    reg.modifier(sid, "maitre", chambre="verte")
    assert ann.tour(tout=True)["ratees"] == 0
    ev, = ha.evenements_de(VERTE)
    assert ha.evenements_de(BLEUE) == [] and ev["summary"] == "Eli Roux (20/03)" and ev["location"] == "Chez nous"
    assert ev["description"].startswith("Note perso")
    reg.modifier(sid, "maitre", arrivee="2027-03-21")              # rattaché au nouvel évènement
    ann.tour(tout=True)
    ev2, = ha.evenements_de(VERTE)
    assert ev2["uid"] == ev["uid"] and ev2["start"]["date"] == "2027-03-21"
    main.ETAT["reprise"].executer()                                 # relancer la reprise ne double rien
    assert len(reg.base.lignes("SELECT id FROM sejours")) == 1
    reg.annuler(sid, "maitre")
    ann.tour(tout=True)
    assert ha.evenements_de(VERTE) == []


def test_evenement_d_origine_suit_le_nom(maison_essai):
    reg, ann, ha, uid, sid = _adopte(maison_essai)
    reg.modifier(sid, "maitre", invites=ALICE)
    ann.tour(tout=True)
    ev, = ha.evenements_de(BLEUE)
    assert ev["uid"] == uid and ev["summary"] == "Alice Martin" and ev["location"] == "Chez nous"
    assert "Note perso" in ev["description"] and "personne:p-alice" in ev["description"]
    assert f"registre:{sid}" in ev["description"]


def test_serie_repetee_jamais_touchee(maison_essai):
    reg, ann, ha = _trois(maison_essai)
    serie = ha.ajouter_evenement(BLEUE, "Série", "2027-05-01", "2027-05-04", rrule="FREQ=WEEKLY")
    s = reg.creer("bleue", "2027-05-01", "2027-05-03", ALICE, "maitre")
    reg.base.executer("UPDATE sejours SET ha_calendrier = ?, ha_uid = ?, ha_debut = '' WHERE id = ?", (BLEUE, serie, s["id"]))
    reg.modifier(s["id"], "maitre", chambre="verte")
    assert ann.tour(tout=True)["ratees"] == 0
    assert [e["uid"] for e in ha.evenements_de(BLEUE)] == [serie] and len(ha.evenements_de(VERTE)) == 1
    assert "ancienne chambre" in reg.base.ligne("SELECT raison FROM evenements_ha_a_corriger")["raison"]


def test_page_sillage_de_la_chambre_quittee(maison_essai):
    reg, ann, _ = _trois(maison_essai)
    sil = maison_essai["applis"]["sillage"]

    def apres(annonce, _rep):                                       # comme Sillage : une page par chambre
        main._noter_page_sillage(annonce, {"chemin": f"/invite/{annonce['chambre']}-{sil.livraisons}"})
    sil.apres = apres
    a = reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE, "maitre")
    ann.tour()
    reg.modifier(a["id"], "maitre", chambre="verte")
    ann.tour()
    assert main._page_sillage("bleue") == "" and main._page_sillage("verte").startswith("/invite/verte")
    b = reg.creer("bleue", "2027-03-12", "2027-03-16", BRUNO, "maitre")
    ann.tour()
    # échange des deux chambres : aucune boucle
    reg.modifier(a["id"], "maitre", chambre="bleue")
    reg.modifier(b["id"], "maitre", chambre="verte")
    avant = sil.livraisons
    ann.tour()
    assert sil.livraisons - avant <= 4 and ann.tour() == {"livrees": 0, "ratees": 0}


def test_api_modifier(maitre):
    s = maitre.post("/api/sejours", json={"chambre": "bleue", "arrivee": "2027-03-12", "depart": "2027-03-16",
                                          "invites": ALICE}).json()
    url = f"/api/sejours/{s['id']}/modifier"
    r = maitre.post(url, json={"chambre": "verte", "depart": "2027-03-15", "invites": BRUNO, "version": 1})
    assert r.status_code == 200 and r.json()["chambre_nom"] == "Chambre verte" and r.json()["version"] == 2
    assert maitre.post(url, json={"chambre": "bleue", "version": 1}).status_code == 409
    assert maitre.post(url, json={"invites": []}).status_code == 400
    assert maitre.post(url, json={}).json()["version"] == 2


def test_migration_remplit_la_chambre_des_jetons(tmp_path):
    import sqlite3

    from app.base import MIGRATIONS, Base
    cx = sqlite3.connect(tmp_path / "r.db")
    for m in MIGRATIONS[:4]:
        cx.executescript(m)
    cx.execute("INSERT INTO sejours (id, chambre, lit, arrivee, depart, etat, cree_par, cree_le, maj_le) "
               "VALUES ('S', 'bleue', 1, '2027-03-12', '2027-03-16', 'reserve', 'maitre', '', '')")
    cx.execute("INSERT INTO jetons (sejour_id, uid, nom_jeton, debut, fin, etat, cree_le, maj_le) "
               "VALUES ('S', 'u', 'n', '2027-03-12', '2027-03-16', 'actif', '', '')")
    cx.execute("PRAGMA user_version=4")
    cx.commit()
    cx.close()
    assert Base(tmp_path / "r.db").ligne("SELECT chambre FROM jetons")["chambre"] == "bleue"
