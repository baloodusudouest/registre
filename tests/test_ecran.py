"""Tests d'écran : Registre dans un vrai navigateur, sur PC et iPhone (maison de démonstration, aucun réseau).

À chaque écran : aucune erreur de page, aucun débordement horizontal de la page (la frise défile dans son cadre).
Sautés si Playwright ou l'interface compilée manquent (la CI les installe).

Charte 0.17.0 (Registre 0.13.0) : un geste qui efface ou clôt passe par BoutonMaintenu (appui maintenu à la souris, deux
temps au toucher) ; « À traiter » est une grille de tuiles dont une seule liste est ouverte ; dates communes, en nuits.
Les expressions régulières tournent en JavaScript (`\b` ne connaît pas les accents) : on compare des textes exacts.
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
    page.get_by_role("heading", name="Séjours", exact=True).wait_for()
    return ctx, page, erreurs


def _maintenir(page, bouton, ms: int = 1800):
    """Appui maintenu à la souris sur un BoutonMaintenu (1,5 s) : le geste n'a lieu qu'au bout du temps."""
    bouton.scroll_into_view_if_needed()
    bouton.hover()
    page.mouse.down()
    page.wait_for_timeout(ms)
    page.mouse.up()


def _tuile(page, nom: str):
    """La tuile « À traiter » dont le nom commence par `nom` (son nom accessible est « <nom> : <nombre> »)."""
    t = page.locator("[role=group] button[aria-pressed]").filter(has_text=nom)
    t.first.wait_for()
    return t.first


def _a_traiter(page, adresse, nom: str):
    """Ouvre « À traiter » puis la liste de la tuile `nom`."""
    page.goto(adresse + "/#/a-traiter")
    page.get_by_role("heading", name="À traiter", exact=True).wait_for()
    t = _tuile(page, nom)
    t.click()
    page.get_by_role("heading", name=nom, exact=True).wait_for()


def _jour(n: int) -> str:
    """Jour à n jours d'aujourd'hui (Paris), comme la maison de démonstration."""
    from datetime import timedelta

    from app import dates
    return (dates.aujourdhui() + timedelta(days=n)).isoformat()


def _cliquer_jour(page, jour: str, cal: str = "dates"):
    """Avance le calendrier `cal` jusqu'au mois du jour, puis clique le jour (0.6.0)."""
    boite = page.locator(f"[data-calendrier='{cal}']")
    for _ in range(40):
        bouton = boite.locator(f"[data-jour='{jour}']")
        if bouton.count() and bouton.first.is_visible():
            bouton.first.click()
            return
        premier = boite.locator("[data-mois]").first.get_attribute("data-mois")      # « 2027-03 » : le premier mois montré
        boite.get_by_role("button", name="Mois précédent" if jour[:7] < premier else "Mois suivant").click()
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
        page.get_by_role("heading", name="À traiter", exact=True).wait_for()
        _controler(page, erreurs, f"{taille}-a-traiter")
        page.goto(adresse + "/#/connexion")
        page.wait_for_timeout(300)
        _controler(page, erreurs, f"{taille}-connexion")
        page.goto(adresse + "/#/reglages")
        page.get_by_role("heading", name="Réglages", exact=True).wait_for()
        page.get_by_text("Chambre jaune").first.wait_for()
        _controler(page, erreurs, f"{taille}-reglages")
    finally:
        ctx.close()


def test_parcours_nouveau_sejour_puis_annulation(navigateur, adresse):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "iphone", None)
    try:
        page.goto(adresse + "/#/nouveau")
        page.get_by_label("Chambre", exact=True).select_option("jaune")
        _dates(page, _jour(2), _jour(4))
        page.get_by_label("Premier invité").fill("Noé Garnier")
        page.get_by_role("button", name="Créer le séjour").click()
        page.get_by_role("heading", name="Noé Garnier").wait_for()
        _maintenir(page, page.get_by_role("button", name="Annuler le séjour"))
        page.get_by_text("Séjour annulé.").first.wait_for()
        _controler(page, erreurs, "iphone-annule")
    finally:
        ctx.close()


