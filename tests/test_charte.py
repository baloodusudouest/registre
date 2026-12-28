"""0.13.0, charte commune 0.17.0 : Journal commun, reprise de l'ancien historique, état, changelog, même origine,
tuile du dossier de données, photo dans Immich, aucun secret dans une réponse GET. Aucun réseau, personnes inventées."""
from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import ecritures, main
from tests.conftest import CODE, JETON_HA, MDP

INV = [{"nom": "Zéphyrine Quartz", "personne_id": ""}]
RACINE = Path(__file__).resolve().parents[1]


def _lignes(client, **q):
    r = client.get("/api/journal", params=q)
    assert r.status_code == 200, r.text
    return r.json()["lignes"]


# ------------------------------------------------------------------ Journal commun
def test_le_journal_est_au_maitre_seulement(client, maitre):
    assert TestClient(main.app).get("/api/journal").status_code == 401
    hote = TestClient(main.app)
    assert hote.post("/api/connexion", json={"mot_de_passe": CODE}).status_code == 200
    assert hote.get("/api/journal").status_code == 403
    assert hote.post("/api/journal/1/annuler").status_code == 403
    assert maitre.get("/api/journal").status_code == 200


def test_un_reglage_modifie_est_au_journal_et_s_annule_seulement_s_il_est_inchange(maitre):
    maitre.put("/api/reglages", json={"maison": "Chez nous"})
    ligne = _lignes(maitre)[0]
    assert ligne["phrase"] == "Réglage modifié : Nom de la maison." and ligne["annulable"] and not ligne["annulee"]
    assert "maison" not in ligne["phrase"].split(":")[0].lower() or "Nom de la maison" in ligne["phrase"]
    # la valeur change depuis : l'annulation refuse, avec une phrase
    maitre.put("/api/reglages", json={"maison": "Chez eux"})
    r = maitre.post(f"/api/journal/{ligne['id']}/annuler")
    assert r.status_code == 409 and r.json()["detail"]
    assert maitre.get("/api/reglages").json()["reglages"]["maison"] == "Chez eux"
    # la dernière ligne, elle, s'annule : l'ancienne valeur revient
    derniere = _lignes(maitre)[0]
    assert maitre.post(f"/api/journal/{derniere['id']}/annuler").status_code == 200
    assert maitre.get("/api/reglages").json()["reglages"]["maison"] == "Chez nous"
    assert _lignes(maitre)[0]["phrase"].startswith("Annulé")


def test_le_test_d_un_sejour_se_defait_s_il_est_inchange(maitre, maison_essai):
    s = maison_essai["registre"].creer("bleue", "2027-03-12", "2027-03-14", INV, "maitre")
    assert maitre.post(f"/api/sejours/{s['id']}/test", json={"test": True}).status_code == 200
    ligne = _lignes(maitre)[0]
    assert "Chambre bleue" in ligne["phrase"] and "12 au 14 mars 2027" in ligne["phrase"]
    assert s["id"] not in str(ligne) and "Zéphyrine" not in str(ligne)              # ni identifiant brut, ni nom d'invité
    assert maitre.post(f"/api/journal/{ligne['id']}/annuler").status_code == 200
    assert maitre.get(f"/api/sejours/{s['id']}").json()["test"] in (False, 0)
    assert maitre.post(f"/api/journal/{ligne['id']}/annuler").status_code == 409          # déjà annulé


def test_l_annulation_d_un_geste_vers_les_services_est_refusee_en_lecture_seule(maitre, maison_essai):
    s = maison_essai["registre"].creer("bleue", "2027-03-12", "2027-03-14", INV, "maitre")
    maitre.post(f"/api/sejours/{s['id']}/test", json={"test": True})
    ligne = _lignes(maitre)[0]
    main.ETAT["cfg"] = dataclasses.replace(main.ETAT["cfg"], lecture_seule=True, origine_lecture_seule="appli")
    r = maitre.post(f"/api/journal/{ligne['id']}/annuler")
    assert r.status_code == 409 and "lecture seule" in r.json()["detail"].lower() and "REGISTRE_" not in r.json()["detail"]
    # un réglage est interne à l'appli : il s'annule même en lecture seule (charte § 8)
    maitre.put("/api/reglages", json={"maison": "Chez nous"})
    assert maitre.post(f"/api/journal/{_lignes(maitre)[0]['id']}/annuler").status_code == 200


def test_les_annonces_ecrivent_des_phrases_francaises(maitre, maison_essai):
    s = maison_essai["registre"].creer("bleue", "2027-03-12", "2027-03-14", INV, "maitre")
    maison_essai["annonces"].tour()
    # un geste fait par l'écran porte le nom affiché, jamais « maitre »
    maitre.post(f"/api/sejours/{s['id']}/invites", json={"invites": INV})
    texte = " ".join(l["phrase"] for l in _lignes(maitre))
    assert "(maitre)" not in texte and "(hote)" not in texte and "journal_ecritures" not in texte


