"""Registre : seul maître des séjours de la maison d'hôtes (dossier du 08/12/2026, avenant du 09/12/2026).

Routes
- public : /health, /api/session, /api/connexion, /api/deconnexion ;
- session (maître ou hôte) : /api/chambres, /api/sejours…, /api/a-traiter, /api/envois…, /api/jetons…,
  /api/personnes, /api/sejours/{id}/aliments, /api/personnes/{personne_id}/aliments (carnet ≥ 3.10) ;
- maître seulement : Réglages (/api/reglages PUT, /api/restaurer), /api/journal, /api/terminer-tous,
  /api/chambres/recharger ;
- Home Assistant (REGISTRE_JETON_HA) : /ha/etat, /ha/sejours… ;
- l'Anneau : /externe/sauvegarde (MAISON_JETON), /api/maison/services (session ou ANNEAU_CLE) ;
- 0.7.0 (session, maître ou hôte) : /api/frise, /api/sejours/recherche, /api/chambres/tableau, /api/annuaire…,
  /api/personnes/{id}/prochain|journaux|aliments, Souvenirs (/api/sejours/{id}/livre-or|photos|sillage,
  /api/photos/{asset}), gestes /api/sejours/{id}/test et /rattacher ; maître seulement : /api/reprise ;
- 0.8.0 (session) : /api/livre-or/propositions, /api/livre-or/{cle}/sejour (PUT, DELETE) et /signataire (PUT) ;
  maître seulement : DELETE /api/livre-or/{cle} (le livre d'or reste chez carnet ≥ 3.14.0) ;
- 0.13.0 (charte commune 0.17.0, socle 0.17.1) : /api/etat (dossier de données, écriture), /api/changelog (bas du rail),
  /api/journal… (le Journal commun, maître seulement : les anciennes « Écritures chez les services » y sont reprises),
  /api/photos/{asset}/immich (une photo s'ouvre dans Immich), même origine exigée sur toute écriture de /api/ ;
- 0.15.0 (session) : /api/soirees (soirées de Douze points, pour information : rien n'est gardé ni annoncé) et
  /api/soirees/{id}/ouvrir (la soirée s'ouvre dans Douze points).
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
import re
import sqlite3
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response

from . import __version__, dates, journal as historique, maison
from .abonnes import AbonneAppli, AbonneCalendrier, AbonneJetons, a_change_de_chambre
from .annonces import Annonces
from .auth import COMMUN, DUREE, Sessions, SessionsHote, en_https, role
from .base import Base
from .carnet import CAPACITE_RANGEMENT, Carnet, ErreurCarnet, aliments_de_chambre, nettoyer_listes
from . import ecritures as ecritures_mod, invitation, livre_or, reprise as reprise_mod, vues
from .chambres import Chambres
from .lectures import Cache, Miniatures
from .config import APPLI, Config, charger
from .ha import HomeAssistant
from .sejours import Refus, Registre
from .soirees import Soirees

ETAT: dict = {}
PUBLIQUES = ("/api/connexion", "/api/session")
RESERVEES_MAITRE = ("/api/restaurer", "/api/journal", "/api/terminer-tous", "/api/chambres/recharger",
                    "/api/reprise")
ASSET = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
CLE_JOURNAL = re.compile(r"^[A-Za-z0-9_.-]{1,120}$")
TYPES_IMAGE = ("image/jpeg", "image/webp", "image/png", "image/avif", "image/gif")
journal = logging.getLogger("registre")
HEURE_NUIT = (0, 1)             # passage de nuit : 00:01 heure de Paris
TOUR_ANNONCES_S = 30

REGLAGES_DEFAUTS: dict = {
    "maison": "",                          # nom de la maison dans l'invitation et sur le porte-carte
    "invitation": invitation.MODELE_DEFAUT,  # modèle commun, balises {prenoms} {maison} {chambre} {dates}…
    "phrases": [],                         # « cle=phrase » : phrase de chaque chambre au dos du porte-carte
}
REGLAGES_VARIABLES: dict = {}
# Aucun réglage secret dans Registre : le wifi, les jetons et les codes sont des variables de la stack, jamais des réglages.
REGLAGES_SECRETS: tuple[str, ...] = ()
# Les noms que lit le propriétaire (écran Réglages, Journal) : une seule table, rendue par GET /api/reglages dans `noms`
REGLAGES_LIBELLES = {"maison": "Nom de la maison", "invitation": "Message d'invitation",
                     "phrases": "Phrases du porte-carte"}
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
    """L'accusé de Sillage porte le chemin de la page d'invitation de la chambre (vide : plus d'invités).
    0.7.0 : un séjour repris ou test n'a pas de page (chemin vide) : on l'ignore, la page de la chambre ne bouge pas."""
    if annonce.get("repris") or annonce.get("test"):
        return
    if isinstance(reponse, dict) and isinstance(reponse.get("chemin"), str):
        ETAT["base"].executer("INSERT INTO pages_sillage (chambre, chemin, maj_le) VALUES (?, ?, ?) "
                              "ON CONFLICT(chambre) DO UPDATE SET chemin = excluded.chemin, maj_le = excluded.maj_le",
                              (annonce["chambre"], reponse["chemin"][:200],
                               datetime.now(timezone.utc).isoformat(timespec="seconds")))
        _relire_pages_quittees(annonce)


def _relire_pages_quittees(annonce: dict) -> None:
    """0.17.0 : le séjour a changé de chambre, Sillage a refait la page de l'ancienne : son nouveau chemin se lit en
    annonçant de nouveau un séjour resté dans cette chambre (version déjà reçue : sans effet là-bas, mais l'accusé porte
    le chemin). Plus personne : chemin vide. Le drapeau évite que deux séjours échangés se relancent sans fin."""
    if ETAT.get("relit_sillage"):
        return
    ETAT["relit_sillage"] = True
    try:
        for cle_ in a_change_de_chambre(ETAT["base"], annonce["id"]):
            if cle_ == annonce["chambre"]:
                continue
            reste = next((s for s in ETAT["registre"].liste() if s["chambre"] == cle_ and not s["test"]), None)
            if reste:
                ETAT["abonnes"]["sillage"].livrer(ETAT["registre"].annonce(reste["id"]))
            else:
                ETAT["base"].executer("UPDATE pages_sillage SET chemin = '' WHERE chambre = ?", (cle_,))
    finally:
        ETAT["relit_sillage"] = False


def _page_sillage(chambre: str) -> str:
    l = ETAT["base"].ligne("SELECT chemin FROM pages_sillage WHERE chambre = ?", (chambre,))
    return l["chemin"] if l else ""


def assembler(cfg: Config, ha=None, abonnes_applis=None, horloge=None, carnet=None, douze_points=None) -> None:
    """Construit tout l'état de l'appli. Les tests passent un faux HA et de faux abonnés."""
    cfg.data.mkdir(parents=True, exist_ok=True)
    base = Base(cfg.data / "registre.db")
    chambres = Chambres(cfg.data / "chambres.json")
    # 0.13.0 : le Journal commun (journal.db) s'ouvre avant tout ce qui y écrit. Base illisible : l'appli démarre quand
    # même (journal absent, routes en 503, aucun geste refusé).
    ETAT["journal"] = None
    try:
        j = historique.Journal(cfg.data / "journal.db")
        j.annuleur("reglage", _defaire_reglage)
        j.annuleur("etat", _defaire_etat)
        j.annuleur("test", _defaire_test)
        ETAT["journal"] = j
    except (OSError, sqlite3.Error) as exc:
        journal.warning("journal indisponible (%s)", maison.message_erreur(exc))
    base.ecritures = ecritures_mod.Ecritures(base, chambres, lambda: ETAT.get("journal"), nom_auteur)
    ha = ha if ha is not None else HomeAssistant(cfg.ha_url, cfg.ha_token, cfg.ha_token_admin)
    annuaire = maison.Annuaire() if (abonnes_applis is None or carnet is None) else None

    def adresse(var: str, nom: str):
        return lambda: var or (annuaire.adresse(nom) if annuaire is not None else "")

    if carnet is None:
        carnet = Carnet(adresse(cfg.carnet_url, "carnet"), maison.jeton_a_envoyer)
    if abonnes_applis is None:
        abonnes_applis = [
            AbonneAppli("gazette", "Gazette", adresse(cfg.gazette_url, "Gazette"), maison.jeton_a_envoyer),
            AbonneAppli("sillage", "Sillage", adresse(cfg.sillage_url, "Sillage"), maison.jeton_a_envoyer,
                        apres=_noter_page_sillage),
            AbonneAppli("carnet", "carnet", adresse(cfg.carnet_url, "carnet"), maison.jeton_a_envoyer),
        ]
    if douze_points is None:             # 0.15.0 : lu seulement, jamais dans la liste des abonnés (rien ne lui est annoncé)
        douze_points = AbonneAppli("douze-points", "Douze points", adresse(cfg.douze_points_url, "Douze points"),
                                   maison.jeton_a_envoyer)
    abonnes = [AbonneCalendrier(ha, chambres, base), AbonneJetons(ha, chambres, base, horloge=horloge),
               *abonnes_applis]
    annonces = Annonces(base, abonnes, lecture_seule=lambda: cfg.lecture_seule)
    registre = Registre(base, chambres, annonces, horloge=horloge)
    registre.immich_de = _immich_de
    annonces.registre = registre
    maison.TACHES.declarer("reprise", type="demande")
    ETAT["annuaire"] = annuaire
    ETAT.update(reprise=reprise_mod.Reprise(base, registre, chambres, ha, carnet, lecture_seule=lambda: cfg.lecture_seule,
                                          dossier=cfg.data),
                lectures=Cache(), miniatures=Miniatures(), soirees=Soirees(douze_points, base, chambres),
                cfg=cfg, base=base, chambres=chambres, ha=ha, carnet=carnet, annonces=annonces, registre=registre,
                abonnes={a.nom: a for a in abonnes},
                sessions=Sessions(APPLI, cfg.password, _lire_generation(cfg)),
                hote=SessionsHote(cfg.code_hote, _lire_generation(cfg, "hote_generation")),
                reglages=maison.Reglages(cfg.data / "reglages.json", REGLAGES_DEFAUTS, REGLAGES_VARIABLES, REGLAGES_SECRETS))
    for k in ETAT["reglages"].repris:      # le nom seulement : la valeur peut être personnelle
        journal.warning("réglage « %s » repris de la variable %s (dernière lecture de cette variable)",
                        k, REGLAGES_VARIABLES[k])
    ETAT["ecritures"] = base.ecritures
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


# ---- 0.13.0 : l'essai d'écriture du dossier de données (au démarrage, puis toutes les heures)

def _essai_ecriture(dossier: Path) -> str:
    """Écrit un fichier d'essai puis l'efface. « ok » ; « ecriture » : l'écriture est refusée (volume plein, en lecture
    seule, parti) ; « effacement » : l'écriture passe mais le fichier d'essai ne s'efface pas (le dossier reste utilisable)."""
    essai = dossier / ".essai-ecriture"
    try:
        essai.write_text("ok")
    except OSError:
        return "ecriture"
    try:
        essai.unlink()
    except OSError:
        return "effacement"
    return "ok"


