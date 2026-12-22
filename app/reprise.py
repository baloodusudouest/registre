"""Reprise de TOUS les séjours depuis les calendriers de HA (0.7.0, dossier § 3), lancée à la main depuis Réglages
(maître), après une copie de registre.db et du .ics de HA.

Pour chaque chambre qui a un calendrier (une chambre après l'autre, journal des écritures à chaque geste) :
1. lecture de tous les évènements, par tranches d'un an ;
2. classement : journée entière = séjour ; à heure donnée, répété, titre vide, plus de 4 noms, dates illisibles,
   sans identifiant, marqueur d'un séjour inconnu = « Évènements à vérifier » (jamais transformés en séjour) ;
3. noms : suffixe « (dates) » retiré ; invités reliés à carnet quand le nom est SÛR (un seul nom identique,
   accents et casse mis à part), sinon « Invités à rattacher » ;
4. lit : le premier libre (lit 1, puis lit 2…) ; le contrôle d'occupation compte aussi les séjours terminés ;
   un chevauchement (plus aucun lit libre) est signalé, jamais fusionné ;
5. clé unique (calendrier, uid, début) : relancer ne crée jamais de doublon, même après un plantage ;
6. marqueur registre:<id> sur l'évènement d'origine (ha.poser_marqueur) ; un échec du marqueur n'arrête rien.

Décisions du propriétaire du 12/12/2026 :
- arrivée ET départ passés : séjour « repris » (terminé ; annoncé à Gazette, Sillage et carnet seulement, ni calendrier
  ni jetons) ; en cours ou à venir : séjour NORMAL (repris = 0), annoncé à tous, l'évènement d'origine rattaché (uid +
  marqueur) et réutilisé par l'abonné calendrier ; ses jetons : adoption du jeton existant, sinon « Jetons à rattacher » ;
- avant de lancer : copie de registre.db (SQLite cohérente, horodatée, dans le dossier de données) ; copie ratée = refus ;
- clé unique (calendrier, uid) pour un évènement non répété ; le début ne sert qu'à une occurrence de série ;
- un séjour de mêmes chambre et dates qui partage un invité : « à vérifier », jamais un doublon sur le lit 2 ;
- lecture seule vérifiée avant chaque évènement repris et chaque marqueur.
"""
from __future__ import annotations

import hashlib
import sqlite3
import threading
from datetime import date, datetime, timedelta, timezone

from . import dates
from .abonnes import _journal
from .base import Base
from .carnet import ErreurCarnet
from .ha import ErreurHA, jour_evenement, poser_marqueur
from .noms import noms_du_titre, normaliser
from pathlib import Path

from .sejours import Chevauchement, DoublonProbable, Refus, Registre

DEPUIS_DEFAUT = date(2018, 1, 1)
AVANCE_JOURS = 730               # on lit jusqu'à deux ans après aujourd'hui
TRANCHE_JOURS = 366
NOMS_MAX = 4


def _maintenant_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class LectureSeuleEnCours(Exception):
    """Le mode lecture seule s'est allumé pendant la reprise : on s'arrête net, sans plus rien écrire."""


class Evenement:
    """Un évènement de calendrier lu dans HA, classé."""

    def __init__(self, calendrier: str, chambre: str, brut: dict):
        self.calendrier, self.chambre, self.brut = calendrier, chambre, brut
        self.titre = str(brut.get("summary") or "")
        self.description = str(brut.get("description") or "")
        debut, fin = brut.get("start"), brut.get("end")
        self.uid = str(brut.get("uid") or "")
        self.journee = self._journee(debut) and self._journee(fin)
        self.debut = jour_evenement(debut)
        self.fin_exclusive = jour_evenement(fin)
        self.noms: list[str] = []
        self.raison = ""                       # non vide : à vérifier
        self.sejour_connu = ""                 # marqueur d'un séjour de Registre déjà là

    @staticmethod
    def _journee(valeur) -> bool:
        if isinstance(valeur, dict):
            return "date" in valeur and "dateTime" not in valeur
        return isinstance(valeur, str) and len(valeur) == 10

    @property
    def repete(self) -> bool:
        return bool(self.brut.get("rrule") or self.brut.get("recurrence_id"))

    @property
    def cle(self) -> tuple[str, str, str]:
        """(calendrier, uid, début) : le début ne compte que pour une occurrence de série ; un évènement non répété
        garde la même clé même si on change ses dates dans HA."""
        uid = self.uid or "sans-uid-" + hashlib.sha1(
            f"{self.titre}|{self.debut}|{self.fin_exclusive}".encode()).hexdigest()[:12]
        return (self.calendrier, uid, (self.debut.isoformat() if self.debut else "") if self.repete else "")

    @property
    def depart(self) -> date | None:
        return dates.depart_inclus(self.fin_exclusive) if self.fin_exclusive else None