def test_hote_ne_voit_pas_les_reglages_du_maitre(navigateur, adresse):
    from tests import demo
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "pc", demo.CODE)
    try:
        page.goto(adresse + "/#/reglages")
        page.get_by_role("heading", name="État", exact=True).wait_for()
        assert page.get_by_text("Terminer tous les séjours en cours").count() == 0
        for titre in ("Chambres", "Invitation et porte-carte", "Restaurer les réglages", "Journal", "Reprise depuis Home Assistant"):
            assert page.get_by_role("heading", name=titre, exact=True).count() == 0, titre      # le maître seulement
        page.get_by_role("button", name="Se déconnecter").wait_for()
        _controler(page, erreurs, "pc-reglages-hote")
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_fiche_alimentation_lue_et_modifiee(navigateur, adresse, taille):
    """Tranche carnet : allergies en rouge, ajout écrit chez carnet, retrait d'allergie par appui maintenu."""
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        page.get_by_role("link", name="Camille Ferrand").first.click()
        page.get_by_role("heading", name="Camille Ferrand").wait_for()
        bloc = page.locator("[data-aliments='p1']")
        bloc.get_by_text("fruits à coque", exact=True).wait_for()
        assert bloc.get_by_text("bonbons acidulés", exact=True).count() == 1
        _controler(page, erreurs, f"{taille}-fiche-aliments")
        kiwi = f"kiwi {taille}"                       # le serveur est commun aux deux tailles
        bloc.get_by_label("Ajouter : Allergies").fill(kiwi)
        bloc.get_by_label("Ajouter : Allergies").press("Enter")
        bloc.get_by_text(kiwi, exact=True).wait_for()
        _maintenir(page, bloc.get_by_role("button", name=f"Retirer {kiwi}"))     # appui maintenu : plus de panneau de confirmation
        page.wait_for_function("(k) => !document.body.innerText.includes(k)", arg=kiwi)
        assert bloc.get_by_text(kiwi, exact=True).count() == 0 and bloc.get_by_text("fruits à coque", exact=True).count() == 1
        _controler(page, erreurs, f"{taille}-fiche-aliments-modifiee")
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_fiche_d_un_foyer_sans_champs_de_saisie(navigateur, adresse, taille):
    from app import main
    carnet = main.ETAT["carnet"]
    carnet.foyers["p1"] = ["p1", "p2"]
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        page.get_by_role("link", name="Camille Ferrand").first.click()
        bloc = page.locator("[data-aliments='p1']")
        bloc.get_by_text("Cette fiche est un foyer : modifie l'alimentation de chaque personne dans carnet.").wait_for()
        bloc.get_by_text("fruits à coque", exact=True).wait_for()
        assert bloc.locator("input").count() == 0 and bloc.get_by_role("button").count() == 0
        _controler(page, erreurs, f"{taille}-fiche-aliments-foyer")
    finally:
        carnet.foyers.clear()
        ctx.close()


def test_nouveau_sejour_relie_a_carnet(navigateur, adresse):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "pc", None)
    try:
        page.goto(adresse + "/#/nouveau")
        page.get_by_label("Chambre", exact=True).select_option("jaune")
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
        page.get_by_label("Chambre", exact=True).select_option("jaune")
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
        page.get_by_label("Chambre", exact=True).select_option("verte")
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
        page.locator("details[data-repliable]").first.wait_for()
        page.evaluate("document.querySelectorAll('details[data-repliable]').forEach((d) => { d.open = true })")   # liste de plus de 5 : repliée au départ
        page.get_by_role("link", name="Paul Lemaire").first.wait_for()
    finally:
        ctx.close()


def test_fiche_change_les_dates_au_calendrier(navigateur, adresse):
    """0.6.0 : dans la fiche, « Modifier » ouvre le même calendrier, limité au lit du séjour."""
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "iphone", None)
    try:
        page.goto(adresse + "/#/nouveau")
        page.get_by_label("Chambre", exact=True).select_option("bleue")
        _dates(page, _jour(30), _jour(31))
        page.get_by_label("Premier invité").fill("Théo Brun")
        page.get_by_role("button", name="Créer le séjour").click()
        page.get_by_role("heading", name="Théo Brun").wait_for()
        page.get_by_role("button", name="Modifier", exact=True).click()
        _dates(page, _jour(32), _jour(34), cal="dates-fiche")
        _controler(page, erreurs, "iphone-fiche-dates")
        page.get_by_role("button", name="Enregistrer", exact=True).click()
        page.get_by_text("Séjour modifié.").wait_for()
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_modifier_chambre_dates_et_nom(navigateur, adresse, taille):
    """0.17.0 : un seul « Modifier » : chambre prise refusée sur place, puis chambre et nom changés d'un coup."""
    debut = 400 if taille == "pc" else 440
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        for chambre, nom in (("jaune", "Yann Colin"), ("bleue", "Rose Imbert")):
            page.goto(adresse + "/#/nouveau")
            page.get_by_label("Chambre", exact=True).select_option(chambre)
            _dates(page, _jour(debut), _jour(debut + 2))
            page.get_by_label("Premier invité").fill(nom)
            page.get_by_role("button", name="Créer le séjour").click()
            page.get_by_role("heading", name=nom).wait_for()
        assert page.get_by_role("button", name="Modifier les invités").count() == 0
        page.get_by_role("button", name="Modifier", exact=True).click()
        enregistrer = page.get_by_role("button", name="Enregistrer", exact=True)
        page.get_by_label("Chambre", exact=True).locator("option", has_text="Chambre jaune").wait_for(state="attached")
        page.get_by_label("Chambre", exact=True).select_option("jaune")
        page.get_by_text("Chambre jaune n'est pas libre à ces dates.").wait_for()
        assert enregistrer.is_disabled()
        page.get_by_label("Chambre", exact=True).select_option("verte")
        page.locator("[data-modifier] [data-choix-personne]").first.fill("Rose Imbert-Colin")
        _controler(page, erreurs, f"{taille}-modifier")
        enregistrer.click()
        page.get_by_text("Séjour modifié.").wait_for()
        page.get_by_role("heading", name="Rose Imbert-Colin").wait_for()
        page.get_by_text("Chambre verte, lit 1.").wait_for()
        _controler(page, erreurs, f"{taille}-modifie")
    finally:
        ctx.close()


