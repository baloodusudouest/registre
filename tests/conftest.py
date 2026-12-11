import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import Config
from tests.faux_abonne import FauxAbonne
from tests.faux_carnet import FauxCarnet
from tests.faux_ha import FauxHA

MDP = "mot-de-passe-commun-essai"
CODE = "code-hote-essai"
JETON_HA = "jeton-ha-essai"
CHAMBRES = [
    {"cle": "bleue", "nom": "Chambre bleue", "lits": 2, "calendrier": "calendar.chambre_bleue",
     "tableau": "invites/bleue", "utilisateur_jeton": "Invités Bleue"},
    {"cle": "verte", "nom": "Chambre verte", "lits": 1, "calendrier": "calendar.chambre_verte",
     "tableau": "invites/verte"},
]


class Horloge:
    """Horloge réglable : midi à Paris le jour donné."""
    def __init__(self, jour="2027-03-10"):
        self.regler(jour)

    def regler(self, jour, heure="11:00"):
        self.t = datetime.fromisoformat(f"{jour}T{heure}:00+00:00")

    def __call__(self):
        return self.t.astimezone(timezone.utc)


@pytest.fixture
def maison_essai(tmp_path, monkeypatch):
    """Toute l'appli assemblée avec un faux HA, de faux abonnés, une horloge réglable. Rend un dict."""
    for v in ("MAISON_LECTURE_SEULE", "MAISON_JETON", "ANNEAU_CLE"):
        monkeypatch.delenv(v, raising=False)
    (tmp_path / "chambres.json").write_text(json.dumps(CHAMBRES), encoding="utf-8")
    return _assembler(tmp_path)


def _assembler(tmp_path, lecture_seule=False, code=CODE):
    cfg = Config(password=MDP, data=tmp_path, static=tmp_path / "static", attente_connexion=False,
                 lecture_seule=lecture_seule, origine_lecture_seule="appli" if lecture_seule else "",
                 code_hote=code, nom_hote="Hôte d'essai", nom_maitre="Maître d'essai", jeton_ha=JETON_HA)
    ha = FauxHA()
    applis = [FauxAbonne("gazette"), FauxAbonne("sillage"), FauxAbonne("carnet")]
    horloge = Horloge()
    carnet = FauxCarnet()
    main.ETAT.clear()
    main.ETAT["sans_boucles"] = True
    main.assembler(cfg, ha=ha, abonnes_applis=applis, horloge=horloge, carnet=carnet)
    main.ETAT["abonnes"]["jetons"].dormir = lambda s: None
    main.ETAT["sans_boucles"] = True
    return {"cfg": cfg, "ha": ha, "carnet": carnet, "applis": {a.nom: a for a in applis}, "horloge": horloge,
            "registre": main.ETAT["registre"], "annonces": main.ETAT["annonces"]}


@pytest.fixture
def client(maison_essai):
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def maitre(client):
    r = client.post("/api/connexion", json={"mot_de_passe": MDP})
    assert r.status_code == 200
    return client


@pytest.fixture
def lecture_seule(tmp_path, monkeypatch):
    (tmp_path / "chambres.json").write_text(json.dumps(CHAMBRES), encoding="utf-8")
    return _assembler(tmp_path, lecture_seule=True)
