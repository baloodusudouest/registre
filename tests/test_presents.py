"""0.16.0 : qui est à la maison aujourd'hui, pour Comptoir (personnes inventées ; aujourd'hui : 2027-03-10)."""
import pytest

JETON = "jeton-commun-d-essai-123456"


def _creer(reg, a, d, nom, pid="", chambre="bleue"):
    return reg.creer(chambre, a, d, [{"nom": nom, "personne_id": pid}], "maitre")["id"]


def lire(c, jeton=JETON):
    return c.get("/externe/presents", headers={"Authorization": f"Bearer {jeton}"})


def test_porte_a_jeton(client, monkeypatch):
    monkeypatch.delenv("MAISON_JETON", raising=False)
    assert lire(client).status_code == 404
    monkeypatch.setenv("MAISON_JETON", JETON)
    assert client.get("/externe/presents").status_code == 401 and lire(client, "mauvais").status_code == 401


@pytest.mark.parametrize("a, d, la", [("2027-03-10", "2027-03-12", True), ("2027-03-08", "2027-03-10", True),      # le jour du départ compte
                                      ("2027-03-11", "2027-03-12", False)])
def test_present_du_premier_au_dernier_jour(maitre, maison_essai, monkeypatch, a, d, la):
    monkeypatch.setenv("MAISON_JETON", JETON)
    _creer(maison_essai["registre"], a, d, "Alice Martin", "p-alice")
    r = lire(maitre).json()
    assert r["jour"] == "2027-03-10"
    assert r["presents"] == ([{"personne_id": "p-alice", "nom": "Alice Martin"}] if la else [])


def test_ni_annule_ni_test(maitre, maison_essai, monkeypatch):
    monkeypatch.setenv("MAISON_JETON", JETON)
    un = _creer(maison_essai["registre"], "2027-03-10", "2027-03-12", "Alice Martin", "p-alice")
    maitre.post(f"/api/sejours/{un}/test", json={"test": True})
    deux = _creer(maison_essai["registre"], "2027-03-10", "2027-03-12", "Bruno Petit", "p-bruno", "verte")
    maitre.post(f"/api/sejours/{deux}/annuler")
    assert lire(maitre).json()["presents"] == []