def _inscriptible(dossier: Path) -> bool:
    resultat = _essai_ecriture(dossier)
    if resultat == "effacement":
        journal.warning("le dossier de données accepte l'écriture mais pas l'effacement du fichier d'essai")
    return resultat != "ecriture"


TACHE_DONNEES = "ecriture-du-dossier"
PERIODE_DONNEES_S = 3600
ID_TUILE_DONNEES = "donnees"


def verifier_donnees() -> bool:
    """Essaie d'écrire dans le dossier de données et garde le résultat dans ETAT. Un refus devient une tuile « À traiter »,
    ET le tour échoue (OSError) : la tâche passe en erreur dans /health. Un fichier d'essai qui ne s'efface pas n'est pas
    un refus d'écriture (avertissement seulement)."""
    cfg = ETAT.get("cfg")
    if cfg is None:
        return False
    avant = ETAT.get("donnees_ecriture")
    ok = _inscriptible(cfg.data)
    ETAT["donnees_ecriture"] = ok
    if avant is not ok and "a_traiter" in ETAT:
        ETAT["a_traiter"].oublier()          # l'« À traiter » se recalcule à la prochaine lecture
    if not ok:
        journal.warning("le dossier de données refuse l'écriture")
        raise OSError("le dossier de données refuse l'écriture")
    return ok


async def surveiller_donnees(dormir=asyncio.sleep, tours: int | None = None) -> None:
    """Boucle d'une heure (tâche régulière du registre TACHES) ; `dormir` et `tours` servent aux tests."""
    fait = 0
    while tours is None or fait < tours:
        await dormir(PERIODE_DONNEES_S)
        try:
            async with maison.TACHES.tour_async(TACHE_DONNEES):
                await asyncio.to_thread(verifier_donnees)
        except Exception as exc:                                  # noqa: BLE001 — la boucle ne meurt pas
            journal.warning("essai d'écriture du dossier de données raté (%s)", maison.message_erreur(exc))
        fait += 1


@asynccontextmanager
async def cycle(app: FastAPI):
    if "registre" not in ETAT:
        assembler(ETAT.get("cfg") or charger())
    app.state.journal = ETAT.get("journal")
    ETAT["a_traiter"] = A_TRAITER
    # le dossier de données s'essaie d'abord ; un refus fait échouer le tour (tâche en erreur), jamais le démarrage
    maison.TACHES.declarer(TACHE_DONNEES, PERIODE_DONNEES_S)
    try:
        with maison.TACHES.tour(TACHE_DONNEES):
            verifier_donnees()
    except OSError:
        pass                                  # déjà dit : ETAT["donnees_ecriture"] vaut False, la tâche est en erreur
    taches = [asyncio.create_task(surveiller_donnees())]
    j = ETAT.get("journal")
    if j is not None:
        # reprise de l'ancien journal des écritures : au démarrage, hors de la première requête (par lots) ; en test, d'un coup
        if ETAT.get("sans_boucles"):
            ecritures_mod.reprendre_anciennes(ETAT["base"], j, ETAT["ecritures"])
        else:
            taches.append(asyncio.create_task(ecritures_mod.reprendre_en_fond(ETAT["base"], j, ETAT["ecritures"])))
        taches.append(asyncio.create_task(j.planifier_purge()))
    if not ETAT.get("sans_boucles"):
        taches += [asyncio.create_task(_boucle_annonces()), asyncio.create_task(_boucle_nuit()),
                   asyncio.create_task(maison.planifier_copie(APPLI, bases_a_copier(),
                                                              ETAT["cfg"].data / "copies",
                                                              maison.heure_copie(APPLI)))]
    yield
    for t in taches:
        t.cancel()


def bases_a_copier() -> list:
    """Les bases de la copie de nuit : registre.db, et journal.db (le Journal commun) quand il est ouvert."""
    bases = [ETAT["base"].chemin]
    if ETAT.get("journal") is not None:
        bases.append(ETAT["cfg"].data / "journal.db")
    return bases


app = FastAPI(title=APPLI, version=__version__, lifespan=cycle, docs_url=None, redoc_url=None)


# ================================================================ sécurité

def role_de(request: Request) -> str | None:
    if "sessions" not in ETAT:
        return None
    return role(ETAT["sessions"], ETAT["hote"], request.cookies)


def _origine_permise(request: Request) -> None:
    """Origin / Sec-Fetch-Site ne doivent pas montrer un autre site (sans exiger de JSON : le middleware l'applique à
    toute écriture sous /api/). Sec-Fetch-Site est posé par le navigateur lui-même : fiable même derrière Tailscale Serve ou
    un relais qui réécrit Host. Sans lui (vieux navigateur, programme), on compare Origin et Host."""
    site = request.headers.get("sec-fetch-site")
    if site:
        if site not in ("same-origin", "none"):
            raise HTTPException(403, "Demande venue d'un autre site : refusée.")
        return
    origine = request.headers.get("origin")
    if origine:
        hote = origine.split("://", 1)[-1].split("/", 1)[0]
        if hote != request.headers.get("host"):
            raise HTTPException(403, "Demande venue d'un autre site : refusée.")


@app.middleware("http")
async def garde(request: Request, appel):
    chemin = request.url.path
    if chemin.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS") and chemin != "/api/connexion":
        # 0.13.0 : toute écriture venue d'un autre site est refusée, quelle que soit la route (session par cookie)
        try:
            _origine_permise(request)
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    if chemin.startswith("/api/") and chemin not in PUBLIQUES:
        r = role_de(request)
        if r is None:
            return JSONResponse({"detail": "Connexion nécessaire."}, status_code=401)
        reserve = chemin.startswith(RESERVEES_MAITRE) or (chemin == "/api/reglages" and request.method != "GET")
        if reserve and r != "maitre":
            return JSONResponse({"detail": "Réservé au maître de maison."}, status_code=403)
        request.state.role = r
    reponse = await appel(request)
    if chemin.startswith(("/api/", "/externe/", "/ha/")) and "cache-control" not in reponse.headers:
        reponse.headers["Cache-Control"] = "no-store"
    return reponse


def auteur(request: Request) -> str:
    return getattr(request.state, "role", None) or "maitre"


def nom_auteur(code: str) -> str:
    """Le nom que lit le propriétaire (jamais « maitre » ni « hote ») : celui des variables de la stack."""
    cfg = ETAT.get("cfg")
    if cfg is not None and code == "maitre":
        return cfg.nom_maitre
    if cfg is not None and code == "hote":
        return cfg.nom_hote
    return code


def exiger_jeton_ha(request: Request) -> None:
    attendu = ETAT["cfg"].jeton_ha
    if not attendu:
        raise HTTPException(404, "Not Found")             # jeton vide : porte fermée
    if not maison.jeton_valide(maison.jeton_propose(request.headers), (attendu,)):
        raise HTTPException(401, "Jeton manquant ou invalide.")


@app.exception_handler(Refus)
async def _refus(_: Request, exc: Refus):
    return JSONResponse({"detail": str(exc)}, status_code=exc.statut)


# ================================================================ journal commun (0.13.0, charte § 11)
# Un seul historique, nommé « Journal », dans Réglages (maître). Origines : « ecran » (un geste à l'écran), « automatique »
# (les annonces et la reprise, en tâche de fond), « externe » (réservé : Home Assistant écrit dans l'historique du séjour).
# Une ligne par chose faite, en phrase du quotidien ; le texte technique va dans le « Détail » replié.

def _noter(quoi: str, phrase: str, origine: str = "ecran", service: str | None = None, avant: dict | None = None,
           apres: dict | None = None, annulable: bool = False, detail: str | None = None, maintenir: bool = False):
    """Écrit au Journal ; rend le numéro de la ligne (None si le Journal est absent ou en panne : une panne du Journal
    n'empêche jamais le geste, il est déjà fait)."""
    j = ETAT.get("journal")
    if j is None:
        return None
    try:
        return j.ecrire(quoi, phrase, origine, service, avant=avant, apres=apres, annulable=annulable, detail=detail, maintenir=maintenir)
    except Exception as exc:                                       # noqa: BLE001
        journal.warning("geste fait, mais non noté au Journal (%s)", maison.message_erreur(exc))
        return None


def _libelle_reglage(cle: str) -> str:
    return REGLAGES_LIBELLES.get(cle, "Un réglage")


def _noter_reglages(avant: dict, apres: dict, debut: str = "Réglage modifié") -> None:
    """Une ligne annulable pour les réglages ordinaires ; une ligne qui ne garde AUCUNE valeur (et n'est pas annulable) pour
    un secret (il n'y en a pas dans Registre, mais la règle est commune)."""
    changes = [k for k in apres if apres[k] != avant.get(k)]
    ordinaires = [k for k in changes if k not in REGLAGES_SECRETS]
    secrets = [k for k in changes if k in REGLAGES_SECRETS]
    if ordinaires:
        noms = ", ".join(_libelle_reglage(k) for k in ordinaires)
        _noter("reglage", f"{debut} : {noms}.", "ecran", avant={k: avant.get(k) for k in ordinaires},
               apres={k: apres[k] for k in ordinaires}, annulable=True,
               # annuler une première saisie efface le texte tapé : appui maintenu
               maintenir=any(avant.get(k) in (None, "", [], {}) for k in ordinaires))
    if secrets:
        noms = ", ".join(_libelle_reglage(k) for k in secrets)
        _noter("reglage-secret", f"{debut} : {noms}.", "ecran")


def _defaire_reglage(avant, apres) -> None:
    """Annuleur du Journal : remet l'ancienne valeur seulement si la valeur actuelle est encore celle d'après (vérifié et
    écrit sous le même verrou). Permis en lecture seule : les réglages sont internes à l'appli (charte § 8)."""
    try:
        ETAT["reglages"].changer_si(apres or {}, avant or {})
    except maison.ValeurChangee as exc:
        raise historique.PlusAnnulable("Ce réglage a changé depuis : rien n'a été remis.") from exc