def test_jeton_supprime_dans_ha_est_refuse_en_lecture_seule(maitre, maison_essai):
    reg, ann = maison_essai["registre"], maison_essai["annonces"]
    maison_essai["ha"].admin = False
    s = reg.creer("bleue", "2027-03-12", "2027-03-14", INV, "maitre")
    ann.tour()
    reg.annuler(s["id"], "maitre")
    ann.tour()
    jid = {t["id"]: t for t in maitre.get("/api/a-traiter").json()["tuiles"]}["jetons"]["elements"][0]["id"]
    main.ETAT["cfg"] = dataclasses.replace(main.ETAT["cfg"], lecture_seule=True, origine_lecture_seule="appli")
    r = maitre.post(f"/api/jetons/{jid}/supprime")
    assert r.status_code >= 400 and "lecture seule" in r.json()["detail"].lower()
    main.ETAT["cfg"] = dataclasses.replace(main.ETAT["cfg"], lecture_seule=False, origine_lecture_seule="")
    assert maitre.post(f"/api/jetons/{jid}/supprime").json()["ok"]


# ------------------------------------------------------------------ reprise de l'ancien historique
def _ancienne(base, quand, service, quoi, sejour_id="", detail="", ok=1):
    base.executer("INSERT INTO journal_ecritures (quand, service, quoi, sejour_id, detail, ok) VALUES (?,?,?,?,?,?)",
                  (quand, service, quoi, sejour_id, detail, ok))


def test_reprise_de_l_ancien_historique_sans_perte_ni_doublon(maitre, maison_essai):
    base = maison_essai["registre"].base
    s = maison_essai["registre"].creer("bleue", "2027-03-12", "2027-03-14", INV, "maitre")
    _ancienne(base, "2026-12-12T17:22:00+01:00", "carnet", "alimentation modifiée (maitre)", s["id"], "abcdef0123")
    _ancienne(base, "2026-12-13T09:00:00+01:00", "reprise", "reprise des séjours (hote)", "", "3 séjours", ok=0)
    j, ecr = main.ETAT["journal"], main.ETAT["ecritures"]
    avant = len(_lignes(maitre))
    assert ecritures.reprendre_anciennes(base, j, ecr) == 2
    lignes = _lignes(maitre)
    assert len(lignes) == avant + 2
    texte = " ".join(f"{l['phrase']} {l['detail'] or ''}" for l in lignes)
    assert "Maître d'essai" in texte and "Hôte d'essai" in texte           # « (maitre) » est devenu le nom affiché
    assert "(maitre)" not in " ".join(l["phrase"] for l in lignes)
    assert "Chambre bleue" in texte and "abcdef0123" in texte             # le séjour se reconnaît, le détail technique est gardé
    assert any("pas abouti" in (l["detail"] or "") for l in lignes)       # l'échec reste dit
    # une seconde passe ne reprend rien ; une ligne ajoutée plus tard est reprise seule (une clé par ligne, jamais de marque globale)
    assert ecritures.reprendre_anciennes(base, j, ecr) == 0
    _ancienne(base, "2026-12-14T09:00:00+01:00", "gazette", "journal à préparer", s["id"])
    assert ecritures.reprendre_anciennes(base, j, ecr) == 1 and ecritures.reprendre_anciennes(base, j, ecr) == 0
    assert len(_lignes(maitre)) == avant + 3


def test_reprise_reconnait_aussi_par_maitre_et_par_hote(maitre, maison_essai):
    """Anciennes lignes « alimentation modifiée par maitre » (sans parenthèses) : l'auteur devient le nom affiché."""
    base = maison_essai["registre"].base
    _ancienne(base, "2026-12-12T17:22:00+01:00", "carnet", "alimentation modifiée par maitre")
    _ancienne(base, "2026-12-12T17:23:00+01:00", "carnet", "alimentation modifiée par hote")
    assert ecritures.reprendre_anciennes(base, main.ETAT["journal"], main.ETAT["ecritures"]) == 2
    phrases = [l["phrase"] for l in _lignes(maitre)]
    assert any("par Maître d'essai" in p for p in phrases) and any("par Hôte d'essai" in p for p in phrases)
    assert not any("par maitre" in p or "par hote" in p for p in phrases)


def test_la_copie_de_nuit_prend_aussi_journal_db(maitre, tmp_path):
    from app import maison
    bases = main.bases_a_copier()
    assert [b.name for b in bases] == ["registre.db", "journal.db"] and all(b.is_file() for b in bases)
    maison.copier_bases(bases, tmp_path)
    assert (tmp_path / "journal-derniere.db").is_file() and (tmp_path / "registre-derniere.db").is_file()


