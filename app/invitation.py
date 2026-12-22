"""Invitation et porte-carte d'un séjour (avenant du 09/12/2026, points 6 et 7 ; choix du propriétaire du 11/12/2026).

- Modèle d'invitation commun (Réglages), balises {prenoms} {maison} {chambre} {dates} {lien_acces} {wifi_ssid}
  {wifi_mdp} ; Registre connaît le wifi par la stack (REGISTRE_WIFI_SSID, REGISTRE_WIFI_MDP), jamais écrit ailleurs.
  Pour Home Assistant, le texte part avec les balises du wifi laissées telles quelles : HA les remplit au dernier
  moment (le mot de passe ne passe pas par un état de HA lisible par les comptes invités).
- Lien d'accès : <REGISTRE_LIEN_INVITE_BASE>/guest-mode/login?token=<uid du jeton actif du séjour>.
- Porte-carte : chevalet de chevet (A6 plié, deux faces de 148 × 105 mm) sur une feuille A4 imprimée d'un seul côté,
  face arrière tournée de 180° pour se lire droite une fois pliée, repères de coupe et pli. Face avant noire et or :
  maison, prénoms, chambre, dates, QR d'accès. Face arrière ivoire : QR du wifi, réseau, mot de passe, phrase de la
  chambre.
"""
from __future__ import annotations

import io
from datetime import date

from . import dates

BALISES = ("{prenoms}", "{maison}", "{chambre}", "{dates}", "{lien_acces}", "{wifi_ssid}", "{wifi_mdp}")
MODELE_DEFAUT = ("Bonjour {prenoms} 🗝️\nTa {chambre} t'attendra à {maison} — {dates}.\n\n"
                 "📶 Wifi sur place : {wifi_ssid} / {wifi_mdp}\n\n"
                 "🗝️ Une fois sur le wifi, ta chambre en un clic (garde ce lien sous le coude !) :\n{lien_acces}\n\n"
                 "À très vite — vos hôtes")
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre")


def prenoms(noms: list[str]) -> str:
    p = [n.split()[0] for n in noms if n.split()]
    return p[0] if len(p) == 1 else ", ".join(p[:-1]) + " et " + p[-1] if p else ""


def jour_long(d: date) -> str:
    return f"{JOURS[d.weekday()]} {d.day}{'er' if d.day == 1 else ''} {MOIS[d.month - 1]}"


def periode_longue(arrivee: date, depart: date) -> str:
    if arrivee == depart:
        return f"le {jour_long(arrivee)}"
    return f"du {jour_long(arrivee)} au {jour_long(depart)}"


def lien_acces(base: str, uid: str) -> str:
    return f"{base.rstrip('/')}/guest-mode/login?token={uid}" if base and uid else ""


def remplir(modele: str, valeurs: dict) -> str:
    texte = modele or MODELE_DEFAUT
    for b in BALISES:
        if b in valeurs:
            texte = texte.replace(b, valeurs[b])
    return texte


def manques(valeurs: dict, modele: str) -> list[str]:
    """Les balises du modèle qui restent vides (ce que l'écran signale avant de partager)."""
    return [b for b in BALISES if b in (modele or MODELE_DEFAUT) and not valeurs.get(b)]


# ------------------------------------------------------------------ porte-carte (PDF)

def _qr(c, texte: str, x: float, y: float, taille: float, encre, fond) -> None:
    """Dessine le QR de `texte` dans le carré (x, y, taille), en points."""
    import segno
    q = segno.make(texte, error="m", micro=False)
    lignes = list(q.matrix)
    n = len(lignes) + 8                                # zone calme de 4 modules de chaque côté
    m = taille / n
    c.setFillColor(fond)
    c.rect(x, y, taille, taille, stroke=0, fill=1)
    c.setFillColor(encre)
    for i, ligne in enumerate(lignes):
        for j, v in enumerate(ligne):
            if v:
                c.rect(x + (j + 4) * m, y + taille - (i + 5) * m, m + 0.02, m + 0.02, stroke=0, fill=1)


def _wifi_qr(ssid: str, mdp: str, securite: str) -> str:
    def esc(s: str) -> str:
        return "".join("\\" + ch if ch in "\\;,:\"" else ch for ch in s)
    if securite == "ouvert" or not mdp:
        return f"WIFI:T:nopass;S:{esc(ssid)};;"
    return f"WIFI:T:WPA;S:{esc(ssid)};P:{esc(mdp)};;"


def _ajuster(c, texte: str, police: str, taille: float, largeur: float, mini: float = 9) -> float:
    while taille > mini and c.stringWidth(texte, police, taille) > largeur:
        taille -= 0.5
    return taille


def _lignes(c, texte: str, police: str, taille: float, largeur: float) -> list[str]:
    mots, lignes, cour = [m for m in texte.split(" ") if m], [], ""     # l'espace insécable reste dans le mot
    for m in mots:
        essai = f"{cour} {m}".strip()
        if c.stringWidth(essai, police, taille) <= largeur:
            cour = essai
        else:
            if cour:
                lignes.append(cour)
            cour = m
    if cour:
        lignes.append(cour)
    return lignes


