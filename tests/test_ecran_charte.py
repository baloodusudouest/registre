"""Charte commune 0.17.0 (Registre 0.13.0) à l'écran, sur PC et iPhone : ordre du menu, rail (icône, version, changelog),
ouverture sur Séjours, « À traiter » en tuiles, Réglages par blocs, Journal commun, dates et durées communes, aucun
identifiant ni nom de variable à l'écran, photos ouvertes dans Immich, contraste de la couleur de l'appli. Aucun réseau,
personnes inventées (maison de démonstration)."""
from __future__ import annotations

import json
import re

import pytest

from tests.test_ecran import (TAILLES, _a_traiter, _controler, _maintenir, _ouvrir, _tuile, adresse, navigateur)  # noqa: F401

ISO = re.compile(r"\b20\d\d-\d\d-\d\d\b")                       # une date au format machine
COURTE = re.compile(r"\b\d\d/\d\d/\d\d\b")                      # « 10/12/26 »
VARIABLE = re.compile(r"\b(?:REGISTRE|MAISON|CARNET|GAZETTE|SILLAGE|ANNEAU)_[A-Z_]{3,}\b")
IDENTIFIANT = re.compile(r"\b[0-9A-HJKMNP-TV-Z]{26}\b|\bn° [0-9A-Z]{6}\b")      # un ULID ou « n° 7PZKER »
TAILLE = list(TAILLES)


def _texte(page) -> str:
    return page.get_by_role("main").inner_text()


@pytest.mark.parametrize("taille", TAILLE)
def test_ordre_du_menu_rail_et_changelog(navigateur, adresse, taille):  # noqa: F811
    from app import __version__
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        page.get_by_role("link", name=re.compile("^À traiter")).wait_for()
        noms = [a.get_attribute("aria-label") for a in page.locator("nav[aria-label=Sections] > a").all()]
        assert re.fullmatch(r"À traiter, \d+", noms[0]) and noms[1:] == ["Séjours", "Chambres", "Personnes", "Connexion", "Réglages"]
        assert page.locator("nav[aria-label=Sections] > a[aria-current=page]").get_attribute("aria-label") == "Séjours"   # écran principal
        assert page.get_by_role("main").locator("header p.etiquette").count() == 0                    # aucun surtitre
        rail = page.get_by_role("navigation", name="Sections")
        if taille == "pc":
            assert rail.locator("img[src='/icone.svg']").is_visible()                                 # l'icône, puis le nom
            assert rail.get_by_text("Registre", exact=True).first.is_visible()
            assert rail.locator("[data-version]").inner_text().strip() == f"Registre {__version__}"
            rail.locator("[data-version]").click()
            dialogue = page.get_by_role("dialog")
            dialogue.get_by_role("heading", name=re.compile("^Nouveautés")).wait_for()
            dialogue.get_by_role("heading", level=3).first.wait_for()                                 # les versions sont lues au serveur
            assert __version__ in dialogue.inner_text()
            assert re.search(r"\d{1,2} \S+ 20\d\d", dialogue.get_by_role("heading", level=3).first.inner_text())   # « 19 déc. 2026 »
            page.keyboard.press("Escape")
            dialogue.wait_for(state="detached")
        else:
            assert not rail.locator("img").is_visible()
            page.goto(adresse + "/#/reglages")
            page.get_by_role("button", name=f"Nouveautés de la version {__version__}").click()          # la version, en bas de Réglages
            page.get_by_role("dialog").get_by_role("heading", name=re.compile("^Nouveautés")).wait_for()
        _controler(page, erreurs, f"{taille}-menu")
    finally:
        ctx.close()