# Gestes réversibles de « À traiter » : un état écrit dans la base de Registre (table, champ, ligne). Seules ces cases
# sont permises : l'annuleur ne bâtit jamais une requête à partir d'un texte venu d'ailleurs.
ETATS_ANNULABLES = {("evenements_a_verifier", "etat"): ("id",), ("jetons_a_rattacher", "etat"): ("sejour_id",),
                    ("evenements_ha_a_corriger", "etat"): ("sejour_id",), ("jetons", "etat"): ("id",),
                    ("invites", "libre"): ("sejour_id", "rang")}


def _noter_etat(phrase: str, table: str, champ: str, ou: dict, avant, apres, sejour_id: str = "") -> None:
    """Une ligne annulable « seulement si inchangé » : `champ` de `table` passait de `avant` à `apres`."""
    ctx = ETAT["ecritures"].contexte(sejour_id)
    _noter("etat", phrase.rstrip(".") + (f" ({ctx})" if ctx else "") + ".", "ecran",
           avant={"table": table, "champ": champ, "ou": ou, "valeur": avant},
           apres={"table": table, "champ": champ, "ou": ou, "valeur": apres}, annulable=True)


def _defaire_etat(avant, apres) -> None:
    avant, apres = avant or {}, apres or {}
    table, champ, ou = apres.get("table"), apres.get("champ"), apres.get("ou") or {}
    colonnes = ETATS_ANNULABLES.get((table, champ))
    if colonnes is None or avant.get("table") != table or sorted(ou) != sorted(colonnes):
        raise historique.PlusAnnulable("Cette ligne ne peut plus être annulée.")
    if ETAT["cfg"].lecture_seule:
        raise historique.PlusAnnulable("Registre est en lecture seule : rien n'a été remis.")
    ou_sql = " AND ".join(f"{c} = ?" for c in colonnes)
    n = ETAT["base"].executer(f"UPDATE {table} SET {champ} = ? WHERE {ou_sql} AND {champ} = ?",
                              (avant.get("valeur"), *(ou[c] for c in colonnes), apres.get("valeur")))
    if not n:
        raise historique.PlusAnnulable("Cet élément a changé depuis : rien n'a été remis.")


def _defaire_test(avant, apres) -> None:
    """Annuleur de « Marquer comme test » : remet la marque d'avant seulement si elle est encore celle de la ligne."""
    avant, apres = avant or {}, apres or {}
    if ETAT["cfg"].lecture_seule:
        raise historique.PlusAnnulable("Registre est en lecture seule : rien n'a été remis.")
    try:
        s = ETAT["registre"].sejour(str(apres.get("sejour")))
    except Refus as exc:
        raise historique.PlusAnnulable("Ce séjour n'existe plus : rien n'a été remis.") from exc
    if bool(s["test"]) != bool(apres.get("test")):
        raise historique.PlusAnnulable("La marque « test » de ce séjour a changé depuis : rien n'a été remis.")
    ETAT["registre"].marquer_test(s["id"], "maitre", bool(avant.get("test")))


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


    def un_sejour_recu_par(abonne: str):
        """Un séjour commencé que cet abonné a déjà reçu : de quoi essayer sa lecture sans rien écrire."""
        l = ETAT["base"].ligne("SELECT s.id FROM sejours s JOIN envois e ON e.sejour_id = s.id AND e.abonne = ? "
                               "AND e.version_recue > 0 WHERE s.etat IN ('en_cours', 'termine') "
                               "ORDER BY s.arrivee DESC LIMIT 1", (abonne,))
        return l["id"] if l else None

    def essai_photos():
        sil = ETAT["abonnes"]["sillage"]
        sid = un_sejour_recu_par("sillage")
        if not sid:
            ok, detail = sil.essai()
            return ok, (detail or "") + " Photos pas encore essayées : aucun séjour commencé reçu par Sillage."
        try:
            sil.lire(f"/registre/sejours/{sid}/photos?limite=1")
        except RuntimeError as exc:
            if "404" in str(exc):
                return False, "Sillage répond mais ne rend pas les photos (version 0.29 ? Sillage relié à Registre ?)."
            raise
        return True, "Sillage répond : les photos se lisent."

    def essai_livre_or():
        cn = ETAT["carnet"]
        sid = un_sejour_recu_par("carnet")
        if not sid:
            ok, detail = ETAT["abonnes"]["carnet"].essai()
            return ok, (detail or "") + " Livre d'or pas encore essayé : aucun séjour commencé reçu par carnet."
        try:
            cn.livre_or(sid)
        except ErreurCarnet as exc:
            if exc.statut == 404:
                return False, "carnet répond mais ne rend pas le livre d'or (carnet 3.13 ? séjour annulé ?)."
            raise
        try:
            rangement = CAPACITE_RANGEMENT in cn.capacites()
        except ErreurCarnet:
            rangement = False
        if not rangement:
            return True, ("carnet répond : le livre d'or se lit, mais carnet n'annonce pas « livre-or-rangement » "
                          "(carnet 3.14.0 attendu) : Registre ne peut pas le ranger.")
        return True, "carnet répond : le livre d'or se lit et se range."

    SERVICES.ajouter("sillage-photos", "Sillage (photos)", genre="maison", cible="sillage",
                     lit="Les miniatures des photos prises pendant un séjour (relayées par Registre : le navigateur ne "
                         "voit ni Sillage, ni Immich, ni le jeton) et la page du séjour.",
                     ecrit="Rien.", regle=lambda: "abonnes" in ETAT and ETAT["abonnes"]["sillage"].relie(),
                     reglage="MAISON_JETON", essai=essai_photos)
    SERVICES.ajouter("carnet-livre-or", "carnet (livre d'or)", genre="maison", cible="carnet",
                     lit="Les mots du livre d'or des invités d'un séjour, et les mots sans séjour.",
                     ecrit="Le rangement du livre d'or (rattacher, déplacer, détacher, changer le signataire, "
                           "supprimer : maître seulement), envoyé à carnet qui l'enregistre ; Registre ne garde rien "
                           "(carnet 3.14.0).", regle=lambda: "carnet" in ETAT and ETAT["carnet"].relie(),
                     reglage="MAISON_JETON", essai=essai_livre_or)
    SERVICES.ajouter("douze-points", "Douze points", genre="maison", cible="douze-points",
                     lit="Les soirées datées, à venir et passées (nom, date, heure, prénoms des invités), montrées dans "
                         "Séjours pour information (Douze points 1.57.0).",
                     ecrit="Rien.", regle=lambda: "soirees" in ETAT and ETAT["soirees"].relie(),
                     reglage="MAISON_JETON", essai=lambda: ETAT["soirees"].essai())


_declarer_services()
maison.monter_services(app, SERVICES, lambda r: role_de(r) is not None)


@app.middleware("http")
async def _meme_origine_des_fiches(request: Request, appel):
    """« Vérifier » d'une fiche (POST /api/maison/services/{id}/verifier) passe par la route du socle, montée avant la
    garde : le contrôle de même origine est refait ici. L'Anneau appelle depuis son serveur, sans en-tête de navigateur :
    rien à refuser."""
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.url.path.startswith(maison.CHEMIN_SERVICES + "/"):
        try:
            _origine_permise(request)
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    return await appel(request)


def _tuiles_a_traiter() -> list[dict]:
    """Contrat 4 (socle 0.12.0) : les tuiles de l'écran « À traiter », MÊME calcul que GET /api/a-traiter (complet).
    Ids courts (tirets, pas de « _ ») = ids du DOM de l'écran. Pas les tuiles hors badge (« Annonces en attente de version », une
    information ; « Mots sans séjour », jamais comptés) : le total est celui de /health et de /ha/etat. Libellés génériques, aucun nom de personne."""
    sortie = []
    for t in _a_traiter(complet=True):
        if t.get("hors_badge"):              # « version » et « mots » : le même compte que /health et /ha/etat
            continue
        sortie.append({"id": t["id"].replace("_", "-"), "nom": t["nom"], "nombre": t["nombre"]})
    return sortie


A_TRAITER = maison.monter_a_traiter(app, _tuiles_a_traiter, lambda r: role_de(r) is not None, lien="#/a-traiter")


@app.middleware("http")
async def _oublier_a_traiter(request: Request, appel):
    """Après tout geste d'écriture réussi, le calcul gardé pour l'Anneau est oublié (la lecture suivante recalcule)."""
    reponse = await appel(request)
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and reponse.status_code < 400 \
            and not request.url.path.startswith("/api/maison/"):
        A_TRAITER.oublier()
    return reponse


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


# ================================================================ 0.7.0 : séjours passés, chambres, personnes

def _refuser_en_lecture_seule(quoi: str = "rien n'est écrit") -> None:
    if ETAT["cfg"].lecture_seule:
        raise Refus(f"Registre est en lecture seule : {quoi}.")


def _date_requise(valeur: str, nom: str) -> date:
    try:
        return dates.jour(valeur)
    except ValueError as exc:
        raise HTTPException(400, f"{nom} : date attendue sous la forme AAAA-MM-JJ.") from exc


@app.get("/api/frise")
def api_frise(debut: str = "", jours: int = 29):
    """Séjours (hors annulés) qui touchent la fenêtre de la frise ; elle peut reculer dans le passé."""
    reg: Registre = ETAT["registre"]
    d = _date_requise(debut, "debut") if debut else reg.aujourdhui() - timedelta(days=1)
    jours = max(7, min(int(jours), 120))
    return {"aujourdhui": reg.aujourdhui().isoformat(), "debut": d.isoformat(), "jours": jours,
            "sejours": vues.frise(reg, d, jours), **_chambres_publiques()}


@app.get("/api/sejours/recherche")
def api_recherche(portee: str = "tous", chambre: str = "", annee: int = 0, q: str = "", limite: int = 300):
    """Séjours passés (filtres chambre et année) ou tous les séjours d'un invité (recherche par nom)."""
    return {"aujourdhui": ETAT["registre"].aujourdhui().isoformat(),
            **vues.recherche(ETAT["registre"], "passes" if portee == "passes" else "tous", chambre[:30],
                             annee or None, q[:80], max(1, min(limite, 1000))), **_chambres_publiques()}


@app.get("/api/chambres/tableau")
def api_chambres_tableau(portee: str = "venir", limite: int = 60):
    return {"aujourdhui": ETAT["registre"].aujourdhui().isoformat(),
            "chambres": vues.tableau_chambres(ETAT["registre"], "passes" if portee == "passes" else "venir",
                                              max(1, min(limite, 1000))),
            "erreur": ETAT["chambres"].erreur}


@app.get("/api/annuaire")
def api_annuaire(q: str = ""):
    return {"personnes": vues.annuaire(ETAT["registre"], q[:80])}


@app.get("/api/annuaire/fiche")
def api_annuaire_fiche(cle: str):
    f = vues.fiche_personne(ETAT["registre"], cle[:200])
    if f is None:
        raise HTTPException(404, "Personne introuvable.")
    return f


