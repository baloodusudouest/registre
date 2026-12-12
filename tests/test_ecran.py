"""Tests d'écran : Registre dans un vrai navigateur, sur PC et iPhone (maison de démonstration, aucun réseau).

À chaque écran : aucune erreur de page, aucun débordement horizontal de la page (la frise défile dans son cadre).
Sautés si Playwright ou l'interface compilée manquent (la CI les installe).
"""
from __future__ import annotations

import os
import shutil
import socket
import threading
import time
from pathlib import Path

import pytest

pw = pytest.importorskip("playwright.sync_api")
STATIQUE = Path(__file__).resolve().parents[1] / "app" / "static"
pytestmark = pytest.mark.skipif(not (STATIQUE / "index.html").exists(),
                                reason="interface non compilée (cd frontend && npx vite build)")
TAILLES = {"pc": {"width": 1366, "height": 900}, "iphone": {"width": 390, "height": 844}}
CAPTURES = os.environ.get("CAPTURES")          # dossier : garder les captures (revue à l'œil)


@pytest.fixture(scope="module")
def adresse(tmp_path_factory):
    import httpx
    import uvicorn

    from app import main
    from tests import demo
    demo.preparer(tmp_path_factory.mktemp("ecran"))
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    serveur = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=serveur.run, daemon=True).start()
    for _ in range(200):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    serveur.should_exit = True


@pytest.fixture(scope="module")
def navigateur():
    with pw.sync_playwright() as p:
        chrome = os.environ.get("CHROME") or shutil.which("google-chrome")
        b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
        yield b
        b.close()


def _ouvrir(navigateur, adresse, taille, secret):
    from tests import demo
    ctx = navigateur.new_context(viewport=TAILLES[taille], device_scale_factor=2 if taille == "iphone" else 1)
    page = ctx.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.on("console", lambda m: erreurs.append(m.text) if m.type == "error" else None)
    page.goto(adresse + "/")
    page.fill("#mot-de-passe", secret or demo.MDP)
    page.get_by_role("button", name="Se connecter").click()
    page.get_by_role("heading", name="Séjours").wait_for()
    return ctx, page, erreurs


def _jour(n: int) -> str:
    """Jour à n jours d'aujourd'hui (Paris), comme la maison de démonstration."""
    from datetime import timedelta

    from app import dates
    return (dates.aujourdhui() + timedelta(days=n)).isoformat()


def _cliquer_jour(page, jour: str, cal: str = "dates"):
    """Avance le calendrier `cal` jusqu'au mois du jour, puis clique le jour (0.6.0)."""
    boite = page.locator(f"[data-calendrier='{cal}']")
    for _ in range(14):
        bouton = boite.locator(f"[data-jour='{jour}']")
        if bouton.count() and bouton.first.is_visible():
            bouton.first.click()
            return
        boite.get_by_role("button", name="Mois suivant").click()
    raise AssertionError(f"jour {jour} introuvable dans le calendrier {cal}")


def _dates(page, arrivee: str, depart: str, cal: str = "dates", champ: str = "Arrivée"):
    """Clic sur le champ d'arrivée, clic sur l'arrivée, clic sur le dernier jour : le calendrier se referme."""
    page.get_by_label(champ, exact=True).click()
    _cliquer_jour(page, arrivee, cal)
    _cliquer_jour(page, depart, cal)
    page.locator(f"[data-calendrier='{cal}']").wait_for(state="detached")


def _controler(page, erreurs, nom):
    page.wait_for_timeout(250)
    large = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert large <= 0, f"{nom} : débordement horizontal de {large} px"
    assert not erreurs, f"{nom} : {erreurs}"
    if CAPTURES:
        Path(CAPTURES).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=f"{CAPTURES}/{nom}.png", full_page=True)


@pytest.mark.parametrize("taille", list(TAILLES))
def test_ecrans(navigateur, adresse, taille):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        page.get_by_text("Camille Ferrand").first.wait_for()
        _controler(page, erreurs, f"{taille}-sejours")
        page.get_by_role("link", name="Léa Morel").first.click()
        page.get_by_role("heading", name="Léa Morel").wait_for()
        _controler(page, erreurs, f"{taille}-fiche")
        page.goto(adresse + "/#/nouveau")
        page.get_by_role("heading", name="Nouveau séjour").wait_for()
        _controler(page, erreurs, f"{taille}-nouveau")
        page.goto(adresse + "/#/a-traiter")
        page.get_by_role("heading", name="À traiter").wait_for()
        _controler(page, erreurs, f"{taille}-a-traiter")
        page.goto(adresse + "/#/connexion")
        page.wait_for_timeout(300)
        _controler(page, erreurs, f"{taille}-connexion")
        page.goto(adresse + "/#/reglages")
        page.get_by_role("heading", name="Réglages").wait_for()
        page.get_by_text("Chambre jaune").first.wait_for()
        _controler(page, erreurs, f"{taille}-reglages")
    finally:
        ctx.close()