def test_ouverture_sur_l_ecran_principal_et_adresses_precises(navigateur, adresse):  # noqa: F811
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "pc", None)
    try:
        page.goto(adresse + "/#/")
        page.get_by_role("heading", name="Séjours", exact=True).wait_for()
        page.goto(adresse + "/#/reglages")
        page.get_by_role("heading", name="Réglages", exact=True).wait_for()
        page.goto(adresse + "/#/n-importe-quoi")
        page.get_by_role("heading", name="Séjours", exact=True).wait_for()
        assert page.evaluate("location.hash") == "#/sejours"                                          # l'adresse dit vrai
        assert "ECRAN_PRINCIPAL = 'sejours'" in open("frontend/src/lib/config.js", encoding="utf-8").read()
        assert "Séjours" in open("docs/dossier.md", encoding="utf-8").read().split("## Écran principal")[1][:200]
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", TAILLE)
def test_a_traiter_tuiles_a_nombre_sans_zero_ni_information(navigateur, adresse, taille):  # noqa: F811
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        page.goto(adresse + "/#/a-traiter")
        page.get_by_role("heading", name="À traiter", exact=True).wait_for()
        groupe = page.get_by_role("group", name="Ce qui attend une décision")
        groupe.get_by_role("button").first.wait_for()
        tuiles = [b.get_attribute("aria-label") for b in groupe.get_by_role("button").all()]
        assert tuiles and all(re.search(r" : [1-9]\d*$", t) for t in tuiles), tuiles                     # jamais une tuile à 0
        assert not any("version" in t for t in tuiles)                                                # information : dans Réglages
        nb = sum(int(t.rsplit(" : ", 1)[1]) for t in tuiles)
        assert page.locator("nav[aria-label=Sections] [data-compteur]").inner_text() == str(nb)       # le rail compte les mêmes
        assert page.locator("[role=group] button[aria-pressed=true]").count() == 1                    # une seule liste ouverte
        corps = _texte(page)
        assert not ISO.search(corps) and not COURTE.search(corps) and not VARIABLE.search(corps) and not IDENTIFIANT.search(corps)
        _controler(page, erreurs, f"{taille}-a-traiter-tuiles")
        # plus rien à décider : une phrase, pas de bouton
        page.route("**/api/a-traiter", lambda r: r.fulfill(content_type="application/json", body=json.dumps({"tuiles": []})))
        page.reload()
        page.get_by_text("Rien à traiter.").wait_for()
        assert groupe.count() == 0
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", TAILLE)
def test_reglages_par_blocs_journal_etat_et_un_seul_enregistrer(navigateur, adresse, taille):  # noqa: F811
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        page.goto(adresse + "/#/reglages")
        page.get_by_role("heading", name="État", exact=True).wait_for()
        assert page.get_by_role("heading", level=1).inner_text() == "Réglages"
        titres = [h.inner_text() for h in page.get_by_role("main").get_by_role("heading", level=2).all()]
        assert titres[:2] == ["Chambres", "Fin des séjours"]
        assert titres.index("Invitation et porte-carte") < titres.index("Reprise depuis Home Assistant") < titres.index("Restaurer les réglages")
        assert titres[-3:] == ["Restaurer les réglages", "Journal", "État"] or titres[-2:] == ["Journal", "État"]
        assert "Écritures chez les services" not in _texte(page)                                          # remplacé par le Journal commun
        etat = page.get_by_role("region", name="État")
        etat.get_by_text("écriture possible").wait_for()
        assert "Annonces en attente de version" in etat.inner_text()
        assert not VARIABLE.search(_texte(page))                                                          # jamais un nom de variable
        # un seul « Enregistrer » dans le bloc, en pourtour seul tant que rien n'a changé
        bloc = page.get_by_role("region", name="Invitation et porte-carte")
        assert bloc.get_by_role("button", name="Enregistrer").count() == 1
        bouton = bloc.get_by_role("button", name="Enregistrer")
        page.wait_for_function("(e) => ['rgba(0, 0, 0, 0)', 'transparent'].includes(getComputedStyle(e).backgroundColor)", arg=bouton.element_handle())   # pourtour seul
        nom = bloc.get_by_label("Nom de la maison")
        ancien = nom.input_value()
        nom.fill(ancien + " bis")
        page.wait_for_function("(e) => !['rgba(0, 0, 0, 0)', 'transparent'].includes(getComputedStyle(e).backgroundColor)", arg=bouton.element_handle())   # plein une fois modifié
        bouton.click()
        bloc.get_by_text("Invitation et porte-carte enregistrés.").wait_for()
        journal = page.get_by_role("region", name="Journal")
        journal.locator("summary").first.click()                                                              # plus de 5 lignes : repliée au départ
        journal.get_by_text("Réglage modifié : Nom de la maison.").first.wait_for()
        assert not ISO.search(journal.inner_text()) and not VARIABLE.search(journal.inner_text())
        # annuler : l'ancienne valeur revient (la valeur n'a pas changé depuis). La maison de démonstration a déjà un nom :
        # rien ne s'efface, un simple clic suffit (le cas vide, en appui maintenu, est dans test_charte.py)
        ligne = journal.locator("li").filter(has_text="Réglage modifié : Nom de la maison.").first
        ligne.get_by_role("button", name="Annuler", exact=True).click()
        journal.get_by_text("annulée").first.wait_for()
        page.reload()
        page.get_by_role("region", name="Invitation et porte-carte").get_by_label("Nom de la maison").wait_for()
        assert page.get_by_label("Nom de la maison").input_value() == ancien
        _controler(page, erreurs, f"{taille}-reglages-blocs")
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", TAILLE)
def test_dates_communes_et_durees_en_nuits(navigateur, adresse, taille):  # noqa: F811
    """Le propriétaire (20/12) : trois formats sur un même écran, et « 2 j » pour deux jours du 10 au 11 (donc 1 nuit)."""
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        for ecran, attendre in (("sejours", "Camille Ferrand"), ("chambres", "Camille Ferrand")):
            page.goto(adresse + "/#/" + ecran)
            page.get_by_text(attendre).first.wait_for()
            page.wait_for_timeout(300)
            corps = _texte(page)
            assert not ISO.search(corps) and not COURTE.search(corps), ecran
            assert re.search(r"\b\d{1,2} (janv\.|févr\.|mars|avr\.|mai|juin|juil\.|août|sept\.|oct\.|nov\.|déc\.) 20\d\d\b", corps), ecran
            assert re.search(r"\d nuits?\b", corps) and not re.search(r"\b\d+ j\b", corps), ecran
        page.get_by_role("link", name="Camille Ferrand").first.click()
        page.get_by_role("heading", name="Camille Ferrand").wait_for()
        # le texte d'invitation (partagé avec les invités) contient légitimement le jeton d'accès : on le retire du contrôle
        corps = page.evaluate("""() => { const m = document.querySelector('main').cloneNode(true);
            m.querySelectorAll('[data-invitation]').forEach((e) => e.remove()); return m.textContent }""")
        assert re.search(r"20\d\d → \d{1,2} \S+ 20\d\d · \d+ nuits?", _texte(page))
        assert not ISO.search(corps) and not COURTE.search(corps) and not IDENTIFIANT.search(corps)       # ni date machine, ni « n° XXXXXX »
        assert "Journal" not in [h.inner_text() for h in page.get_by_role("main").get_by_role("heading").all()]   # c'est l'historique du séjour
        page.get_by_text("Historique du séjour").first.wait_for()
        _controler(page, erreurs, f"{taille}-fiche-dates")
    finally:
        ctx.close()