@app.post("/api/sejours/{sejour_id}/test")
def api_test(request: Request, sejour_id: str, corps: dict = Body(...)):
    """« Marquer comme test » (et son inverse), sur tout séjour, terminé compris."""
    _refuser_en_lecture_seule()
    voulu = corps.get("test") is True
    avant = bool(ETAT["registre"].sejour(sejour_id)["test"])
    ETAT["registre"].marquer_test(sejour_id, auteur(request), voulu)
    if avant != voulu:
        ctx = ETAT["ecritures"].contexte(sejour_id)
        _noter("test", ("Séjour marqué comme test" if voulu else "Marque « test » retirée") + (f" ({ctx})" if ctx else "") + ".",
               "ecran", avant={"sejour": sejour_id, "test": avant}, apres={"sejour": sejour_id, "test": voulu}, annulable=True)
    return _fiche(sejour_id)


@app.post("/api/sejours/{sejour_id}/rattacher")
def api_rattacher(request: Request, sejour_id: str, corps: dict = Body(...)):
    """Relie à carnet un invité resté en nom libre (reprise) : personne_id seulement, permis sur un séjour terminé."""
    _refuser_en_lecture_seule()
    pid = str(corps.get("personne_id") or "").strip()
    cn = ETAT["carnet"]
    if not cn.relie():
        raise HTTPException(502, "carnet n'est pas relié : impossible de vérifier la personne.")
    try:
        connues = {p["personne_id"] for p in cn.personnes()}
    except ErreurCarnet as exc:
        raise HTTPException(502, f"carnet ne répond pas ({exc}) : impossible de vérifier la personne.") from exc
    if pid not in connues:
        raise HTTPException(400, "Cette personne n'est pas dans carnet.")
    try:
        rang = int(corps.get("rang"))
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, "Rang de l'invité attendu.") from exc
    ETAT["registre"].rattacher_invite(sejour_id, auteur(request), rang, pid)
    return _fiche(sejour_id)


@app.post("/api/sejours/{sejour_id}/nom-libre")
def api_nom_libre(sejour_id: str, corps: dict = Body(...)):
    """« Garder en nom libre » : l'invité sort de « Invités à rattacher » et reste sans fiche carnet. Rien n'est annoncé."""
    _refuser_en_lecture_seule()
    ETAT["registre"].sejour(sejour_id)
    try:
        rang = int(corps.get("rang"))
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, "Rang de l'invité attendu.") from exc
    n = ETAT["base"].executer("UPDATE invites SET libre = 1 WHERE sejour_id = ? AND rang = ? AND personne_id = '' AND libre = 0",
                              (sejour_id, rang))
    if not n:
        raise HTTPException(404, "Invité introuvable, ou déjà relié à carnet.")
    _noter_etat("Invité gardé en nom libre", "invites", "libre", {"sejour_id": sejour_id, "rang": rang}, 0, 1, sejour_id)
    return {"ok": True}


@app.post("/api/sejours/{sejour_id}/jeton-rattache")
def api_jeton_rattache(sejour_id: str):
    """Coché une fois le jeton d'invité de ce séjour rattaché à la main (pas de jeton administrateur)."""
    _refuser_en_lecture_seule()
    n = ETAT["base"].executer("UPDATE jetons_a_rattacher SET etat = 'fait', maj_le = ? WHERE sejour_id = ? "
                              "AND etat = 'a_rattacher'", (datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                                          sejour_id))
    if not n:
        raise HTTPException(404, "Rien à rattacher pour ce séjour.")
    _noter_etat("Jeton d'invité rattaché à la main", "jetons_a_rattacher", "etat", {"sejour_id": sejour_id},
                "a_rattacher", "fait", sejour_id)
    return {"ok": True}


@app.post("/api/sejours/{sejour_id}/corriger-dates")
def api_corriger_dates(request: Request, sejour_id: str, corps: dict = Body(...)):
    """0.7.1 — « Corriger les dates » d'un séjour REPRIS. `apercu` : avant / après et conflit éventuel, sans rien écrire
    (permis en lecture seule) ; sinon la correction, refusée en lecture seule."""
    reg: Registre = ETAT["registre"]
    arrivee = _date_requise(str(corps.get("arrivee") or ""), "arrivee").isoformat()
    depart = _date_requise(str(corps.get("depart") or ""), "depart").isoformat()
    if corps.get("apercu") is True:
        return reg.apercu_correction(sejour_id, arrivee, depart)
    _refuser_en_lecture_seule()
    reg.corriger_dates_repris(sejour_id, auteur(request), arrivee, depart)
    return _fiche(sejour_id)


@app.post("/api/sejours/{sejour_id}/n-a-pas-eu-lieu")
def api_n_a_pas_eu_lieu(request: Request, sejour_id: str, corps: dict = Body(default={})):
    """0.7.1 — un séjour repris qui n'a pas eu lieu : état annulé, motif facultatif gardé dans l'historique."""
    _refuser_en_lecture_seule()
    ETAT["registre"].n_a_pas_eu_lieu(sejour_id, auteur(request), str(corps.get("motif") or ""))
    return _fiche(sejour_id)


@app.post("/api/sejours/{sejour_id}/evenement-corrige")
def api_evenement_corrige(sejour_id: str):
    """Coché une fois l'évènement de HA (série répétée, évènement horaire) corrigé à la main."""
    _refuser_en_lecture_seule()
    n = ETAT["base"].executer("UPDATE evenements_ha_a_corriger SET etat = 'fait', maj_le = ? WHERE sejour_id = ? "
                              "AND etat = 'a_corriger'", (datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                                          sejour_id))
    if not n:
        raise HTTPException(404, "Rien à corriger à la main pour ce séjour.")
    _noter_etat("Évènement de Home Assistant corrigé à la main", "evenements_ha_a_corriger", "etat",
                {"sejour_id": sejour_id}, "a_corriger", "fait", sejour_id)
    return {"ok": True}


# ---- Souvenirs : chaque source répond seule ; une panne n'éteint que son bloc

def _commence(s: dict) -> bool:
    return s["etat"] in ("en_cours", "termine")


def _bloc_vide(message: str) -> dict:
    return {"erreur": message, "lu_le": None, "a_jour": False}


def _message_source(exc: Exception, libelle: str, inconnu: str) -> str:
    texte = str(exc)
    if "HTTP 404" in texte or getattr(exc, "statut", None) == 404:
        return inconnu
    return texte or f"{libelle} ne répond pas."


@app.get("/api/sejours/{sejour_id}/livre-or")
def api_livre_or(sejour_id: str, rafraichir: bool = False):
    """Le livre d'or du séjour, lu chez carnet : mots placés à la main, puis mots automatiques (signataire et date :
    carnet fait ce travail). Un mot est un groupe (plusieurs signataires), affiché une fois."""
    s = ETAT["registre"].sejour(sejour_id)
    cn = ETAT["carnet"]
    if not _commence(s):
        return {"mots": [], **_bloc_vide(""), "rangement": {"possible": False, "message": ""}}
    if not cn.relie():
        return {"mots": [], **_bloc_vide("carnet n'est pas relié."), "rangement": {"possible": False, "message": ""}}

    def lire():
        try:
            return cn.livre_or(sejour_id)
        except ErreurCarnet as exc:
            raise RuntimeError(_message_source(exc, "carnet", "carnet ne connaît pas ce séjour (pas encore "
                                                              "annoncé, ou annulé).")) from exc
    r = ETAT["lectures"].lire(("livre-or", sejour_id), lire, rafraichir)
    mots = [livre_or.mot(m) for m in (r["valeur"] or [])]
    ok, message = _rangement_possible()
    return {"mots": mots, "erreur": r["erreur"], "lu_le": r["lu_le"], "a_jour": r["a_jour"],
            "rangement": {"possible": ok, "message": message}}


# ---- 0.8.0 : ranger le livre d'or (carnet ≥ 3.14.0). Maître ET hôte, sauf « Supprimer » (maître seulement).
# Registre relaie vers carnet et ne garde rien : un refus ou une panne de carnet remonte tel quel à l'écran.

def _etat_rangement() -> tuple[bool, str, int]:
    """(possible, message clair, statut du refus) : Registre pas en lecture seule, carnet relié, joignable, et à jour
    (capacité annoncée). Refus 409 (rien à faire) ou 502 (carnet muet : réessayer)."""
    if ETAT["cfg"].lecture_seule:
        return False, "Registre est en lecture seule : le livre d'or ne se range pas.", 409
    cn = ETAT["carnet"]
    if not cn.relie():
        return False, "carnet n'est pas relié.", 409
    try:
        caps = cn.capacites()
    except ErreurCarnet as exc:
        return False, f"carnet ne répond pas ({exc}) : le livre d'or ne se range pas pour l'instant.", 502
    if CAPACITE_RANGEMENT not in caps:
        return False, ("carnet ne sait pas encore ranger le livre d'or (carnet 3.14.0 ou plus récent attendu) : "
                       "lecture seule."), 409
    return True, "", 200


def _rangement_possible() -> tuple[bool, str]:
    ok, message, _ = _etat_rangement()
    return ok, message


def _oublier_livre_or() -> None:
    """Après chaque geste : livre d'or de TOUS les séjours, tuile des mots sans séjour, pages des personnes."""
    for debut in livre_or.CACHES_A_OUBLIER:
        ETAT["lectures"].oublier(debut)


def _cle_de_mot(cle: str) -> str:
    if not livre_or.cle_valide(cle):
        raise HTTPException(400, "Identifiant de mot invalide.")
    return cle


def _statut_carnet(exc: ErreurCarnet) -> int:
    return 502 if exc.statut is None or exc.statut >= 500 else exc.statut


VARIABLE = re.compile(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]{2,}\b")


def _sans_variable(texte: str) -> str:
    """Un message de carnet qui nomme une variable de sa stack (« CARNET_LECTURE_SEULE ») : le nom ne s'affiche jamais."""
    return VARIABLE.sub("un réglage de sa stack", str(texte))


def _geste_livre_or(request: Request, quoi: str, cle: str, appel, sejour_id: str = ""):
    """Un geste : refus en lecture seule (Registre, ou carnet qui n'annonce pas la capacité), appel de carnet, journal
    des écritures (jamais le texte du mot ni un nom), caches oubliés. Rend la réponse de carnet."""
    _refuser_en_lecture_seule("le livre d'or ne se range pas")
    ok, message, statut = _etat_rangement()
    if not ok:
        raise HTTPException(statut, message)
    qui = auteur(request)
    repere = f"mot {cle[:10]}"
    try:
        rep = appel()
    except ErreurCarnet as exc:
        _oublier_livre_or()                    # carnet a pu changer (409 : le mot a bougé) : l'écran relira du frais
        _noter_ecriture("carnet", f"{quoi} refusé", f"{repere} : {_sans_variable(exc)}", ok=False, sejour_id=sejour_id, par=qui)
        raise HTTPException(_statut_carnet(exc), _sans_variable(exc)) from exc
    _oublier_livre_or()
    _noter_ecriture("carnet", quoi, repere, ok=True, sejour_id=sejour_id, par=qui)
    return rep


