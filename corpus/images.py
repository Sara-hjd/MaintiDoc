"""Génération des figures du corpus fictif (PIL) et de « photos » de test.

- `draw_panel`     : panneau de commande avec voyants (états configurables) et afficheur.
- `draw_schematic` : schéma de principe en blocs reliés par des flèches.
- `photo_effect`   : transforme un rendu propre en pseudo-photo (perspective,
                     flou, bruit, éclairage) pour tester l'analyse de photos.
"""
from __future__ import annotations

import random

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

COLORS = {"vert": (40, 200, 70), "orange": (255, 150, 0), "rouge": (230, 30, 30), "bleu": (40, 110, 230)}
OFF = (70, 70, 70)


def _font(size: int, bold: bool = False):
    for name in (["Arial Bold.ttf", "DejaVuSans-Bold.ttf"] if bold else ["Arial.ttf", "DejaVuSans.ttf"]):
        for base in ("/System/Library/Fonts/Supplemental/", "/usr/share/fonts/truetype/dejavu/", ""):
            try:
                return ImageFont.truetype(base + name, size)
            except OSError:
                continue
    return ImageFont.load_default(size=size)


def draw_panel(brand: str, model: str, leds: list[tuple[str, str]], display: str = "--.-",
               states: dict[str, str] | None = None, buttons: list[str] | None = None,
               lit_all: bool = True) -> Image.Image:
    """leds : [(libellé, couleur)] ; states : {libellé: "on"|"off"|"blink"}.

    `lit_all=True` (figure de manuel) dessine tous les voyants allumés dans leur couleur.
    """
    states = states or {}
    buttons = buttons or ["START", "STOP", "RESET"]
    w, h = 900, 560
    img = Image.new("RGB", (w, h), (205, 208, 212))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([20, 20, w - 20, h - 20], 24, fill=(52, 56, 62), outline=(25, 25, 25), width=4)
    d.text((50, 40), f"{brand}  {model}", font=_font(38, True), fill=(235, 235, 235))
    d.text((52, 88), "CONTROL PANEL", font=_font(20), fill=(170, 170, 170))

    # afficheur
    d.rectangle([520, 45, 850, 150], fill=(15, 35, 20), outline=(10, 10, 10), width=3)
    d.text((545, 62), display, font=_font(62, True), fill=(110, 255, 140))

    # voyants
    x0, gap = 80, 190
    for i, (label, color) in enumerate(leds):
        cx, cy = x0 + i * gap, 250
        st = states.get(label, "on" if lit_all else "off")
        fill = COLORS[color] if st in ("on", "blink") else OFF
        if st in ("on", "blink"):
            for r, a in ((62, 40), (52, 80)):  # halo
                halo = Image.new("RGBA", img.size, (0, 0, 0, 0))
                ImageDraw.Draw(halo).ellipse([cx - r, cy - r, cx + r, cy + r], fill=(*COLORS[color], a))
                img.paste(Image.alpha_composite(img.convert("RGBA"), halo).convert("RGB"))
            d = ImageDraw.Draw(img)
        d.ellipse([cx - 38, cy - 38, cx + 38, cy + 38], fill=fill, outline=(20, 20, 20), width=4)
        d.ellipse([cx - 22, cy - 26, cx - 6, cy - 10], fill=tuple(min(255, c + 90) for c in fill))
        d.text((cx - 45, cy + 52), label, font=_font(26, True), fill=(235, 235, 235))
        if st == "blink":
            d.text((cx - 40, cy + 86), "((( )))", font=_font(18), fill=COLORS[color])

    # boutons
    for i, b in enumerate(buttons):
        bx = 80 + i * 170
        col = (40, 150, 60) if b in ("START", "I") else (190, 40, 40) if b in ("STOP", "O") else (90, 90, 110)
        d.rounded_rectangle([bx, 410, bx + 140, 480], 12, fill=col, outline=(15, 15, 15), width=3)
        d.text((bx + 22, 428), b, font=_font(26, True), fill="white")
    # arrêt d'urgence
    d.ellipse([w - 170, 380, w - 50, 500], fill=(240, 200, 0), outline=(20, 20, 20), width=3)
    d.ellipse([w - 150, 400, w - 70, 480], fill=(200, 20, 20), outline=(20, 20, 20), width=3)
    return img