# ------------------------------------------------------------------ état, changelog, tuile « donnees »
def test_etat_et_changelog(maitre, maison_essai):
    e = maitre.get("/api/etat").json()
    assert e["donnees_ecriture"] is True and e["lecture_seule"] is False
    assert e["en_attente_de_version"] == {"nombre": 0, "abonnes": []}
    c = maitre.get("/api/changelog").json()
    assert c["version"] == main.__version__ and c["versions"] and c["versions"][0]["version"] == main.__version__
    assert TestClient(main.app).get("/api/etat").status_code == 401 and TestClient(main.app).get("/api/changelog").status_code == 401


def test_le_dockerfile_embarque_le_changelog():
    assert "COPY CHANGELOG.md ./CHANGELOG.md" in (RACINE / "Dockerfile").read_text(encoding="utf-8")
    assert (RACINE / "CHANGELOG.md").read_text(encoding="utf-8").lstrip().startswith("# ")


def test_dossier_de_donnees_refuse_l_ecriture_tuile_et_etat(maitre, maison_essai, monkeypatch):
    main.A_TRAITER.oublier()
    monkeypatch.setattr(main, "_essai_ecriture", lambda dossier: "ecriture")
    with pytest.raises(OSError):                              # le tour échoue : la tâche passe en erreur dans /health
        main.verifier_donnees()
    assert maitre.get("/api/etat").json()["donnees_ecriture"] is False
    tuiles = {t["id"]: t for t in maitre.get("/api/a-traiter").json()["tuiles"]}
    assert tuiles["donnees"]["nombre"] == 1
    main.A_TRAITER.oublier()
    assert any(t["id"] == "donnees" and t["nombre"] == 1 for t in maitre.get("/api/maison/a-traiter").json()["tuiles"])


def test_les_annonces_en_attente_de_version_ne_comptent_pas_a_traiter(maitre, maison_essai, monkeypatch):
    class Faux:
        def non_recues(self): return []
        def en_attente_de_version(self): return {"nombre": 3, "abonnes": [{"libelle": "Gazette", "nombre": 3}]}
    monkeypatch.setitem(main.ETAT, "annonces", Faux())
    assert main._nombre_a_traiter() == 0
    tuiles = {t["id"]: t for t in maitre.get("/api/maison/a-traiter").json()["tuiles"]}
    assert "version" not in tuiles
    assert maitre.get("/api/etat").json()["en_attente_de_version"]["nombre"] == 3


# ------------------------------------------------------------------ même origine sur toute écriture
def test_une_ecriture_d_un_autre_site_est_refusee(maitre):
    r = maitre.put("/api/reglages", json={"maison": "X"}, headers={"Origin": "https://autre.example"})
    assert r.status_code == 403
    assert maitre.get("/api/reglages").json()["reglages"]["maison"] != "X"
    ok = maitre.put("/api/reglages", json={"maison": "Y"}, headers={"Origin": "http://testserver"})
    assert ok.status_code == 200
    # la connexion reste ouverte (l'écran de connexion n'a pas encore de session) ; un autre site ne passe pas pour autant en maître
    assert TestClient(main.app).post("/api/connexion", json={"mot_de_passe": "faux-faux-faux"},
                                     headers={"Origin": "https://autre.example"}).status_code != 403


def test_meme_origine_sec_fetch_site_fiche_de_service_et_annulation_au_journal(maitre):
    autre = {"Sec-Fetch-Site": "cross-site"}
    assert maitre.put("/api/reglages", json={"maison": "Z"}, headers=autre).status_code == 403
    assert maitre.put("/api/reglages", json={"maison": "Z"}, headers={"Sec-Fetch-Site": "same-site"}).status_code == 403
    assert maitre.put("/api/reglages", json={"maison": "W"}, headers={"Sec-Fetch-Site": "same-origin"}).status_code == 200
    # la fiche d'un service (Vérifier) et l'annulation au Journal passent aussi par la garde
    for chemin in ("/api/maison/services/ha/verifier", "/api/journal/1/annuler"):
        assert maitre.post(chemin, headers=autre).status_code == 403, chemin
        assert maitre.post(chemin, headers={"Origin": "https://autre.example"}).status_code == 403, chemin
    assert maitre.get("/api/reglages").json()["reglages"]["maison"] == "W"


# ------------------------------------------------------------------ une photo s'ouvre dans Immich
class _Annuaire:
    def __init__(self, adresse): self._a = adresse
    def adresse(self, nom, prive=False):
        return self._a if nom == "Immich" else ""


