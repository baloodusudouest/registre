"""Faux Home Assistant des tests (et, plus tard, du Bac à sable).

Recalé le 11/12/2026 sur la sonde lancée contre le vrai HA (2026.12.2, ha_guest_mode 1.28) :
- calendrier : uid gardé après une modification ; suppression d'un uid inconnu → erreur « failed » ;
- create_token : « username » doit être le nom affiché d'un utilisateur existant (sinon HTTP 400) ; custom_token
  gardé tel quel comme uid ; custom_token déjà pris → HTTP 400 ; dates rangées en UTC ;
- list_users / delete_token : seulement avec un jeton administrateur (sinon « unauthorized ») ; delete_token d'un
  id inconnu → result false.
"""
from __future__ import annotations

import itertools
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from app import dates
from app.ha import ErreurHA

PARIS = ZoneInfo("Europe/Paris")


class FauxHA:
    def __init__(self, relie: bool = True, admin: bool = True, utilisateurs: set[str] | None = None):
        self._relie = relie
        self.admin = admin                 # vrai : REGISTRE_HA_TOKEN_ADMIN réglé
        self.utilisateurs = utilisateurs   # None : tout nom d'utilisateur est accepté
        self.calendriers: dict[str, dict[str, dict]] = {}
        self.tokens: list[dict] = []
        self.panne = False                 # vrai : tout appel lève ErreurHA (HA arrêté)
        self.reponses_perdues = 0          # nombre de create_token exécutés dont la réponse se perd (délai)
        self.appels: list[tuple] = []
        self._n = itertools.count(1)

    def relie(self) -> bool:
        return self._relie

    def peut_supprimer_jetons(self) -> bool:
        return self._relie and self.admin

    def _verifier(self, quoi, *args):
        self.appels.append((quoi, *args))
        if self.panne:
            raise ErreurHA("Home Assistant injoignable (faux)")

    # calendrier ------------------------------------------------------------
    def creer_evenement(self, calendrier, titre, description, arrivee: date, depart: date, location=""):
        self._verifier("creer_evenement", calendrier)
        uid = f"uid-{next(self._n)}"
        self.calendriers.setdefault(calendrier, {})[uid] = {
            "uid": uid, "summary": titre, "description": description,
            "start": {"date": arrivee.isoformat()}, "end": {"date": dates.fin_exclusive(depart).isoformat()}}
        if location:
            self.calendriers[calendrier][uid]["location"] = location

    def evenements(self, calendrier, debut: date, fin: date):
        self._verifier("evenements", calendrier)
        sortie = []
        for e in self.calendriers.get(calendrier, {}).values():
            a = date.fromisoformat((e["start"].get("date") or e["start"]["dateTime"])[:10])
            f = date.fromisoformat((e["end"].get("date") or e["end"]["dateTime"])[:10])
            if a < fin and f > debut:
                sortie.append(dict(e))
        return sortie

    def modifier_evenement(self, calendrier, uid, titre, description, arrivee, depart, location=""):
        self._verifier("modifier_evenement", calendrier, uid)
        cal = self.calendriers.get(calendrier, {})
        if uid not in cal:
            raise ErreurHA("websocket calendar/event/update : failed", statut=400)
        # comme HA : un champ non envoyé (location vide) est effacé ; Registre doit donc le recopier
        cal[uid].pop("location", None)
        if location:
            cal[uid]["location"] = location
        cal[uid].update(summary=titre, description=description, start={"date": arrivee.isoformat()},
                        end={"date": dates.fin_exclusive(depart).isoformat()})

    def supprimer_evenement(self, calendrier, uid):
        self._verifier("supprimer_evenement", calendrier, uid)
        cal = self.calendriers.get(calendrier, {})
        if uid not in cal:
            raise ErreurHA("websocket calendar/event/delete : failed An error occurred while deleting the event",
                           statut=400)
        del cal[uid]

    # 0.7.0 : évènements d'un ancien calendrier (posés à la main, sans Registre) ------------------------------
    def ajouter_evenement(self, calendrier, titre, debut: str, fin_exclusive: str, description="",
                          heure: bool = False, rrule: str | None = None, uid: str | None = None,
                          location: str = "") -> str:
        """Évènement « d'avant Registre ». Journée entière par défaut (fin exclusive, comme HA) ; `heure` : à heure
        donnée ; `rrule` : évènement répété. Rend l'uid."""
        uid = uid or f"uid-{next(self._n)}"
        if heure:
            start, end = {"dateTime": f"{debut}T10:00:00+01:00"}, {"dateTime": f"{fin_exclusive}T11:00:00+01:00"}
        else:
            start, end = {"date": debut}, {"date": fin_exclusive}
        ev = {"uid": uid, "summary": titre, "description": description, "start": start, "end": end}
        if rrule:
            ev["rrule"] = rrule
        if location:
            ev["location"] = location
        self.calendriers.setdefault(calendrier, {})[uid] = ev
        return uid

    # jetons ----------------------------------------------------------------
    def creer_jeton(self, utilisateur, nom, debut, fin, tableau, uid):
        self._verifier("creer_jeton", nom)
        if self.utilisateurs is not None and utilisateur not in self.utilisateurs:
            raise ErreurHA("HTTP 400 sur /api/services/ha_guest_mode/create_token", statut=400)
        if any(t["uid"] == uid for t in self.tokens):
            raise ErreurHA("HTTP 400 sur /api/services/ha_guest_mode/create_token", statut=400)

        def utc(t):
            return datetime.strptime(t, dates.FORMAT_JETON).replace(tzinfo=PARIS).astimezone(timezone.utc).isoformat()
        self.tokens.append({"id": next(self._n), "uid": uid, "name": nom, "user": utilisateur,
                            "start_date": utc(debut), "end_date": utc(fin), "dashboard": tableau})
        if self.reponses_perdues > 0:
            self.reponses_perdues -= 1
            raise ErreurHA("Home Assistant injoignable (TimeoutError)")

    def jeton_de_chambre(self, utilisateur, nom_chambre, arrivee, depart, exclus=()):
        self._verifier("jeton_de_chambre", utilisateur)
        if not self.admin:
            return None
        for t in self.tokens:
            if t["uid"] in exclus or t["user"] != utilisateur:
                continue
            if dates.jours_du_jeton(t["start_date"], t["end_date"]) == (arrivee, depart):
                return {"uid": t["uid"], "nom": t["name"]}
        return None

    def jeton_existe(self, uid):
        self._verifier("jeton_existe", uid)
        if not self.admin:
            return None
        return any(t["uid"] == uid for t in self.tokens)

    def supprimer_jeton(self, uid):
        self._verifier("supprimer_jeton", uid)
        if not self.admin:
            raise ErreurHA("websocket ha_guest_mode/delete_token : unauthorized Unauthorized", statut=400)
        avant = len(self.tokens)
        self.tokens = [t for t in self.tokens if t["uid"] != uid]
        return len(self.tokens) < avant

    def essai(self):
        return (not self.panne, "faux HA")

    # aides de test ---------------------------------------------------------
    def evenements_de(self, calendrier):
        return list(self.calendriers.get(calendrier, {}).values())