def classer(ev: Evenement, sejours_connus: set[str]) -> None:
    """Pose `ev.raison` si l'évènement est douteux, sinon `ev.noms`. L'ordre des tests fixe le message."""
    b = ev.brut
    if b.get("rrule") or b.get("recurrence_id"):
        ev.raison = "Évènement répété : jamais repris automatiquement."
        return
    if not ev.journee:
        ev.raison = "À heure donnée (pas une journée entière)."
        return
    if not ev.uid:
        ev.raison = "Sans identifiant dans le calendrier."
        return
    if ev.debut is None or ev.fin_exclusive is None or ev.fin_exclusive <= ev.debut:
        ev.raison = "Dates illisibles."
        return
    ev.noms = noms_du_titre(ev.titre)
    if not ev.noms:
        ev.raison = "Titre vide."
        return
    if len(ev.noms) > NOMS_MAX:
        ev.raison = f"Plus de {NOMS_MAX} noms dans le titre."
        return
    for ligne in ev.description.splitlines():
        ligne = ligne.strip()
        if ligne.startswith("registre:"):
            if ligne[len("registre:"):] in sejours_connus:
                ev.sejour_connu = ligne[len("registre:"):]
            else:
                ev.raison = "Marqueur d'un séjour que Registre ne connaît pas."
            return