@app.get("/api/livre-or/propositions")
def api_livre_or_propositions(personne: list[str] = Query(default=[]), nom: list[str] = Query(default=[]),
                              chambre: str = "", le: str = "", q: str = "", sauf: str = ""):
    """Séjours proposés pour un mot : seulement ceux dont carnet a accusé réception ; d'abord ceux où un signataire
    est invité, puis la même chambre aux dates les plus proches ; recherche par nom ou date (tous les séjours)."""
    return {"sejours": livre_or.propositions(ETAT["registre"], personne[:20], nom[:20], chambre[:40], le[:10], q[:60],
                                             sauf[:80])}


@app.put("/api/livre-or/{cle}/sejour")
def api_livre_or_sejour(request: Request, cle: str, corps: dict = Body(...)):
    """Rattacher, déplacer ou détacher (`sejour_id` null : « hors séjour », choisi à la main) un mot et tout son groupe."""
    cle = _cle_de_mot(cle)
    sejour_id = corps.get("sejour_id")
    cles = livre_or.cles_valides(corps.get("cles"))
    if cles is None:
        raise HTTPException(400, "Liste des lignes du mot invalide.")
    if sejour_id is not None:
        if not isinstance(sejour_id, str) or not livre_or.sejour_accuse(ETAT["base"], sejour_id):
            raise HTTPException(422, "carnet n'a pas (encore) reçu ce séjour : le mot ne peut pas y être rangé.")
    quoi = "mot du livre d'or laissé hors séjour" if sejour_id is None else "mot du livre d'or rattaché à un séjour"
    _geste_livre_or(request, quoi, cle,
                    lambda: ETAT["carnet"].mot_rattacher(cle, sejour_id, auteur(request), cles), sejour_id or "")
    return {"ok": True}


@app.delete("/api/livre-or/{cle}/sejour")
def api_livre_or_retour_auto(request: Request, cle: str):
    """Efface le choix fait à la main : le mot retombe sous la règle automatique (signataire et date)."""
    cle = _cle_de_mot(cle)
    _geste_livre_or(request, "mot du livre d'or rendu au rangement automatique", cle,
                    lambda: ETAT["carnet"].mot_retour_automatique(cle, auteur(request)))
    return {"ok": True}


@app.put("/api/livre-or/{cle}/signataire")
def api_livre_or_signataire(request: Request, cle: str, corps: dict = Body(...)):
    """Change UN signataire du mot (`ancienne_cle` : la clé de ce signataire, même sans fiche carnet → `personne_id`,
    une personne connue de carnet)."""
    cle = _cle_de_mot(cle)
    _refuser_en_lecture_seule("le livre d'or ne se range pas")
    ancienne, nouveau = str(corps.get("ancienne_cle") or "").strip(), str(corps.get("personne_id") or "").strip()
    if not livre_or.cle_valide(ancienne) or not nouveau:
        raise HTTPException(400, "Le signataire à remplacer et la nouvelle personne sont attendus.")
    cn = ETAT["carnet"]
    try:
        connues = {p["personne_id"] for p in cn.personnes()}
    except ErreurCarnet as exc:
        raise HTTPException(502, f"carnet ne répond pas ({exc}) : impossible de vérifier la personne.") from exc
    if nouveau not in connues:
        raise HTTPException(400, "Cette personne n'est pas dans carnet.")
    _geste_livre_or(request, "signataire d'un mot du livre d'or changé", cle,
                    lambda: cn.mot_changer_signataire(cle, ancienne, nouveau, auteur(request)))
    return {"ok": True}


def _mot_inconnu(exc: ErreurCarnet) -> bool:
    """Le 404 « mot inconnu » de carnet (et lui seul) veut dire : déjà supprimé."""
    return exc.statut == 404 and str(exc).strip().rstrip(".").casefold() == "mot inconnu"


@app.delete("/api/livre-or/{cle}")
def api_livre_or_supprimer(request: Request, cle: str, cles: str = ""):
    """Supprimer le mot (et tout son groupe, `cles` = celles affichées) : maître seulement. 409 de carnet : le mot a
    changé, relire. Le 404 « mot inconnu » est un succès (déjà supprimé) ; tout autre 404 est affiché."""
    cle = _cle_de_mot(cle)
    if auteur(request) != "maitre":
        raise HTTPException(403, "Seul le maître de maison peut supprimer un mot du livre d'or.")
    liste = livre_or.cles_valides([c for c in cles.split(",") if c])
    if liste is None:
        raise HTTPException(400, "Liste des lignes du mot invalide.")

    def appel():
        try:
            return ETAT["carnet"].mot_supprimer(cle, liste, "maitre")
        except ErreurCarnet as exc:
            if _mot_inconnu(exc):
                return {"supprimes": 0, "message": "Ce mot était déjà supprimé."}
            raise
    rep = _geste_livre_or(request, "mot du livre d'or supprimé", cle, appel)
    return {"ok": True, "supprimes": rep.get("supprimes"), "message": str(rep.get("message") or "")}


def _lire_photos(sejour_id: str, rafraichir: bool = False) -> dict:
    """Lecture (en cache 10 min) des photos d'un séjour chez Sillage : {valeur, erreur, lu_le, a_jour}."""
    sil = ETAT["abonnes"]["sillage"]

    def lire():
        try:
            return sil.lire(f"/registre/sejours/{urllib.parse.quote(sejour_id, safe='')}/photos?limite=24")
        except RuntimeError as exc:
            raise RuntimeError(_message_source(exc, "Sillage", "Sillage n'a pas ce séjour (pas encore annoncé, ou "
                                                               "Sillage pas relié à Registre).")) from exc
    return ETAT["lectures"].lire(("photos", sejour_id), lire, rafraichir)


@app.get("/api/sejours/{sejour_id}/photos")
def api_photos_sejour(sejour_id: str, rafraichir: bool = False):
    """Photos du séjour lues chez Sillage ; les miniatures passent par /api/photos/{id} (Registre les relaie)."""
    s = ETAT["registre"].sejour(sejour_id)
    sil = ETAT["abonnes"]["sillage"]
    if not _commence(s):
        return {"photos": [], "page": False, **_bloc_vide("")}
    if not sil.relie():
        return {"photos": [], "page": False, **_bloc_vide("Sillage n'est pas relié.")}
    r = _lire_photos(sejour_id, rafraichir)
    v = r["valeur"] if isinstance(r["valeur"], dict) else {}
    photos = [{"id": p["id"], "date": str(p.get("date") or ""), "personnes": [str(n) for n in p.get("personnes") or []],
               "miniature": f"/api/photos/{p['id']}"}
              for p in v.get("photos") or [] if isinstance(p, dict) and ASSET.match(str(p.get("id") or ""))]
    return {"photos": photos, "page": bool(v.get("page")), "erreur": r["erreur"], "lu_le": r["lu_le"],
            "a_jour": r["a_jour"]}


@app.get("/api/sejours/{sejour_id}/sillage")
def api_page_sillage(request: Request, sejour_id: str):
    """Clic sur une photo ou sur « Page Sillage » : Registre redirige vers la page. L'adresse de Sillage ne figure
    dans aucune réponse JSON, seulement dans cette redirection."""
    ETAT["registre"].sejour(sejour_id)
    if not ETAT["abonnes"]["sillage"].relie():
        raise HTTPException(404, "Sillage n'est pas relié.")
    lu = _lire_photos(sejour_id)["valeur"]                  # relue si le cache a expiré (la purge l'a pu retirer)
    page = lu.get("page") if isinstance(lu, dict) else ""
    if not page or not str(page).startswith("/"):
        raise HTTPException(404, "Pas de page Sillage pour ce séjour.")
    adresse = ""
    if ETAT.get("annuaire") is not None:
        adresse = ETAT["annuaire"].adresse("Sillage", prive=maison.est_prive(request.url.hostname or ""))
    adresse = adresse or ETAT["cfg"].sillage_url or ""
    if not adresse:
        raise HTTPException(404, "L'adresse de Sillage n'est pas connue.")
    return RedirectResponse(adresse.rstrip("/") + str(page), status_code=302)


@app.get("/api/photos/{asset_id}")
def api_photo(asset_id: str):
    """Miniature relayée : le navigateur ne voit ni Sillage, ni Immich, ni le jeton. Type d'image gardé tel quel."""
    if not ASSET.match(asset_id):
        raise HTTPException(404, "Photo introuvable.")
    sil = ETAT["abonnes"]["sillage"]
    if not sil.relie():
        raise HTTPException(503, "Sillage n'est pas relié.")

    def charger():
        return sil.lire(f"/registre/photos/{asset_id}/miniature", brut=True, delai=15)
    try:
        octets, type_ = ETAT["miniatures"].lire(asset_id, charger)
    except RuntimeError as exc:
        raise HTTPException(404 if "HTTP 404" in str(exc) else 502, str(exc)) from exc
    type_ = (type_ or "").split(";")[0].strip().lower()
    if type_ not in TYPES_IMAGE:
        raise HTTPException(502, "Sillage n'a pas rendu une image.")
    return Response(octets, media_type=type_, headers={"Cache-Control": "private, max-age=600",
                                                       "X-Content-Type-Options": "nosniff"})


@app.get("/api/photos/{asset_id}/immich")
def api_photo_dans_immich(request: Request, asset_id: str):
    """0.13.0 : un clic sur une photo l'ouvre DANS Immich, sur cette photo. Registre n'a aucune variable d'Immich : l'adresse
    vient de l'annuaire de l'Anneau (la tuile « Immich », privée si la page vient du réseau privé), comme celle de la page
    Sillage. Elle ne figure dans aucune réponse JSON, seulement dans cette redirection ; l'écran ouvre un nouvel onglet."""
    if not ASSET.match(asset_id):
        raise HTTPException(404, "Photo introuvable.")
    adresse = ""
    if ETAT.get("annuaire") is not None:
        adresse = ETAT["annuaire"].adresse("Immich", prive=maison.est_prive(request.url.hostname or ""))
    if not adresse:
        raise HTTPException(404, "L'adresse d'Immich n'est pas connue de Registre : la photo ne peut pas s'y ouvrir.")
    return RedirectResponse(f"{adresse.rstrip('/')}/photos/{asset_id}", status_code=302)


