"""Maison de démonstration (personnes et chambres inventées) : tests d'écran et essais à la main.

    python -m tests.demo            # http://127.0.0.1:8090, mot de passe « mot-de-passe-demo », code d'hôte « code-demo-hote »
"""
from __future__ import annotations

import json
import struct
import zlib
from datetime import date, timedelta
from pathlib import Path

from app import dates, main
from app.config import Config
from tests.faux_abonne import FauxAbonne, FauxGazette, FauxSillage
from tests.faux_ha import FauxHA
from tests.faux_carnet import FauxCarnet, mot

MDP = "mot-de-passe-demo"
CODE = "code-demo-hote"
STATIQUE = Path(__file__).resolve().parents[1] / "app" / "static"
CHAMBRES = [
    {"cle": "bleue", "nom": "Chambre bleue", "lits": 2, "calendrier": "calendar.chambre_bleue", "tableau": "h/bleue"},
    {"cle": "verte", "nom": "Chambre verte", "lits": 2, "calendrier": "calendar.chambre_verte", "tableau": "h/verte"},
    {"cle": "jaune", "nom": "Chambre jaune", "lits": 1, "calendrier": "calendar.chambre_jaune", "tableau": "h/jaune"},
]


def _png(rouge: int, vert: int, bleu: int, cote: int = 24) -> bytes:
    """Une vignette PNG unie (aucune vraie photo dans ce dépôt public)."""
    def bloc(nom: bytes, donnees: bytes) -> bytes:
        return struct.pack(">I", len(donnees)) + nom + donnees + struct.pack(">I", zlib.crc32(nom + donnees))
    ligne = b"\x00" + bytes((rouge, vert, bleu)) * cote
    return (b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", cote, cote, 8, 2, 0, 0, 0))
            + bloc(b"IDAT", zlib.compress(ligne * cote)) + bloc(b"IEND", b""))


