"""Annonces garanties (critères 1, 4, 5) et recopie dans HA (calendrier, jetons : critères 3, 7)."""
from app.ha import evenement_du_marqueur

INV = [{"nom": "Alice Martin", "personne_id": "p-alice"}]
INV2 = [{"nom": "Bruno Petit", "personne_id": ""}]
CAL = "calendar.chambre_bleue"


def _ev(ha, sid):
    return evenement_du_marqueur(ha.evenements_de(CAL), f"registre:{sid}")


def test_chaque_abonne_recoit_la_derniere_version(maison_essai):
    reg, ann, ha, ap = (maison_essai[k] for k in ("registre", "annonces", "ha", "applis"))
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    reg.modifier_dates(s["id"], "maitre", depart="2027-03-14")
    assert ann.tour() == {"livrees": 5, "ratees": 0}
    for a in ap.values():
        assert a.recus[s["id"]]["version"] == 2 and a.recus[s["id"]]["depart"] == "2027-03-14"
        assert a.livraisons == 1          # la version 1 n'est jamais partie seule : on envoie la dernière
    ev = _ev(ha, s["id"])
    assert ev["start"]["date"] == "2027-03-12" and ev["end"]["date"] == "2027-03-15"   # fin exclusive
    assert ev["summary"] == "Alice Martin" and "personne:p-alice" in ev["description"]
    assert ann.tour() == {"livrees": 0, "ratees": 0}
    assert all(e["a_jour"] for e in ann.etat_sejour(s["id"]))


def test_annulation_avant_l_arrivee(maison_essai):
    """Critère 4 : l'annulation est annoncée explicitement ; l'évènement disparaît ; le jeton est supprimé dans HA
    (jeton administrateur réglé)."""
    reg, ann, ha, ap = (maison_essai[k] for k in ("registre", "annonces", "ha", "applis"))
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    ann.tour()
    assert _ev(ha, s["id"]) is not None
    reg.annuler(s["id"], "hote")
    ann.tour()
    assert _ev(ha, s["id"]) is None
    assert all(a.recus[s["id"]]["etat"] == "annule" for a in ap.values())
    jetons = reg.sejour(s["id"], complet=True)["jetons"]
    assert [j["etat"] for j in jetons] == ["supprime"] and ha.tokens == []


def test_abonne_arrete_puis_revenu(maison_essai):
    """Critère 5 : gardée, renvoyée, accusée au retour ; alerte après une heure ; rejouée = sans effet."""
    reg, ann, ap = maison_essai["registre"], maison_essai["annonces"], maison_essai["applis"]
    t = [1_000_000.0]
    ann.horloge = lambda: t[0]
    gaz = ap["gazette"]
    gaz.panne = True
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    reg.annuler(s["id"], "maitre")
    assert ann.tour()["ratees"] == 1
    assert ann.tour() == {"livrees": 0, "ratees": 0}           # pas avant 10 min
    t[0] += 601
    assert ann.tour()["ratees"] == 1
    assert ann.non_recues() == []
    t[0] += 3600
    alerte = ann.non_recues()
    assert len(alerte) == 1 and alerte[0]["abonne"] == "gazette" and "injoignable" in alerte[0]["derniere_erreur"]
    gaz.panne = False
    assert ann.renvoyer("gazette", s["id"]) is True
    assert gaz.recus[s["id"]]["etat"] == "annule" and ann.non_recues() == []
    n = gaz.livraisons
    assert ann.renvoyer("gazette", s["id"]) is True and gaz.livraisons == n + 1   # rejouée : sans effet chez lui


def test_accuse_d_une_version_ancienne(maison_essai):
    reg, ann, ap = maison_essai["registre"], maison_essai["annonces"], maison_essai["applis"]
    ap["sillage"].accuse_ancien = True
    reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    r = ann.tour()
    assert r["ratees"] == 1
    l = ann.base.ligne("SELECT * FROM envois WHERE abonne = 'sillage'")
    assert "accusé de la version 0" in l["derniere_erreur"]


def test_pas_relie_attend_sans_alerter(maison_essai):
    reg, ann, ap = maison_essai["registre"], maison_essai["annonces"], maison_essai["applis"]
    ap["carnet"]._relie = False
    t = [1_000_000.0]
    ann.horloge = lambda: t[0]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    ann.tour()
    t[0] += 7200
    assert ann.non_recues() == []
    assert ap["carnet"].livraisons == 0
    ap["carnet"]._relie = True
    ann.tour()
    assert ap["carnet"].recus[s["id"]]["version"] == 1


