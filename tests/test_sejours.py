import pytest

from app.sejours import Refus

INV = [{"nom": "Alice Martin", "personne_id": "p-alice"}]
INV2 = [{"nom": "Bruno Petit", "personne_id": ""}]


def test_creer_premier_lit_libre_puis_second(maison_essai):
    reg = maison_essai["registre"]
    s1 = reg.creer("bleue", "2027-03-12", "2027-03-14", INV, "maitre")
    s2 = reg.creer("bleue", "2027-03-13", "2027-03-15", INV2, "maitre")
    assert (s1["lit"], s2["lit"], s1["etat"], s1["version"]) == (1, 2, "reserve", 1)
    with pytest.raises(Refus, match="pas de lit libre"):
        reg.creer("bleue", "2027-03-14", "2027-03-14", INV2, "maitre")


def test_jamais_d_ecrasement_sur_un_lit_demande(maison_essai):
    reg = maison_essai["registre"]
    reg.creer("verte", "2027-03-12", "2027-03-14", INV, "maitre")
    with pytest.raises(Refus, match="déjà pris"):
        reg.creer("verte", "2027-03-14", "2027-03-16", INV2, "maitre", lit=1)
    # le lendemain du départ : permis
    assert reg.creer("verte", "2027-03-15", "2027-03-16", INV2, "maitre", lit=1)["lit"] == 1


def test_refus_divers(maison_essai):
    reg = maison_essai["registre"]
    with pytest.raises(Refus):
        reg.creer("inconnue", "2027-03-12", "2027-03-14", INV, "maitre")
    with pytest.raises(Refus):
        reg.creer("bleue", "2027-03-14", "2027-03-12", INV, "maitre")
    with pytest.raises(Refus):
        reg.creer("bleue", "2027-03-12", "2027-03-14", [], "maitre")
    with pytest.raises(Refus):
        reg.creer("bleue", "2027-03-12", "2027-03-14", [{"nom": "  "}], "maitre")
    with pytest.raises(Refus, match="déjà fini"):
        reg.creer("bleue", "2027-03-01", "2027-03-02", INV, "maitre")
    with pytest.raises(Refus):
        reg.creer("verte", "2027-03-12", "2027-03-14", INV, "maitre", lit=2)


def test_etat_selon_le_jour(maison_essai):
    reg = maison_essai["registre"]
    s = reg.creer("bleue", "2027-03-09", "2027-03-11", INV, "maitre")     # aujourd'hui : 10/03
    assert s["etat"] == "en_cours"


def test_modifier_raccourcir_garde_l_id_et_trace(maison_essai):
    reg = maison_essai["registre"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "hote")
    s2 = reg.modifier_dates(s["id"], "maitre", depart="2027-03-14")
    assert s2["id"] == s["id"] and s2["version"] == 2 and s2["depart"] == "2027-03-14"
    s3 = reg.modifier_dates(s["id"], "carte_ha", arrivee="2027-03-20", depart="2027-03-22")
    fiche = reg.sejour(s["id"], complet=True)
    assert [h["quoi"] for h in fiche["historique"]] == ["cree", "raccourci", "dates_modifiees"]
    assert [h["auteur"] for h in fiche["historique"]] == ["hote", "maitre", "carte_ha"]
    assert fiche["historique"][1]["avant"] == {"arrivee": "2027-03-12", "depart": "2027-03-16"}
    assert s3["version"] == 3


def test_modifier_sans_changement_ne_fait_rien(maison_essai):
    reg = maison_essai["registre"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "hote")
    assert reg.modifier_dates(s["id"], "maitre", "2027-03-12", "2027-03-16")["version"] == 1


def test_version_attendue(maison_essai):
    reg = maison_essai["registre"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "hote")
    reg.modifier_dates(s["id"], "maitre", depart="2027-03-15")
    with pytest.raises(Refus, match="changé entre-temps"):
        reg.modifier_dates(s["id"], "hote", depart="2027-03-14", version_attendue=1)


def test_en_cours_arrivee_figee(maison_essai):
    reg = maison_essai["registre"]
    s = reg.creer("bleue", "2027-03-09", "2027-03-12", INV, "maitre")
    with pytest.raises(Refus, match="arrivée ne bouge plus"):
        reg.modifier_dates(s["id"], "maitre", arrivee="2027-03-10")
    assert reg.modifier_dates(s["id"], "maitre", depart="2027-03-15")["depart"] == "2027-03-15"


def test_deplacement_sur_un_autre_sejour_refuse(maison_essai):
    reg = maison_essai["registre"]
    reg.creer("verte", "2027-03-12", "2027-03-14", INV, "maitre")
    s = reg.creer("verte", "2027-03-20", "2027-03-22", INV2, "maitre")
    with pytest.raises(Refus, match="autre séjour"):
        reg.modifier_dates(s["id"], "maitre", arrivee="2027-03-13", depart="2027-03-21")


