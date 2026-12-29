"""Les abonnés de Registre : ceux qui reçoivent chaque changement de séjour (voir annonces.py).

- calendrier : le calendrier local de la chambre dans HA, simple recopie de Registre (marqueur registre:<id>) ;
- jetons : le jeton d'invité du séjour (créé par HA à la demande de Registre) ;
- gazette, sillage, carnet : PUT <adresse>/registre/sejours/<id>, jeton commun, réponse {"version_recue": n}.

Chaque abonné est idempotent : livrer deux fois la même version ne change rien de plus.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from . import dates
from .base import Base, id_court
from .chambres import Chambres
from .ha import ErreurHA, evenement_du_marqueur, jour_evenement

DUREE_CAPACITES_S = 60
FENETRE_JOURS = 400        # recherche d'un évènement par son marqueur : ±400 jours autour du séjour


def marqueur(sejour_id: str) -> str:
    return f"registre:{sejour_id}"


def titre_evenement(annonce: dict) -> str:
    return " & ".join(i["nom"] for i in annonce["invites"]) or "Séjour"


def description_evenement(annonce: dict) -> str:
    """Marqueur sur sa propre ligne, puis les personne_id de carnet (même usage que la carte 2.4)."""
    lignes = [marqueur(annonce["id"])]
    lignes += [f"personne:{i['personne_id']}" for i in annonce["invites"] if i["personne_id"]]
    return "\n".join(lignes)


def a_change_de_chambre(base: Base, sejour_id: str) -> list[str]:
    """0.17.0 : clés des chambres quittées par ce séjour, lues dans son historique (vide : jamais changé de chambre).
    La chambre actuelle peut y figurer : partie, puis revenue."""
    sortie: list[str] = []
    for h in base.lignes("SELECT avant FROM historique WHERE sejour_id = ? AND quoi IN ('chambre_changee', 'modifie') "
                         "ORDER BY id", (sejour_id,)):
        cle = json.loads(h["avant"]).get("chambre")
        if cle and cle not in sortie:
            sortie.append(cle)
    return sortie


def invites_changes(base: Base, sejour_id: str) -> bool:
    return any("invites" in json.loads(h["avant"]) for h in base.lignes(
        "SELECT avant FROM historique WHERE sejour_id = ? AND quoi IN ('invites_modifies', 'modifie')", (sejour_id,)))


def _serie_ou_horaire(ev: dict) -> bool:
    """Évènement que Registre ne touche jamais : série répétée, ou à heure donnée."""
    return bool(ev.get("rrule") or ev.get("recurrence_id")
                or not (isinstance(ev.get("start"), dict) and "date" in ev["start"]))


def _journal(base: Base, service: str, quoi: str, sejour_id: str, detail: str = "", ok: bool = True) -> None:
    """Une écriture chez un service, au Journal commun (0.13.0 : plus de table à part). Sans Journal posé sur la base
    (essais de la base seule), rien n'est noté."""
    ecritures = getattr(base, "ecritures", None)
    if ecritures is not None:
        ecritures.noter(service, quoi, sejour_id, detail, ok)


