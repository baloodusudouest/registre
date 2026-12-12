"""Lectures à la demande chez les autres appli (Souvenirs, Personnes, prochain journal) : un cache de 10 minutes en
mémoire, un bouton « Rafraîchir », et une source en panne qui n'éteint que son bloc (0.7.0, dossier § 4).

- `Cache.lire(cle, appel)` rend toujours un dict {valeur, erreur, lu_le, a_jour} : jamais d'exception ;
- une panne est gardée 30 s (pas de martèlement) ; la dernière valeur connue reste servie, marquée « pas à jour » ;
- `Miniatures` : octets des photos relayés par Registre (le navigateur ne voit jamais Sillage ni son jeton).
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

DUREE_S = 600
PANNE_S = 30
MINIATURES_OCTETS_MAX = 32 * 1024 * 1024
MINIATURE_OCTETS_MAX = 4 * 1024 * 1024


def _maintenant_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Cache:
    def __init__(self, duree_s: float = DUREE_S, horloge=time.monotonic):
        self.duree_s, self.horloge = duree_s, horloge
        self._verrou = threading.Lock()
        self._valeurs: dict = {}          # cle -> (t, valeur, lu_le)
        self._pannes: dict = {}           # cle -> (t, message)

    def lire(self, cle, appel, rafraichir: bool = False) -> dict:
        maintenant = self.horloge()
        with self._verrou:
            garde = self._valeurs.get(cle)
            panne = self._pannes.get(cle)
        if not rafraichir:
            if garde and maintenant - garde[0] < self.duree_s:
                return {"valeur": garde[1], "erreur": "", "lu_le": garde[2], "a_jour": True}
            if panne and maintenant - panne[0] < PANNE_S:
                return self._echec(garde, panne[1])
        try:
            valeur = appel()
        except Exception as exc:       # noqa: BLE001 — une source en panne n'éteint que son bloc
            message = str(exc) or exc.__class__.__name__
            with self._verrou:
                self._pannes[cle] = (maintenant, message)
            return self._echec(garde, message)
        lu_le = _maintenant_iso()
        with self._verrou:
            for k in [k for k, v in self._valeurs.items() if maintenant - v[0] >= self.duree_s]:
                del self._valeurs[k]                  # à chaque écriture : plus rien de plus vieux que la durée
            self._valeurs[cle] = (maintenant, valeur, lu_le)
            self._pannes.pop(cle, None)
        return {"valeur": valeur, "erreur": "", "lu_le": lu_le, "a_jour": True}

    @staticmethod
    def _echec(garde, message: str) -> dict:
        if garde:
            return {"valeur": garde[1], "erreur": message, "lu_le": garde[2], "a_jour": False}
        return {"valeur": None, "erreur": message, "lu_le": None, "a_jour": False}

    def deja_lu(self, cle):
        """Dernière valeur gardée (même périmée), sans rien appeler ; None si jamais lue."""
        with self._verrou:
            g = self._valeurs.get(cle)
        return g[1] if g else None

    def oublier(self, debut_cle) -> None:
        """Oublie tout ce dont la clé (tuple) commence par `debut_cle` (après une écriture chez la source)."""
        n = len(debut_cle)
        with self._verrou:
            for d in (self._valeurs, self._pannes):
                for k in [k for k in d if isinstance(k, tuple) and k[:n] == debut_cle]:
                    del d[k]


class Miniatures:
    """Cache des octets de miniatures : mémoire, 10 min, 32 Mo au plus (les plus anciennes sortent d'abord)."""

    def __init__(self, duree_s: float = DUREE_S, horloge=time.monotonic):
        self.duree_s, self.horloge = duree_s, horloge
        self._verrou = threading.Lock()
        self._d: dict[str, tuple[float, bytes, str]] = {}

    def lire(self, asset_id: str, charger) -> tuple[bytes, str]:
        """`charger()` rend (octets, content-type) ; lève si la source ne répond pas."""
        maintenant = self.horloge()
        with self._verrou:
            g = self._d.get(asset_id)
            if g and maintenant - g[0] < self.duree_s:
                return g[1], g[2]
        octets, type_ = charger()
        if len(octets) <= MINIATURE_OCTETS_MAX:
            with self._verrou:
                self._d[asset_id] = (maintenant, octets, type_)
                while sum(len(v[1]) for v in self._d.values()) > MINIATURES_OCTETS_MAX:
                    plus_ancien = min(self._d, key=lambda k: self._d[k][0])
                    del self._d[plus_ancien]
        return octets, type_