# ---- 0.15.0 : les soirées de Douze points, pour information (jamais un séjour, aucun lit pris, aucune annonce)

@app.get("/api/soirees")
def api_soirees():
    return {"aujourdhui": ETAT["registre"].aujourdhui().isoformat(), **ETAT["soirees"].lire()}


@app.get("/api/soirees/{soiree_id}/ouvrir")
def api_soiree_ouvrir(request: Request, soiree_id: int):
    """Un clic sur une soirée l'ouvre dans Douze points (nouvel onglet) : adresse privée si la page vient du réseau privé,
    comme pour Immich et Sillage ; elle ne figure que dans cette redirection."""
    adresse = ""
    if ETAT.get("annuaire") is not None:
        adresse = ETAT["annuaire"].adresse("Douze points", prive=maison.est_prive(request.url.hostname or ""))
    adresse = adresse or ETAT["cfg"].douze_points_url or ""
    if not adresse:
        raise HTTPException(404, "L'adresse de Douze points n'est pas connue de Registre.")
    return RedirectResponse(f"{adresse.rstrip('/')}/#/soiree/{soiree_id}", status_code=302)


# ---- 0.11.0 : souvenirs de tous les séjours d'une personne (fiche Personne)
# Une carte par séjour : tous les mots du livre d'or du séjour (lecture seule) et 6 photos. On réutilise les lectures
# des Souvenirs d'un séjour (même cache de 10 minutes) ; au plus 4 séjours lus en même temps ; une source en panne
# n'est plus appelée pour la suite de la fiche (on sert ce qui est déjà gardé), pour ne pas attendre séjour par séjour.

PHOTOS_PAR_SEJOUR = 6
PHOTOS_MAX_LUES = 24             # Sillage rend 24 photos au plus par séjour (`?limite=24`)
SOUVENIRS_EN_MEME_TEMPS = 4
INCONNUS = ("carnet ne connaît pas ce séjour", "Sillage n'a pas ce séjour", "carnet n'est pas relié",
            "Sillage n'est pas relié")


def _est_panne(message: str) -> bool:
    return bool(message) and not message.startswith(INCONNUS)


def _livre_garde(sejour_id: str, message: str) -> dict:
    garde = ETAT["lectures"].deja_lu(("livre-or", sejour_id))
    return {"mots": [livre_or.mot(m) for m in (garde or [])], "erreur": message}


def _photos_gardees(sejour_id: str, message: str) -> dict:
    garde = ETAT["lectures"].deja_lu(("photos", sejour_id))
    v = garde if isinstance(garde, dict) else {}
    photos = [{"id": p["id"], "date": str(p.get("date") or ""), "personnes": [str(n) for n in p.get("personnes") or []],
               "miniature": f"/api/photos/{p['id']}"}
              for p in v.get("photos") or [] if isinstance(p, dict) and ASSET.match(str(p.get("id") or ""))]
    return {"photos": photos, "page": bool(v.get("page")), "erreur": message}


def _souvenirs_de(sejour_id: str, rafraichir: bool, carnet_coupe: str, sillage_coupe: str) -> tuple[dict, dict]:
    livre = (_livre_garde(sejour_id, carnet_coupe) if carnet_coupe
             else api_livre_or(sejour_id, rafraichir))
    photos = (_photos_gardees(sejour_id, sillage_coupe) if sillage_coupe
              else api_photos_sejour(sejour_id, rafraichir))
    return livre, photos


@app.get("/api/annuaire/souvenirs")
def api_annuaire_souvenirs(cle: str, rafraichir: bool = False):
    """Reprise des séjours d'une personne : résumé (séjours, jours, mots, photos, premier et dernier séjour ; les
    séjours test ne comptent pas) et, pour chaque séjour commencé, tous les mots du livre d'or (lecture seule : ranger
    un mot se fait depuis le séjour) et ses 6 premières photos. Lecture seule, jamais d'écriture chez carnet ni Sillage."""
    from concurrent.futures import ThreadPoolExecutor

    f = vues.fiche_personne(ETAT["registre"], cle[:200])
    if f is None:
        raise HTTPException(404, "Personne introuvable.")
    commences = [s for s in f["sejours"] if s["etat"] in ("en_cours", "termine")]
    lus: dict[str, tuple[dict, dict]] = {}
    coupe = {"carnet": "", "sillage": ""}
    with ThreadPoolExecutor(max_workers=SOUVENIRS_EN_MEME_TEMPS) as pool:
        for i in range(0, len(commences), SOUVENIRS_EN_MEME_TEMPS):
            lot = commences[i:i + SOUVENIRS_EN_MEME_TEMPS]
            c, s_ = coupe["carnet"], coupe["sillage"]
            for sej, r in zip(lot, pool.map(lambda x: _souvenirs_de(x["id"], rafraichir, c, s_), lot)):
                lus[sej["id"]] = r
            # coupe-circuit : tout le lot en panne chez une source = on ne l'appelle plus pour cette fiche
            if not coupe["carnet"] and all(_est_panne(lus[x["id"]][0]["erreur"]) for x in lot):
                coupe["carnet"] = "carnet ne répond pas : dernière lecture connue seulement."
            if not coupe["sillage"] and all(_est_panne(lus[x["id"]][1]["erreur"]) for x in lot):
                coupe["sillage"] = "Sillage ne répond pas : dernière lecture connue seulement."

    sortie, mots_total, photos_total, photos_plus = [], 0, 0, False
    for s in f["sejours"]:
        nuits = (dates.jour(s["depart"]) - dates.jour(s["arrivee"])).days
        carte = {**s, "nuits": nuits, "mots": [], "livre_erreur": "", "photos": [], "photos_total": 0,
                 "photos_plus": False, "page": False, "photos_erreur": ""}
        if s["id"] in lus:
            livre, photos = lus[s["id"]]
            liste = photos.get("photos") or []
            carte.update(mots=livre.get("mots") or [], livre_erreur=livre.get("erreur") or "",
                         photos=liste[:PHOTOS_PAR_SEJOUR], photos_total=len(liste),
                         photos_plus=len(liste) >= PHOTOS_MAX_LUES, page=bool(photos.get("page")),
                         photos_erreur=photos.get("erreur") or "")
            if not s["test"]:
                mots_total += len(carte["mots"])
                photos_total += len(liste)
                photos_plus = photos_plus or carte["photos_plus"]
        sortie.append(carte)

    vrais = [s for s in sortie if not s["test"]]
    faits = [s for s in vrais if s["quand"] != "a_venir"]
    a_venir = sorted((s for s in vrais if s["quand"] == "a_venir"), key=lambda s: s["arrivee"])
    resume = {"sejours": len(vrais), "nuits": sum(s["nuits"] for s in vrais), "mots": mots_total,
              "photos": photos_total, "photos_plus": photos_plus,
              "premier": min((s["arrivee"] for s in vrais), default=""),
              "dernier": max((s["arrivee"] for s in faits), default=""),
              "prochain": a_venir[0]["arrivee"] if a_venir else ""}
    return {"cle": f["cle"], "resume": resume, "sejours": sortie,
            "carnet_erreur": coupe["carnet"], "sillage_erreur": coupe["sillage"]}


# ---- Personnes : prochain journal et journaux parus (Gazette), alimentation (carnet)

def _gazette():
    g = ETAT["abonnes"].get("gazette")
    return g if g is not None and g.relie() else None


@app.get("/api/personnes/{personne_id}/prochain")
def api_prochain(personne_id: str, rafraichir: bool = False):
    g = _gazette()
    if g is None:
        return {"prochain": None, **_bloc_vide("Gazette n'est pas reliée.")}
    chemin = f"/registre/personnes/{urllib.parse.quote(personne_id, safe='')}/prochain"

    def lire():
        try:
            return g.lire(chemin)
        except RuntimeError as exc:
            raise RuntimeError(_message_source(exc, "Gazette", "Gazette répond 404 : elle n'est pas reliée à Registre (jeton vide chez Gazette).")) from exc
    r = ETAT["lectures"].lire(("prochain", personne_id), lire, rafraichir)
    return {"prochain": r["valeur"], "erreur": r["erreur"], "lu_le": r["lu_le"], "a_jour": r["a_jour"]}


@app.put("/api/personnes/{personne_id}/prochain")
def api_prochain_corriger(request: Request, personne_id: str, corps: dict = Body(...)):
    """« Corriger » : le prochain journal est la Gazette, ou la Récidive n° 2 à 99, ou le choix est retiré."""
    _refuser_en_lecture_seule("le numéro du journal ne se corrige pas")
    journal_ = corps.get("journal")
    if journal_ not in ("gazette", "recidive", None):
        raise HTTPException(400, "Journal : « gazette », « recidive » ou rien (retirer le choix).")
    envoi = {"journal": journal_}
    if journal_ == "recidive":
        numero = corps.get("numero")
        if not isinstance(numero, int) or isinstance(numero, bool) or not 2 <= numero <= 99:
            raise HTTPException(400, "Numéro de la Récidive : de 2 à 99.")
        envoi["numero"] = numero
    g = _gazette()
    if g is None:
        raise HTTPException(503, "Gazette n'est pas reliée.")
    try:
        rep = g.ecrire(f"/registre/personnes/{urllib.parse.quote(personne_id, safe='')}/prochain", envoi)
    except RuntimeError as exc:
        _noter_ecriture("gazette", "numéro du prochain journal non corrigé", str(exc), ok=False, par=auteur(request))
        raise HTTPException(502, str(exc)) from exc
    ETAT["lectures"].oublier(("prochain", personne_id))
    _noter_ecriture("gazette", "numéro du prochain journal corrigé", "", ok=True, par=auteur(request))
    return {"prochain": rep}


@app.get("/api/personnes/{personne_id}/journaux")
def api_journaux_personne(personne_id: str, rafraichir: bool = False):
    g = _gazette()
    if g is None:
        return {"journaux": [], **_bloc_vide("Gazette n'est pas reliée.")}
    chemin = f"/registre/personnes/{urllib.parse.quote(personne_id, safe='')}/journaux"

    def lire():
        try:
            return g.lire(chemin)
        except RuntimeError as exc:
            raise RuntimeError(_message_source(exc, "Gazette", "Gazette répond 404 : elle n'est pas reliée à Registre (jeton vide chez Gazette).")) from exc
    r = ETAT["lectures"].lire(("journaux", personne_id), lire, rafraichir)
    journaux = []
    for j in r["valeur"] or []:
        if isinstance(j, dict) and CLE_JOURNAL.match(str(j.get("cle") or "")) and ".." not in str(j["cle"]):
            journaux.append({"cle": j["cle"], "journal": j.get("journal"), "numero": j.get("numero"),
                             "sejour_id": str(j.get("sejour_id") or ""), "approuve_le": j.get("approuve_le"),
                             "pdf": f"/api/journaux/{j['cle']}.pdf" if j.get("pdf") else ""})
    return {"journaux": journaux, "erreur": r["erreur"], "lu_le": r["lu_le"], "a_jour": r["a_jour"]}