def test_modifier_pendant_le_sejour_previent(navigateur, adresse):
    """0.17.0 : séjour commencé : arrivée fixe ; changer de chambre prévient que l'accès change. Rien n'est enregistré."""
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "iphone", None)
    try:
        page.get_by_role("link", name="Camille Ferrand").first.click()
        page.get_by_role("button", name="Modifier", exact=True).click()
        page.get_by_label("Chambre", exact=True).locator("option", has_text="Chambre jaune").wait_for(state="attached")
        assert page.get_by_label("Arrivée", exact=True).is_disabled()
        assert page.locator("[data-avis-acces]").count() == 0
        page.get_by_label("Chambre", exact=True).select_option("jaune")
        page.locator("[data-avis-acces]").wait_for()
        _controler(page, erreurs, "iphone-modifier-en-cours")
        page.get_by_role("button", name="Laisser").click()
        page.get_by_role("button", name="Modifier", exact=True).wait_for()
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


# ---------------------------------------------------------------- 0.7.0 : passés, chambres, personnes, Souvenirs

@pytest.mark.parametrize("taille", list(TAILLES))
def test_frise_deux_semaines_du_lundi(navigateur, adresse, taille):
    """0.10.0 : la frise montre 14 jours, du lundi au dimanche, sans défiler ; « Semaine » avance de 7 jours."""
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        frise = page.locator("[data-frise]")
        frise.wait_for()
        entetes = frise.locator(".frise > div.flex-col")
        assert entetes.count() == 14
        assert entetes.first.inner_text().split()[-2] == "lu"
        assert entetes.nth(13).inner_text().split()[-2] == "di"
        assert frise.evaluate("e => e.scrollWidth <= e.clientWidth + 1"), "la frise ne doit plus défiler"
        premier = entetes.first.inner_text().split()[-1]
        page.get_by_role("button", name="Avancer d'une semaine").click()
        page.wait_for_function(f"() => document.querySelector('[data-frise] .frise > div.flex-col:nth-child(2)')"
                               f".innerText.trim().split(/\\s+/).pop() !== '{premier}'")
        assert entetes.first.inner_text().split()[-2] == "lu"
        page.get_by_role("button", name="Aujourd'hui").click()
        page.wait_for_function(f"() => document.querySelector('[data-frise] .frise > div.flex-col:nth-child(2)')"
                               f".innerText.trim().split(/\\s+/).pop() === '{premier}'")
        _controler(page, erreurs, f"{taille}-frise-semaine")
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_passes_recherche_et_frise_qui_recule(navigateur, adresse, taille):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        page.get_by_role("tab", name="Passés").click()
        passes = page.locator("[data-passes]")
        passes.get_by_role("link", name="Mathilde Rey").wait_for()
        assert passes.get_by_role("link", name="Paul Durand").count() == 1
        passes.get_by_label("Chambre").select_option("verte")
        passes.get_by_role("link", name="Paul Durand").wait_for()
        page.wait_for_timeout(200)
        assert passes.get_by_role("link", name="Mathilde Rey").count() == 0
        assert passes.get_by_label("Année").locator("option").count() >= 2
        _controler(page, erreurs, f"{taille}-sejours-passes")
        page.get_by_role("tab", name="En cours et à venir").click()
        # 0.10.0 : la frise montre deux semaines (du lundi) et recule d'une semaine ; Paul Durand est à j-60…j-57
        for _ in range(9):
            page.get_by_role("button", name="Reculer d'une semaine").click()
        bande = page.locator("[data-frise] a[data-etat='termine']", has_text="Paul Durand")
        bande.wait_for()
        _controler(page, erreurs, f"{taille}-frise-reculee")
        page.get_by_label("Chercher un invité").fill("CAMILLE")
        trouves = page.locator("[data-recherche]")
        trouves.get_by_text("2 séjours pour").wait_for()
        assert trouves.get_by_role("link", name="Camille Ferrand").count() == 2
        _controler(page, erreurs, f"{taille}-recherche")
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_chambres_une_ligne_par_sejour(navigateur, adresse, taille):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        page.goto(adresse + "/#/chambres")
        page.get_by_role("heading", name="Chambres").wait_for()
        page.locator("[data-chambre='bleue']").get_by_role("link", name="Camille Ferrand").wait_for()
        _controler(page, erreurs, f"{taille}-chambres-venir")
        page.get_by_role("tab", name="Passés").click()
        bleue = page.locator("[data-chambre='bleue']")
        ligne = bleue.get_by_role("row").filter(has_text="Mathilde Rey")
        ligne.wait_for()
        assert "Théo Marchand" in ligne.inner_text()                      # les deux lits aux mêmes dates : une ligne
        assert bleue.get_by_role("row").filter(has_text="Léa Morel").count() == 1
        assert page.locator("[data-chambre='verte'] .barre").count() == 1  # le séjour « test » est barré
        _controler(page, erreurs, f"{taille}-chambres-passes")
        ligne.get_by_role("link", name="Mathilde Rey").click()
        page.get_by_role("heading", name="Mathilde Rey").wait_for()
        page.get_by_text("Repris de Home Assistant").wait_for()
        _controler(page, erreurs, f"{taille}-fiche-reprise")
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_personnes_et_corriger_le_prochain_journal(navigateur, adresse, taille):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        page.goto(adresse + "/#/personnes")
        page.get_by_role("heading", name="Personnes").wait_for()
        page.locator("[data-personnes]").get_by_text("Nom libre").first.wait_for()
        page.get_by_label("Chercher une personne").fill("camille")
        page.wait_for_timeout(500)
        _controler(page, erreurs, f"{taille}-personnes")
        page.get_by_role("link", name="Camille Ferrand").click()
        page.get_by_role("heading", name="Camille Ferrand").wait_for()
        prochain = page.locator("[data-prochain]")
        prochain.get_by_text("La Récidive n° 4").wait_for()
        journaux = page.locator("[data-journaux]")
        journaux.get_by_text("Ouvrir le PDF").first.wait_for()
        assert journaux.get_by_text("Ouvrir le PDF").count() == 2
        pdf = page.request.get(adresse + journaux.get_by_text("Ouvrir le PDF").first.get_attribute("href"))
        assert pdf.status == 200 and pdf.body()[:4] == b"%PDF"
        alim = page.locator("[data-alimentation]")
        alim.get_by_text("fruits à coque").wait_for()
        texte = alim.inner_text()
        assert "bonbons acidulés" not in texte and "thé le matin" not in texte      # jamais plaisirs ni note
        assert page.locator("[data-sejours] a").count() >= 2
        # 0.11.0 : reprise des séjours avec le livre d'or et les photos de chacun (lecture seule)
        reprise = page.locator("[data-reprise]")
        reprise.locator("[data-resume]").wait_for()
        assert "séjours" in reprise.locator("[data-resume]").inner_text().lower()
        carte = reprise.locator("[data-carte-sejour]").first
        carte.get_by_text("Un séjour dans le calme, merci pour tout.").wait_for()
        assert carte.get_by_role("button", name="Ranger").count() == 0                     # lecture seule
        carte.locator("[data-photos-sejour] img").first.wait_for()
        assert carte.locator("[data-photos-sejour] img").count() == 6
        page.wait_for_function("[...document.querySelectorAll('[data-photos-sejour] img')]"
                               ".every(i => i.complete && i.naturalWidth > 0)")
        _controler(page, erreurs, f"{taille}-personne")
        prochain.get_by_role("button", name="Corriger").click()
        prochain.get_by_label("Numéro de la Récidive").fill("6")
        _controler(page, erreurs, f"{taille}-personne-corriger")
        prochain.get_by_role("button", name="Enregistrer").click()
        prochain.get_by_text("La Récidive n° 6").wait_for()
        prochain.get_by_text("Numéro choisi à la main").wait_for()
        prochain.get_by_role("button", name="Corriger").click()                      # on remet 4 pour l'autre taille
        prochain.get_by_label("Numéro de la Récidive").fill("4")
        prochain.get_by_role("button", name="Enregistrer").click()
        prochain.get_by_text("La Récidive n° 4").wait_for()
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_souvenirs_livre_d_or_photos_et_panne_isolee(navigateur, adresse, taille):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    requetes = []
    page.on("request", lambda r: requetes.append(r.url))
    try:
        page.get_by_role("link", name="Camille Ferrand").first.click()
        page.get_by_role("heading", name="Camille Ferrand").wait_for()
        page.get_by_role("tab", name="Souvenirs").click()
        page.locator("[data-livre-or]").get_by_text("Un séjour dans le calme").wait_for()
        photos = page.locator("[data-photos]")
        photos.locator("img").first.wait_for()
        assert photos.locator("img").count() == 6
        page.wait_for_function("[...document.querySelectorAll('[data-photos] img')].every(i => i.complete && i.naturalWidth > 0)")
        assert all(i.startswith("/api/photos/") for i in photos.locator("img").evaluate_all("els => els.map(e => e.getAttribute('src'))"))
        lien = photos.get_by_role("link", name="Ouvrir la page Sillage", exact=True)
        assert lien.get_attribute("target") == "_blank" and lien.get_attribute("href").endswith("/sillage")
        html = page.content()
        assert "invite/demo" not in html and "/registre/photos" not in html and "Bearer" not in html
        assert all(u.startswith(adresse) for u in requetes), [u for u in requetes if not u.startswith(adresse)]
        assert page.locator("[data-journaux-sejour]").get_by_text("Ouvrir le PDF").count() == 1
        _controler(page, erreurs, f"{taille}-souvenirs")
        # Sillage en panne : seul le bloc photos le dit, le livre d'or reste affiché
        page.route("**/photos**", lambda r: r.fulfill(status=502, content_type="application/json",
                                                       body='{"detail": "Sillage injoignable (essai)"}')
                   if "/api/sejours/" in r.request.url else r.continue_())
        page.get_by_role("button", name="Rafraîchir").click()
        photos.get_by_text("Sillage injoignable (essai)").wait_for()
        assert page.locator("[data-livre-or]").get_by_text("Un séjour dans le calme").count() == 1
        erreurs.clear()                                              # l'erreur réseau simulée est attendue
        large = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert large <= 0
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_a_traiter_et_reprise_dans_reglages(navigateur, adresse, taille):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        _a_traiter(page, adresse, "Évènements à vérifier")
        assert page.get_by_role("button", name="Écarter").count() == 3
        page.get_by_text("Évènement répété").wait_for()
        _tuile(page, "Invités à rattacher").click()
        page.get_by_role("heading", name="Invités à rattacher", exact=True).wait_for()
        assert page.get_by_role("button", name="Garder en nom libre").count() >= 1
        _tuile(page, "Mots sans séjour").click()
        page.get_by_text("Mot ancien sans date de séjour.").wait_for()
        _controler(page, erreurs, f"{taille}-a-traiter-reprise")
        page.goto(adresse + "/#/reglages")
        bloc = page.locator("[data-reprise]")
        bloc.get_by_role("button", name="Lancer la reprise des séjours").click()
        bloc.get_by_role("button", name="Oui, copies faites : lancer la reprise").click()
        bloc.locator("[data-rapport]").wait_for()
        bloc.get_by_text("déjà connus").wait_for()                    # une relance : rien de nouveau, aucun doublon
        _controler(page, erreurs, f"{taille}-reglages-reprise")
    finally:
        ctx.close()