def test_parcours_nouveau_sejour_puis_annulation(navigateur, adresse):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "iphone", None)
    try:
        page.goto(adresse + "/#/nouveau")
        page.get_by_label("Chambre").select_option("jaune")
        _dates(page, _jour(2), _jour(4))
        page.get_by_label("Premier invité").fill("Noé Garnier")
        page.get_by_role("button", name="Créer le séjour").click()
        page.get_by_role("heading", name="Noé Garnier").wait_for()
        page.get_by_role("button", name="Annuler le séjour").click()
        page.get_by_role("button", name="Annuler le séjour").last.click()
        page.get_by_text("Séjour annulé.").first.wait_for()
        _controler(page, erreurs, "iphone-annule")
    finally:
        ctx.close()


def test_hote_ne_voit_pas_les_reglages_du_maitre(navigateur, adresse):
    from tests import demo
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "pc", demo.CODE)
    try:
        page.goto(adresse + "/#/reglages")
        page.get_by_text("Connecté comme Hôte de démonstration").wait_for()
        assert page.get_by_text("Terminer tous les séjours en cours").count() == 0
        _controler(page, erreurs, "pc-reglages-hote")
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_fiche_alimentation_lue_et_modifiee(navigateur, adresse, taille):
    """Tranche carnet : allergies en rouge, ajout écrit chez carnet, retrait d'allergie confirmé."""
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        page.get_by_role("link", name="Camille Ferrand").first.click()
        page.get_by_role("heading", name="Camille Ferrand").wait_for()
        bloc = page.locator("[data-aliments='p1']")
        bloc.get_by_text("fruits à coque").wait_for()
        assert bloc.get_by_text("bonbons acidulés").count() == 1
        _controler(page, erreurs, f"{taille}-fiche-aliments")
        kiwi = f"kiwi {taille}"                       # le serveur est commun aux deux tailles
        bloc.get_by_label("Ajouter : Allergies").fill(kiwi)
        bloc.get_by_label("Ajouter : Allergies").press("Enter")
        bloc.get_by_text(kiwi).wait_for()
        bloc.get_by_role("button", name=f"Retirer {kiwi}").click()
        page.get_by_role("alertdialog").get_by_role("button", name="Retirer").click()
        page.wait_for_timeout(300)
        assert bloc.get_by_text(kiwi).count() == 0 and bloc.get_by_text("fruits à coque").count() == 1
        _controler(page, erreurs, f"{taille}-fiche-aliments-modifiee")
    finally:
        ctx.close()


def test_nouveau_sejour_relie_a_carnet(navigateur, adresse):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "pc", None)
    try:
        page.goto(adresse + "/#/nouveau")
        page.get_by_label("Chambre").select_option("jaune")
        _dates(page, _jour(5), _jour(6))
        page.get_by_label("Premier invité").fill("Nora Vidal")
        page.get_by_text("Relié à carnet").wait_for()
        page.get_by_label("Premier invité").fill("Nora Vida")
        page.get_by_text("Nom libre").wait_for()
        page.get_by_label("Premier invité").fill("Nora Vidal")
        page.get_by_role("button", name="Créer le séjour").click()
        page.get_by_role("heading", name="Nora Vidal").wait_for()
        page.get_by_text("Allergies jamais vérifiées : à demander.").wait_for()
        _controler(page, erreurs, "pc-nouveau-relie")
    finally:
        ctx.close()


