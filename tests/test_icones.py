"""0.6.1 (audit du 12/12/2026) : les icônes PNG sont celles de Registre, pas celles du socle reprises au départ.

L'écran d'accueil de l'iPhone prend `icone-180.png` ; il montrait l'icône du socle alors que `icone.svg` était bien
celle de Registre. Empreintes des PNG du socle relevées le 12/12/2026."""
import hashlib
import struct
from pathlib import Path

PUBLIC = Path(__file__).resolve().parents[1] / "frontend" / "public"
SOCLE = {"ba68bcfb9c151a0670d13e6cc6a6efbc", "d9b1195238f035a70239fee5a09dfb90"}


def test_icones_png_propres_a_registre():
    for nom, cote in (("icone-180.png", 180), ("icone-512.png", 512)):
        octets = (PUBLIC / nom).read_bytes()
        assert hashlib.md5(octets).hexdigest() not in SOCLE, nom
        assert octets[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", octets[16:24]) == (cote, cote), nom