def test_fiche_test_et_rattachement_sur_un_sejour_termine(navigateur, adresse):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "iphone", None)
    try:
        page.get_by_role("tab", name="Passés").click()
        page.locator("[data-passes]").get_by_role("link", name="Paul Durand").click()
        page.get_by_role("heading", name="Paul Durand").wait_for()
        page.get_by_role("button", name="Relier à carnet").click()
        page.get_by_label("Personne de carnet").fill("Nora Vidal")
        page.get_by_text("Relié à carnet", exact=True).wait_for()
        _controler(page, erreurs, "iphone-fiche-rattacher")
        page.get_by_role("button", name="Relier", exact=True).click()
        page.get_by_text("Invité relié à carnet.").wait_for()
        assert page.get_by_role("button", name="Relier à carnet").count() == 0
        page.get_by_role("button", name="Marquer comme test").click()
        page.get_by_text("Séjour marqué comme test.").wait_for()
        assert page.locator("[data-badge='test']").count() == 1 and page.locator("h1.barre").count() == 1
        _controler(page, erreurs, "iphone-fiche-test")
        page.get_by_role("button", name="Retirer la marque « test »").click()
        page.get_by_text("Marque « test » retirée.").wait_for()
        assert page.locator("h1.barre").count() == 0
    finally:
        ctx.close()


