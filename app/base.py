"""Base SQLite de Registre (`/data/registre.db`).

Un seul processus (uvicorn sans --workers) : une connexion partagée, protégée par un verrou.
Les migrations sont numérotées ; une base plus récente que le code refuse de démarrer.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

MIGRATIONS = [
    # 1 — 0.1.0
    """
    CREATE TABLE sejours (
        id TEXT PRIMARY KEY,
        chambre TEXT NOT NULL,
        lit INTEGER NOT NULL,
        arrivee TEXT NOT NULL,
        depart TEXT NOT NULL,
        etat TEXT NOT NULL CHECK (etat IN ('reserve', 'en_cours', 'termine', 'annule')),
        version INTEGER NOT NULL DEFAULT 1,
        arrivee_detectee TEXT,
        album TEXT NOT NULL DEFAULT '',
        cree_par TEXT NOT NULL,
        cree_le TEXT NOT NULL,
        maj_le TEXT NOT NULL
    );
    CREATE INDEX sejours_chambre ON sejours (chambre, lit, arrivee);
    CREATE TABLE invites (
        id INTEGER PRIMARY KEY,
        sejour_id TEXT NOT NULL REFERENCES sejours (id),
        rang INTEGER NOT NULL,
        personne_id TEXT NOT NULL DEFAULT '',
        nom TEXT NOT NULL
    );
    CREATE INDEX invites_sejour ON invites (sejour_id);
    CREATE INDEX invites_personne ON invites (personne_id);
    CREATE TABLE jetons (
        id INTEGER PRIMARY KEY,
        sejour_id TEXT NOT NULL REFERENCES sejours (id),
        uid TEXT NOT NULL DEFAULT '',
        nom_jeton TEXT NOT NULL,
        debut TEXT NOT NULL,
        fin TEXT NOT NULL,
        etat TEXT NOT NULL CHECK (etat IN ('demande', 'actif', 'a_supprimer', 'supprime')),
        cree_le TEXT NOT NULL,
        maj_le TEXT NOT NULL
    );
    CREATE INDEX jetons_sejour ON jetons (sejour_id);
    CREATE TABLE historique (
        id INTEGER PRIMARY KEY,
        sejour_id TEXT NOT NULL,
        quand TEXT NOT NULL,
        quoi TEXT NOT NULL,
        avant TEXT NOT NULL DEFAULT '{}',
        apres TEXT NOT NULL DEFAULT '{}',
        auteur TEXT NOT NULL
    );
    CREATE INDEX historique_sejour ON historique (sejour_id, id);
    CREATE TABLE envois (
        abonne TEXT NOT NULL,
        sejour_id TEXT NOT NULL,
        version INTEGER NOT NULL,
        version_recue INTEGER NOT NULL DEFAULT 0,
        tentatives INTEGER NOT NULL DEFAULT 0,
        derniere_erreur TEXT NOT NULL DEFAULT '',
        en_attente_depuis REAL,
        prochain_essai REAL NOT NULL DEFAULT 0,
        maj_le TEXT NOT NULL,
        PRIMARY KEY (abonne, sejour_id)
    );
    CREATE TABLE journal_ecritures (
        id INTEGER PRIMARY KEY,
        quand TEXT NOT NULL,
        service TEXT NOT NULL,
        quoi TEXT NOT NULL,
        sejour_id TEXT NOT NULL DEFAULT '',
        detail TEXT NOT NULL DEFAULT '',
        ok INTEGER NOT NULL
    );
    """,
    # 2 — 0.4.0 : page d'invitation de Sillage de chaque chambre (chemin rendu par Sillage dans son accusé)
    """
    CREATE TABLE pages_sillage (
        chambre TEXT PRIMARY KEY,
        chemin TEXT NOT NULL DEFAULT '',
        maj_le TEXT NOT NULL
    );
    """,
    # 3 — 0.7.0 : séjours repris des calendriers de HA (repris, clé unique de l'évènement d'origine), séjours « test »,
    # évènements douteux gardés pour « Évènements à vérifier »
    """
    ALTER TABLE sejours ADD COLUMN repris INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE sejours ADD COLUMN test INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE sejours ADD COLUMN ha_calendrier TEXT;
    ALTER TABLE sejours ADD COLUMN ha_uid TEXT;
    ALTER TABLE sejours ADD COLUMN ha_debut TEXT;          -- '' pour un évènement non répété ; début d'une occurrence sinon
    ALTER TABLE invites ADD COLUMN libre INTEGER NOT NULL DEFAULT 0;   -- « Garder en nom libre » (reprise)
    CREATE UNIQUE INDEX sejours_ha ON sejours (ha_calendrier, ha_uid, ha_debut) WHERE ha_uid IS NOT NULL;
    CREATE INDEX sejours_arrivee ON sejours (arrivee);
    CREATE TABLE evenements_a_verifier (
        id INTEGER PRIMARY KEY,
        ha_calendrier TEXT NOT NULL,
        ha_uid TEXT NOT NULL,
        ha_debut TEXT NOT NULL,
        chambre TEXT NOT NULL,
        titre TEXT NOT NULL DEFAULT '',
        debut TEXT NOT NULL DEFAULT '',
        fin TEXT NOT NULL DEFAULT '',
        raison TEXT NOT NULL,
        etat TEXT NOT NULL DEFAULT 'a_verifier' CHECK (etat IN ('a_verifier', 'ecarte')),
        vu_le TEXT NOT NULL,
        UNIQUE (ha_calendrier, ha_uid, ha_debut)
    );
    CREATE TABLE jetons_a_rattacher (
        sejour_id TEXT PRIMARY KEY REFERENCES sejours (id),
        etat TEXT NOT NULL DEFAULT 'a_rattacher' CHECK (etat IN ('a_rattacher', 'fait')),
        maj_le TEXT NOT NULL
    );
    """,
    # 4 — 0.7.1 : évènement de HA (série répétée, évènement horaire) que Registre ne touche pas
    """
    CREATE TABLE evenements_ha_a_corriger (
        sejour_id TEXT PRIMARY KEY REFERENCES sejours (id),
        raison TEXT NOT NULL,
        etat TEXT NOT NULL DEFAULT 'a_corriger' CHECK (etat IN ('a_corriger', 'fait')),
        maj_le TEXT NOT NULL
    );
    """,
    # 5 — 0.17.0 : la chambre ouverte par chaque jeton (un séjour peut changer de chambre ; jusqu'ici, jamais)
    """
    ALTER TABLE jetons ADD COLUMN chambre TEXT NOT NULL DEFAULT '';
    UPDATE jetons SET chambre = COALESCE((SELECT chambre FROM sejours WHERE sejours.id = jetons.sejour_id), '');
    """,
]


def nouvel_id(horloge=time.time, hasard=os.urandom) -> str:
    """ULID : 48 bits d'horodatage (ms) + 80 bits de hasard, 26 caractères Crockford, triables par date."""
    n = (int(horloge() * 1000) & ((1 << 48) - 1)) << 80 | int.from_bytes(hasard(10), "big")
    return "".join(CROCKFORD[(n >> (5 * i)) & 31] for i in range(25, -1, -1))