@app.get("/api/journaux/{cle}.pdf")
def api_journal_pdf(cle: str):
    """Un journal paru, en PDF, relayé tel quel depuis Gazette."""
    if not CLE_JOURNAL.match(cle) or ".." in cle:
        raise HTTPException(404, "Journal introuvable.")
    g = _gazette()
    if g is None:
        raise HTTPException(503, "Gazette n'est pas reliée.")
    try:
        contenu, _ = g.lire(f"/registre/journaux/{cle}.pdf", brut=True, delai=60)
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    return Response(contenu, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="journal-{cle[-12:]}.pdf"'})


@app.get("/api/personnes/{personne_id}/aliments")
def api_aliments_personne(personne_id: str):
    """Alimentation lue chez carnet, en lecture seule : allergies, intolérances et non aimés. Jamais les plaisirs
    ni la note d'hôte."""
    cn = ETAT["carnet"]
    if not cn.relie():
        return {"aliments": None, **_bloc_vide("carnet n'est pas relié.")}
    fiche, a_jour = cn.aliments(personne_id)
    if fiche is None:
        return {"aliments": None, **_bloc_vide("carnet ne répond pas.")}
    return {"aliments": {k: fiche[k] for k in ("allergies", "intolerances", "non_aimes", "statut")},
            "erreur": "", "lu_le": None, "a_jour": a_jour}


# ---- Reprise (maître seulement : /api/reprise est dans RESERVEES_MAITRE)

def _executer_reprise(f) -> None:
    with maison.TACHES.tour("reprise"):
        f()


@app.get("/api/reprise")
def api_reprise_etat():
    return {"reprise": ETAT["reprise"].etat, "lecture_seule": ETAT["cfg"].lecture_seule,
            "ha_relie": ETAT["ha"].relie(), "depuis_defaut": reprise_mod.DEPUIS_DEFAUT.isoformat()}


@app.post("/api/reprise")
def api_reprise_lancer(corps: dict = Body(default={})):
    depuis = _date_requise(str(corps["depuis"]), "depuis") if corps.get("depuis") else None
    if not ETAT["ha"].relie():
        raise Refus("Home Assistant n'est pas relié : rien à reprendre.")
    return {"reprise": ETAT["reprise"].demarrer(depuis, executeur=_executer_reprise)}


@app.post("/api/evenements-a-verifier/{evenement_id}/ecarter")
def api_ecarter_evenement(evenement_id: int):
    """Évènement douteux réglé à la main (séjour noté dans Registre, ou sans intérêt) : il quitte la tuile."""
    _refuser_en_lecture_seule()
    n = ETAT["base"].executer("UPDATE evenements_a_verifier SET etat = 'ecarte' WHERE id = ? AND etat = 'a_verifier'",
                              (evenement_id,))
    if not n:
        raise HTTPException(404, "Évènement introuvable.")
    ev = ETAT["base"].ligne("SELECT chambre, debut, fin FROM evenements_a_verifier WHERE id = ?", (evenement_id,)) or {}
    ch = ETAT["chambres"].get(ev.get("chambre") or "")
    ou = ", ".join(x for x in (ch.nom if ch else "", ecritures_mod.periode_texte(ev.get("debut") or "", ev.get("fin") or ev.get("debut") or "")) if x)
    _noter("etat", "Évènement à vérifier écarté" + (f" ({ou})" if ou else "") + ".", "ecran",
           avant={"table": "evenements_a_verifier", "champ": "etat", "ou": {"id": evenement_id}, "valeur": "a_verifier"},
           apres={"table": "evenements_a_verifier", "champ": "etat", "ou": {"id": evenement_id}, "valeur": "ecarte"},
           annulable=True)
    return {"ok": True}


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


@app.post("/api/sejours/{sejour_id}/modifier")
def api_modifier(request: Request, sejour_id: str, corps: dict = Body(...)):
    """0.17.0 : dates, chambre et invités d'un coup (bouton « Modifier » de la fiche) ; un champ absent ne bouge pas."""
    ETAT["registre"].modifier(sejour_id, auteur(request), corps.get("arrivee"), corps.get("depart"),
                              chambre=str(corps.get("chambre") or "") or None, invites=corps.get("invites"),
                              version_attendue=corps.get("version"))
    return _fiche(sejour_id)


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
        _noter_ecriture("carnet", "alimentation non modifiée", str(exc), ok=False, par=auteur(request))
        raise HTTPException(502 if exc.statut is None or exc.statut >= 500 else exc.statut, str(exc)) from exc
    _noter_ecriture("carnet", "alimentation modifiée", "", ok=True, par=auteur(request))
    return {"aliments": fiche}


def _noter_ecriture(service: str, quoi: str, detail: str, ok: bool, sejour_id: str = "", par: str = "") -> None:
    """Une écriture chez un service, au Journal commun (geste de l'écran). Jamais le contenu (allergies) ni le nom d'une
    personne : le séjour se reconnaît par sa chambre et ses dates."""
    ETAT["ecritures"].noter(service, quoi, sejour_id, detail, ok, origine="ecran", par=par)


# ================================================================ invitation et porte-carte (0.5.0)

def _jeton_actif(sejour_id: str) -> str:
    # 0.17.0 : celui de la chambre actuelle (pendant un changement de chambre, l'ancien est encore actif un instant)
    l = ETAT["base"].ligne("SELECT j.uid FROM jetons j JOIN sejours s ON s.id = j.sejour_id AND s.chambre = j.chambre "
                           "WHERE j.sejour_id = ? AND j.etat = 'actif' AND j.uid != '' ORDER BY j.id DESC LIMIT 1",
                           (sejour_id,))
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
    """Le chevalet de chevet du séjour, une feuille A4 (choix du propriétaire du 11/12/2026)."""
    s = ETAT["registre"].sejour(sejour_id)
    cfg = ETAT["cfg"]
    uid = _jeton_actif(sejour_id)
    if not uid:
        raise HTTPException(409, "Le jeton d'accès n'est pas encore créé dans Home Assistant : pas de porte-carte.")
    if not cfg.lien_invite_base:
        raise HTTPException(409, "L'adresse du lien d'accès invité n'est pas réglée dans la stack : le QR d'accès n'aurait pas d'adresse.")
    if not cfg.wifi_ssid:
        raise HTTPException(409, "Le nom du wifi n'est pas réglé dans la stack : pas de QR du wifi.")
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
    ids = ETAT["registre"].terminer_tous(auteur(request))
    if ids:
        _noter("terminer-tous", f"{len(ids)} séjour{'s' if len(ids) > 1 else ''} en cours passé{'s' if len(ids) > 1 else ''} à « Terminé ».",
               "ecran")
    return {"termines": ids}


# ================================================================ À traiter

def _jetons_a_supprimer() -> list[dict]:
    return ETAT["base"].lignes("SELECT j.id, j.nom_jeton, j.debut, j.fin, j.sejour_id FROM jetons j "
                               "WHERE j.etat = 'a_supprimer' ORDER BY j.id")


def _mots_sans_sejour(complet: bool) -> dict:
    """Tuile « Mots sans séjour » (0.8.0 : active). Lue à la demande (cache de 10 min) ; le compteur rapide (badge,
    /health) n'appelle jamais carnet et ne compte pas cette tuile. Un mot est un groupe (`cle`, `cles`)."""
    cn = ETAT["carnet"]
    tuile = {"id": "mots", "nom": "Mots sans séjour", "nombre": 0, "elements": [], "hors_badge": True,
             "lecture_seule": True, "rangement": {"possible": False, "message": ""}, "erreur": ""}
    if not cn.relie():
        return {**tuile, "erreur": "carnet n'est pas relié."}
    if complet:
        r = ETAT["lectures"].lire(("mots-sans-sejour",), cn.livre_or_sans_sejour)
        mots, tuile["erreur"] = r["valeur"], r["erreur"]
        ok, message = _rangement_possible()
        tuile["rangement"], tuile["lecture_seule"] = {"possible": ok, "message": message}, not ok
    else:
        mots = ETAT["lectures"].deja_lu(("mots-sans-sejour",))
    mots = mots or []
    tuile["nombre"] = len(mots)
    tuile["elements"] = [{**livre_or.mot(m), "message": str(m.get("message") or "")[:300]} for m in mots[:50]]
    return tuile


def _contexte_sejour(sejour_id: str) -> str:
    """« Chambre bleue, du 10 au 11 déc. 2026 » : de quel séjour il s'agit, sans identifiant ni nom d'invité."""
    ec = ETAT.get("ecritures")
    try:
        return ec.contexte(sejour_id) if ec else ""
    except Exception:       # une ligne illisible ne coupe jamais l'écran
        return ""


def _a_traiter(complet: bool = True) -> list[dict]:
    non_recues = [{**e, "sejour": _contexte_sejour(e["sejour_id"])} for e in ETAT["annonces"].non_recues()]
    jetons = [{**j, "sejour": _contexte_sejour(j["sejour_id"])} for j in _jetons_a_supprimer()]
    attente = ETAT["annonces"].en_attente_de_version()
    verifier = reprise_mod.evenements_a_verifier(ETAT["base"])
    jetons_r = reprise_mod.jetons_a_rattacher(ETAT["base"])
    for r in jetons_r:
        ch = ETAT["chambres"].get(r["chambre"])
        r["chambre_nom"] = ch.nom if ch else r["chambre"]
        r["noms"] = " & ".join(i["nom"] for i in ETAT["registre"]._invites(r["sejour_id"]))
    ha_corriger = reprise_mod.evenements_ha_a_corriger(ETAT["base"])
    for r in ha_corriger:
        ch = ETAT["chambres"].get(r["chambre"])
        r["chambre_nom"] = ch.nom if ch else r["chambre"]
        r["noms"] = " & ".join(i["nom"] for i in ETAT["registre"]._invites(r["sejour_id"]))
    rattacher = reprise_mod.invites_a_rattacher(ETAT["base"])
    for r in rattacher:
        ch = ETAT["chambres"].get(r["chambre"])
        r["chambre_nom"] = ch.nom if ch else r["chambre"]
    tuiles = [
        {"id": "annonces", "nom": "Annonces non reçues", "nombre": len(non_recues), "elements": non_recues},
        {"id": "jetons", "nom": "Jetons à supprimer", "nombre": len(jetons), "elements": jetons},
        {"id": "version", "nom": "Annonces en attente de version", "nombre": attente["nombre"],
         "elements": attente["abonnes"], "hors_badge": True},   # information (rien à décider) : ni badge, ni écran « À traiter »
        {"id": "evenements", "nom": "Évènements à vérifier", "nombre": len(verifier), "elements": verifier},
        {"id": "jetons_rattacher", "nom": "Jetons à rattacher", "nombre": len(jetons_r), "elements": jetons_r},
        {"id": "ha_a_corriger", "nom": "Évènement HA à corriger à la main", "nombre": len(ha_corriger),
         "elements": ha_corriger},
        {"id": "rattacher", "nom": "Invités à rattacher", "nombre": len(rattacher), "elements": rattacher},
        _mots_sans_sejour(complet),
    ]
    if ETAT["chambres"].erreur:
        tuiles.insert(0, {"id": "chambres", "nom": "Chambres à régler", "nombre": 1,
                          "elements": [{"message": ETAT["chambres"].erreur}]})
    if not ETAT.get("donnees_ecriture", True):          # 0.13.0 : le dossier de données refuse l'écriture (jamais acceptable)
        tuiles.append({"id": ID_TUILE_DONNEES, "nom": "Dossier de données", "nombre": 1,
                       "elements": [{"message": "Le dossier de données refuse l'écriture."}]})
    return tuiles


def _nombre_a_traiter() -> int:
    """Le badge et /health : sans les tuiles « hors badge » (mots du livre d'or), et sans jamais appeler carnet."""
    return sum(t["nombre"] for t in _a_traiter(complet=False) if not t.get("hors_badge"))


@app.get("/api/a-traiter")
def api_a_traiter(rapide: bool = False):
    return {"tuiles": _a_traiter(complet=not rapide)}


@app.post("/api/envois/{abonne}/{sejour_id}/renvoyer")
def api_renvoyer(abonne: str, sejour_id: str):
    if abonne not in ETAT["abonnes"]:
        raise HTTPException(404, "Abonné inconnu.")
    ok = ETAT["annonces"].renvoyer(abonne, sejour_id)
    return {"ok": ok, "envois": ETAT["annonces"].etat_sejour(sejour_id)}


@app.post("/api/jetons/{jeton_id}/supprime")
def api_jeton_supprime(jeton_id: int):
    """Coché par l'hôte une fois le jeton supprimé à la main dans l'onglet Guest de HA (pas de jeton administrateur,
    ou suppression automatique en échec). Refusé en lecture seule, comme son annulation au Journal."""
    _refuser_en_lecture_seule()
    n = ETAT["base"].executer("UPDATE jetons SET etat = 'supprime', maj_le = ? WHERE id = ? AND etat = 'a_supprimer'",
                              (datetime.now(timezone.utc).isoformat(timespec="seconds"), jeton_id))
    if not n:
        raise HTTPException(404, "Jeton introuvable ou pas à supprimer.")
    j = ETAT["base"].ligne("SELECT sejour_id FROM jetons WHERE id = ?", (jeton_id,)) or {}
    _noter_etat("Jeton d'invité marqué supprimé dans Home Assistant", "jetons", "etat", {"id": jeton_id},
                "a_supprimer", "supprime", j.get("sejour_id") or "")
    return {"ok": True}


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


# ================================================================ état, changelog (0.13.0)

@app.get("/api/etat")
def etat():
    """Les lignes d'état de Réglages : le dossier de données (essayé au démarrage puis toutes les heures), l'écriture, et
    les annonces qui attendent qu'un service soit à jour (information : rien à décider ici, donc pas dans « À traiter »)."""
    cfg: Config = ETAT["cfg"]
    attente = ETAT["annonces"].en_attente_de_version()
    return {"donnees_ecriture": bool(ETAT.get("donnees_ecriture")), "lecture_seule": cfg.lecture_seule,
            "origine_lecture_seule": cfg.origine_lecture_seule,
            "en_attente_de_version": {"nombre": attente["nombre"],
                                      "abonnes": [{"libelle": a["libelle"], "nombre": a["nombre"]} for a in attente["abonnes"]]}}


CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"    # dans l'image : /app/CHANGELOG.md (Dockerfile)


@app.get("/api/changelog")
def changelog():
    """Les 10 dernières versions (Markdown brut, jamais d'HTML) : {"version", "versions": [{version, date, titre, texte}]}."""
    cfg: Config = ETAT["cfg"]
    return {"version": __version__, "versions": maison.lire_changelog(cfg.changelog or CHANGELOG, 10)}


# ================================================================ réglages et sauvegarde (contrat 2)

@app.get("/api/reglages")
def lire_reglages():
    # un secret n'y serait que {"regle", "fin"} (aucun dans Registre) ; `noms` : la table des libellés, la même que le Journal
    return {"reglages": ETAT["reglages"].vue(), "noms": REGLAGES_LIBELLES}


@app.put("/api/reglages")
def changer_reglages(corps=Body(...)):
    if not isinstance(corps, dict):
        raise HTTPException(400, "Réglages attendus sous la forme {clé: valeur}.")
    reglages = ETAT["reglages"]
    try:
        avant, apres = reglages.changer_avec_avant(corps)
    except maison.ValeurRefusee as exc:
        return JSONResponse({"detail": f"Valeur refusée : {exc}.", "champ": exc.champ}, status_code=400)
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, f"Valeur refusée : {exc}.") from exc
    _noter_reglages(avant, apres)
    return {"reglages": reglages.vue()}


