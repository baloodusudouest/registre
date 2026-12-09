"""Les abonnés de Registre : ceux qui reçoivent chaque changement de séjour (voir annonces.py).

- calendrier : le calendrier local de la chambre dans HA, simple recopie de Registre (marqueur registre:<id>) ;
- jetons : le jeton d'invité du séjour (créé par HA à la demande de Registre) ;
- gazette, sillage, carnet : PUT <adresse>/registre/sejours/<id>, jeton commun, réponse {"version_recue": n}.

Chaque abonné est idempotent : livrer deux fois la même version ne change rien de plus.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from . import dates
from .base import Base, id_court
from .chambres import Chambres
from .ha import evenement_du_marqueur, jour_evenement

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


def _journal(base: Base, service: str, quoi: str, sejour_id: str, detail: str = "", ok: bool = True) -> None:
    base.executer("INSERT INTO journal_ecritures (quand, service, quoi, sejour_id, detail, ok) VALUES (?, ?, ?, ?, ?, ?)",
                  (datetime.now(timezone.utc).isoformat(timespec="seconds"), service, quoi, sejour_id, detail[:300],
                   int(ok)))


class AbonneCalendrier:
    nom = "calendrier"
    libelle = "Calendriers de Home Assistant"

    def __init__(self, ha, chambres: Chambres, base: Base):
        self.ha, self.chambres, self.base = ha, chambres, base

    def relie(self) -> bool:
        return self.ha.relie()

    def livrer(self, annonce: dict) -> int:
        ch = self.chambres.get(annonce["chambre"])
        if not ch or not ch.calendrier:
            return annonce["version"]          # chambre sans calendrier : rien à recopier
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
    """Un jeton par séjour, couvrant exactement arrivée → départ.

    - séjour réservé ou en cours : s'il n'y a pas de jeton actif sur exactement ces dates, on en crée un
      (après avoir vérifié dans HA qu'il n'existe pas déjà : un essai précédent a pu le créer sans relire son uid),
      puis les autres jetons actifs du séjour passent « à supprimer » (l'invité garde son accès jusque-là) ;
    - séjour annulé, ou terminé avant la fin de son jeton : jetons actifs « à supprimer ».
    La suppression se fait à la main dans l'onglet Guest de HA (aucun service de suppression).
    """
    nom = "jetons"
    libelle = "Jetons d'invité (Home Assistant)"
    ESSAIS_RELECTURE = 3

    def __init__(self, ha, chambres: Chambres, base: Base, dormir=None, horloge=None):
        import time
        self.ha, self.chambres, self.base = ha, chambres, base
        self.dormir = dormir or time.sleep
        self.horloge = horloge

    def relie(self) -> bool:
        return self.ha.relie()

    @staticmethod
    def nom_jeton(chambre_nom: str, annonce: dict) -> str:
        a, d = dates.jour(annonce["arrivee"]), dates.jour(annonce["depart"])
        return f"{chambre_nom} {dates.libelle_periode(a, d)} {id_court(annonce['id'])}"

    def _a_supprimer(self, sejour_id: str, sauf_id: int | None = None) -> None:
        maintenant = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.base.executer("UPDATE jetons SET etat = 'a_supprimer', maj_le = ? WHERE sejour_id = ? "
                           "AND etat IN ('actif', 'demande') AND id != ?", (maintenant, sejour_id, sauf_id or -1))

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
            return annonce["version"]
        ch = self.chambres.get(annonce["chambre"])
        if not ch or not ch.tableau:
            return annonce["version"]          # chambre sans tableau d'invité : pas de jeton
        bon = self.base.ligne("SELECT * FROM jetons WHERE sejour_id = ? AND etat = 'actif' AND debut = ? AND fin = ? "
                              "AND uid != ''", (sid, annonce["arrivee"], annonce["depart"]))
        if bon:
            self._a_supprimer(sid, bon["id"])
            return annonce["version"]
        nom = self.nom_jeton(ch.nom, annonce)
        maintenant = datetime.now(timezone.utc).isoformat(timespec="seconds")
        demande = self.base.ligne("SELECT * FROM jetons WHERE sejour_id = ? AND nom_jeton = ? AND etat = 'demande'",
                                  (sid, nom))
        trouve = self._chercher(nom)
        if trouve is None and demande is None:
            # la demande est notée AVANT l'appel : si HA tarde à montrer le jeton, on ne le recrée jamais
            with self.base.transaction() as cx:
                cur = cx.execute("INSERT INTO jetons (sejour_id, uid, nom_jeton, debut, fin, etat, cree_le, maj_le) "
                                 "VALUES (?, '', ?, ?, ?, 'demande', ?, ?)",
                                 (sid, nom, annonce["arrivee"], annonce["depart"], maintenant, maintenant))
                demande = {"id": cur.lastrowid}
            debut, fin = dates.periode_jeton(dates.jour(annonce["arrivee"]), dates.jour(annonce["depart"]))
            try:
                self.ha.creer_jeton(ch.utilisateur_jeton or f"Invités {ch.nom}", nom, debut, fin, ch.tableau)
            except Exception:
                # refus net de HA (rien n'a été créé) : la demande est retirée, on réessaiera
                self.base.executer("DELETE FROM jetons WHERE id = ?", (demande["id"],))
                raise
            _journal(self.base, "jetons", "jeton demandé", sid, nom)
            for _ in range(self.ESSAIS_RELECTURE):
                self.dormir(5)
                trouve = self._chercher(nom)
                if trouve is not None:
                    break
        if trouve is None:
            raise RuntimeError(f"jeton « {nom} » demandé mais pas encore visible dans l'attribut tokens")
        uid = str(trouve.get("uid") or trouve.get("token") or trouve.get("id") or "")
        if not uid:
            raise RuntimeError(f"jeton « {nom} » sans uid lisible dans l'attribut tokens")
        with self.base.transaction() as cx:
            if demande:
                cx.execute("UPDATE jetons SET uid = ?, etat = 'actif', maj_le = ? WHERE id = ?",
                           (uid, maintenant, demande["id"]))
                garde = demande["id"]
            else:
                cur = cx.execute("INSERT INTO jetons (sejour_id, uid, nom_jeton, debut, fin, etat, cree_le, maj_le) "
                                 "VALUES (?, ?, ?, ?, ?, 'actif', ?, ?)",
                                 (sid, uid, nom, annonce["arrivee"], annonce["depart"], maintenant, maintenant))
                garde = cur.lastrowid
            self._a_supprimer(sid, garde)
        return annonce["version"]

    def _chercher(self, nom: str) -> dict | None:
        return next((t for t in self.ha.jetons() if isinstance(t, dict) and t.get("token_name") == nom), None)


class AbonneAppli:
    """Gazette, Sillage, carnet : PUT <adresse>/registre/sejours/<id> avec le jeton commun."""

    def __init__(self, nom: str, libelle: str, adresse, jeton, ouvrir=None):
        self.nom, self.libelle = nom, libelle
        self._adresse, self._jeton = adresse, jeton          # fonctions : relues à chaque envoi
        self._ouvrir = ouvrir or urllib.request.urlopen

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
        return recue

    def essai(self) -> tuple[bool, str]:
        from . import maison
        return maison.essai_http(self.adresse())