def test_annuler_et_terminer_ne_se_rouvrent_jamais(maison_essai):
    reg = maison_essai["registre"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-14", INV, "maitre")
    with pytest.raises(Refus, match="pas commencé"):
        reg.terminer(s["id"], "maitre")
    assert reg.annuler(s["id"], "hote")["etat"] == "annule"
    for geste in (lambda: reg.annuler(s["id"], "maitre"), lambda: reg.terminer(s["id"], "maitre"),
                  lambda: reg.modifier_dates(s["id"], "maitre", depart="2027-03-13")):
        with pytest.raises(Refus):
            geste()
    # le lit est libre à nouveau
    assert reg.creer("bleue", "2027-03-12", "2027-03-14", INV2, "maitre")["lit"] == 1
    with pytest.raises(ValueError):
        reg.annuler(reg.creer("verte", "2027-03-20", "2027-03-21", INV, "maitre")["id"], "registre")


def test_passage_de_nuit(maison_essai):
    reg, h = maison_essai["registre"], maison_essai["horloge"]
    a = reg.creer("bleue", "2027-03-11", "2027-03-12", INV, "maitre")
    b = reg.creer("verte", "2027-03-10", "2027-03-10", INV2, "maitre")
    assert b["etat"] == "en_cours"
    h.regler("2027-03-11", "00:30")      # 01:30 à Paris
    assert set(reg.passage_de_nuit()) == {a["id"], b["id"]}
    assert reg.sejour(a["id"])["etat"] == "en_cours" and reg.sejour(b["id"])["etat"] == "termine"
    assert reg.passage_de_nuit() == []
    assert reg.sejour(b["id"], complet=True)["historique"][-1]["auteur"] == "registre"


def test_arrivee_une_fois(maison_essai):
    reg = maison_essai["registre"]
    s = reg.creer("bleue", "2027-03-10", "2027-03-12", INV, "maitre")
    s1 = reg.noter_arrivee(s["id"], "carte_ha", "2027-03-10T15:42:00+00:00")
    s2 = reg.noter_arrivee(s["id"], "carte_ha", "2027-03-10T18:00:00+00:00")
    assert s1["arrivee_detectee"] == s2["arrivee_detectee"] == "2027-03-10T15:42:00+00:00"
    futur = reg.creer("verte", "2027-03-20", "2027-03-21", INV, "maitre")
    with pytest.raises(Refus):
        reg.noter_arrivee(futur["id"], "maitre")


def test_album(maison_essai):
    reg = maison_essai["registre"]
    s = reg.creer("bleue", "2027-03-10", "2027-03-12", INV, "maitre")
    assert reg.changer_album(s["id"], "maitre", "https://photos.exemple/s/abc")["album"].endswith("abc")
    with pytest.raises(Refus):
        reg.changer_album(s["id"], "maitre", "javascript:alert(1)")


def test_sejour_affiche_deux_sejours_meme_chambre(maison_essai):
    """Règle de HA 1.107 : lundi → mardi au lit 1, jeudi → vendredi au lit 2 : on montre celui en cours."""
    reg, h = maison_essai["registre"], maison_essai["horloge"]
    a = reg.creer("bleue", "2027-03-15", "2027-03-16", INV, "maitre", lit=1)
    b = reg.creer("bleue", "2027-03-18", "2027-03-19", INV2, "maitre", lit=2)
    e = reg.etat_maison()["chambres"]["bleue"]
    assert e["sejour"]["id"] == a["id"] and e["prochain"]["id"] == b["id"] and e["etat"] == "reservee"
    assert [i["nom"] for i in e["invites"]] == ["Alice Martin"]
    h.regler("2027-03-17")
    reg.passage_de_nuit()
    e = reg.etat_maison()["chambres"]["bleue"]
    assert e["sejour"]["id"] == b["id"] and e["etat"] == "en_preparation"
    h.regler("2027-03-18")
    reg.passage_de_nuit()
    e = reg.etat_maison()
    assert e["chambres"]["bleue"]["etat"] == "en_preparation" and e["maison_hote"]
    reg.noter_arrivee(b["id"], "carte_ha")
    assert reg.etat_maison()["chambres"]["bleue"]["etat"] == "occupee"
    assert reg.etat_maison()["chambres"]["verte"]["etat"] == "libre"


def test_habitue(maison_essai):
    reg, h = maison_essai["registre"], maison_essai["horloge"]
    vieux = reg.creer("bleue", "2027-03-10", "2027-03-10", INV, "maitre")
    nouveau = reg.creer("verte", "2027-03-20", "2027-03-21", INV, "maitre")
    assert not reg.habitue("p-alice", nouveau["id"])
    reg.terminer(vieux["id"], "maitre")
    assert reg.habitue("p-alice", nouveau["id"])
    assert not reg.habitue("", nouveau["id"])
    e = reg.etat_maison()["chambres"]["verte"]
    assert e["invites"][0]["habitue"] is True


def test_terminer_tous(maison_essai):
    reg = maison_essai["registre"]
    a = reg.creer("bleue", "2027-03-09", "2027-03-12", INV, "maitre")
    b = reg.creer("verte", "2027-03-20", "2027-03-21", INV, "maitre")
    assert reg.terminer_tous("maitre") == [a["id"]]
    assert reg.sejour(b["id"])["etat"] == "reserve"