class Reprise:
    def __init__(self, base: Base, registre: Registre, chambres, ha, carnet, lecture_seule=lambda: False,
                 dossier: Path | None = None):
        self.base, self.registre, self.chambres, self.ha, self.carnet = base, registre, chambres, ha, carnet
        self.lecture_seule = lecture_seule
        self.dossier = Path(dossier) if dossier else Path(base.chemin).parent
        self._verrou = threading.Lock()
        self._fil: threading.Thread | None = None
        self.etat: dict = {"etat": "inactif"}
        self.apres_creation = None        # crochet des tests : appelé après chaque séjour créé (plantage simulé)

    # ------------------------------------------------------------------ copie de sécurité
    def copier_base(self) -> str:
        """Copie cohérente de registre.db (API de sauvegarde de SQLite, sous le verrou de la base) dans un fichier
        horodaté du dossier de données. Rend son nom ; toute erreur : Refus (la reprise ne se lance pas)."""
        nom = f"registre-avant-reprise-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')}.db"
        chemin = self.dossier / nom
        try:
            with self.base._verrou:                                    # noqa: SLF001 — une seule connexion partagée
                cible = sqlite3.connect(chemin)
                try:
                    self.base._cx.backup(cible)                        # noqa: SLF001
                finally:
                    cible.close()
            if not chemin.is_file() or chemin.stat().st_size == 0:
                raise OSError("fichier de copie vide")
        except (OSError, sqlite3.Error) as exc:
            chemin.unlink(missing_ok=True)
            raise Refus(f"Copie de registre.db impossible ({exc.__class__.__name__}) : la reprise ne se lance pas.") from exc
        return nom

    # ------------------------------------------------------------------ lancement
    def demarrer(self, depuis: date | None = None, executeur=None) -> dict:
        """Lance la reprise à part (un seul fil) ; `executeur(fonction)` enveloppe l'exécution (tâche de fond)."""
        if self.lecture_seule():
            raise Refus("Registre est en lecture seule : la reprise n'écrit rien.")
        with self._verrou:
            if self._fil and self._fil.is_alive():
                raise Refus("Une reprise est déjà en cours.")
            copie = self.copier_base()                                 # échec : Refus, rien ne démarre
            self.etat = {"etat": "en_cours", "debut": _maintenant_iso(), "chambre": "", "chambres_faites": 0,
                         "chambres_total": len([c for c in self.chambres.toutes() if c.calendrier]),
                         "rapport": None, "copie": copie}
            faire = lambda: self.executer(depuis, copie=copie)         # noqa: E731
            marche = (lambda: executeur(faire)) if executeur else faire
            self._fil = threading.Thread(target=self._proteger, args=(marche,), daemon=True, name="reprise")
            self._fil.start()
        return dict(self.etat)

    def _proteger(self, marche) -> None:
        try:
            marche()
        except Exception as exc:       # noqa: BLE001 — l'état dit pourquoi ; relancer reprend où ça s'est arrêté
            self.etat = {**self.etat, "etat": "erreur", "message": f"{exc.__class__.__name__}: {exc}"[:300],
                         "fin": _maintenant_iso()}

    def attendre(self, delai: float = 30) -> None:
        if self._fil:
            self._fil.join(delai)

    # ------------------------------------------------------------------ exécution
    def executer(self, depuis: date | None = None, copie: str = "") -> dict:
        """Corps de la reprise. `copie` : nom de la copie déjà faite par `demarrer` ; vide (appel direct) : elle est
        faite ici, avant toute écriture."""
        if self.lecture_seule():
            raise Refus("Registre est en lecture seule : la reprise n'écrit rien.")
        if not copie:
            copie = self.copier_base()
        depuis = depuis or DEPUIS_DEFAUT
        fin = self.registre.aujourdhui() + timedelta(days=AVANCE_JOURS)
        rapport = {"copie": copie, "crees": 0, "deja": 0, "doublons": 0, "a_verifier": 0, "chevauchements": 0, "marqueurs_poses": 0,
                   "marqueurs_non_poses": 0, "invites_a_rattacher": 0, "erreurs": [], "chambres": []}
        if not self.etat.get("etat") == "en_cours":
            self.etat = {"etat": "en_cours", "debut": _maintenant_iso(), "chambre": "", "chambres_faites": 0,
                         "chambres_total": len([c for c in self.chambres.toutes() if c.calendrier]), "rapport": None,
                         "copie": copie}
        personnes = self._personnes_carnet(rapport)
        _journal(self.base, "reprise", "reprise lancée", "", f"depuis {depuis.isoformat()}, copie {copie}")
        for ch in self.chambres.toutes():
            if not ch.calendrier:
                continue
            self.etat["chambre"] = ch.cle
            bilan = {"chambre": ch.cle, "crees": 0, "deja": 0, "a_verifier": 0}
            try:
                self._chambre(ch, depuis, fin, personnes, rapport, bilan)
            except ErreurHA as exc:
                rapport["erreurs"].append({"chambre": ch.cle, "message": str(exc)})
                _journal(self.base, "reprise", "chambre non lue", "", f"{ch.cle} : {exc}"[:300], ok=False)
            rapport["chambres"].append(bilan)
            self.etat["chambres_faites"] += 1
        rapport["invites_a_rattacher"] = len(invites_a_rattacher(self.base))
        _journal(self.base, "reprise", "reprise finie", "",
                 f"{rapport['crees']} repris, {rapport['a_verifier']} à vérifier")
        self.etat = {**self.etat, "etat": "fini", "fin": _maintenant_iso(), "rapport": rapport, "chambre": ""}
        return rapport

    def _personnes_carnet(self, rapport: dict) -> dict[str, list[str]]:
        """nom normalisé → [personne_id]. Carnet muet : vide, tous les invités iront dans « à rattacher »."""
        if self.carnet is None or not self.carnet.relie():
            rapport["erreurs"].append({"chambre": "", "message": "carnet n'est pas relié : aucun invité relié."})
            return {}
        try:
            liste = self.carnet.personnes()
        except ErreurCarnet as exc:
            rapport["erreurs"].append({"chambre": "", "message": f"carnet : {exc} ; aucun invité relié."})
            return {}
        index: dict[str, list[str]] = {}
        for p in liste:
            index.setdefault(normaliser(p.get("nom", "")), []).append(p["personne_id"])
        return index

    def _evenements(self, ch, depuis: date, fin: date) -> list[dict]:
        """Lecture par tranches d'un an ; un évènement à cheval sur deux tranches n'est gardé qu'une fois."""
        vus: set[tuple] = set()
        sortie = []
        debut = depuis
        while debut < fin:
            bout = min(debut + timedelta(days=TRANCHE_JOURS), fin)
            for e in self.ha.evenements(ch.calendrier, debut, bout):
                k = (e.get("uid"), str(e.get("start")), e.get("recurrence_id"))
                if k not in vus:
                    vus.add(k)
                    sortie.append(e)
            debut = bout
        return sortie

    def _chambre(self, ch, depuis, fin, personnes, rapport, bilan) -> None:
        connus = {r["id"] for r in self.base.lignes("SELECT id FROM sejours")}
        evenements = [Evenement(ch.calendrier, ch.cle, b) for b in self._evenements(ch, depuis, fin)]
        for ev in evenements:
            classer(ev, connus)
        vus: set[tuple] = set()
        retenus = []
        for ev in evenements:
            if ev.raison:
                self._a_verifier(ev, ev.raison, rapport, bilan)
                vus.add(ev.cle)
            elif ev.sejour_connu:
                self._garder_cle(ev)
                rapport["deja"] += 1
                bilan["deja"] += 1
            else:
                retenus.append(ev)
        for ev in sorted(retenus, key=lambda e: (e.debut, e.fin_exclusive, e.uid)):
            if not self._reprendre(ev, personnes, rapport, bilan):
                vus.add(ev.cle)              # reste « à vérifier » : on le garde
        self._oublier_disparus(ch, vus)

    def _garder_cle(self, ev: Evenement) -> None:
        """Séjour déjà dans Registre (marqueur) : on note l'évènement d'origine s'il ne l'est pas encore."""
        self.base.executer("UPDATE sejours SET ha_calendrier = ?, ha_uid = ?, ha_debut = ? WHERE id = ? "
                           "AND ha_uid IS NULL", (*ev.cle, ev.sejour_connu))

    def _a_verifier(self, ev: Evenement, raison: str, rapport: dict, bilan: dict) -> None:
        cal, uid, cle_debut = ev.cle
        debut = ev.debut.isoformat() if ev.debut else ""
        self.base.executer(
            "INSERT INTO evenements_a_verifier (ha_calendrier, ha_uid, ha_debut, chambre, titre, debut, fin, raison, "
            "vu_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (ha_calendrier, ha_uid, ha_debut) DO UPDATE SET "
            "raison = excluded.raison, titre = excluded.titre, debut = excluded.debut, fin = excluded.fin, "
            "vu_le = excluded.vu_le",
            (cal, uid, cle_debut, ev.chambre, ev.titre[:200], debut,
             dates.depart_inclus(ev.fin_exclusive).isoformat() if ev.fin_exclusive else "", raison, _maintenant_iso()))
        rapport["a_verifier"] += 1
        bilan["a_verifier"] += 1
        _journal(self.base, "reprise", "évènement à vérifier", "", f"{ev.chambre} {debut} : {raison}"[:300])

    def _oublier_disparus(self, ch, vus: set[tuple]) -> None:
        """Évènements à vérifier de la chambre qui ne sont plus dans HA, ou devenus des séjours : retirés."""
        for l in self.base.lignes("SELECT id, ha_calendrier, ha_uid, ha_debut FROM evenements_a_verifier "
                                  "WHERE chambre = ? AND etat = 'a_verifier'", (ch.cle,)):
            if (l["ha_calendrier"], l["ha_uid"], l["ha_debut"]) not in vus:
                self.base.executer("DELETE FROM evenements_a_verifier WHERE id = ?", (l["id"],))

    def _reprendre(self, ev: Evenement, personnes, rapport, bilan) -> bool:
        """Vrai si l'évènement est réglé (séjour créé ou déjà connu) ; faux s'il est parti dans « à vérifier »."""
        self._verifier_lecture_seule()
        invites = []
        for nom in ev.noms:
            ids = personnes.get(normaliser(nom), [])
            invites.append({"nom": nom, "personne_id": ids[0] if len(ids) == 1 else ""})
        try:
            s = self.registre.reprendre(ev.chambre, ev.debut, ev.depart, invites, ev.cle)
        except DoublonProbable as exc:
            rapport["doublons"] += 1
            self._a_verifier(ev, f"Doublon probable : {exc}", rapport, bilan)
            return False
        except Chevauchement as exc:
            rapport["chevauchements"] += 1
            self._a_verifier(ev, f"Chevauchement : {exc}", rapport, bilan)
            return False
        except Refus as exc:
            self._a_verifier(ev, f"Refusé : {exc}", rapport, bilan)
            return False
        if s["deja"]:
            rapport["deja"] += 1
            bilan["deja"] += 1
        else:
            rapport["crees"] += 1
            bilan["crees"] += 1
            _journal(self.base, "reprise", "séjour repris", s["id"], f"{ev.chambre} {ev.debut} → {ev.depart}")
            if self.apres_creation:
                self.apres_creation(s)
        self._marqueur(ev, s["id"], rapport)
        return True

    def _verifier_lecture_seule(self) -> None:
        if self.lecture_seule():
            raise LectureSeuleEnCours("Mode lecture seule allumé pendant la reprise : arrêt, rien de plus n'est écrit.")

    def _marqueur(self, ev: Evenement, sejour_id: str, rapport: dict) -> None:
        self._verifier_lecture_seule()
        try:
            r = poser_marqueur(self.ha, ev.calendrier, ev.brut, sejour_id)
        except ErreurHA as exc:
            rapport["marqueurs_non_poses"] += 1
            _journal(self.base, "reprise", "marqueur non posé", sejour_id, str(exc)[:200], ok=False)
            return
        if r == "pose":
            rapport["marqueurs_poses"] += 1
            _journal(self.base, "reprise", "marqueur posé", sejour_id, ev.calendrier)
        elif r != "deja":
            rapport["marqueurs_non_poses"] += 1


