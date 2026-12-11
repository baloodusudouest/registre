"""Le VRAI client de carnet (app/carnet.py) avec une fausse ouverture HTTP : adresses, jeton, mémoire courte,
dernière valeur gardée quand carnet se tait, pause d'une minute après une panne."""
from __future__ import annotations

import io
import json
import urllib.error

from app.carnet import Carnet, ErreurCarnet


class Ouvreur:
    def __init__(self):
        self.panne = False
        self.demandes = []

    def __call__(self, req, timeout=0):
        self.demandes.append((req.get_method(), req.full_url, req.headers.get("Authorization"),
                              json.loads(req.data) if req.data else None))
        if self.panne:
            raise OSError("muet")
        if "/registre/aliments/modifier" in req.full_url:
            corps = json.loads(req.data)
            if corps["personne_id"] == "p-x":
                raise urllib.error.HTTPError(req.full_url, 404, "x", {},
                                             io.BytesIO(b'{"detail": "Personne inconnue de carnet."}'))
            return io.BytesIO(json.dumps({"allergies": corps["ajouts"].get("allergies", []), "statut": "a_connaitre"}).encode())
        if "/registre/aliments" in req.full_url:
            return io.BytesIO(b'{"allergies": ["arachide"], "plaisirs": ["chips"], "statut": "a_connaitre"}')
        return io.BytesIO(b'{"personnes": [{"personne_id": "p-a", "nom": "A"}, {"nom": "sans id"}]}')


class Horloge:
    t = 1000.0

    def __call__(self):
        return self.t


def _client():
    o, h = Ouvreur(), Horloge()
    return Carnet(lambda: "http://carnet.essai:8096/", lambda: "jeton-commun", ouvrir=o, horloge=h), o, h


def test_adresses_jeton_et_memoire():
    c, o, h = _client()
    assert [p["personne_id"] for p in c.personnes()] == ["p-a"]
    c.personnes()
    assert len(o.demandes) == 1                                       # gardé 5 min
    assert o.demandes[0][:3] == ("GET", "http://carnet.essai:8096/registre/personnes", "Bearer jeton-commun")
    fiche, a_jour = c.aliments("p-a")
    assert a_jour and fiche["allergies"] == ["arachide"] and fiche["plaisirs"] == ["chips"]
    assert o.demandes[-1][1].endswith("/registre/aliments?personne_id=p-a")


def test_carnet_muet_derniere_valeur_et_pause():
    c, o, h = _client()
    c.aliments("p-a")
    h.t += 200
    o.panne = True
    fiche, a_jour = c.aliments("p-a")
    assert fiche["allergies"] == ["arachide"] and a_jour is False
    n = len(o.demandes)
    assert c.aliments("p-b") == (None, False)                         # en pause : pas d'appel
    assert len(o.demandes) == n
    h.t += 61
    o.panne = False
    assert c.aliments("p-b")[1] is True


def test_modifier_envoie_une_operation_et_dit_l_erreur():
    c, o, _ = _client()
    f = c.modifier("p-a", {"allergies": ["kiwi"]}, {}, confirme=True)
    corps = o.demandes[-1][3]
    assert corps["operation"].startswith("registre-") and corps["confirme"] is True and f["allergies"] == ["kiwi"]
    try:
        c.modifier("p-x", {"allergies": ["kiwi"]}, {})
    except ErreurCarnet as exc:
        assert exc.statut == 404 and "inconnue" in str(exc)
    else:
        raise AssertionError("erreur attendue")


def test_pas_relie_aucun_appel():
    o = Ouvreur()
    c = Carnet(lambda: "", lambda: "jeton", ouvrir=o)
    assert c.relie() is False
    try:
        c.personnes()
    except ErreurCarnet:
        pass
    assert o.demandes == []
