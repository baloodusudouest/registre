"""0.4.0 : Gazette relayée dans la fiche (journal de chaque invité, PDF approuvé), page Sillage de la chambre (chemin
reçu dans l'accusé de Sillage, donné à Home Assistant), personne d'Immich de chaque invité dans l'annonce."""
from app import main
from tests.conftest import JETON_HA

ALICE = [{"nom": "Alice Martin", "personne_id": "p-alice"}]
H = {"Authorization": f"Bearer {JETON_HA}"}


def test_annonce_porte_la_personne_d_immich(maison_essai):
    reg, ann, ap = maison_essai["registre"], maison_essai["annonces"], maison_essai["applis"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE + [{"nom": "Zoé Libre", "personne_id": ""}], "maitre")
    ann.tour()
    invites = ap["sillage"].recus[s["id"]]["invites"]
    assert invites[0]["immich_id"] == "im-alice" and invites[1]["immich_id"] == ""


def test_page_sillage_de_la_chambre(client, maison_essai):
    reg, ann, ap, h = (maison_essai[k] for k in ("registre", "annonces", "applis", "horloge"))
    ap["sillage"].apres = main._noter_page_sillage
    ap["sillage"].reponse = {"chemin": "/invite/jeton-essai"}
    h.regler("2027-03-12")
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE, "maitre")
    ann.tour()
    assert client.get("/ha/etat", headers=H).json()["chambres"]["bleue"]["sillage"] == "/invite/jeton-essai"
    client.post("/api/connexion", json={"mot_de_passe": maison_essai["cfg"].password})
    fiche = client.get(f"/api/sejours/{s['id']}").json()
    assert fiche["sillage"]["chemin"] == "/invite/jeton-essai"


def test_gazette_relayee(maitre, maison_essai):
    reg, ap = maison_essai["registre"], maison_essai["applis"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE, "maitre")
    r = maitre.get(f"/api/sejours/{s['id']}/gazette").json()
    assert r["invites"] == [] and "pas encore reçu" in r["erreur"]
    ap["gazette"].pages[f"/registre/sejours/{s['id']}/journal"] = {
        "invites": [{"nom": "Alice Martin", "journal": "gazette", "etat": "approuve", "pdf": True}]}
    ap["gazette"].pages[f"/registre/sejours/{s['id']}/journal/0.pdf"] = (b"%PDF-1.4 essai", "application/pdf")
    r = maitre.get(f"/api/sejours/{s['id']}/gazette").json()
    assert r["erreur"] == "" and r["invites"][0]["pdf"] is True
    pdf = maitre.get(f"/api/sejours/{s['id']}/gazette/0.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and pdf.headers["content-type"] == "application/pdf"
    assert maitre.get(f"/api/sejours/{s['id']}/gazette/1.pdf").status_code == 502
    ap["gazette"].panne = True
    assert "injoignable" in maitre.get(f"/api/sejours/{s['id']}/gazette").json()["erreur"]


def test_hote_ouvre_la_gazette(client, maison_essai):
    from tests.conftest import CODE
    reg, ap = maison_essai["registre"], maison_essai["applis"]
    s = reg.creer("bleue", "2027-03-12", "2027-03-16", ALICE, "maitre")
    ap["gazette"].pages[f"/registre/sejours/{s['id']}/journal/0.pdf"] = (b"%PDF-1.4 essai", "application/pdf")
    client.post("/api/connexion", json={"mot_de_passe": CODE})
    assert client.get(f"/api/sejours/{s['id']}/gazette/0.pdf").status_code == 200
