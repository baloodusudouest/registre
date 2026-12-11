"""Maison de démonstration (personnes et chambres inventées) : tests d'écran et essais à la main.

    python -m tests.demo            # http://127.0.0.1:8090, mot de passe « mot-de-passe-demo », code d'hôte « code-demo-hote »
"""
from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from app import dates, main
from app.config import Config
from tests.faux_abonne import FauxAbonne
from tests.faux_ha import FauxHA
from tests.faux_carnet import FauxCarnet

MDP = "mot-de-passe-demo"
CODE = "code-demo-hote"
STATIQUE = Path(__file__).resolve().parents[1] / "app" / "static"
CHAMBRES = [
    {"cle": "bleue", "nom": "Chambre bleue", "lits": 2, "calendrier": "calendar.chambre_bleue", "tableau": "h/bleue"},
    {"cle": "verte", "nom": "Chambre verte", "lits": 2, "calendrier": "calendar.chambre_verte", "tableau": "h/verte"},
    {"cle": "jaune", "nom": "Chambre jaune", "lits": 1, "calendrier": "calendar.chambre_jaune", "tableau": "h/jaune"},
]


def preparer(dossier: Path) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "chambres.json").write_text(json.dumps(CHAMBRES), encoding="utf-8")
    cfg = Config(password=MDP, data=dossier, static=STATIQUE, attente_connexion=False, code_hote=CODE,
                 nom_hote="Hôte de démonstration", nom_maitre="Maître de démonstration", jeton_ha="jeton-demo",
                 lien_invite_base="http://ha.demo:8123", wifi_ssid="Wifi-demo", wifi_mdp="mot de passe demo")
    main.ETAT.clear()
    main.ETAT["sans_boucles"] = True
    applis = [FauxAbonne("gazette"), FauxAbonne("sillage"), FauxAbonne("carnet", relie=False)]
    fc = FauxCarnet()
    fc.gens = {"p1": {"nom": "Camille Ferrand", "prenom": "Camille", "immich_id": "im-1"},
               "p2": {"nom": "Hugo Ferrand", "prenom": "Hugo", "immich_id": "im-2"},
               "p4": {"nom": "Maximilien de La Tour-Aubert", "prenom": "Maximilien", "immich_id": ""},
               "p5": {"nom": "Nora Vidal", "prenom": "Nora", "immich_id": "im-5"}}
    fc.alim = {"p1": {"allergies": ["fruits à coque"], "intolerances": ["lactose"], "non_aimes": ["coriandre"],
                      "plaisirs": ["bonbons acidulés"], "note": "thé le matin", "aucune": False},
               "p2": {"allergies": [], "intolerances": [], "non_aimes": [], "plaisirs": [], "note": "",
                      "aucune": True}}
    main.assembler(cfg, ha=FauxHA(), abonnes_applis=applis, carnet=fc)
    main.ETAT["abonnes"]["jetons"].dormir = lambda s: None
    reg = main.ETAT["registre"]
    if reg.liste():
        return
    a = dates.aujourdhui()
    j = lambda n: (a + timedelta(days=n)).isoformat()      # noqa: E731
    s1 = reg.creer("bleue", j(-2), j(1), [{"nom": "Camille Ferrand", "personne_id": "p1"}], "maitre")
    reg.creer("bleue", j(-2), j(1), [{"nom": "Hugo Ferrand", "personne_id": "p2"}], "maitre")
    reg.noter_arrivee(s1["id"], "carte_ha")
    reg.creer("verte", j(3), j(6), [{"nom": "Léa Morel"}], "hote")
    s4 = reg.creer("verte", j(9), j(12), [{"nom": "Maximilien de La Tour-Aubert", "personne_id": "p4"}], "maitre")
    reg.modifier_dates(s4["id"], "hote", depart=j(11))
    reg.creer("jaune", j(14), j(40), [{"nom": "Inès Bonnet"}], "carte_ha")
    main.ETAT["reglages"].changer({"maison": "La Maison de démonstration", "phrases": ["bleue=Ici, le temps ralentit."]})
    applis[1].apres = main._noter_page_sillage
    applis[1].reponse = {"chemin": "/invite/demo"}
    main.ETAT["annonces"].tour()
    applis[0].pages[f"/registre/sejours/{s1['id']}/journal"] = {"invites": [
        {"nom": "Camille Ferrand", "journal": "recidive", "numero": 3, "etat": "approuve", "pdf": True}]}
    applis[0].pages[f"/registre/sejours/{s1['id']}/journal/0.pdf"] = (b"%PDF-1.4 demo", "application/pdf")
    main.ETAT["applis_demo"] = applis


if __name__ == "__main__":
    import uvicorn
    preparer(Path("/tmp/registre-demo"))
    uvicorn.run(main.app, host="127.0.0.1", port=8090)