def test_corriger_les_dates_d_un_sejour_repris(navigateur, adresse):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "pc", None)
    try:
        page.get_by_role("tab", name="Passés").click()
        page.locator("[data-passes]").get_by_role("link", name="Gaspard Fabre").click()
        page.get_by_role("heading", name="Gaspard Fabre").wait_for()
        page.get_by_role("button", name="Corriger", exact=True).click()
        boite = page.locator("[data-corriger]")
        _dates(page, _jour(-151), _jour(-148), cal="dates-corriger")          # le même calendrier que partout
        boite.locator("[data-apercu]").get_by_text("Après :").wait_for()
        assert "Avant" in boite.locator("[data-apercu]").inner_text()
        _controler(page, erreurs, "pc-corriger-dates")
        boite.get_by_role("button", name="Corriger les dates").click()
        page.get_by_text("Dates corrigées.").wait_for()
        assert page.locator("[data-corriger]").count() == 0 and "Terminé" in page.inner_text("header")
        _controler(page, erreurs, "pc-corriger-dates-fait")
        # un chevauchement (le séjour de Rémi ou de Sonia, jamais modifié par un test) est refusé avec un message
        page.get_by_role("button", name="Corriger", exact=True).click()
        boite = page.locator("[data-corriger]")
        _dates(page, _jour(-151), _jour(-89), cal="dates-corriger")
        boite.get_by_text("chevauchent").wait_for()
        assert boite.get_by_role("button", name="Corriger les dates").is_disabled()
    finally:
        ctx.close()