def id_court(sejour_id: str) -> str:
    """Les 6 derniers caractères (partie aléatoire) : assez pour distinguer, assez court pour un nom de jeton."""
    return sejour_id[-6:]


class Base:
    def __init__(self, chemin: str | Path):
        self.chemin = Path(chemin)
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        self._verrou = threading.RLock()
        self.ecritures = None       # 0.13.0 : posé par main.assembler (écritures chez les services, au Journal commun)
        self._cx = sqlite3.connect(self.chemin, check_same_thread=False, isolation_level=None)
        self._cx.row_factory = sqlite3.Row
        self._cx.execute("PRAGMA journal_mode=WAL")
        self._cx.execute("PRAGMA foreign_keys=ON")
        self._migrer()

    def _migrer(self) -> None:
        with self._verrou:
            v = self._cx.execute("PRAGMA user_version").fetchone()[0]
            if v > len(MIGRATIONS):
                raise SystemExit(f"registre.db est en version {v}, plus récente que ce code ({len(MIGRATIONS)}) : "
                                 "remettre l'image plus récente ou restaurer une copie.")
            for i in range(v, len(MIGRATIONS)):
                self._cx.executescript("BEGIN;" + MIGRATIONS[i] + f"PRAGMA user_version={i + 1};COMMIT;")

    @contextmanager
    def transaction(self):
        """Tout ou rien ; réentrant (une transaction dans une transaction ne fait qu'une)."""
        with self._verrou:
            if self._cx.in_transaction:
                yield self._cx
                return
            self._cx.execute("BEGIN IMMEDIATE")
            try:
                yield self._cx
            except BaseException:
                self._cx.execute("ROLLBACK")
                raise
            self._cx.execute("COMMIT")

    def lignes(self, sql: str, params=()) -> list[dict]:
        with self._verrou:
            return [dict(r) for r in self._cx.execute(sql, params).fetchall()]

    def ligne(self, sql: str, params=()) -> dict | None:
        with self._verrou:
            r = self._cx.execute(sql, params).fetchone()
            return dict(r) if r else None

    def executer(self, sql: str, params=()) -> int:
        with self._verrou:
            return self._cx.execute(sql, params).rowcount

    def fermer(self) -> None:
        with self._verrou:
            self._cx.close()


def en_json(v) -> str:
    return json.dumps(v, ensure_ascii=False, sort_keys=True, default=str)