class AbonneCalendrier:
    nom = "calendrier"
    libelle = "Calendriers de Home Assistant"

    def __init__(self, ha, chambres: Chambres, base: Base):
        self.ha, self.chambres, self.base = ha, chambres, base

    def relie(self) -> bool:
        return self.ha.relie()

    def _livrer_origine(self, annonce: dict, ch, origine: dict) -> int:
        """Séjour issu d'un évènement de HA (reprise, 0.7.0) : on réutilise l'évènement d'origine, repéré par son uid
        (ou, à défaut, son marqueur), jamais recopié en double. Annulation : il est supprimé ; dates changées : il est
        mis à jour en gardant titre, description et lieu ; une série répétée n'est jamais touchée."""
        cal = origine["ha_calendrier"] or ch.calendrier
        a, d = dates.jour(annonce["arrivee"]), dates.jour(annonce["depart"])
        fenetre = timedelta(days=FENETRE_JOURS)
        evenements = self.ha.evenements(cal, a - fenetre, d + fenetre)
        ev = next((e for e in evenements if str(e.get("uid")) == origine["ha_uid"]), None) \
            or evenement_du_marqueur(evenements, marqueur(annonce["id"]))
        repris = bool(origine.get("repris"))
        if ev is not None and (ev.get("rrule") or ev.get("recurrence_id")):
            if repris:
                self._a_corriger(annonce, "série répétée : l'évènement de HA est à corriger à la main")
            return annonce["version"]
        if repris and ev is None:               # corrigé ou annulé ici, déjà disparu de HA : rien à refaire
            return annonce["version"]
        if annonce["etat"] == "annule":
            if ev:
                self.ha.supprimer_evenement(cal, ev["uid"])
                _journal(self.base, "calendrier", "évènement d'origine supprimé", annonce["id"])
            return annonce["version"]
        if ev is None:                          # l'évènement d'origine a disparu de HA : on le recrée une seule fois
            self.ha.creer_evenement(cal, titre_evenement(annonce), description_evenement(annonce), a, d)
            _journal(self.base, "calendrier", "évènement créé", annonce["id"])
            return annonce["version"]
        debut, fin = jour_evenement(ev.get("start")), jour_evenement(ev.get("end"))
        journee = isinstance(ev.get("start"), dict) and "date" in ev["start"]
        titre, description = self._textes_d_origine(annonce, ev)
        deplace = (debut, fin) != (a, dates.fin_exclusive(d))
        if journee and (deplace or titre != str(ev.get("summary") or "")
                        or description != str(ev.get("description") or "")):
            self.ha.modifier_evenement(cal, ev["uid"], titre, description, a, d, location=str(ev.get("location") or ""))
            _journal(self.base, "calendrier", "évènement d'origine déplacé" if deplace else "évènement d'origine modifié",
                     annonce["id"])
        elif not journee and repris and (debut, fin) != (a, dates.fin_exclusive(d)):
            self._a_corriger(annonce, "évènement horaire : l'évènement de HA est à corriger à la main")
        return annonce["version"]

    def _textes_d_origine(self, annonce: dict, ev: dict) -> tuple[str, str]:
        """Titre et description d'un évènement d'origine : gardés tels quels, sauf si les invités ont été changés dans
        Registre (0.17.0) : le titre et les lignes « personne: » suivent, le reste de la description ne bouge pas."""
        titre, description = str(ev.get("summary") or ""), str(ev.get("description") or "")
        if not invites_changes(self.base, annonce["id"]):
            return titre, description
        lignes = [x for x in description.splitlines() if not x.strip().startswith("personne:")]
        lignes += [f"personne:{i['personne_id']}" for i in annonce["invites"] if i["personne_id"]]
        return titre_evenement(annonce), "\n".join(lignes)

    def _evenements(self, calendrier: str, annonce: dict) -> list[dict]:
        fenetre = timedelta(days=FENETRE_JOURS)
        return self.ha.evenements(calendrier, dates.jour(annonce["arrivee"]) - fenetre,
                                  dates.jour(annonce["depart"]) + fenetre)

    def _deplacer_origine(self, annonce: dict, ch, origine: dict) -> dict:
        """0.17.0 : le séjour issu d'un évènement de HA a changé de chambre. L'évènement est recréé dans le calendrier de la
        nouvelle chambre (titre, description, lieu gardés), l'ancien est supprimé, puis le séjour se rattache au nouveau.
        Dans cet ordre, une panne au milieu se reprend au prochain essai, sans doublon. Une série répétée ou un
        évènement horaire n'est jamais touché : tuile « à corriger à la main »."""
        avant, marq = origine["ha_calendrier"], marqueur(annonce["id"])
        a, d = dates.jour(annonce["arrivee"]), dates.jour(annonce["depart"])
        evenements = self._evenements(avant, annonce)
        ancien = next((e for e in evenements if str(e.get("uid")) == origine["ha_uid"]), None) \
            or evenement_du_marqueur(evenements, marq)
        intouchable = ancien is not None and _serie_ou_horaire(ancien)
        nouveau = evenement_du_marqueur(self._evenements(ch.calendrier, annonce), marq)
        if nouveau is None:
            titre, description, lieu = titre_evenement(annonce), description_evenement(annonce), ""
            if ancien is not None and not intouchable:
                titre, description = self._textes_d_origine(annonce, ancien)
                lieu = str(ancien.get("location") or "")
                if marq not in (x.strip() for x in description.splitlines()):
                    description = "\n".join(x for x in (description.rstrip("\n"), marq) if x)
            self.ha.creer_evenement(ch.calendrier, titre, description, a, d, location=lieu)
            _journal(self.base, "calendrier", "évènement créé dans la nouvelle chambre", annonce["id"])
            nouveau = evenement_du_marqueur(self._evenements(ch.calendrier, annonce), marq)
            if nouveau is None:
                raise RuntimeError("évènement créé mais pas encore visible dans Home Assistant")
        if intouchable:
            self._a_corriger(annonce, "changement de chambre : l'évènement de HA (série répétée ou à heure donnée) est à "
                                      "retirer à la main du calendrier de l'ancienne chambre")
        elif ancien is not None:
            self.ha.supprimer_evenement(avant, ancien["uid"])
            _journal(self.base, "calendrier", "évènement retiré de l'ancienne chambre", annonce["id"])
        self.base.executer("UPDATE sejours SET ha_calendrier = ?, ha_uid = ?, ha_debut = '' WHERE id = ?",
                           (ch.calendrier, str(nouveau["uid"]), annonce["id"]))
        return {**origine, "ha_calendrier": ch.calendrier, "ha_uid": str(nouveau["uid"])}

    def _retirer_ailleurs(self, annonce: dict, quittees: list[str], ch) -> None:
        """0.17.0 : l'évènement posé par Registre dans les chambres quittées est supprimé (repéré par son marqueur)."""
        garde = ch.calendrier if ch and annonce["etat"] != "annule" else ""
        cals = {c.calendrier for c in (self.chambres.get(q) for q in quittees) if c and c.calendrier}
        if annonce["etat"] == "annule" and ch and ch.calendrier:
            cals.add(ch.calendrier)
        for cal in sorted(cals - {garde}):
            ev = evenement_du_marqueur(self._evenements(cal, annonce), marqueur(annonce["id"]))
            if ev is not None and not _serie_ou_horaire(ev):
                self.ha.supprimer_evenement(cal, ev["uid"])
                _journal(self.base, "calendrier", "évènement retiré de l'ancienne chambre", annonce["id"])

    def _a_corriger(self, annonce: dict, raison: str) -> None:
        """Évènement d'origine que Registre ne touche pas (0.7.1) : tuile « Évènement HA à corriger à la main »."""
        if annonce["etat"] == "annule":
            raison = raison.replace("à corriger", "à supprimer")
        self.base.executer("INSERT INTO evenements_ha_a_corriger (sejour_id, raison, etat, maj_le) "
                           "VALUES (?, ?, 'a_corriger', ?) ON CONFLICT (sejour_id) DO UPDATE SET "
                           "raison = excluded.raison, etat = 'a_corriger', maj_le = excluded.maj_le",
                           (annonce["id"], raison, datetime.now(timezone.utc).isoformat(timespec="seconds")))
        _journal(self.base, "calendrier", "évènement d'origine à corriger à la main", annonce["id"], raison)

    def livrer(self, annonce: dict) -> int:
        ch = self.chambres.get(annonce["chambre"])
        version = self._livrer_chambre(annonce, ch)
        quittees = a_change_de_chambre(self.base, annonce["id"])
        if quittees:                           # le nouveau d'abord, puis l'ancien : jamais un moment sans évènement
            self._retirer_ailleurs(annonce, quittees, ch)
        return version

    def _livrer_chambre(self, annonce: dict, ch) -> int:
        if not ch or not ch.calendrier:
            return annonce["version"]          # chambre sans calendrier : rien à recopier
        origine = self.base.ligne("SELECT ha_calendrier, ha_uid, repris FROM sejours WHERE id = ?", (annonce["id"],))
        if origine and origine["ha_uid"]:
            if not origine["repris"] and annonce["etat"] != "annule" and origine["ha_calendrier"] \
                    and origine["ha_calendrier"] != ch.calendrier and a_change_de_chambre(self.base, annonce["id"]):
                origine = self._deplacer_origine(annonce, ch, origine)
            return self._livrer_origine(annonce, ch, origine)
        a, d = dates.jour(annonce["arrivee"]), dates.jour(annonce["depart"])
        fenetre = timedelta(days=FENETRE_JOURS)
        ev = evenement_du_marqueur(self.ha.evenements(ch.calendrier, a - fenetre, d + fenetre),
                                   marqueur(annonce["id"]))
        titre, description = titre_evenement(annonce), description_evenement(annonce)
        if annonce["etat"] == "annule":
            if ev:
                self.ha.supprimer_evenement(ch.calendrier, ev["uid"])
                _journal(self.base, "calendrier", "évènement supprimé", annonce["id"])
            return annonce["version"]
        if ev is None:
            self.ha.creer_evenement(ch.calendrier, titre, description, a, d)
            _journal(self.base, "calendrier", "évènement créé", annonce["id"])
            return annonce["version"]
        debut, fin = jour_evenement(ev.get("start")), jour_evenement(ev.get("end"))
        if (debut, fin) != (a, dates.fin_exclusive(d)) or ev.get("summary") != titre \
                or (ev.get("description") or "") != description:
            self.ha.modifier_evenement(ch.calendrier, ev["uid"], titre, description, a, d)
            _journal(self.base, "calendrier", "évènement modifié", annonce["id"])
        return annonce["version"]