def test_n_a_pas_eu_lieu_sur_iphone(navigateur, adresse):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "iphone", None)
    try:
        page.get_by_role("tab", name="Passés").click()
        page.locator("[data-passes]").get_by_role("link", name="Bérénice Perrin").click()
        page.get_by_role("heading", name="Bérénice Perrin").wait_for()
        page.get_by_role("button", name="Corriger", exact=True).click()
        boite = page.locator("[data-corriger]")
        boite.get_by_label("N'a pas eu lieu").check()
        boite.get_by_label("Motif (facultatif)").fill("Annulé par l'invitée")
        _controler(page, erreurs, "iphone-n-a-pas-eu-lieu")
        bouton = boite.get_by_role("button", name="N'a pas eu lieu")
        page.mouse.move(0, 0)
        bouton.click()                                         # un clic court ne fait rien : il faut maintenir
        page.wait_for_timeout(300)
        assert page.get_by_text("Séjour marqué : n'a pas eu lieu.").count() == 0
        _maintenir(page, bouton)
        page.get_by_text("Séjour marqué : n'a pas eu lieu.").wait_for()
        assert "Annulé" in page.inner_text("header") and page.get_by_role("button", name="Corriger", exact=True).count() == 0
        _controler(page, erreurs, "iphone-n-a-pas-eu-lieu-fait")
    finally:
        ctx.close()


def test_rattacher_tape_avant_la_fin_de_la_lecture_de_carnet(navigateur, adresse):
    """Cause de l'instabilité de test_fiche_test_et_rattachement… : la liste de carnet arrive après coup ; un nom tapé
    avant sa réception restait « Nom libre » pour toujours. Ici la réponse est retenue jusqu'après la frappe."""
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "pc", None)
    try:
        retenues = []
        page.get_by_role("tab", name="Passés").click()
        page.locator("[data-passes]").get_by_role("link", name="Gaspard Fabre").click()
        page.get_by_role("heading", name="Gaspard Fabre").wait_for()
        page.route("**/api/personnes", lambda route: retenues.append(route))
        page.get_by_role("button", name="Relier à carnet").click()
        page.get_by_label("Personne de carnet").fill("Nora Vidal")
        page.get_by_text("Nom libre", exact=False).wait_for()
        assert retenues, "la lecture de carnet devait être en attente"
        retenues[0].continue_()
        page.get_by_text("Relié à carnet", exact=True).wait_for()
        _controler(page, erreurs, "pc-rattacher-liste-tardive")
    finally:
        ctx.close()


# ---------------------------------------------------------------- 0.8.0 : ranger le livre d'or (mots inventés de la démo)

def _mot(page, cle):
    return page.locator(f'[data-mot="{cle}"]')


def _menu_ranger(page, cle):
    m = _mot(page, cle)
    m.get_by_role("button", name="Ranger", exact=True).click()
    return m


def _ouvrir_souvenirs(page, adresse):
    page.goto(adresse + "/#/")
    page.get_by_role("link", name="Camille Ferrand").first.click()
    page.get_by_role("heading", name="Camille Ferrand").wait_for()
    page.get_by_role("tab", name="Souvenirs").click()
    page.locator("[data-livre-or]").get_by_text("Un séjour dans le calme").wait_for()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_mots_sans_sejour_menus_et_panneaux_sans_debordement(navigateur, adresse, taille):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        _a_traiter(page, adresse, "Mots sans séjour")
        _mot(page, "m-nora").wait_for()
        assert _mot(page, "m-annule").locator("[data-motif]").inner_text() == "séjour annulé"
        m = _menu_ranger(page, "m-nora")
        for nom in ("Rattacher à un séjour", "Changer le signataire", "Laisser hors séjour", "Supprimer"):
            m.get_by_role("button", name=nom, exact=True).wait_for()
        m.get_by_role("button", name="Rattacher à un séjour").click()
        m.locator("[data-proposition]").first.wait_for()
        assert m.locator("[data-proposition]").count() >= 1
        _controler(page, erreurs, f"{taille}-mots-rattacher")
        m.get_by_role("button", name="Changer le signataire").click()
        m.locator("[data-choix-signataire]").wait_for()
        _controler(page, erreurs, f"{taille}-mots-signataire")
        _controler(page, erreurs, f"{taille}-mots-supprimer")
        assert m.get_by_role("alertdialog").count() == 0           # plus de panneau de confirmation : appui maintenu
    finally:
        ctx.close()


def test_mots_sans_sejour_rattacher_puis_supprimer_sur_pc(navigateur, adresse):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "pc", None)
    try:
        _a_traiter(page, adresse, "Mots sans séjour")
        _mot(page, "m-maxi").wait_for()
        m = _menu_ranger(page, "m-maxi")
        m.get_by_role("button", name="Rattacher à un séjour").click()
        premiere = m.locator("[data-proposition]").first
        premiere.wait_for()
        assert "Maximilien" in premiere.inner_text() and "signataire invité" in premiere.inner_text()   # d'abord son séjour
        assert "Zoé" not in m.locator("[data-choix-sejour]").inner_text()      # aucun séjour annulé proposé
        premiere.click()
        m.locator("[data-confirmer-sejour]").click()
        page.get_by_text("Mot rattaché au séjour.").wait_for()
        _mot(page, "m-maxi").wait_for(state="detached")
        # supprimer : appui maintenu, puis le message de carnet est relayé
        m = _menu_ranger(page, "m-passant")
        page.mouse.move(0, 0)
        m.get_by_role("button", name="Supprimer", exact=True).click()           # un clic court ne supprime rien
        page.wait_for_timeout(300)
        assert _mot(page, "m-passant").count() == 1
        _maintenir(page, m.get_by_role("button", name="Supprimer", exact=True))
        page.get_by_text("todo.livre_or", exact=False).wait_for()
        _mot(page, "m-passant").wait_for(state="detached")
        _controler(page, erreurs, "pc-mots-apres-gestes")
    finally:
        ctx.close()