@app.get("/externe/sauvegarde")
def externe_sauvegarde(request: Request):
    acceptes = maison.jetons()
    if not acceptes:
        raise HTTPException(404, "Not Found")
    if not maison.jeton_valide(maison.jeton_propose(request.headers), acceptes):
        raise HTTPException(401, "Jeton commun manquant ou invalide.")
    return maison.sauvegarde(APPLI, __version__, ETAT["reglages"].publics(), exclus=EXCLUS_SAUVEGARDE)


@app.get("/externe/presents")
def externe_presents(request: Request):
    """0.16.0, pour Comptoir : qui est à la maison aujourd'hui, jour du départ compris (jeton commun). Le nom et l'identifiant
    de carnet, rien d'autre : ni chambre, ni dates. Séjours annulés, terminés à la main et « test » écartés."""
    acceptes = maison.jetons()
    if not acceptes:
        raise HTTPException(404, "Not Found")
    if not maison.jeton_valide(maison.jeton_propose(request.headers), acceptes):
        raise HTTPException(401, "Jeton commun manquant ou invalide.")
    jour = ETAT["registre"].aujourdhui().isoformat()
    lignes = ETAT["base"].lignes(
        "SELECT DISTINCT i.personne_id, i.nom FROM invites i JOIN sejours s ON s.id = i.sejour_id "
        "WHERE s.etat IN ('reserve', 'en_cours') AND s.test = 0 AND s.arrivee <= ? AND s.depart >= ? ORDER BY i.nom", (jour, jour))
    return {"jour": jour, "presents": [{"personne_id": x["personne_id"], "nom": x["nom"]} for x in lignes]}


JOUR = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _demander_anneau(le: str = "") -> dict:
    """Demande à l'Anneau ; ses pannes deviennent des messages clairs (404 rien à restaurer, 503 injoignable)."""
    if le:
        try:
            if not JOUR.match(le):
                raise ValueError(le)
            date.fromisoformat(le)                                # « 2026-13-45 » a la bonne forme mais n'est pas une date
        except ValueError as exc:
            raise HTTPException(400, "Date attendue sous la forme AAAA-MM-JJ.") from exc
    try:
        reponse = maison.lire_sauvegarde(APPLI, le, lire=ETAT.get("lire_anneau"))
    except Exception as exc:                                  # noqa: BLE001 — urllib, réseau, JSON…
        if getattr(exc, "code", None) == 404:
            raise HTTPException(404, "L'Anneau n'a aucune sauvegarde de Registre"
                                     f"{' le ' + historique.date_courte(le) if le else ''}.") from exc
        raise HTTPException(503, "L'Anneau ne répond pas : restauration impossible pour l'instant "
                                 f"({exc.__class__.__name__}).") from exc
    if not isinstance(reponse, dict):
        raise HTTPException(503, "Réponse de l'Anneau illisible.")
    if le and not isinstance(reponse.get("reglages"), dict):
        raise HTTPException(404, f"L'Anneau n'a aucune sauvegarde de Registre le {historique.date_courte(le)}.")
    return reponse


@app.get("/api/restaurer")
def restaurer_voir(le: str = ""):
    if not le:
        dates_ = _demander_anneau().get("dates") or []
        return {"dates": [d for d in dates_ if isinstance(d, str)]}
    sauve = _demander_anneau(le)
    return {"le": le, "version": sauve.get("version", ""),
            "differences": maison.differences(ETAT["reglages"].publics(), sauve["reglages"], EXCLUS_SAUVEGARDE)}


@app.post("/api/restaurer")
def restaurer(corps: dict = Body(...)):
    le = str(corps.get("le", ""))
    if not le:
        raise HTTPException(400, "Choisis la date de la sauvegarde à restaurer.")
    sauve = _demander_anneau(le)
    reglages = ETAT["reglages"]
    avant: dict = {}                           # valeurs d'avant, prises sous le verrou à chaque changement
    appliques, ignores = [], []
    for d in maison.differences(reglages.publics(), sauve["reglages"], EXCLUS_SAUVEGARDE):
        try:
            d_avant, _ = reglages.changer_avec_avant({d["cle"]: d["sauve"]})
            avant.setdefault(d["cle"], d_avant[d["cle"]])
            appliques.append(d["cle"])
        except (TypeError, ValueError):
            ignores.append(d["cle"])          # valeur d'une ancienne version qui n'a plus le bon type
    journal.warning("réglages restaurés depuis la sauvegarde du %s : %s", le, ", ".join(appliques) or "aucun")
    if appliques:
        apres_tout = reglages.tout()
        _noter_reglages(avant, {k: apres_tout[k] for k in appliques},
                        f"Réglages restaurés depuis la sauvegarde du {historique.date_courte(le)}")
    return {"le": le, "appliques": appliques, "ignores": ignores, "reglages": reglages.vue()}


# ================================================================ journal commun : ses routes (0.13.0)
# AVANT la route qui sert l'interface (adresse fourre-tout), APRÈS la garde et la lecture seule. Maître seulement
# (RESERVEES_MAITRE : /api/journal…).
historique.monter(app, lambda r: role_de(r) is not None, _refuser_en_lecture_seule)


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