class AbonneJetons:
    """Un jeton par séjour, pour sa chambre, couvrant exactement arrivée → départ (recalé sur la sonde du 11/12/2026).

    - séjour réservé ou en cours : s'il n'y a pas de jeton actif sur exactement ces dates, on en crée un avec un
      custom_token choisi par Registre (« registre-<id>-<arrivée>-<départ> »), gardé tel quel par HA comme uid :
      plus besoin de relire l'attribut tokens. La demande est notée AVANT l'appel ; si la réponse s'est perdue,
      le nouvel essai reçoit HTTP 400 (custom_token déjà pris) et le jeton est adopté, jamais créé deux fois ;
    - un nouveau jeton actif fait passer les autres jetons du séjour « à supprimer » (l'invité garde son accès
      jusque-là) ; séjour annulé, ou terminé avant la fin de son jeton : jetons « à supprimer » ;
    - 0.17.0 : un séjour qui change de chambre reçoit un nouveau jeton (tableau et utilisateur de la nouvelle chambre),
      l'ancien est « à supprimer » ; son custom_token porte alors aussi la clé de la chambre ;
    - avec un jeton administrateur (REGISTRE_HA_TOKEN_ADMIN), les jetons « à supprimer » sont supprimés dans HA
      tout de suite ; sans lui, ils restent dans « À traiter » pour l'onglet Guest de HA.
    """
    nom = "jetons"
    libelle = "Jetons d'invité (Home Assistant)"

    def __init__(self, ha, chambres: Chambres, base: Base, dormir=None, horloge=None):
        self.ha, self.chambres, self.base = ha, chambres, base
        self.dormir = dormir           # gardé pour les anciens appels ; plus de relecture depuis la 0.2.0
        self.horloge = horloge

    def relie(self) -> bool:
        return self.ha.relie()

    @staticmethod
    def nom_jeton(chambre_nom: str, annonce: dict) -> str:
        a, d = dates.jour(annonce["arrivee"]), dates.jour(annonce["depart"])
        return f"{chambre_nom} {dates.libelle_periode(a, d)} {id_court(annonce['id'])}"

    @staticmethod
    def uid_jeton(annonce: dict, deplace: bool = False) -> str:
        """custom_token du jeton : [A-Za-z0-9_-], 53 caractères (l'id est un ULID en Crockford), plus la clé de la chambre
        (30 au plus) si le séjour en a changé : mêmes dates, autre chambre, donc un autre jeton."""
        a, d = dates.jour(annonce["arrivee"]), dates.jour(annonce["depart"])
        return f"registre-{annonce['id']}-{a:%Y%m%d}-{d:%Y%m%d}" + (f"-{annonce['chambre']}" if deplace else "")

    def _a_supprimer(self, sejour_id: str, sauf_id: int | None = None) -> None:
        maintenant = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.base.executer("UPDATE jetons SET etat = 'a_supprimer', maj_le = ? WHERE sejour_id = ? "
                           "AND etat IN ('actif', 'demande') AND id != ?", (maintenant, sejour_id, sauf_id or -1))

    def _supprimer_dans_ha(self, sejour_id: str) -> None:
        """Jetons « à supprimer » du séjour : supprimés dans HA si un jeton administrateur est réglé."""
        if not self.ha.peut_supprimer_jetons():
            return
        for j in self.base.lignes("SELECT * FROM jetons WHERE sejour_id = ? AND etat = 'a_supprimer'", (sejour_id,)):
            existait = self.ha.supprimer_jeton(j["uid"]) if j["uid"] else False
            self.base.executer("UPDATE jetons SET etat = 'supprime', maj_le = ? WHERE id = ?",
                               (datetime.now(timezone.utc).isoformat(timespec="seconds"), j["id"]))
            _journal(self.base, "jetons", "jeton supprimé" if existait else "jeton déjà absent de HA",
                     sejour_id, j["nom_jeton"])

    def _jeton_d_origine(self, annonce: dict, ch) -> bool:
        """Séjour issu de la reprise (0.7.0) : avant d'en créer un, chercher le jeton déjà présent dans HA pour cette
        chambre et ces dates (jeton administrateur) et l'adopter. Sans jeton administrateur : rien n'est créé, le
        séjour va dans « Jetons à rattacher » (À traiter). Rend vrai si l'annonce est réglée (adopté ou à rattacher),
        faux s'il faut créer un jeton comme d'habitude (administrateur réglé, aucun jeton trouvé)."""
        sid = annonce["id"]
        maintenant = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if not self.ha.peut_supprimer_jetons():
            self.base.executer("INSERT INTO jetons_a_rattacher (sejour_id, maj_le) VALUES (?, ?) "
                               "ON CONFLICT (sejour_id) DO NOTHING", (sid, maintenant))
            _journal(self.base, "jetons", "jeton à rattacher à la main", sid)
            return True
        pris = {j["uid"] for j in self.base.lignes("SELECT uid FROM jetons WHERE etat IN ('actif', 'demande')")}
        trouve = self.ha.jeton_de_chambre(ch.utilisateur_jeton or f"Invités {ch.nom}", ch.nom,
                                          dates.jour(annonce["arrivee"]), dates.jour(annonce["depart"]), exclus=pris)
        if not trouve:
            return False
        with self.base.transaction() as cx:
            cur = cx.execute("INSERT INTO jetons (sejour_id, uid, nom_jeton, debut, fin, etat, cree_le, maj_le, chambre) "
                             "VALUES (?, ?, ?, ?, ?, 'actif', ?, ?, ?)",
                             (sid, trouve["uid"], trouve["nom"] or self.nom_jeton(ch.nom, annonce),
                              annonce["arrivee"], annonce["depart"], maintenant, maintenant, ch.cle))
        self._a_supprimer(sid, cur.lastrowid)
        self._supprimer_dans_ha(sid)
        _journal(self.base, "jetons", "jeton existant adopté", sid, trouve["nom"])
        return True

    def livrer(self, annonce: dict) -> int:
        sid = annonce["id"]
        if annonce["etat"] in ("annule", "termine"):
            auj = dates.aujourdhui(self.horloge).isoformat()
            if annonce["etat"] == "annule":
                self._a_supprimer(sid)
            else:
                # terminé : un jeton qui court encore après aujourd'hui est à supprimer ; sinon il expire seul
                self.base.executer("UPDATE jetons SET etat = 'a_supprimer' WHERE sejour_id = ? AND etat = 'actif' "
                                   "AND fin > ?", (sid, auj))
            self._supprimer_dans_ha(sid)
            return annonce["version"]
        ch = self.chambres.get(annonce["chambre"])
        deplace = bool(a_change_de_chambre(self.base, sid))
        if not ch or not ch.tableau:           # chambre sans tableau d'invité : pas de jeton
            if deplace:                        # celui de l'ancienne chambre ne doit plus ouvrir
                self._a_supprimer(sid)
                self._supprimer_dans_ha(sid)
            return annonce["version"]
        bon = self.base.ligne("SELECT * FROM jetons WHERE sejour_id = ? AND etat = 'actif' AND debut = ? AND fin = ? "
                              "AND uid != '' AND chambre = ?", (sid, annonce["arrivee"], annonce["depart"], ch.cle))
        if bon:
            self._a_supprimer(sid, bon["id"])
            self._supprimer_dans_ha(sid)
            return annonce["version"]
        origine = self.base.ligne("SELECT ha_uid FROM sejours WHERE id = ?", (sid,))
        if origine and origine["ha_uid"] and not deplace and self._jeton_d_origine(annonce, ch):
            return annonce["version"]
        nom, uid = self.nom_jeton(ch.nom, annonce), self.uid_jeton(annonce, deplace)
        maintenant = datetime.now(timezone.utc).isoformat(timespec="seconds")
        demande = self.base.ligne("SELECT * FROM jetons WHERE sejour_id = ? AND uid = ? AND etat = 'demande'",
                                  (sid, uid))
        deja_essaye = demande is not None
        if demande is None:
            # la demande est notée AVANT l'appel : une réponse perdue ne fait jamais créer un second jeton
            with self.base.transaction() as cx:
                cur = cx.execute("INSERT INTO jetons (sejour_id, uid, nom_jeton, debut, fin, etat, cree_le, maj_le, "
                                 "chambre) VALUES (?, ?, ?, ?, ?, 'demande', ?, ?, ?)",
                                 (sid, uid, nom, annonce["arrivee"], annonce["depart"], maintenant, maintenant, ch.cle))
                demande = {"id": cur.lastrowid}
        debut, fin = dates.periode_jeton(dates.jour(annonce["arrivee"]), dates.jour(annonce["depart"]))
        try:
            self.ha.creer_jeton(ch.utilisateur_jeton or f"Invités {ch.nom}", nom, debut, fin, ch.tableau, uid)
            _journal(self.base, "jetons", "jeton créé", sid, nom)
        except ErreurHA as exc:
            if exc.statut is None:
                raise                          # réseau ou délai : on ne sait pas, la demande reste, on réessaiera
            existe = self.ha.jeton_existe(uid) if deja_essaye else False
            if existe is False:
                # refus net (utilisateur inconnu, tableau…) : rien n'a été créé, la demande est retirée
                self.base.executer("DELETE FROM jetons WHERE id = ?", (demande["id"],))
                raise
            # HTTP 400 après une réponse perdue : custom_token déjà pris, donc le jeton existe (vérifié si possible)
            _journal(self.base, "jetons", "jeton déjà créé, adopté" + ("" if existe else " (non vérifié)"), sid, nom)
        with self.base.transaction() as cx:
            cx.execute("UPDATE jetons SET etat = 'actif', maj_le = ? WHERE id = ?", (maintenant, demande["id"]))
        self._a_supprimer(sid, demande["id"])
        self._supprimer_dans_ha(sid)
        return annonce["version"]


