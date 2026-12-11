"""Registre : seul maître des séjours de la maison d'hôtes (dossier du 08/12/2026, avenant du 09/12/2026).

Routes
- public : /health, /api/session, /api/connexion, /api/deconnexion ;
- session (maître ou hôte) : /api/chambres, /api/sejours…, /api/a-traiter, /api/envois…, /api/jetons…,
  /api/personnes, /api/sejours/{id}/aliments, /api/personnes/{personne_id}/aliments (carnet ≥ 3.10) ;
- maître seulement : Réglages (/api/reglages PUT, /api/restaurer), /api/journal, /api/terminer-tous,
  /api/chambres/recharger ;
- Home Assistant (REGISTRE_JETON_HA) : /ha/etat, /ha/sejours… ;
- l'Anneau : /externe/sauvegarde (MAISON_JETON), /api/maison/services (session ou ANNEAU_CLE).
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from . import __version__, dates, maison
from .abonnes import AbonneAppli, AbonneCalendrier, AbonneJetons
from .annonces import Annonces
from .auth import COMMUN, DUREE, Sessions, SessionsHote, en_https, role
from .base import Base
from .carnet import Carnet, ErreurCarnet, aliments_de_chambre, nettoyer_listes
from . import invitation
from .chambres import Chambres
from .config import APPLI, Config, charger
from .ha import HomeAssistant
from .sejours import Refus, Registre

ETAT: dict = {}
PUBLIQUES = ("/api/connexion", "/api/session")
RESERVEES_MAITRE = ("/api/restaurer", "/api/journal", "/api/terminer-tous", "/api/chambres/recharger")
journal = logging.getLogger("registre")
HEURE_COPIE = "02:40"           # copie de nuit de registre.db (hors de maison.HEURES_COPIE, qui ne connaît pas Registre)
HEURE_NUIT = (0, 1)             # passage de nuit : 00:01 heure de Paris
TOUR_ANNONCES_S = 30

REGLAGES_DEFAUTS: dict = {
    "maison": "",                          # nom de la maison dans l'invitation et sur le porte-carte
    "invitation": invitation.MODELE_DEFAUT,  # modèle commun, balises {prenoms} {maison} {chambre} {dates}…
    "phrases": [],                         # « cle=phrase » : phrase de chaque chambre au dos du porte-carte
}
REGLAGES_VARIABLES: dict = {}
EXCLUS_SAUVEGARDE: tuple[str, ...] = ()


# ================================================================ assemblage

def _fichier_generation(cfg: Config, nom: str = "session_generation") -> Path:
    return cfg.data / nom


def _lire_generation(cfg: Config, nom: str = "session_generation") -> int:
    try:
        return int(_fichier_generation(cfg, nom).read_text().strip())
    except (OSError, ValueError):
        return 0


def _immich_de(personne_id: str) -> str:
    """La personne d'Immich d'une fiche carnet (dernière liste lue ; carnet muet : vide, Sillage cherchera par le nom)."""
    cn = ETAT.get("carnet")
    if cn is None:
        return ""
    personnes = cn.personnes_connues()
    if not personnes and cn.relie():
        try:
            personnes = cn.personnes()
        except ErreurCarnet:
            personnes = []
    return next((p.get("immich_id") or "" for p in personnes if p["personne_id"] == personne_id), "")


def _noter_page_sillage(annonce: dict, reponse: dict) -> None:
    """L'accusé de Sillage porte le chemin de la page d'invitation de la chambre (vide : plus d'invités)."""
    if isinstance(reponse, dict) and isinstance(reponse.get("chemin"), str):
        ETAT["base"].executer("INSERT INTO pages_sillage (chambre, chemin, maj_le) VALUES (?, ?, ?) "
                              "ON CONFLICT(chambre) DO UPDATE SET chemin = excluded.chemin, maj_le = excluded.maj_le",
                              (annonce["chambre"], reponse["chemin"][:200],
                               datetime.now(timezone.utc).isoformat(timespec="seconds")))


def _page_sillage(chambre: str) -> str:
    l = ETAT["base"].ligne("SELECT chemin FROM pages_sillage WHERE chambre = ?", (chambre,))
    return l["chemin"] if l else ""


def assembler(cfg: Config, ha=None, abonnes_applis=None, horloge=None, carnet=None) -> None:
    """Construit tout l'état de l'appli. Les tests passent un faux HA et de faux abonnés."""
    cfg.data.mkdir(parents=True, exist_ok=True)
    base = Base(cfg.data / "registre.db")
    chambres = Chambres(cfg.data / "chambres.json")
    ha = ha if ha is not None else HomeAssistant(cfg.ha_url, cfg.ha_token, cfg.ha_token_admin)
    annuaire = maison.Annuaire() if (abonnes_applis is None or carnet is None) else None

    def adresse(var: str, nom: str):
        return lambda: var or annuaire.adresse(nom)

    if carnet is None:
        carnet = Carnet(adresse(cfg.carnet_url, "carnet"), maison.jeton_a_envoyer)
    if abonnes_applis is None:
        abonnes_applis = [
            AbonneAppli("gazette", "Gazette", adresse(cfg.gazette_url, "Gazette"), maison.jeton_a_envoyer),
            AbonneAppli("sillage", "Sillage", adresse(cfg.sillage_url, "Sillage"), maison.jeton_a_envoyer,
                        apres=_noter_page_sillage),
            AbonneAppli("carnet", "carnet", adresse(cfg.carnet_url, "carnet"), maison.jeton_a_envoyer),
        ]
    abonnes = [AbonneCalendrier(ha, chambres, base), AbonneJetons(ha, chambres, base, horloge=horloge),
               *abonnes_applis]
    annonces = Annonces(base, abonnes, lecture_seule=lambda: cfg.lecture_seule)
    registre = Registre(base, chambres, annonces, horloge=horloge)
    registre.immich_de = _immich_de
    annonces.registre = registre
    ETAT["annuaire"] = annuaire
    ETAT.update(cfg=cfg, base=base, chambres=chambres, ha=ha, carnet=carnet, annonces=annonces, registre=registre,
                abonnes={a.nom: a for a in abonnes},
                sessions=Sessions(APPLI, cfg.password, _lire_generation(cfg)),
                hote=SessionsHote(cfg.code_hote, _lire_generation(cfg, "hote_generation")),
                reglages=maison.Reglages(cfg.data / "reglages.json", REGLAGES_DEFAUTS, REGLAGES_VARIABLES))
    ETAT.setdefault("lire_anneau", None)


async def _boucle_annonces() -> None:
    maison.TACHES.declarer("annonces", TOUR_ANNONCES_S)
    reveil = asyncio.Event()
    ETAT["annonces"].reveil = reveil
    while True:
        try:
            async with maison.TACHES.tour_async("annonces"):
                await asyncio.to_thread(ETAT["annonces"].tour)
        except Exception as exc:       # noqa: BLE001 — la boucle ne meurt jamais (leçon R4)
            journal.warning("tour des annonces raté : %s", maison.message_erreur(exc))
        reveil.clear()
        try:
            await asyncio.wait_for(reveil.wait(), TOUR_ANNONCES_S)
            await asyncio.sleep(2)     # regroupe les gestes rapprochés
        except asyncio.TimeoutError:
            pass


def prochain_passage(maintenant_utc: datetime) -> datetime:
    """Prochain 00:01 de Paris (UTC), strictement après maintenant."""
    paris = maintenant_utc.astimezone(dates.PARIS)
    for j in range(0, 3):
        jour = paris.date() + timedelta(days=j)
        cible = datetime(jour.year, jour.month, jour.day, *HEURE_NUIT, tzinfo=dates.PARIS).astimezone(timezone.utc)
        if cible > maintenant_utc:
            return cible
    raise RuntimeError("impossible")


async def _boucle_nuit() -> None:
    maison.TACHES.declarer("passage-de-nuit", 86400)
    while True:
        try:
            async with maison.TACHES.tour_async("passage-de-nuit"):
                await asyncio.to_thread(ETAT["registre"].passage_de_nuit)
        except Exception as exc:       # noqa: BLE001
            journal.warning("passage de nuit raté : %s", maison.message_erreur(exc))
        cible = prochain_passage(datetime.now(timezone.utc))
        while (reste := (cible - datetime.now(timezone.utc)).total_seconds()) > 0:
            await asyncio.sleep(min(reste, 3600))


@asynccontextmanager
async def cycle(app: FastAPI):
    if "registre" not in ETAT:
        assembler(ETAT.get("cfg") or charger())
    taches = []
    if not ETAT.get("sans_boucles"):
        taches = [asyncio.create_task(_boucle_annonces()), asyncio.create_task(_boucle_nuit()),
                  asyncio.create_task(maison.planifier_copie(APPLI, [ETAT["base"].chemin],
                                                             ETAT["cfg"].data / "copies", HEURE_COPIE))]
    yield
    for t in taches:
        t.cancel()


app = FastAPI(title=APPLI, version=__version__, lifespan=cycle, docs_url=None, redoc_url=None)


# ================================================================ sécurité

def role_de(request: Request) -> str | None:
    if "sessions" not in ETAT:
        return None
    return role(ETAT["sessions"], ETAT["hote"], request.cookies)


@app.middleware("http")
async def garde(request: Request, appel):
    chemin = request.url.path
    if chemin.startswith("/api/") and chemin not in PUBLIQUES:
        r = role_de(request)
        if r is None:
            return JSONResponse({"detail": "Connexion nécessaire."}, status_code=401)
        reserve = chemin.startswith(RESERVEES_MAITRE) or (chemin == "/api/reglages" and request.method != "GET")
        if reserve and r != "maitre":
            return JSONResponse({"detail": "Réservé au maître de maison."}, status_code=403)
        request.state.role = r
    reponse = await appel(request)
    if chemin.startswith(("/api/", "/externe/", "/ha/")):
        reponse.headers["Cache-Control"] = "no-store"
    return reponse


def auteur(request: Request) -> str:
    return getattr(request.state, "role", None) or "maitre"


def exiger_jeton_ha(request: Request) -> None:
    attendu = ETAT["cfg"].jeton_ha
    if not attendu:
        raise HTTPException(404, "Not Found")             # jeton vide : porte fermée
    if not maison.jeton_valide(maison.jeton_propose(request.headers), (attendu,)):
        raise HTTPException(401, "Jeton manquant ou invalide.")


@app.exception_handler(Refus)
async def _refus(_: Request, exc: Refus):
    return JSONResponse({"detail": str(exc)}, status_code=exc.statut)


# ================================================================ fiches « Connexion » (contrat 3)
SERVICES = maison.Services(APPLI)


def _declarer_services() -> None:
    def ha_essai():
        return ETAT["ha"].essai()

    def appli_essai(nom):
        return lambda: ETAT["abonnes"][nom].essai()

    SERVICES.ajouter(
        "home-assistant", "Home Assistant",
        lit="Les évènements des calendriers des chambres ; avec le jeton administrateur, la liste des jetons "
            "d'invité (pour supprimer ceux de Registre).",
        ecrit="Les calendriers des chambres (recopie de Registre, marqueur registre:<id>) et les jetons d'invité "
              "(création ; suppression seulement avec le jeton administrateur).",
        regle=lambda: "ha" in ETAT and ETAT["ha"].relie(),
        reglage="REGISTRE_HA_URL et REGISTRE_HA_TOKEN (utilisateur registre) ; REGISTRE_HA_TOKEN_ADMIN facultatif",
        essai=ha_essai)
    lus = {"carnet": "Les personnes proposées pour un séjour et l'alimentation des invités (allergies, intolérances, "
                     "non aimés, plaisirs, note d'hôte) : /registre/… (carnet 3.10 ou plus récent)."}
    for nom, libelle, ecrit in (
            ("gazette", "Gazette", "Chaque changement de séjour (journal à préparer, à retirer)."),
            ("sillage", "Sillage", "Chaque changement de séjour (page d'invité de la chambre)."),
            ("carnet", "carnet", "Chaque changement de séjour (séjours de chaque invité) et l'alimentation modifiée "
                                 "dans la fiche d'un séjour (ajouts et retraits, écrits tout de suite).")):
        SERVICES.ajouter(nom, libelle, genre="maison", cible=nom,
                         lit=lus.get(nom, "Rien pour l'instant (accusés de réception seulement)."), ecrit=ecrit,
                         regle=(lambda n: lambda: "abonnes" in ETAT and ETAT["abonnes"][n].relie())(nom),
                         reglage="MAISON_JETON", essai=appli_essai(nom))


_declarer_services()
maison.monter_services(app, SERVICES, lambda r: role_de(r) is not None)


# ================================================================ public

@app.get("/health")
def sante(request: Request):
    session_ok = role_de(request) is not None
    corps = {"ok": True, "version": __version__, **maison.sante(request, session_ok=session_ok)}
    # les nombres ne disent rien sans session ni ANNEAU_CLE (présence d'invités sur le réseau local)
    if session_ok or maison.cle_anneau_valide(request.headers):
        corps["nombres"] = {"sejours_a_venir": len(ETAT["registre"].liste()), "a_traiter": _nombre_a_traiter()}
    return corps


@app.get("/api/session")
def session(request: Request):
    r = role_de(request)
    cfg = ETAT["cfg"]
    return {"connecte": r is not None, "role": r, "version": __version__,
            "nom": (cfg.nom_maitre if r == "maitre" else cfg.nom_hote) if r else "",
            "lecture_seule": cfg.lecture_seule, "origine_lecture_seule": cfg.origine_lecture_seule}


@app.post("/api/connexion")
async def connexion(request: Request, corps: dict = Body(...)):
    """Un seul champ : le mot de passe commun (maître) ou le code de l'hôte."""
    s, h = ETAT["sessions"], ETAT["hote"]
    if ETAT["cfg"].attente_connexion:
        await asyncio.sleep(s.attente())
    propose = str(corps.get("mot_de_passe", ""))
    if s.verifier_mot_de_passe(propose):
        r = JSONResponse({"ok": True, "role": "maitre"})
        r.set_cookie(s.cookie, s.creer(), max_age=DUREE, httponly=True, samesite="strict", secure=en_https(request))
        return r
    if h.actif and h.verifier_code(propose):
        r = JSONResponse({"ok": True, "role": "hote"})
        r.set_cookie(h.cookie, h.creer(), max_age=DUREE, httponly=True, samesite="strict", secure=en_https(request))
        return r
    if h.actif and h.bloque():
        raise HTTPException(429, f"Trop d'essais : réessaie dans {int(h.bloque() // 60) + 1} min.")
    raise HTTPException(401, "Mot de passe ou code incorrect.")


@app.post("/api/deconnexion")
def deconnexion(request: Request):
    r_ = role_de(request)
    cfg = ETAT["cfg"]
    if r_ == "hote":
        h = ETAT["hote"]
        h.generation += 1
        try:
            _fichier_generation(cfg, "hote_generation").write_text(str(h.generation))
        except OSError:
            pass
    else:
        s = ETAT["sessions"]
        s.generation += 1
        try:
            _fichier_generation(cfg).write_text(str(s.generation))
        except OSError:
            pass
    r = JSONResponse({"ok": True})
    r.delete_cookie(ETAT["sessions"].cookie)
    r.delete_cookie(ETAT["hote"].cookie)
    if r_ == "maitre":
        r.delete_cookie(COMMUN)
    return r


# ================================================================ séjours (session)

def _chambres_publiques() -> dict:
    ch = ETAT["chambres"]
    return {"chambres": [c.public() for c in ch.toutes()], "erreur": ch.erreur}


@app.get("/api/chambres")
def api_chambres():
    return _chambres_publiques()


@app.post("/api/chambres/recharger")
def api_chambres_recharger():
    ETAT["chambres"].recharger()
    return _chambres_publiques()


@app.get("/api/sejours")
def api_sejours(depuis: str = ""):
    try:
        d = dates.jour(depuis) if depuis else None
    except ValueError as exc:
        raise HTTPException(400, "Date attendue sous la forme AAAA-MM-JJ.") from exc
    reg: Registre = ETAT["registre"]
    return {"aujourdhui": reg.aujourdhui().isoformat(), "sejours": reg.liste(depuis=d),
            **_chambres_publiques()}


def _fiche(sejour_id: str) -> dict:
    s = ETAT["registre"].sejour(sejour_id, complet=True)
    s["envois"] = ETAT["annonces"].etat_sejour(sejour_id)
    noms = {"maitre": ETAT["cfg"].nom_maitre, "hote": ETAT["cfg"].nom_hote, "carte_ha": "Carte Home Assistant",
            "registre": "Registre", "reprise": "Reprise"}
    for h in s["historique"]:
        h["auteur_nom"] = noms.get(h["auteur"], h["auteur"])
    s["habitues"] = [i["personne_id"] for i in s["invites"]
                     if ETAT["registre"].habitue(i["personne_id"], sejour_id)]
    return s


@app.get("/api/sejours/{sejour_id}")
def api_sejour(request: Request, sejour_id: str):
    s = _fiche(sejour_id)
    chemin = _page_sillage(s["chambre"])
    adresse = ""
    if chemin and ETAT.get("annuaire") is not None:
        adresse = ETAT["annuaire"].adresse("Sillage", prive=maison.est_prive(request.url.hostname or ""))
    adresse = adresse or (ETAT["cfg"].sillage_url or "")
    s["sillage"] = {"chemin": chemin, "lien": (adresse.rstrip("/") + chemin) if chemin and adresse else ""}
    return s


@app.get("/api/sejours/{sejour_id}/gazette")
def api_gazette(sejour_id: str):
    """Le journal de chaque invité (Gazette ou La Récidive), lu chez Gazette ; l'hôte n'a pas besoin d'un accès à Gazette."""
    ETAT["registre"].sejour(sejour_id)                           # 404 si inconnu
    g = ETAT["abonnes"].get("gazette")
    if g is None or not g.relie():
        return {"invites": [], "erreur": "Gazette n'est pas reliée."}
    try:
        return {"invites": (g.lire(f"/registre/sejours/{sejour_id}/journal") or {}).get("invites") or [], "erreur": ""}
    except RuntimeError as exc:
        msg = str(exc)
        if "404" in msg:
            msg = "Gazette n'a pas encore reçu ce séjour."
        return {"invites": [], "erreur": msg}


@app.get("/api/sejours/{sejour_id}/gazette/{rang}.pdf")
def api_gazette_pdf(sejour_id: str, rang: int):
    """Le PDF approuvé, relayé tel quel (Registre n'en garde pas de copie)."""
    ETAT["registre"].sejour(sejour_id)
    g = ETAT["abonnes"].get("gazette")
    if g is None or not g.relie():
        raise HTTPException(503, "Gazette n'est pas reliée.")
    try:
        contenu, _ = g.lire(f"/registre/sejours/{sejour_id}/journal/{int(rang)}.pdf", brut=True, delai=60)
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    return Response(contenu, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="journal-{sejour_id[-6:]}-{int(rang) + 1}.pdf"'})


@app.post("/api/sejours")
def api_creer(request: Request, corps: dict = Body(...)):
    s = ETAT["registre"].creer(str(corps.get("chambre", "")), corps.get("arrivee"), corps.get("depart"),
                               corps.get("invites"), auteur(request), lit=corps.get("lit"),
                               album=str(corps.get("album") or ""))
    return _fiche(s["id"])


@app.post("/api/sejours/{sejour_id}/dates")
def api_dates(request: Request, sejour_id: str, corps: dict = Body(...)):
    ETAT["registre"].modifier_dates(sejour_id, auteur(request), corps.get("arrivee"), corps.get("depart"),
                                    version_attendue=corps.get("version"))
    return _fiche(sejour_id)


@app.post("/api/sejours/{sejour_id}/invites")
def api_invites(request: Request, sejour_id: str, corps: dict = Body(...)):
    ETAT["registre"].modifier_invites(sejour_id, auteur(request), corps.get("invites"))
    return _fiche(sejour_id)


@app.post("/api/sejours/{sejour_id}/annuler")
def api_annuler(request: Request, sejour_id: str):
    ETAT["registre"].annuler(sejour_id, auteur(request))
    return _fiche(sejour_id)


# ================================================================ personnes et alimentation (carnet ≥ 3.10)

@app.get("/api/personnes")
def api_personnes():
    """Personnes proposées par carnet pour un séjour ; carnet muet : liste vide et message (nom libre toujours permis)."""
    cn = ETAT["carnet"]
    if not cn.relie():
        return {"personnes": [], "erreur": "carnet n'est pas relié : saisis le nom à la main."}
    try:
        return {"personnes": cn.personnes(), "erreur": ""}
    except ErreurCarnet as exc:
        return {"personnes": cn.personnes_connues(), "erreur": str(exc)}


@app.get("/api/sejours/{sejour_id}/aliments")
def api_aliments_sejour(sejour_id: str):
    """L'alimentation de chaque invité du séjour, lue chez carnet (plaisirs et note d'hôte compris : ils ne quittent
    jamais Registre vers HA)."""
    s = ETAT["registre"].sejour(sejour_id)
    cn = ETAT["carnet"]
    sortie = []
    for inv in s["invites"]:
        ligne = {"nom": inv["nom"], "personne_id": inv["personne_id"], "aliments": None, "a_jour": False,
                 "etat": "sans_fiche"}
        if inv["personne_id"]:
            if not cn.relie():
                ligne["etat"] = "pas_relie"
            else:
                fiche, a_jour = cn.aliments(inv["personne_id"])
                ligne.update(aliments=fiche, a_jour=a_jour, etat="lu" if fiche is not None else "injoignable")
        sortie.append(ligne)
    return {"invites": sortie}


@app.post("/api/personnes/{personne_id}/aliments")
def api_modifier_aliments(request: Request, personne_id: str, corps: dict = Body(...)):
    """Ajouts et retraits écrits directement chez carnet (pas de file) ; un échec s'affiche tout de suite."""
    cfg = ETAT["cfg"]
    if cfg.lecture_seule:
        raise HTTPException(409, "Registre est en lecture seule : rien n'est écrit chez carnet.")
    ajouts, retraits = nettoyer_listes(corps.get("ajouts")), nettoyer_listes(corps.get("retraits"))
    if not ajouts and not retraits:
        raise HTTPException(400, "Rien à ajouter ni à retirer.")
    try:
        fiche = ETAT["carnet"].modifier(personne_id, ajouts, retraits, confirme=corps.get("confirme") is True)
    except ErreurCarnet as exc:
        _noter_ecriture("carnet", "alimentation non modifiée", str(exc), ok=False)
        raise HTTPException(502 if exc.statut is None or exc.statut >= 500 else exc.statut, str(exc)) from exc
    _noter_ecriture("carnet", f"alimentation modifiée par {auteur(request)}", "", ok=True)
    return {"aliments": fiche}


def _noter_ecriture(service: str, quoi: str, detail: str, ok: bool) -> None:
    """Journal des écritures : jamais le contenu (allergies) ni le nom de la personne."""
    ETAT["base"].executer("INSERT INTO journal_ecritures (quand, service, quoi, sejour_id, detail, ok) "
                          "VALUES (?, ?, ?, ?, ?, ?)",
                          (datetime.now(timezone.utc).isoformat(timespec="seconds"), service, quoi, "",
                           detail[:300], int(ok)))


# ================================================================ invitation et porte-carte (0.5.0)

def _jeton_actif(sejour_id: str) -> str:
    l = ETAT["base"].ligne("SELECT uid FROM jetons WHERE sejour_id = ? AND etat = 'actif' AND uid != '' "
                           "ORDER BY id DESC LIMIT 1", (sejour_id,))
    return l["uid"] if l else ""


def _phrase(chambre: str) -> str:
    for ligne in ETAT["reglages"].get("phrases"):
        cle_, _, texte = str(ligne).partition("=")
        if cle_.strip() == chambre:
            return texte.strip()
    return ""


def _valeurs_invitation(s: dict, avec_wifi: bool = True) -> dict:
    cfg, regl = ETAT["cfg"], ETAT["reglages"]
    v = {"{prenoms}": invitation.prenoms([i["nom"] for i in s["invites"]]),
         "{maison}": regl.get("maison"), "{chambre}": s["chambre_nom"],
         "{dates}": invitation.periode_longue(dates.jour(s["arrivee"]), dates.jour(s["depart"])),
         "{lien_acces}": invitation.lien_acces(cfg.lien_invite_base, _jeton_actif(s["id"]))}
    if avec_wifi:
        v["{wifi_ssid}"] = cfg.wifi_ssid
        v["{wifi_mdp}"] = cfg.wifi_mdp if cfg.wifi_securite != "ouvert" else "(réseau ouvert)"
    return v


@app.get("/api/sejours/{sejour_id}/invitation")
def api_invitation(sejour_id: str):
    """L'invitation prête à partager (wifi compris) et ce qui manque encore (jeton pas encore créé, wifi pas réglé…)."""
    s = ETAT["registre"].sejour(sejour_id)
    modele = ETAT["reglages"].get("invitation")
    v = _valeurs_invitation(s)
    return {"texte": invitation.remplir(modele, v), "manque": invitation.manques(v, modele)}


@app.get("/api/sejours/{sejour_id}/porte-carte.pdf")
def api_porte_carte(sejour_id: str):
    """Le chevalet de chevet du séjour, une feuille A4 (choix de Julien du 11/12/2026)."""
    s = ETAT["registre"].sejour(sejour_id)
    cfg = ETAT["cfg"]
    uid = _jeton_actif(sejour_id)
    if not uid:
        raise HTTPException(409, "Le jeton d'accès n'est pas encore créé dans Home Assistant : pas de porte-carte.")
    if not cfg.lien_invite_base:
        raise HTTPException(409, "REGISTRE_LIEN_INVITE_BASE n'est pas réglée : le QR d'accès n'aurait pas d'adresse.")
    if not cfg.wifi_ssid:
        raise HTTPException(409, "REGISTRE_WIFI_SSID n'est pas réglée : pas de QR du wifi.")
    pdf = invitation.porte_carte(
        maison=ETAT["reglages"].get("maison"), noms=[i["nom"] for i in s["invites"]], chambre=s["chambre_nom"],
        arrivee=dates.jour(s["arrivee"]), depart=dates.jour(s["depart"]),
        lien=invitation.lien_acces(cfg.lien_invite_base, uid), wifi_ssid=cfg.wifi_ssid, wifi_mdp=cfg.wifi_mdp,
        wifi_securite=cfg.wifi_securite, phrase=_phrase(s["chambre"]))
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="porte-carte-{s["chambre"]}-{s["id_court"]}.pdf"'})


@app.post("/api/sejours/{sejour_id}/terminer")
def api_terminer(request: Request, sejour_id: str):
    ETAT["registre"].terminer(sejour_id, auteur(request))
    return _fiche(sejour_id)


@app.post("/api/sejours/{sejour_id}/arrivee")
def api_arrivee(request: Request, sejour_id: str):
    ETAT["registre"].noter_arrivee(sejour_id, auteur(request))
    return _fiche(sejour_id)


@app.post("/api/sejours/{sejour_id}/album")
def api_album(request: Request, sejour_id: str, corps: dict = Body(...)):
    ETAT["registre"].changer_album(sejour_id, auteur(request), str(corps.get("album") or ""))
    return _fiche(sejour_id)


@app.post("/api/terminer-tous")
def api_terminer_tous(request: Request):
    return {"termines": ETAT["registre"].terminer_tous(auteur(request))}


# ================================================================ À traiter

def _jetons_a_supprimer() -> list[dict]:
    return ETAT["base"].lignes("SELECT j.id, j.nom_jeton, j.debut, j.fin, j.sejour_id FROM jetons j "
                               "WHERE j.etat = 'a_supprimer' ORDER BY j.id")


def _a_traiter() -> list[dict]:
    non_recues = ETAT["annonces"].non_recues()
    jetons = _jetons_a_supprimer()
    tuiles = [
        {"id": "annonces", "nom": "Annonces non reçues", "nombre": len(non_recues), "elements": non_recues},
        {"id": "jetons", "nom": "Jetons à supprimer", "nombre": len(jetons), "elements": jetons},
    ]
    if ETAT["chambres"].erreur:
        tuiles.insert(0, {"id": "chambres", "nom": "Chambres à régler", "nombre": 1,
                          "elements": [{"message": ETAT["chambres"].erreur}]})
    return tuiles


def _nombre_a_traiter() -> int:
    return sum(t["nombre"] for t in _a_traiter())


@app.get("/api/a-traiter")
def api_a_traiter():
    return {"tuiles": _a_traiter()}


@app.post("/api/envois/{abonne}/{sejour_id}/renvoyer")
def api_renvoyer(abonne: str, sejour_id: str):
    if abonne not in ETAT["abonnes"]:
        raise HTTPException(404, "Abonné inconnu.")
    ok = ETAT["annonces"].renvoyer(abonne, sejour_id)
    return {"ok": ok, "envois": ETAT["annonces"].etat_sejour(sejour_id)}


@app.post("/api/jetons/{jeton_id}/supprime")
def api_jeton_supprime(jeton_id: int):
    """Coché par l'hôte une fois le jeton supprimé à la main dans l'onglet Guest de HA (pas de jeton administrateur,
    ou suppression automatique en échec)."""
    n = ETAT["base"].executer("UPDATE jetons SET etat = 'supprime', maj_le = ? WHERE id = ? AND etat = 'a_supprimer'",
                              (datetime.now(timezone.utc).isoformat(timespec="seconds"), jeton_id))
    if not n:
        raise HTTPException(404, "Jeton introuvable ou pas à supprimer.")
    return {"ok": True}


@app.get("/api/journal")
def api_journal():
    return {"ecritures": ETAT["base"].lignes("SELECT * FROM journal_ecritures ORDER BY id DESC LIMIT 200")}


# ================================================================ Home Assistant (jeton REGISTRE_JETON_HA)

@app.get("/ha/etat")
def ha_etat(request: Request):
    exiger_jeton_ha(request)
    etat = ETAT["registre"].etat_maison()
    _completer_pour_ha(etat)
    return {"version": __version__, **etat, "a_traiter": _nombre_a_traiter()}


def _completer_pour_ha(etat: dict) -> None:
    """Allergies, intolérances et non aimés des invités affichés de chaque chambre (lus chez carnet), et la personne
    d'Immich de chaque invité. Jamais les plaisirs ni la note d'hôte (avenant du 09/12/2026, point 2)."""
    cn = ETAT.get("carnet")
    immich = {p["personne_id"]: p.get("immich_id") or "" for p in (cn.personnes_connues() if cn else [])}
    if cn is not None and cn.relie() and not immich:
        try:
            immich = {p["personne_id"]: p.get("immich_id") or "" for p in cn.personnes()}
        except ErreurCarnet:
            pass
    for cle_, ch in etat["chambres"].items():
        for inv in ch["invites"]:
            inv["immich_id"] = immich.get(inv.get("personne_id") or "", "")
        ch["aliments"] = aliments_de_chambre(cn, ch["invites"])
        ch["sillage"] = _page_sillage(cle_) if ch["invites"] else ""     # chemin de la page d'invitation (Sillage)
        sid = (ch.get("sejour") or {}).get("id")
        ch["invitation"] = ""
        if sid:
            s = ETAT["registre"].sejour(sid)
            # invités de tous les lits affichés ; wifi laissé en balises : HA le remplit au dernier moment
            s = {**s, "invites": [{"nom": i["nom"]} for i in ch["invites"]]}
            ch["invitation"] = invitation.remplir(ETAT["reglages"].get("invitation"),
                                                  _valeurs_invitation(s, avec_wifi=False))


@app.post("/ha/sejours")
def ha_creer(request: Request, corps: dict = Body(...)):
    exiger_jeton_ha(request)
    s = ETAT["registre"].creer(str(corps.get("chambre", "")), corps.get("arrivee"), corps.get("depart"),
                               corps.get("invites"), "carte_ha", lit=corps.get("lit"))
    return {"id": s["id"], "version": s["version"], "etat": s["etat"], "lit": s["lit"]}


@app.patch("/ha/sejours/{sejour_id}")
def ha_modifier(request: Request, sejour_id: str, corps: dict = Body(...)):
    exiger_jeton_ha(request)
    s = ETAT["registre"].modifier_dates(sejour_id, "carte_ha", corps.get("arrivee"), corps.get("depart"))
    return {"id": s["id"], "version": s["version"], "etat": s["etat"]}


@app.post("/ha/sejours/{sejour_id}/{geste}")
def ha_geste(request: Request, sejour_id: str, geste: str):
    exiger_jeton_ha(request)
    reg: Registre = ETAT["registre"]
    faire = {"annuler": reg.annuler, "terminer": reg.terminer, "arrivee": reg.noter_arrivee}.get(geste)
    if faire is None:
        raise HTTPException(404, "Geste inconnu.")
    s = faire(sejour_id, "carte_ha")
    return {"id": s["id"], "version": s["version"], "etat": s["etat"]}


# ================================================================ réglages et sauvegarde (contrat 2)

@app.get("/api/reglages")
def lire_reglages():
    return {"reglages": ETAT["reglages"].tout()}


@app.put("/api/reglages")
def changer_reglages(corps=Body(...)):
    if not isinstance(corps, dict):
        raise HTTPException(400, "Réglages attendus sous la forme {clé: valeur}.")
    try:
        return {"reglages": ETAT["reglages"].changer(corps)}
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, f"Valeur refusée : {exc}.") from exc


@app.get("/externe/sauvegarde")
def externe_sauvegarde(request: Request):
    acceptes = maison.jetons()
    if not acceptes:
        raise HTTPException(404, "Not Found")
    if not maison.jeton_valide(maison.jeton_propose(request.headers), acceptes):
        raise HTTPException(401, "Jeton commun manquant ou invalide.")
    return maison.sauvegarde(APPLI, __version__, ETAT["reglages"].tout(), exclus=EXCLUS_SAUVEGARDE)


# ================================================================ interface

@app.get("/{chemin:path}")
def interface(chemin: str):
    if chemin.startswith(("api/", "ha/", "externe/")):
        raise HTTPException(404, "Not Found")
    statique = ETAT["cfg"].static
    fichier = (statique / chemin).resolve() if chemin else None
    if fichier and fichier.is_file() and statique.resolve() in fichier.parents:
        return FileResponse(fichier)
    index = statique / "index.html"
    if index.is_file():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": "Interface non compilée."}, status_code=404)