def test_chambres_sans_titre_repete_ni_signe_isole(navigateur, adresse):  # noqa: F811
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "pc", None)
    try:
        page.goto(adresse + "/#/chambres")
        page.get_by_role("heading", name="Chambres", exact=True).wait_for()
        page.locator("[data-chambre='bleue']").get_by_role("link", name="Camille Ferrand").wait_for()
        assert "Séjours de la chambre" not in _texte(page)                                                # plus de titre répété
        assert "·" not in "".join(page.locator("[data-chambre] [role=cell]").all_inner_texts()).replace("\n", "")
        libres = page.locator("[data-chambre] [role=cell] .sr-only", has_text="Lit libre")
        assert libres.count() >= 1 and libres.first.inner_text() == "Lit libre"       # un lit libre se dit aux lecteurs d'écran, sans signe
    finally:
        ctx.close()


@pytest.mark.parametrize("taille", TAILLE)
def test_une_photo_s_ouvre_dans_immich(navigateur, adresse, taille):  # noqa: F811
    from app import main
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)

    class Annuaire:
        def adresse(self, nom, prive=False):
            return "http://immich.essai:2283" if nom == "Immich" else ""
    avant = main.ETAT.get("annuaire")
    main.ETAT["annuaire"] = Annuaire()
    try:
        page.get_by_role("link", name="Camille Ferrand").first.click()
        page.get_by_role("heading", name="Camille Ferrand").wait_for()
        page.get_by_role("tab", name="Souvenirs").click()
        photos = page.locator("[data-photos]")
        photos.locator("img").first.wait_for()
        liens = photos.locator("a[href^='/api/photos/'][href$='/immich']")
        assert liens.count() == 6 and liens.first.get_attribute("target") == "_blank"
        assert "noopener" in liens.first.get_attribute("rel")
        r = page.request.get(adresse + liens.first.get_attribute("href"), max_redirects=0)
        assert r.status == 302 and r.headers["location"].startswith("http://immich.essai:2283/photos/")
        assert photos.get_by_role("link", name="Ouvrir la page Sillage", exact=True).count() == 1         # la page Sillage reste à part
        assert "immich.essai" not in page.content()                                                      # l'adresse n'est jamais dans l'écran
        _controler(page, erreurs, f"{taille}-photos-immich")
    finally:
        main.ETAT["annuaire"] = avant
        ctx.close()