class AbonneAppli:
    """Gazette, Sillage, carnet : PUT <adresse>/registre/sejours/<id> avec le jeton commun."""

    def __init__(self, nom: str, libelle: str, adresse, jeton, ouvrir=None, apres=None, horloge=None):
        self._horloge = horloge or time.monotonic
        self._capacites: tuple[float, list[str]] | None = None
        self._echec_capacites: tuple[float, str] | None = None
        self.nom, self.libelle = nom, libelle
        self._adresse, self._jeton = adresse, jeton          # fonctions : relues à chaque envoi
        self._ouvrir = ouvrir or urllib.request.urlopen
        self._apres = apres                                  # 0.4.0 : (annonce, réponse) → rien (chemin de Sillage)

    def lire(self, chemin: str, brut: bool = False, delai: int = 10):
        """0.4.0 : GET <adresse><chemin> avec le jeton commun (journal de Gazette pour la fiche). `brut` : octets."""
        req = urllib.request.Request(f"{self.adresse()}{chemin}",
                                     headers={"Authorization": f"Bearer {self._jeton()}"})
        try:
            with self._ouvrir(req, timeout=delai) as r:       # noqa: S310 — adresse de l'annuaire
                corps = r.read()
                return (corps, r.headers.get("Content-Type", "")) if brut else json.loads(corps.decode() or "null")
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"{self.libelle} a répondu HTTP {exc.code}") from exc
        except OSError as exc:
            raise RuntimeError(f"{self.libelle} injoignable ({exc.__class__.__name__})") from exc

    def ecrire(self, chemin: str, corps, methode: str = "PUT", delai: int = 10):
        """0.7.0 : PUT/POST JSON avec le jeton commun (numéro du prochain journal chez Gazette). Rend la réponse."""
        req = urllib.request.Request(f"{self.adresse()}{chemin}", method=methode,
                                     data=json.dumps(corps, ensure_ascii=False).encode(),
                                     headers={"Authorization": f"Bearer {self._jeton()}",
                                              "Content-Type": "application/json"})
        try:
            with self._ouvrir(req, timeout=delai) as r:       # noqa: S310 — adresse de l'annuaire
                return json.loads(r.read().decode() or "null")
        except urllib.error.HTTPError as exc:
            try:
                detail = json.loads(exc.read().decode() or "{}").get("detail")
            except Exception:                                 # noqa: BLE001 — corps illisible
                detail = None
            raise RuntimeError(f"{self.libelle} a répondu HTTP {exc.code}" + (f" : {detail}" if detail else "")) from exc
        except OSError as exc:
            raise RuntimeError(f"{self.libelle} injoignable ({exc.__class__.__name__})") from exc

    def capacites(self) -> list[str]:
        """Les capacités annoncées dans /health (« repris », « test »…), gardées une minute. Vide si /health n'en
        annonce aucune (appli pas encore à jour) ; une erreur réseau remonte (essai raté, pas « trop ancien »)."""
        maintenant = self._horloge()
        if self._capacites and maintenant - self._capacites[0] < DUREE_CAPACITES_S:
            return self._capacites[1]
        if self._echec_capacites and maintenant - self._echec_capacites[0] < DUREE_CAPACITES_S:
            raise RuntimeError(self._echec_capacites[1])        # un échec aussi est gardé une minute
        try:
            sante = self.lire("/health", delai=5)
        except RuntimeError as exc:
            self._echec_capacites = (maintenant, str(exc))
            raise
        self._echec_capacites = None
        brut = sante.get("capacites") if isinstance(sante, dict) else None
        caps = [str(c) for c in brut] if isinstance(brut, list) else []
        self._capacites = (maintenant, caps)
        return caps

    def adresse(self) -> str:
        return (self._adresse() or "").rstrip("/")

    def relie(self) -> bool:
        return bool(self.adresse() and self._jeton())

    def livrer(self, annonce: dict) -> int:
        req = urllib.request.Request(f"{self.adresse()}/registre/sejours/{annonce['id']}", method="PUT",
                                     data=json.dumps(annonce, ensure_ascii=False).encode(),
                                     headers={"Authorization": f"Bearer {self._jeton()}",
                                              "Content-Type": "application/json"})
        try:
            with self._ouvrir(req, timeout=10) as r:          # noqa: S310 — adresse de l'annuaire
                corps = json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"{self.libelle} a répondu HTTP {exc.code}") from exc
        except OSError as exc:
            raise RuntimeError(f"{self.libelle} injoignable ({exc.__class__.__name__})") from exc
        recue = corps.get("version_recue") if isinstance(corps, dict) else None
        if not isinstance(recue, int) or isinstance(recue, bool):
            raise RuntimeError(f"{self.libelle} n'a pas accusé (version_recue absente)")
        if self._apres:
            self._apres(annonce, corps)
        return recue

    def essai(self) -> tuple[bool, str]:
        from . import maison
        return maison.essai_http(self.adresse())