def invites_a_rattacher(base: Base) -> list[dict]:
    """Invités de séjours issus de la reprise restés en nom libre : tuile « Invités à rattacher » (séjours terminés
    compris). « Garder en nom libre » (`libre`) les en sort."""
    return base.lignes(
        "SELECT s.id AS sejour_id, i.rang, i.nom, s.chambre, s.arrivee, s.depart, s.etat FROM invites i "
        "JOIN sejours s ON s.id = i.sejour_id WHERE s.cree_par = 'reprise' AND s.etat != 'annule' AND i.personne_id = '' "
        "AND i.libre = 0 "
        "ORDER BY s.arrivee DESC, s.id, i.rang")


def evenements_a_verifier(base: Base) -> list[dict]:
    return base.lignes("SELECT id, chambre, titre, debut, fin, raison FROM evenements_a_verifier "
                       "WHERE etat = 'a_verifier' ORDER BY debut DESC, id")


def jetons_a_rattacher(base: Base) -> list[dict]:
    """Séjours issus de la reprise dont le jeton d'invité n'a pu être adopté (pas de jeton administrateur) : à rattacher
    à la main dans l'onglet Guest de HA, puis à cocher."""
    return base.lignes("SELECT s.id AS sejour_id, s.chambre, s.arrivee, s.depart FROM jetons_a_rattacher j "
                       "JOIN sejours s ON s.id = j.sejour_id WHERE j.etat = 'a_rattacher' "
                       "AND s.etat IN ('reserve', 'en_cours') ORDER BY s.arrivee")


def evenements_ha_a_corriger(base: Base) -> list[dict]:
    """0.7.1 : séjours repris corrigés (ou « n'a pas eu lieu ») dont l'évènement de HA est une série répétée ou un
    évènement horaire : Registre n'y touche pas, c'est à corriger à la main dans HA, puis à cocher."""
    return base.lignes("SELECT s.id AS sejour_id, s.chambre, s.arrivee, s.depart, s.etat, e.raison "
                       "FROM evenements_ha_a_corriger e JOIN sejours s ON s.id = e.sejour_id "
                       "WHERE e.etat = 'a_corriger' ORDER BY s.arrivee")
