"""Faux Home Assistant des tests (et, plus tard, du Bac à sable).

Il imite ce que Registre attend du vrai HA (app/ha.py). À RECALER sur le rapport de la sonde du 09/12/2026 :
- uid de l'évènement gardé après une modification (supposé : oui) ;
- suppression d'un uid inconnu : erreur (supposé : oui) ;
- jeton relu dans l'attribut tokens par son token_name, dates en UTC, uid dans la clé « uid ».
"""
from __future__ import annotations

import itertools
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app import dates
from app.ha import ErreurHA

PARIS = ZoneInfo("Europe/Paris")


class FauxHA:
    def __init__(self, relie: bool = True):
        self._relie = relie
        self.calendriers: dict[str, dict[str, dict]] = {}
        self.tokens: list[dict] = []
        self.panne = False             # vrai : tout appel lève ErreurHA (HA arrêté)
        self.jetons_invisibles = 0     # nombre de relectures où un jeton tout juste créé n'apparaît pas encore
        self.appels: list[tuple] = []
        self._n = itertools.count(1)

    def relie(self) -> bool:
        return self._relie

    def _verifier(self, quoi, *args):
        self.appels.append((quoi, *args))
        if self.panne:
            raise ErreurHA("Home Assistant injoignable (faux)")

    # calendrier ------------------------------------------------------------
    def creer_evenement(self, calendrier, titre, description, arrivee: date, depart: date):
        self._verifier("creer_evenement", calendrier)
        uid = f"uid-{next(self._n)}"
        self.calendriers.setdefault(calendrier, {})[uid] = {
            "uid": uid, "summary": titre, "description": description,
            "start": {"date": arrivee.isoformat()}, "end": {"date": dates.fin_exclusive(depart).isoformat()}}

    def evenements(self, calendrier, debut: date, fin: date):
        self._verifier("evenements", calendrier)
        sortie = []
        for e in self.calendriers.get(calendrier, {}).values():
            a, f = date.fromisoformat(e["start"]["date"]), date.fromisoformat(e["end"]["date"])
            if a < fin and f > debut:
                sortie.append(dict(e))
        return sortie

    def modifier_evenement(self, calendrier, uid, titre, description, arrivee, depart):
        self._verifier("modifier_evenement", calendrier, uid)
        cal = self.calendriers.get(calendrier, {})
        if uid not in cal:
            raise ErreurHA("websocket calendar/event/update : not_found")
        cal[uid].update(summary=titre, description=description, start={"date": arrivee.isoformat()},
                        end={"date": dates.fin_exclusive(depart).isoformat()})

    def supprimer_evenement(self, calendrier, uid):
        self._verifier("supprimer_evenement", calendrier, uid)
        cal = self.calendriers.get(calendrier, {})
        if uid not in cal:
            raise ErreurHA("websocket calendar/event/delete : not_found")
        del cal[uid]

    # jetons ----------------------------------------------------------------
    def creer_jeton(self, utilisateur, nom, debut, fin, tableau):
        self._verifier("creer_jeton", nom)
        def utc(t):
            return datetime.strptime(t, dates.FORMAT_JETON).replace(tzinfo=PARIS).astimezone(timezone.utc).isoformat()
        self.tokens.append({"uid": f"tok-{next(self._n)}", "token_name": nom, "username": utilisateur,
                            "start_date": utc(debut), "end_date": utc(fin), "dashboard": tableau,
                            "_cache": self.jetons_invisibles})

    def jetons(self):
        self._verifier("jetons")
        visibles = []
        for t in self.tokens:
            if t["_cache"] > 0:
                t["_cache"] -= 1
                continue
            visibles.append({k: v for k, v in t.items() if k != "_cache"})
        return visibles

    def essai(self):
        return (not self.panne, "faux HA")

    # aides de test ---------------------------------------------------------
    def evenements_de(self, calendrier):
        return list(self.calendriers.get(calendrier, {}).values())