def test_mots_sans_sejour_laisser_hors_sejour_sur_iphone(navigateur, adresse):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "iphone", None)
    try:
        _a_traiter(page, adresse, "Mots sans séjour")
        m = _menu_ranger(page, "m-nora")
        m.get_by_role("button", name="Laisser hors séjour").click()
        page.get_by_text("Mot laissé hors séjour : il reste chez carnet.").wait_for()
        _mot(page, "m-nora").wait_for(state="detached")
        _controler(page, erreurs, "iphone-mots-hors-sejour")
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_souvenirs_livre_d_or_automatique_a_la_main_et_menu(navigateur, adresse, taille):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        _ouvrir_souvenirs(page, adresse)
        assert _mot(page, "m-calme").locator("[data-place]").inner_text() == "automatique"
        duo = _mot(page, "g-duo")
        assert duo.locator("[data-place]").inner_text() == "placé à la main"
        assert page.locator('[data-mot="g-duo"]').count() == 1                      # un seul mot, deux signataires
        assert "Camille Ferrand & Hugo Ferrand" in duo.locator("[data-signataires]").inner_text()
        m = _menu_ranger(page, "g-duo")
        for nom in ("Déplacer vers un autre séjour", "Détacher", "Rendre au rangement automatique",
                    "Changer le signataire", "Supprimer"):
            m.get_by_role("button", name=nom, exact=True).wait_for()
        m.get_by_role("button", name="Changer le signataire").click()
        m.get_by_label("Signataire à remplacer").wait_for()                          # deux signataires : on choisit
        _controler(page, erreurs, f"{taille}-souvenirs-menu")
    finally:
        ctx.close()


def test_souvenirs_detacher_deplacer_et_changer_le_signataire_sur_pc(navigateur, adresse):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "pc", None)
    try:
        _ouvrir_souvenirs(page, adresse)
        m = _menu_ranger(page, "m-detache")
        m.get_by_role("button", name="Détacher").click()
        page.get_by_text("Mot détaché : il reste chez carnet, hors séjour.").wait_for()
        _mot(page, "m-detache").wait_for(state="detached")
        # déplacer, en cherchant le séjour par un nom
        m = _menu_ranger(page, "m-deplace")
        m.get_by_role("button", name="Déplacer vers un autre séjour").click()
        m.get_by_label("Séjour (nom d'invité ou date)").fill("Maximilien")
        m.locator("[data-proposition]").filter(has_text="Maximilien").first.click()
        m.locator("[data-confirmer-sejour]").click()
        page.get_by_text("Mot déplacé vers l'autre séjour.").wait_for()
        _mot(page, "m-deplace").wait_for(state="detached")
        # changer un des deux signataires d'un mot de groupe : le mot reste affiché une fois
        m = _menu_ranger(page, "g-duo")
        m.get_by_role("button", name="Changer le signataire").click()
        page.wait_for_function("document.querySelectorAll('datalist option').length > 0")
        m.get_by_label("Nouveau signataire").fill("Nora Vidal")
        m.get_by_text("Relié à carnet", exact=True).wait_for()
        m.get_by_role("button", name="Changer", exact=True).click()
        page.get_by_text("Signataire changé.").wait_for()
        page.wait_for_function("document.querySelector('[data-mot=\"g-duo\"] [data-signataires]').innerText.includes('Nora Vidal')")
        assert page.locator('[data-mot="g-duo"]').count() == 1
        _controler(page, erreurs, "pc-souvenirs-apres-gestes")
    finally:
        ctx.close()


def test_hote_n_a_pas_le_bouton_supprimer(navigateur, adresse):
    from tests import demo
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "pc", demo.CODE)
    try:
        _a_traiter(page, adresse, "Mots sans séjour")
        m = _menu_ranger(page, "m-annule")
        m.get_by_role("button", name="Rattacher à un séjour").wait_for()
        assert m.get_by_role("button", name="Supprimer", exact=True).count() == 0
        _ouvrir_souvenirs(page, adresse)
        m = _menu_ranger(page, "m-calme")
        m.get_by_role("button", name="Détacher").wait_for()
        assert m.get_by_role("button", name="Supprimer", exact=True).count() == 0
        _controler(page, erreurs, "pc-hote-menu-mot")
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_carnet_sans_rangement_tuile_et_souvenirs_en_lecture_seule(navigateur, adresse, taille):
    from app import main
    carnet = main.ETAT["carnet"]
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    carnet.capacites_annoncees = []
    try:
        _a_traiter(page, adresse, "Mots sans séjour")
        page.locator("[data-mots-lecture-seule]").get_by_text("3.14.0", exact=False).wait_for()
        assert _mot(page, "m-annule").get_by_role("button", name="Ranger", exact=True).is_disabled()
        _controler(page, erreurs, f"{taille}-mots-lecture-seule")
        _ouvrir_souvenirs(page, adresse)
        page.locator("[data-livre-lecture-seule]").get_by_text("3.14.0", exact=False).wait_for()
        assert _mot(page, "m-calme").get_by_role("button", name="Ranger", exact=True).is_disabled()
        _controler(page, erreurs, f"{taille}-souvenirs-lecture-seule")
    finally:
        carnet.capacites_annoncees = ["livre-or-rangement"]
        ctx.close()