def test_geste_tactile_en_deux_temps(navigateur, adresse):  # noqa: F811
    """Sur écran tactile : « Annuler le séjour » puis « Valider » (jamais un appui maintenu, jamais un panneau)."""
    from tests import demo
    ctx = navigateur.new_context(viewport=TAILLES["iphone"], device_scale_factor=2, has_touch=True, is_mobile=True)
    page = ctx.new_page()
    try:
        page.goto(adresse + "/")
        page.fill("#mot-de-passe", demo.MDP)
        page.get_by_role("button", name="Se connecter").click()
        page.get_by_role("heading", name="Séjours", exact=True).wait_for()
        page.goto(adresse + "/#/nouveau")
        page.get_by_label("Chambre", exact=True).select_option("jaune")
        from tests.test_ecran import _dates, _jour
        _dates(page, _jour(60), _jour(61))
        page.get_by_label("Premier invité").fill("Lou Tactile")
        page.get_by_role("button", name="Créer le séjour").click()
        page.get_by_role("heading", name="Lou Tactile").wait_for()
        page.get_by_role("button", name="Annuler le séjour").tap()
        page.get_by_role("button", name=re.compile("^Valider")).wait_for()
        page.wait_for_timeout(800)                                    # garde contre le double toucher (600 ms) : un vrai second geste
        page.get_by_role("button", name=re.compile("^Valider")).tap()
        page.get_by_text("Séjour annulé.").first.wait_for()
    finally:
        ctx.close()


def test_contraste_de_la_couleur_de_l_appli(navigateur, adresse):  # noqa: F811
    ctx, page, erreurs = _ouvrir(navigateur, adresse, "pc", None)
    try:
        css = page.evaluate("""() => { const s = getComputedStyle(document.documentElement);
            return ['--app', '--app-texte', '--app-contraste', '--card'].map(n => s.getPropertyValue(n).trim()) }""")
        assert css[0].lower() == "#9dc3a7"                                                              # le vert sauge de Registre
        rvb = [page.evaluate("""(c) => { const e = document.createElement('i'); e.style.color = c; document.body.append(e);
            const v = getComputedStyle(e).color; e.remove(); return v.match(/[\\d.]+/g).slice(0, 3).map(Number) }""", c) for c in css]

        def lum(c):
            f = [(v / 255) / 12.92 if v / 255 <= 0.03928 else (((v / 255) + 0.055) / 1.055) ** 2.4 for v in c]
            return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2]

        def contraste(a, b):
            x, y = sorted((lum(a), lum(b)), reverse=True)
            return (x + 0.05) / (y + 0.05)
        app, texte, sur_app, carte = rvb
        assert contraste(texte, carte) >= 4.5 and contraste(sur_app, app) >= 4.5 and contraste(app, carte) >= 3
    finally:
        ctx.close()