def draw_schematic(title: str, blocks: list[str], loop: list[str] | None = None,
                   loop_title: str = "") -> Image.Image:
    """Schéma de principe : une chaîne principale de blocs (+ une boucle secondaire)."""
    n = len(blocks)
    cols = min(n, 5)
    rows = (n + cols - 1) // cols
    bw, bh, gx, gy = 220, 80, 70, 70
    w = 60 + cols * (bw + gx)
    h = 140 + rows * (bh + gy) + (220 if loop else 0)
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    d.text((30, 20), title, font=_font(30, True), fill=(20, 20, 20))
    f = _font(19)

    def box(x, y, text, color):
        d.rounded_rectangle([x, y, x + bw, y + bh], 10, fill=color, outline=(30, 30, 30), width=3)
        words, lines, cur = text.split(), [], ""
        for wd in words:
            if len(cur) + len(wd) > 18:
                lines.append(cur)
                cur = wd
            else:
                cur = f"{cur} {wd}".strip()
        lines.append(cur)
        for k, ln in enumerate(lines[:3]):
            d.text((x + 12, y + 10 + k * 22), ln, font=f, fill=(10, 10, 10))

    def arrow(x1, y1, x2, y2):
        d.line([x1, y1, x2, y2], fill=(30, 30, 30), width=4)
        import math
        a = math.atan2(y2 - y1, x2 - x1)
        for s in (2.6, -2.6):
            d.line([x2, y2, x2 + 16 * math.cos(a + s), y2 + 16 * math.sin(a + s)], fill=(30, 30, 30), width=4)

    pos = []
    for i, b in enumerate(blocks):
        r, c = divmod(i, cols)
        if r % 2 == 1:
            c = cols - 1 - c  # serpentin
        x, y = 30 + c * (bw + gx), 90 + r * (bh + gy)
        pos.append((x, y))
        box(x, y, b, (214, 232, 250))
    for (x1, y1), (x2, y2) in zip(pos, pos[1:]):
        if y1 == y2:
            if x2 > x1:
                arrow(x1 + bw, y1 + bh // 2, x2, y2 + bh // 2)
            else:
                arrow(x1, y1 + bh // 2, x2 + bw, y2 + bh // 2)
        else:
            arrow(x1 + bw // 2, y1 + bh, x2 + bw // 2, y2)

    if loop:
        y = 90 + rows * (bh + gy) + 40
        d.text((30, y - 35), loop_title, font=_font(22, True), fill=(120, 60, 0))
        for i, b in enumerate(loop):
            x = 30 + i * (bw + gx)
            box(x, y, b, (255, 228, 196))
            if i:
                arrow(x - gx, y + bh // 2, x, y + bh // 2)
    return img


def draw_section(title: str, parts: list[str]) -> Image.Image:
    """Vue en coupe simplifiée avec repères numérotés et nomenclature."""
    w, h = 1000, 620
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    d.text((30, 20), title, font=_font(28, True), fill=(20, 20, 20))
    # arbre + corps stylisés
    d.rectangle([80, 290, 640, 320], fill=(150, 150, 160), outline="black", width=2)       # arbre
    d.ellipse([480, 160, 700, 450], fill=(190, 200, 215), outline="black", width=3)       # volute / corps
    d.rectangle([560, 230, 610, 380], fill=(120, 140, 170), outline="black", width=2)      # roue
    d.rectangle([200, 250, 260, 360], fill=(230, 210, 150), outline="black", width=2)      # roulement 1
    d.rectangle([360, 250, 420, 360], fill=(230, 210, 150), outline="black", width=2)      # roulement 2
    d.rectangle([440, 270, 470, 340], fill=(160, 200, 160), outline="black", width=2)      # garniture
    d.rectangle([60, 260, 110, 350], fill=(200, 160, 160), outline="black", width=2)       # accouplement
    anchors = [(85, 255), (230, 245), (390, 245), (455, 265), (585, 225), (690, 300), (300, 325)]
    for i, name in enumerate(parts):
        ax, ay = anchors[i % len(anchors)]
        lx, ly = 40 + (i % 4) * 240, 480 + (i // 4) * 50
        d.line([ax, ay, lx + 15, ly], fill=(80, 80, 80), width=2)
        d.ellipse([lx, ly, lx + 30, ly + 30], fill="white", outline="black", width=2)
        d.text((lx + 9, ly + 4), str(i + 1), font=_font(18, True), fill="black")
        d.text((lx + 38, ly + 5), name, font=_font(17), fill="black")
    return img


def photo_effect(img: Image.Image, seed: int = 0, strength: float = 1.0) -> Image.Image:
    """Simule une photo prise au smartphone : perspective, flou, bruit, éclairage."""
    rnd = random.Random(seed)
    w, h = img.size
    canvas = Image.new("RGB", (int(w * 1.25), int(h * 1.3)), (rnd.randint(90, 140),) * 3)
    canvas.paste(img, (int(w * 0.12), int(h * 0.15)))
    W, H = canvas.size
    s = 0.06 * strength
    coeffs = _perspective_coeffs(
        [(0, 0), (W, 0), (W, H), (0, H)],
        [(rnd.uniform(0, s) * W, rnd.uniform(0, s) * H), (W - rnd.uniform(0, s) * W, rnd.uniform(0, s) * H),
         (W - rnd.uniform(0, s) * W, H - rnd.uniform(0, s) * H), (rnd.uniform(0, s) * W, H - rnd.uniform(0, s) * H)],
    )
    out = canvas.transform((W, H), Image.PERSPECTIVE, coeffs, Image.BICUBIC)
    out = out.filter(ImageFilter.GaussianBlur(0.6 + 1.2 * strength * rnd.random()))
    out = ImageEnhance.Brightness(out).enhance(rnd.uniform(0.75, 1.1))
    out = ImageEnhance.Color(out).enhance(rnd.uniform(0.8, 1.1))
    noise = Image.effect_noise((W, H), 18 * strength).convert("RGB")
    out = Image.blend(out, noise, 0.06 * strength)
    return out.resize((int(W * 0.8), int(H * 0.8)))


def _perspective_coeffs(src, dst):
    import numpy as np

    m = []
    for (x, y), (u, v) in zip(src, dst):
        m.append([u, v, 1, 0, 0, 0, -x * u, -x * v])
        m.append([0, 0, 0, u, v, 1, -y * u, -y * v])
    a = np.array(m, dtype=float)
    b = np.array(src, dtype=float).reshape(8)
    return np.linalg.solve(a, b).tolist()
