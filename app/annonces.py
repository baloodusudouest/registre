"""Annonces garanties (dossier § 3.2).

Une ligne par (abonné, séjour) dans `envois`, mise à jour à chaque changement : on livre toujours la DERNIÈRE
version complète du séjour, avec son numéro. L'abonné répond par la version reçue (accusé) ; il ignore une
version inférieure ou égale à celle qu'il a déjà, et ne rouvre jamais un séjour annule ou termine.

- premier essai dès le prochain tour (quelques secondes), puis toutes les 10 min jusqu'à l'accusé ;
- sans accusé après une heure : « Annonces non reçues » (À traiter), avec « Renvoyer » ;
- abonné pas relié (adresse ou jeton vide) ou lecture seule : rien ne part, rien n'est perdu, rien n'alerte ;
- une annonce reçue deux fois n'a aucun effet de plus (c'est l'abonné qui compare les versions).

Un abonné est un objet avec : `nom`, `libelle`, `relie()` (bool) et `livrer(annonce: dict) -> int`
(version accusée ; lève une exception si rien n'est accusé).
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from .base import Base

REESSAI_S = 600            # 10 min entre deux essais ratés
ALERTE_S = 3600            # une heure sans accusé : À traiter
journal = logging.getLogger("registre.annonces")


class PasRelie(Exception):
    """L'abonné n'est pas relié (variable vide) : l'annonce attend sans compter d'essai."""


class LectureSeuleActive(Exception):
    """Mode lecture seule : l'annonce attend sans compter d'essai."""


def _maintenant_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _court(texte: str, n: int = 200) -> str:
    t = " ".join(str(texte).split())
    return t if len(t) <= n else t[: n - 1] + "…"


class Annonces:
    def __init__(self, base: Base, abonnes=(), horloge=time.time, lecture_seule=lambda: False):
        self.base = base
        self.abonnes = {a.nom: a for a in abonnes}
        self.horloge = horloge
        self.lecture_seule = lecture_seule
        self.registre = None          # posé par main : fournit annonce(sejour_id)
        self.reveil = None            # asyncio.Event posé par la boucle : réveillée à chaque signalement

    def signaler(self, sejour_id: str, version: int) -> None:
        """Appelé dans la transaction du changement : chaque abonné devra recevoir au moins cette version."""
        maintenant = self.horloge()
        for nom in self.abonnes:
            self.base.executer(
                "INSERT INTO envois (abonne, sejour_id, version, en_attente_depuis, prochain_essai, maj_le) "
                "VALUES (?, ?, ?, ?, 0, ?) ON CONFLICT (abonne, sejour_id) DO UPDATE SET "
                "version = MAX(version, excluded.version), "
                "en_attente_depuis = COALESCE(envois.en_attente_depuis, excluded.en_attente_depuis), "
                "prochain_essai = 0, maj_le = excluded.maj_le",
                (nom, sejour_id, version, maintenant, _maintenant_iso()))
        if self.reveil is not None:
            try:
                self.reveil.set()
            except RuntimeError:
                pass

    def a_livrer(self, tout: bool = False) -> list[dict]:
        cond = "" if tout else "AND prochain_essai <= ?"
        params = () if tout else (self.horloge(),)
        return self.base.lignes(f"SELECT * FROM envois WHERE version_recue < version {cond} "
                                "ORDER BY en_attente_depuis", params)

    def livrer_une(self, ligne: dict) -> bool:
        """Un essai pour (abonné, séjour). Vrai si l'abonné a accusé la version voulue."""
        abonne = self.abonnes.get(ligne["abonne"])
        if abonne is None:
            return False
        annonce = self.registre.annonce(ligne["sejour_id"])
        try:
            if self.lecture_seule():
                raise LectureSeuleActive("mode lecture seule")
            if not abonne.relie():
                raise PasRelie("pas relié")
            recue = int(abonne.livrer(annonce))
        except (PasRelie, LectureSeuleActive) as exc:
            self.base.executer("UPDATE envois SET derniere_erreur = ?, prochain_essai = ?, maj_le = ? "
                               "WHERE abonne = ? AND sejour_id = ?",
                               (str(exc), self.horloge() + REESSAI_S, _maintenant_iso(), ligne["abonne"],
                                ligne["sejour_id"]))
            return False
        except Exception as exc:       # noqa: BLE001 — une annonce ratée ne casse jamais la boucle
            message = _court(f"{exc.__class__.__name__}: {exc}")
            journal.warning("annonce à %s pour %s ratée : %s", ligne["abonne"], ligne["sejour_id"][-6:], message)
            self.base.executer("UPDATE envois SET tentatives = tentatives + 1, derniere_erreur = ?, "
                               "prochain_essai = ?, maj_le = ? WHERE abonne = ? AND sejour_id = ?",
                               (message, self.horloge() + REESSAI_S, _maintenant_iso(), ligne["abonne"],
                                ligne["sejour_id"]))
            return False
        version_voulue = annonce["version"]
        if recue >= version_voulue:
            # accusé : on note la version réellement livrée (une plus récente a pu arriver entre-temps)
            self.base.executer("UPDATE envois SET version_recue = MAX(version_recue, ?), tentatives = 0, "
                               "derniere_erreur = '', en_attente_depuis = CASE WHEN ? >= version THEN NULL "
                               "ELSE en_attente_depuis END, maj_le = ? WHERE abonne = ? AND sejour_id = ?",
                               (version_voulue, version_voulue, _maintenant_iso(), ligne["abonne"],
                                ligne["sejour_id"]))
            return True
        self.base.executer("UPDATE envois SET tentatives = tentatives + 1, derniere_erreur = ?, prochain_essai = ?, "
                           "maj_le = ? WHERE abonne = ? AND sejour_id = ?",
                           (f"accusé de la version {recue}, {version_voulue} attendue", self.horloge() + REESSAI_S,
                            _maintenant_iso(), ligne["abonne"], ligne["sejour_id"]))
        return False

    def tour(self, tout: bool = False) -> dict:
        """Un passage sur tout ce qui attend. `tout` : ignorer l'heure du prochain essai (bouton, tests)."""
        livrees = ratees = 0
        for ligne in self.a_livrer(tout):
            if self.livrer_une(ligne):
                livrees += 1
            else:
                ratees += 1
        return {"livrees": livrees, "ratees": ratees}

    def renvoyer(self, abonne: str, sejour_id: str) -> bool:
        ligne = self.base.ligne("SELECT * FROM envois WHERE abonne = ? AND sejour_id = ?", (abonne, sejour_id))
        if not ligne:
            return False
        return self.livrer_une(ligne)

    def non_recues(self) -> list[dict]:
        """Abonnés reliés qui n'ont pas accusé depuis plus d'une heure (tuile « Annonces non reçues »)."""
        limite = self.horloge() - ALERTE_S
        sortie = []
        for l in self.base.lignes("SELECT * FROM envois WHERE version_recue < version AND en_attente_depuis <= ? "
                                  "ORDER BY en_attente_depuis", (limite,)):
            a = self.abonnes.get(l["abonne"])
            if a is None or not a.relie() or l["derniere_erreur"] in ("pas relié", "mode lecture seule"):
                continue
            sortie.append({"abonne": l["abonne"], "libelle": a.libelle, "sejour_id": l["sejour_id"],
                           "version": l["version"], "version_recue": l["version_recue"],
                           "tentatives": l["tentatives"], "derniere_erreur": l["derniere_erreur"],
                           "depuis": datetime.fromtimestamp(l["en_attente_depuis"], timezone.utc)
                           .isoformat(timespec="seconds")})
        return sortie

    def etat_sejour(self, sejour_id: str) -> list[dict]:
        sortie = []
        for nom, a in self.abonnes.items():
            l = self.base.ligne("SELECT * FROM envois WHERE abonne = ? AND sejour_id = ?", (nom, sejour_id))
            sortie.append({"abonne": nom, "libelle": a.libelle, "relie": a.relie(),
                           "version": l["version"] if l else None,
                           "version_recue": l["version_recue"] if l else None,
                           "a_jour": bool(l) and l["version_recue"] >= l["version"],
                           "derniere_erreur": l["derniere_erreur"] if l else ""})
        return sortie