def test_invitation_et_porte_carte(navigateur, adresse):
    """0.5.0 : invitation prête dans la fiche, porte-carte PDF, réglages de l'invitation."""
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "iphone", None)
    try:
        page.get_by_role("link", name="Camille Ferrand").first.click()
        bloc = page.locator("[data-invitation]")
        bloc.get_by_text("Bonjour Camille").wait_for()
        assert bloc.get_by_text("guest-mode/login?token=").count() == 1
        lien = bloc.get_by_role("link", name="Porte-carte à imprimer (PDF)")
        pdf = page.request.get(adresse + lien.get_attribute("href"))
        assert pdf.status == 200 and pdf.body()[:4] == b"%PDF"
        _controler(page, erreurs, "iphone-fiche-invitation")
        page.goto(adresse + "/#/reglages")
        page.get_by_role("heading", name="Invitation et porte-carte").wait_for()
        assert page.get_by_label("Nom de la maison").input_value() == "La Maison de démonstration"
        _controler(page, erreurs, "iphone-reglages-invitation")
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_calendrier_jours_complets_barres(navigateur, adresse, taille):
    """0.6.0 : la chambre jaune (un lit) est prise de j+14 à j+40 : ces jours sont barrés et ne se cliquent pas ;
    après une arrivée, un départ qui traverserait ces jours est impossible."""
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        page.goto(adresse + "/#/nouveau")
        page.get_by_label("Chambre").select_option("jaune")
        page.get_by_label("Arrivée", exact=True).click()
        boite = page.locator("[data-calendrier='dates']")
        boite.wait_for()
        for _ in range(3):
            if boite.locator(f"[data-jour='{_jour(20)}']").first.is_visible():
                break
            boite.get_by_role("button", name="Mois suivant").click()
        plein = boite.locator(f"[data-jour='{_jour(20)}']").first
        assert plein.get_attribute("data-complet") == "oui" and plein.is_disabled()
        _controler(page, erreurs, f"{taille}-calendrier")
        page.keyboard.press("Escape")
        boite.wait_for(state="detached")
        page.get_by_label("Arrivée", exact=True).click()
        _cliquer_jour(page, _jour(10))
        loin = boite.locator(f"[data-jour='{_jour(15)}']")
        if loin.count() and loin.first.is_visible():
            assert loin.first.is_disabled()
    finally:
        ctx.close()


def test_deux_invites_sur_une_page(navigateur, adresse):
    """0.6.0 : « + Ajouter un invité » sur la même page ; le deuxième à d'autres dates ; deux séjours créés."""
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "pc", None)
    try:
        page.goto(adresse + "/#/nouveau")
        page.get_by_label("Chambre").select_option("verte")
        _dates(page, _jour(20), _jour(22))
        page.get_by_label("Premier invité").fill("Zoé Lemaire")
        page.get_by_role("button", name="Ajouter un invité").click()
        page.get_by_label("Deuxième invité").fill("Paul Lemaire")
        page.get_by_label("À d'autres dates").check()
        _dates(page, _jour(21), _jour(23), cal="dates2", champ="Arrivée du deuxième invité")
        _controler(page, erreurs, "pc-nouveau-deux")
        page.get_by_role("button", name="Créer les séjours").click()
        page.get_by_role("heading", name="Zoé Lemaire").wait_for()
        page.goto(adresse + "/#/sejours")
        page.get_by_role("link", name="Paul Lemaire").first.wait_for()
    finally:
        ctx.close()


def test_fiche_change_les_dates_au_calendrier(navigateur, adresse):
    """0.6.0 : dans la fiche, « Modifier les dates » ouvre le même calendrier, limité au lit du séjour."""
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "iphone", None)
    try:
        page.goto(adresse + "/#/nouveau")
        page.get_by_label("Chambre").select_option("bleue")
        _dates(page, _jour(30), _jour(31))
        page.get_by_label("Premier invité").fill("Théo Brun")
        page.get_by_role("button", name="Créer le séjour").click()
        page.get_by_role("heading", name="Théo Brun").wait_for()
        page.get_by_role("button", name="Modifier les dates").click()
        _dates(page, _jour(32), _jour(34), cal="dates-fiche")
        _controler(page, erreurs, "iphone-fiche-dates")
        page.get_by_role("button", name="Enregistrer les dates").click()
        page.get_by_text("Dates enregistrées.").wait_for()
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_aucun_sejour_une_action_sur_place(navigateur, adresse, taille):
    """0.6.2 (audit du 12/12/2026) : la liste vide propose d'en noter un, au lieu de renvoyer au bouton du haut."""
    import json

    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        def vider(route):
            r = route.fetch()
            corps = r.json()
            corps["sejours"] = []
            route.fulfill(response=r, body=json.dumps(corps))
        page.route("**/api/sejours", vider)
        page.reload()
        page.get_by_text("Personne n'est attendu pour l'instant.").wait_for()
        page.get_by_role("link", name="Noter un séjour").click()
        page.get_by_role("heading", name="Nouveau séjour").wait_for()
        _controler(page, erreurs, f"{taille}-sejours-vide")
    finally:
        ctx.close()