def porte_carte(*, maison: str, noms: list[str], chambre: str, arrivee: date, depart: date, lien: str,
                wifi_ssid: str, wifi_mdp: str, wifi_securite: str = "WPA", phrase: str = "") -> bytes:
    """Le PDF A4 du chevalet de chevet d'un séjour (une page, impression d'un seul côté)."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    NOIR, OR, IVOIRE, GRIS, BRUN = (HexColor(x) for x in ("#121110", "#C9A54A", "#F4EFE4", "#8A847A", "#4A443C"))
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"Porte-carte — {chambre}")
    pw, ph = A4
    fw, fh = 148 * mm, 105 * mm                           # une face
    x0, y0 = (pw - fw) / 2, (ph - 2 * fh) / 2             # bas de la face avant ; la face arrière au-dessus

    # --- face avant (en bas, à l'endroit) : noir et or
    c.setFillColor(NOIR)
    c.rect(x0, y0, fw, fh, stroke=0, fill=1)
    pad = 11 * mm
    q = 52 * mm
    qx, qy = x0 + fw - pad - q, y0 + (fh - q) / 2 + 3 * mm
    _qr(c, lien, qx, qy, q, NOIR, IVOIRE)
    c.setFillColor(GRIS)
    c.setFont("Helvetica", 8)
    c.drawCentredString(qx + q / 2, qy - 5 * mm, "Votre chambre")
    largeur = qx - x0 - pad - 8 * mm
    tx = x0 + pad
    c.setFillColor(OR)
    c.setFont("Times-Roman", 9)
    c.drawString(tx, y0 + fh - pad - 2 * mm, (maison or "").upper())
    titre = " & ".join(n.split()[0] for n in noms if n.split()) or "Bienvenue"
    t = _ajuster(c, titre, "Times-Bold", 26, largeur, 14)
    c.setFillColor(IVOIRE)
    c.setFont("Times-Bold", t)
    c.drawString(tx, y0 + fh - pad - 18 * mm, titre)
    c.setFillColor(OR)
    c.setFont("Helvetica", 10)
    c.drawString(tx, y0 + fh - pad - 26 * mm, chambre)
    c.setFillColor(IVOIRE)
    for i, l in enumerate(_lignes(c, periode_longue(arrivee, depart).capitalize(), "Helvetica", 10, largeur)[:2]):
        c.drawString(tx, y0 + fh - pad - 32 * mm - i * 5 * mm, l)
    c.setFillColor(HexColor("#CFC8BB"))
    c.setFont("Helvetica", 8.5)
    for i, l in enumerate(_lignes(c, "Scannez sur le wifi de la maison : lumières, réveil, photos, petit-déjeuner.",
                                  "Helvetica", 8.5, largeur)[:3]):
        c.drawString(tx, y0 + pad + 8 * mm - i * 4.2 * mm, l)

    # --- face arrière (en haut, tournée de 180° pour le pli) : ivoire
    c.saveState()
    c.translate(x0 + fw, y0 + 2 * fh)
    c.rotate(180)
    c.setFillColor(IVOIRE)
    c.rect(0, 0, fw, fh, stroke=0, fill=1)
    q2 = 44 * mm
    _qr(c, _wifi_qr(wifi_ssid, wifi_mdp, wifi_securite), pad, (fh - q2) / 2 + 3 * mm, q2, NOIR, IVOIRE)
    c.setFillColor(BRUN)
    c.setFont("Helvetica", 8)
    c.drawCentredString(pad + q2 / 2, (fh - q2) / 2 - 2 * mm, "Le wifi")
    tx2 = pad + q2 + 9 * mm
    l2 = fw - tx2 - pad
    c.setFillColor(HexColor("#7A6A3C"))
    c.setFont("Helvetica", 8)
    c.drawString(tx2, fh - pad - 4 * mm, "WIFI")
    c.setFillColor(NOIR)
    s = _ajuster(c, wifi_ssid, "Helvetica-Bold", 15, l2)
    c.setFont("Helvetica-Bold", s)
    c.drawString(tx2, fh - pad - 12 * mm, wifi_ssid)
    c.setFillColor(BRUN)
    s = _ajuster(c, wifi_mdp or "(réseau ouvert)", "Helvetica", 12, l2)
    c.setFont("Helvetica", s)
    c.drawString(tx2, fh - pad - 19 * mm, wifi_mdp or "(réseau ouvert)")
    if phrase:
        c.setFont("Times-Italic", 13)
        for i, l in enumerate(_lignes(c, f"«\u00a0{phrase}\u00a0»", "Times-Italic", 13, l2)[:4]):
            c.drawString(tx2, fh - pad - 33 * mm - i * 6 * mm, l)
    c.restoreState()

    # --- repères de coupe et pli
    c.setStrokeColor(HexColor("#9A948A"))
    c.setLineWidth(0.4)
    for x in (x0, x0 + fw):
        for y in (y0, y0 + 2 * fh):
            dy = -1 if y == y0 else 1
            c.line(x, y + dy * 3 * mm, x, y + dy * 9 * mm)
            dx = -1 if x == x0 else 1
            c.line(x + dx * 3 * mm, y, x + dx * 9 * mm, y)
    c.setDash(3, 3)
    c.line(x0 - 9 * mm, y0 + fh, x0 - 3 * mm, y0 + fh)
    c.line(x0 + fw + 3 * mm, y0 + fh, x0 + fw + 9 * mm, y0 + fh)
    c.setDash()
    c.setFillColor(HexColor("#9A948A"))
    c.setFont("Helvetica", 7)
    c.drawString(x0, y0 - 14 * mm, "Couper sur les traits, plier au milieu (pointillés), face noire devant.")
    c.showPage()
    c.save()
    return buf.getvalue()


def libelle_dates_court(arrivee: date, depart: date) -> str:
    return dates.libelle_periode(arrivee, depart)
