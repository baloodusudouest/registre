"""0.5.0 : invitation (modèle commun, balises) et porte-carte (chevalet de chevet, une feuille A4 par séjour)."""
import dataclasses
from datetime import date

from app import invitation, main
from tests.conftest import JETON_HA

ALICE = [{"nom": "Alice Martin", "personne_id": "p-alice"}]
H = {"Authorization": f"Bearer {JETON_HA}"}


def _regler(**kw):
    main.ETAT["cfg"] = dataclasses.replace(main.ETAT["cfg"], **kw)


def test_dates_et_prenoms():
    assert invitation.periode_longue(date(2027, 3, 12), date(2027, 3, 14)) == "du vendredi 12 mars au dimanche 14 mars"
    assert invitation.periode_longue(date(2027, 3, 1), date(2027, 3, 1)) == "le lundi 1er mars"
    assert invitation.prenoms(["Alice Martin", "Bruno Petit"]) == "Alice et Bruno"
    assert invitation.prenoms(["Alice Martin", "Bruno Petit", "Chloé Roy"]) == "Alice, Bruno et Chloé"


def test_invitation_prete_puis_complete(maitre, maison_essai):
    reg, ann = maison_essai["registre"], maison_essai["annonces"]
    maitre.put("/api/reglages", json={"maison": "La Maison d'essai", "phrases": ["bleue=Dormez bien."]})
    s = reg.creer("bleue", "2027-03-12", "2027-03-14", ALICE, "maitre")
    r = maitre.get(f"/api/sejours/{s['id']}/invitation").json()
    assert "Bonjour Alice" in r["texte"] and "La Maison d'essai" in r["texte"] and "Chambre bleue" in r["texte"]
    assert set(r["manque"]) == {"{lien_acces}", "{wifi_ssid}", "{wifi_mdp}"}
    ann.tour()                                                   # le jeton est créé
    _regler(lien_invite_base="http://ha.essai:8123", wifi_ssid="Reseau-essai", wifi_mdp="mdp essai")
    r = maitre.get(f"/api/sejours/{s['id']}/invitation").json()
    assert r["manque"] == []
    assert f"http://ha.essai:8123/guest-mode/login?token=registre-{s['id']}-20270312-20270314" in r["texte"]
    assert "Reseau-essai / mdp essai" in r["texte"]


def test_ha_recoit_l_invitation_sans_le_wifi(client, maison_essai):
    reg, ann, h = maison_essai["registre"], maison_essai["annonces"], maison_essai["horloge"]
    h.regler("2027-03-12")
    _regler(lien_invite_base="http://ha.essai:8123", wifi_ssid="Reseau-essai", wifi_mdp="secret-wifi")
    reg.creer("bleue", "2027-03-12", "2027-03-14", ALICE, "maitre")
    ann.tour()
    texte = client.get("/ha/etat", headers=H).json()["chambres"]["bleue"]["invitation"]
    assert "Bonjour Alice" in texte and "{wifi_ssid} / {wifi_mdp}" in texte and "secret-wifi" not in texte
    assert "guest-mode/login?token=registre-" in texte


def test_porte_carte(maitre, maison_essai):
    reg, ann = maison_essai["registre"], maison_essai["annonces"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-14", ALICE, "maitre")
    r = maitre.get(f"/api/sejours/{s['id']}/porte-carte.pdf")
    assert r.status_code == 409 and "jeton" in r.json()["detail"]
    ann.tour()
    assert "lien d'accès invité n'est pas réglée" in maitre.get(f"/api/sejours/{s['id']}/porte-carte.pdf").json()["detail"]
    _regler(lien_invite_base="http://ha.essai:8123", wifi_ssid="Reseau-essai", wifi_mdp="mdp")
    r = maitre.get(f"/api/sejours/{s['id']}/porte-carte.pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and r.headers["content-type"] == "application/pdf"


def test_wifi_qr_echappe():
    assert invitation._wifi_qr("Ma;Box", "a:b", "WPA") == r"WIFI:T:WPA;S:Ma\;Box;P:a\:b;;"
    assert invitation._wifi_qr("Libre", "", "ouvert") == "WIFI:T:nopass;S:Libre;;"