def test_lecture_seule_rien_ne_part(lecture_seule):
    reg, ann, ha, ap = (lecture_seule[k] for k in ("registre", "annonces", "ha", "applis"))
    reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    ann.tour(tout=True)
    assert ha.appels == [] and all(a.livraisons == 0 for a in ap.values())
    assert ann.non_recues() == []


def test_ha_en_panne_puis_revenu(maison_essai):
    reg, ann, ha = maison_essai["registre"], maison_essai["annonces"], maison_essai["ha"]
    ha.panne = True
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    assert ann.tour()["ratees"] == 2                  # calendrier + jetons
    ha.panne = False
    assert ann.tour(tout=True)["livrees"] == 2
    assert _ev(ha, s["id"]) is not None


def test_evenement_modifie_a_la_main_est_remis_au_prochain_changement(maison_essai):
    reg, ann, ha = maison_essai["registre"], maison_essai["annonces"], maison_essai["ha"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    ann.tour()
    ev = _ev(ha, s["id"])
    ha.calendriers[CAL][ev["uid"]]["summary"] = "modifié à la main"
    reg.modifier_dates(s["id"], "maitre", depart="2027-03-15")
    ann.tour()
    ev = _ev(ha, s["id"])
    assert ev["summary"] == "Alice Martin" and ev["end"]["date"] == "2027-03-16"
    assert len(ha.evenements_de(CAL)) == 1


def test_evenement_supprime_a_la_main_n_annule_rien(maison_essai):
    """Critère 3 (partie V1) : un évènement disparu n'annule jamais rien tout seul ; recréé au changement suivant."""
    reg, ann, ha = maison_essai["registre"], maison_essai["annonces"], maison_essai["ha"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    ann.tour()
    ha.calendriers[CAL].clear()
    assert reg.sejour(s["id"])["etat"] == "reserve"
    reg.modifier_invites(s["id"], "maitre", INV + INV2)
    ann.tour()
    assert _ev(ha, s["id"])["summary"] == "Alice Martin & Bruno Petit"


def test_jetons_custom_token_et_raccourcissement(maison_essai):
    """Critère 7 (sonde du 11/12/2026) : uid = custom_token choisi par Registre ; raccourci → nouveau jeton d'abord,
    puis l'ancien supprimé dans HA par le jeton administrateur."""
    reg, ann, ha = maison_essai["registre"], maison_essai["annonces"], maison_essai["ha"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    ann.tour()
    j = reg.sejour(s["id"], complet=True)["jetons"]
    assert len(j) == 1 and j[0]["etat"] == "actif" and j[0]["uid_connu"]
    assert j[0]["nom_jeton"] == f"Chambre bleue 12-16/03 {s['id'][-6:]}"
    tok = ha.tokens[0]
    assert tok["uid"] == f"registre-{s['id']}-20270312-20270316"
    assert tok["user"] == "Invités Bleue" and tok["dashboard"] == "invites/bleue"
    assert tok["start_date"] == "2027-03-11T23:00:00+00:00"          # 12/03 00:00 à Paris, rangé en UTC
    reg.modifier_dates(s["id"], "maitre", depart="2027-03-14")
    ann.tour()
    j = reg.sejour(s["id"], complet=True)["jetons"]
    assert [x["etat"] for x in j] == ["supprime", "actif"] and j[1]["fin"] == "2027-03-14"
    assert [t["uid"] for t in ha.tokens] == [f"registre-{s['id']}-20270312-20270314"]
    ordre = [a[0] for a in ha.appels if a[0] in ("creer_jeton", "supprimer_jeton")]
    assert ordre[-2:] == ["creer_jeton", "supprimer_jeton"]          # le nouveau avant de retirer l'ancien
    n = len(ha.tokens)
    ann.renvoyer("jetons", s["id"])
    assert len(ha.tokens) == n                         # rejoué : aucun jeton de plus


def test_reponse_perdue_jamais_de_doublon(maison_essai):
    """create_token exécuté mais réponse perdue : l'essai suivant reçoit HTTP 400 (custom_token pris) et adopte le jeton."""
    reg, ann, ha = maison_essai["registre"], maison_essai["annonces"], maison_essai["ha"]
    ha.reponses_perdues = 1
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    ann.tour()
    assert len(ha.tokens) == 1
    assert [j["etat"] for j in reg.sejour(s["id"], complet=True)["jetons"]] == ["demande"]
    ann.tour(tout=True)
    assert len(ha.tokens) == 1
    assert [j["etat"] for j in reg.sejour(s["id"], complet=True)["jetons"]] == ["actif"]


def test_reponse_perdue_sans_jeton_admin(maison_essai):
    """Sans jeton administrateur, l'existence ne peut pas être vérifiée : le jeton est adopté quand même."""
    reg, ann, ha = maison_essai["registre"], maison_essai["annonces"], maison_essai["ha"]
    ha.admin, ha.reponses_perdues = False, 1
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    ann.tour()
    ann.tour(tout=True)
    assert len(ha.tokens) == 1
    assert [j["etat"] for j in reg.sejour(s["id"], complet=True)["jetons"]] == ["actif"]


def test_utilisateur_inconnu_refus_net(maison_essai):
    """« username » inconnu de HA : HTTP 400, rien de créé, la demande est retirée et l'annonce reste à livrer."""
    reg, ann, ha = maison_essai["registre"], maison_essai["annonces"], maison_essai["ha"]
    ha.utilisateurs = {"Invités Verte"}
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    assert ann.tour()["ratees"] == 1
    assert ha.tokens == [] and reg.sejour(s["id"], complet=True)["jetons"] == []
    ha.utilisateurs = {"Invités Bleue"}
    ann.tour(tout=True)
    assert [j["etat"] for j in reg.sejour(s["id"], complet=True)["jetons"]] == ["actif"]


def test_sans_jeton_admin_reste_a_supprimer(maison_essai):
    reg, ann, ha = maison_essai["registre"], maison_essai["annonces"], maison_essai["ha"]
    ha.admin = False
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    ann.tour()
    reg.annuler(s["id"], "hote")
    ann.tour()
    assert [j["etat"] for j in reg.sejour(s["id"], complet=True)["jetons"]] == ["a_supprimer"]
    assert len(ha.tokens) == 1 and "supprimer_jeton" not in [a[0] for a in ha.appels]


def test_jeton_deja_absent_de_ha(maison_essai):
    """Jeton supprimé à la main dans l'onglet Guest avant Registre : marqué supprimé, sans erreur."""
    reg, ann, ha = maison_essai["registre"], maison_essai["annonces"], maison_essai["ha"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    ann.tour()
    ha.tokens.clear()
    reg.annuler(s["id"], "hote")
    assert ann.tour()["ratees"] == 0
    assert [j["etat"] for j in reg.sejour(s["id"], complet=True)["jetons"]] == ["supprime"]


def test_suppression_en_panne_puis_reprise(maison_essai):
    reg, ann, ha = maison_essai["registre"], maison_essai["annonces"], maison_essai["ha"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", INV, "maitre")
    ann.tour()
    reg.annuler(s["id"], "hote")
    ha.panne = True
    assert ann.tour()["ratees"] >= 1
    assert [j["etat"] for j in reg.sejour(s["id"], complet=True)["jetons"]] == ["a_supprimer"]
    ha.panne = False
    ann.tour(tout=True)
    assert [j["etat"] for j in reg.sejour(s["id"], complet=True)["jetons"]] == ["supprime"] and ha.tokens == []


def test_termine_tot_jeton_supprime(maison_essai):
    reg, ann, ha = maison_essai["registre"], maison_essai["annonces"], maison_essai["ha"]
    s = reg.creer("bleue", "2027-03-09", "2027-03-14", INV, "maitre")
    ann.tour()
    reg.terminer(s["id"], "hote")
    ann.tour()
    assert [j["etat"] for j in reg.sejour(s["id"], complet=True)["jetons"]] == ["supprime"]
    assert _ev(ha, s["id"]) is not None                 # séjour terminé : l'évènement reste (historique)


def test_vrai_client_sans_adresse_n_appelle_rien():
    from app.ha import HomeAssistant
    assert HomeAssistant("", "jeton").relie() is False
    assert HomeAssistant("http://ha.exemple:8123", "").relie() is False