def test_un_clic_sur_une_photo_ouvre_cette_photo_dans_immich(maitre, monkeypatch):
    monkeypatch.setitem(main.ETAT, "annuaire", None)
    r = maitre.get("/api/photos/ab12-cd34/immich", follow_redirects=False)
    assert r.status_code == 404 and "Immich" in r.json()["detail"]               # adresse inconnue : jamais devinée
    monkeypatch.setitem(main.ETAT, "annuaire", _Annuaire("http://immich.essai:2283/"))
    r = maitre.get("/api/photos/ab12-cd34/immich", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "http://immich.essai:2283/photos/ab12-cd34"
    assert maitre.get("/api/photos/../etc/immich", follow_redirects=False).status_code in (404, 405)
    assert maitre.get("/api/photos/a%2Fb/immich", follow_redirects=False).status_code == 404
    assert TestClient(main.app).get("/api/photos/ab12/immich", follow_redirects=False).status_code == 401      # sans connexion : refusé


# ------------------------------------------------------------------ secrets (format.md § 3.9)
def test_aucune_valeur_secrete_dans_une_reponse_get(maison_essai, monkeypatch):
    secrets = {"mdp": MDP, "code": CODE, "ha": JETON_HA, "commun": "jeton-commun-essai-xyz", "anneau": "cle-anneau-essai-xyz",
               "ha_token": "jeton-ha-lecture-essai", "ha_admin": "jeton-ha-admin-essai", "wifi": "motdepasse-wifi-essai"}
    monkeypatch.setenv("MAISON_JETON", secrets["commun"])
    monkeypatch.setenv("ANNEAU_CLE", secrets["anneau"])
    main.ETAT["cfg"] = dataclasses.replace(main.ETAT["cfg"], ha_token=secrets["ha_token"], ha_token_admin=secrets["ha_admin"],
                                           wifi_mdp=secrets["wifi"], wifi_ssid="Reseau-essai")
    s = maison_essai["registre"].creer("bleue", "2027-03-12", "2027-03-14", INV, "maitre")
    maison_essai["annonces"].tour()
    with TestClient(main.app) as c:
        assert c.post("/api/connexion", json={"mot_de_passe": MDP}).status_code == 200
        chemins = ["/api/session", "/api/etat", "/api/changelog", "/api/journal", "/api/reglages", "/api/chambres", "/api/sejours",
                   "/api/a-traiter", "/api/maison/services", "/api/maison/a-traiter", "/health", "/ha/etat", "/externe/sauvegarde",
                   f"/api/sejours/{s['id']}", f"/api/sejours/{s['id']}/aliments", f"/api/sejours/{s['id']}/gazette",
                   "/api/annuaire", "/api/personnes", "/api/reprise", "/api/restaurer", "/api/frise", "/api/chambres/tableau"]
        # toutes les routes GET sans paramètre, en plus de la liste : rien de ce que l'appli sait lire ne doit rendre un secret
        for route in main.app.routes:
            m, p = getattr(route, "methods", None) or set(), getattr(route, "path", "")
            if "GET" in m and p.startswith(("/api/", "/ha/", "/externe/", "/health")) and "{" not in p and p not in chemins:
                chemins.append(p)
        lues = 0
        for chemin in chemins:
            # chaque porte avec SON jeton : /ha/… le jeton de Home Assistant, /externe/… le jeton commun de la maison
            jeton = JETON_HA if chemin.startswith("/ha/") else secrets["commun"] if chemin.startswith("/externe") else ""
            r = c.get(chemin, headers={"Authorization": f"Bearer {jeton}"} if jeton else {})
            if chemin in ("/ha/etat", "/externe/sauvegarde", "/externe/presents"):
                assert r.status_code == 200, f"{chemin} doit répondre avec son jeton ({r.status_code})"
            lues += 1
            corps = r.text + str(dict(r.headers))
            for nom, valeur in secrets.items():
                assert valeur not in corps, f"{chemin} rend le secret « {nom} »"
        assert lues >= 20
    # Exception voulue et unique : le texte d'invitation PARTAGÉ avec les invités contient le mot de passe du wifi (c'est sa
    # fonction : il part sur le téléphone de l'hôte, qui le transmet). Le test la fige pour qu'elle ne s'étende pas.
    with TestClient(main.app) as c:
        c.post("/api/connexion", json={"mot_de_passe": MDP})
        texte = c.get(f"/api/sejours/{s['id']}/invitation").json()["texte"]
        assert secrets["wifi"] in texte and secrets["ha"] not in texte and secrets["mdp"] not in texte


def test_annuler_une_premiere_saisie_de_reglage_demande_un_appui_maintenu(maitre):
    assert maitre.get("/api/reglages").json()["reglages"]["phrases"] == []
    maitre.put("/api/reglages", json={"phrases": ["bleue=Dormez bien."]})
    assert _lignes(maitre)[0]["maintenir"] is True                       # annuler effacerait la phrase tapée
    maitre.put("/api/reglages", json={"phrases": ["bleue=Bonne nuit."]})
    assert not _lignes(maitre)[0].get("maintenir")                       # l'ancienne phrase reviendrait