def preparer(dossier: Path) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "chambres.json").write_text(json.dumps(CHAMBRES), encoding="utf-8")
    cfg = Config(password=MDP, data=dossier, static=STATIQUE, attente_connexion=False, code_hote=CODE,
                 nom_hote="Hôte de démonstration", nom_maitre="Maître de démonstration", jeton_ha="jeton-demo",
                 lien_invite_base="http://ha.demo:8123", wifi_ssid="Wifi-demo", wifi_mdp="mot de passe demo")
    main.ETAT.clear()
    main.ETAT["sans_boucles"] = True
    applis = [FauxGazette(), FauxSillage(), FauxAbonne("carnet")]
    fc = FauxCarnet()
    fc.gens = {"p1": {"nom": "Camille Ferrand", "prenom": "Camille", "immich_id": "im-1"},
               "p2": {"nom": "Hugo Ferrand", "prenom": "Hugo", "immich_id": "im-2"},
               "p4": {"nom": "Maximilien de La Tour-Aubert", "prenom": "Maximilien", "immich_id": ""},
               "p5": {"nom": "Nora Vidal", "prenom": "Nora", "immich_id": "im-5"},
               "p6": {"nom": "Mathilde Rey", "prenom": "Mathilde", "immich_id": "im-6"},
               "p7": {"nom": "Théo Marchand", "prenom": "Théo", "immich_id": ""}}
    fc.alim = {"p1": {"allergies": ["fruits à coque"], "intolerances": ["lactose"], "non_aimes": ["coriandre"],
                      "plaisirs": ["bonbons acidulés"], "note": "thé le matin", "aucune": False},
               "p2": {"allergies": [], "intolerances": [], "non_aimes": [], "plaisirs": [], "note": "",
                      "aucune": True}}
    ha = FauxHA()
    douze = FauxAbonne("douze-points")
    main.assembler(cfg, ha=ha, abonnes_applis=applis, carnet=fc, douze_points=douze)
    main.ETAT["abonnes"]["jetons"].dormir = lambda s: None
    reg = main.ETAT["registre"]
    if reg.liste():
        return
    a = dates.aujourdhui()
    j = lambda n: (a + timedelta(days=n)).isoformat()      # noqa: E731
    # 0.15.0 : trois soirées inventées de Douze points (ce soir, à venir, passée)
    douze.pages["/externe/calendrier"] = {"soirees": [
        {"id": 3, "nom": "Demi-finale de démonstration", "date": j(0), "heure": "21:00", "etat": "brouillon", "invites": [
            {"prenom": "Camille", "personne_id": "p1"}, {"prenom": "Nora", "personne_id": "p5"},
            {"prenom": "Théo", "personne_id": "p7"}]},
        {"id": 4, "nom": "Finale de démonstration", "date": j(4), "heure": "", "etat": "brouillon", "invites": []},
        {"id": 1, "nom": "Première soirée de démonstration", "date": j(-58), "heure": "20:30", "etat": "archivee",
         "invites": [{"prenom": "Nora", "personne_id": "p5"}]}]}
    s1 = reg.creer("bleue", j(-2), j(1), [{"nom": "Camille Ferrand", "personne_id": "p1"}], "maitre")
    reg.creer("bleue", j(-2), j(1), [{"nom": "Hugo Ferrand", "personne_id": "p2"}], "maitre")
    reg.noter_arrivee(s1["id"], "carte_ha")
    reg.creer("verte", j(3), j(6), [{"nom": "Léa Morel"}], "hote")
    s4 = reg.creer("verte", j(9), j(12), [{"nom": "Maximilien de La Tour-Aubert", "personne_id": "p4"}], "maitre")
    reg.modifier_dates(s4["id"], "hote", depart=j(11))
    reg.creer("jaune", j(14), j(40), [{"nom": "Inès Bonnet"}], "carte_ha")
    # 0.7.0 : des séjours d'avant Registre, repris des calendriers de HA (noms inventés) : une chambre à deux lits
    # occupée aux mêmes dates par deux personnes, une personne de carnet qui revient, un nom libre à rattacher,
    # des évènements douteux (répété, à heure donnée, chevauchement)
    cal_b, cal_v = "calendar.chambre_bleue", "calendar.chambre_verte"
    ha.ajouter_evenement(cal_b, "Mathilde Rey (18-22/05)", j(-200), j(-195))
    ha.ajouter_evenement(cal_b, "Théo Marchand (18-22/05)", j(-200), j(-195))
    ha.ajouter_evenement(cal_b, "Léa Morel", j(-120), j(-116))
    ha.ajouter_evenement(cal_v, "Camille Ferrand", j(-300), j(-297))
    ha.ajouter_evenement(cal_v, "Paul Durand", j(-60), j(-57))
    ha.ajouter_evenement(cal_v, "Essai de calendrier", j(-40), j(-39))
    ha.ajouter_evenement(cal_v, "Ménage du jeudi", j(-30), j(-29), rrule="FREQ=WEEKLY")
    ha.ajouter_evenement(cal_v, "Visite du plombier", j(-20), j(-20), heure=True)
    ha.ajouter_evenement("calendar.chambre_jaune", "Rémi Clerc", j(-90), j(-88))
    ha.ajouter_evenement("calendar.chambre_jaune", "Sonia Clerc", j(-90), j(-88))    # un seul lit : chevauchement
    # 0.7.1 : deux séjours repris à corriger (dates ; « n'a pas eu lieu »), sur la chambre jaune
    ha.ajouter_evenement("calendar.chambre_jaune", "Gaspard Fabre", j(-150), j(-147), location="Chez Gaspard")
    ha.ajouter_evenement("calendar.chambre_jaune", "Bérénice Perrin", j(-170), j(-167))
    main.ETAT["reprise"].executer(depuis=date(2020, 1, 1))
    passe = reg.base.ligne("SELECT id FROM sejours WHERE repris = 1 AND chambre = 'verte' AND arrivee = ?",
                           ((a + timedelta(days=-40)).isoformat(),))
    if passe:
        reg.marquer_test(passe["id"], "maitre", True)
    main.ETAT["reglages"].changer({"maison": "La Maison de démonstration", "phrases": ["bleue=Ici, le temps ralentit."]})
    applis[1].apres = main._noter_page_sillage
    applis[1].reponse = {"chemin": "/invite/demo"}
    main.ETAT["annonces"].tour()
    applis[0].pages[f"/registre/sejours/{s1['id']}/journal"] = {"invites": [
        {"nom": "Camille Ferrand", "journal": "recidive", "numero": 3, "etat": "approuve", "pdf": True}]}
    applis[0].pages[f"/registre/sejours/{s1['id']}/journal/0.pdf"] = (b"%PDF-1.4 demo", "application/pdf")
    # Gazette : prochain journal et journaux parus de Camille ; Sillage : photos du séjour en cours ; carnet : mots
    applis[0].prochains["p1"] = {"journal": "recidive", "numero": 4, "force": False}
    applis[0].parus["p1"] = [
        {"cle": "p1-gazette", "journal": "gazette", "numero": None, "sejour_id": "", "approuve_le": "2026-02-02T10:00:00",
         "pdf": "/registre/journaux/p1-gazette.pdf"},
        {"cle": "p1-recidive-3", "journal": "recidive", "numero": 3, "sejour_id": s1["id"],
         "approuve_le": "2026-11-20T10:00:00", "pdf": "/registre/journaux/p1-recidive-3.pdf"}]
    for cle in ("p1-gazette", "p1-recidive-3"):
        applis[0].pdf[cle] = b"%PDF-1.4 demo"
    applis[1].photos[s1["id"]] = {"page": "/invite/demo", "photos": [
        {"id": f"photo-{i}", "date": f"{j(-1)}T1{i}:00:00", "personnes": ["Camille Ferrand"]} for i in range(1, 7)]}
    for i in range(1, 7):
        applis[1].miniatures[f"photo-{i}"] = (_png(40 * i, 200 - 25 * i, 120 + 15 * i), "image/png")
    # 0.8.0 : mots inventés. Séjour en cours de Camille : un mot automatique (jamais touché par les tests), un mot à
    # DEUX signataires placé à la main, deux autres que les tests rangent. Mots sans séjour : un nom libre, deux
    # personnes de carnet, un mot sur un séjour annulé.
    camille, hugo = ("p1", "Camille Ferrand"), ("p2", "Hugo Ferrand")
    fc.livres_or[s1["id"]] = [
        mot("m-calme", "Un séjour dans le calme, merci pour tout.", [camille], le=j(-1)),
        mot("g-duo", "Merci de la part de nous deux, la chambre bleue est un bonheur.", [camille, hugo], le=j(-1),
            chambre="bleue", place="main", cles=["g-duo", "g-duo-2"]),
        mot("m-detache", "Mot que l'on détache du séjour.", [camille], le=j(-1)),
        mot("m-deplace", "Mot placé à la main que l'on déplace.", [camille], le=j(-1), place="main")]
    fc.mots_sans_sejour = [
        mot("m-passant", "Mot ancien sans date de séjour.", [("", "Quelqu'un de passage")], le="2025-08-01"),
        mot("m-nora", "Mot de Nora, à ranger.", [("p5", "Nora Vidal")], le=j(-30), chambre="verte"),
        mot("m-maxi", "Mot de Maximilien, à rattacher à son séjour.", [("p4", "Maximilien de La Tour-Aubert")],
            le=j(9), chambre="verte"),
        mot("m-annule", "Mot dont le séjour a été annulé.", [("p6", "Mathilde Rey")], le=j(-60), motif="sejour_annule")]
    main.ETAT["annonces"].tour()
    main.ETAT["applis_demo"] = applis


if __name__ == "__main__":
    import uvicorn
    preparer(Path("/tmp/registre-demo"))
    uvicorn.run(main.app, host="127.0.0.1", port=8090)