@pytest.mark.parametrize("taille", list(TAILLES))
def test_a_traiter_ouvert_sur_une_tuile_par_l_anneau(navigateur, adresse, taille):
    """Contrat 4 : « #/a-traiter?tuile=<id> » ouvre l'écran « À traiter » (la route ignore ce qui suit « ? »),
    l'élément #<id> existe et reçoit le focus ; aucune erreur de page."""
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        page.goto(adresse + "/#/a-traiter?tuile=mots")
        page.get_by_role("heading", name="À traiter", exact=True).wait_for()
        page.locator("#mots").wait_for()
        page.wait_for_function("document.activeElement && document.activeElement.id === 'mots'")
        page.get_by_role("heading", name="Mots sans séjour", exact=True).wait_for()      # la liste de la tuile visée est ouverte
        ids = [t["id"] for t in page.request.get(adresse + "/api/maison/a-traiter").json()["tuiles"] if t["nombre"] > 0]
        assert "mots" not in ids and len(ids) >= 2            # « mots » est hors badge : l'Anneau ne le compte pas, l'écran le montre
        for ident in ids:                                                  # un id d'Anneau = un id d'écran (tirets)
            assert page.locator(f"#{ident}").count() == 1, ident
        _controler(page, erreurs, f"{taille}-a-traiter-tuile")
    finally:
        ctx.close()


# ---------------------------------------------------------------- 0.15.0 : soirées de Douze points

@pytest.mark.parametrize("taille", list(TAILLES))
def test_soirees_frise_listes_fiche_et_calendrier(navigateur, adresse, taille):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        ce_soir = page.locator("[data-ligne-soirees] a[aria-label*='Demi-finale de démonstration']")
        ce_soir.wait_for()
        assert ce_soir.get_attribute("href") == "/api/soirees/3/ouvrir" and ce_soir.get_attribute("target") == "_blank"
        page.evaluate("document.querySelectorAll('details[data-repliable]').forEach((d) => { d.open = true })")
        ligne = page.locator("a[data-soiree='3']")
        ligne.get_by_text("Camille, Nora, Théo").wait_for()
        assert "3 invités" in ligne.inner_text() and "Camille (Chambre bleue)" in ligne.locator("[data-dorment]").inner_text()
        assert page.locator("a[data-soiree='1']").count() == 0                       # passée : dans l'autre onglet
        _controler(page, erreurs, f"{taille}-soirees-a-venir")
        page.get_by_role("tab", name="Passés").click()
        passee = page.locator("[data-passes] a[data-soiree='1']")
        passee.wait_for()
        _controler(page, erreurs, f"{taille}-soirees-passees")
        page.locator("[data-passes]").get_by_label("Chambre").select_option("verte")
        passee.wait_for(state="detached")                                           # une soirée n'a pas de chambre
        # la fiche du séjour en cours
        page.goto(adresse + "/#/sejours")
        page.reload()
        page.locator("[data-frise] a.bande", has_text="Camille").first.click()
        page.get_by_role("heading", name="Soirée pendant ce séjour").wait_for()
        _controler(page, erreurs, f"{taille}-soirees-fiche")
        # le calendrier d'un nouveau séjour
        page.goto(adresse + "/#/nouveau")
        page.get_by_label("Chambre", exact=True).select_option("jaune")
        page.get_by_label("Arrivée", exact=True).click()
        _cliquer_jour(page, _jour(3))
        page.locator(f"[data-jour='{_jour(4)}'][data-soiree='oui']").first.wait_for(state="attached")
        _controler(page, erreurs, f"{taille}-soirees-calendrier")
        _cliquer_jour(page, _jour(4))
        page.get_by_text("Soirée pendant ces dates : Finale de démonstration").wait_for()
        _controler(page, erreurs, f"{taille}-soirees-nouveau")
    finally:
        ctx.close()


def test_soirees_en_panne_les_sejours_restent(navigateur, adresse):
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "iphone", None)
    try:
        page.route("**/api/soirees", lambda r: r.fulfill(
            json={"soirees": [], "relie": True, "erreur": "Douze points injoignable (URLError)", "a_jour": False}))
        page.reload()
        page.locator("[data-mot-soirees]").get_by_text("Soirées non affichées : Douze points injoignable").wait_for()
        assert page.locator("[data-ligne-soirees]").count() == 0
        page.get_by_role("link", name="Camille Ferrand").first.wait_for()
        _controler(page, erreurs, "iphone-soirees-panne")
    finally:
        ctx.close()
