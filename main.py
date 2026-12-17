from PIL import Image, ImageDraw
import os
import math
from phonemizer import phonemize
import json

# Coordonnées de l'hexagone extérieur
ca = (100, 0)      # haut
cb = (186, 50)     # haut droite
cc = (186, 149)    # bas droite
cd = (100, 200)    # bas
ce = (13, 150)     # bas gauche
cf = (13, 50)      # haut gauche

# Coordonnées points internes
cg = (100, 50)     # haut
ch = (100, 150)    # bas
cj = (50, 100)     # gauche
ci = (150, 100)    # droite

# Centre de l'hexagone (centre du cercle tracé quand la voyelle précède la consonne)
CENTRE = (100, 100)

# Symbole de l'espace : tous les côtés sont tracés
espace = ((ca, cb), (cb, cc), (cc, cd), (cd, ce), (ce, cf), (cf, ca))

coords = {
    "ca": ca, "cb": cb, "cc": cc, "cd": cd, "ce": ce,
    "cf": cf, "cg": cg, "ch": ch, "ci": ci, "cj": cj,
}

# ---------------- Paramètres ----------------
RAYON = 100              # rayon d'un petit hexagone (centre -> sommet)
LARGEUR = 173            # largeur d'un petit hexagone (13 -> 186)
ESPACEMENT = 1.05        # >1 : écarte légèrement les petits hexagones
EPAISSEUR = 7            # épaisseur des traits des phonèmes
RAYON_CERCLE = 50        # rayon du cercle autour des points centraux (> 50, < 86 pour rester dans l'hexagone)
MARGE_MOT = 25           # espace entre les hexagones et le cercle du mot
ECART_MOTS = 40          # distance minimale entre deux cercles de mots
MARGE_PHRASE = 40        # espace entre les cercles de mots et le cercle de la phrase
MARGE_IMAGE = 50         # marge autour
SS = 3                   # suréchantillonnage pour lisser le rendu
COULEUR = "#8B5A2B"

# Chargement du JSON
fichier_json = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phoneme.json")
with open(fichier_json, "r", encoding="utf-8") as f:
    liste = json.load(f)

dico = {}
for occurence in liste:
    points = [coords[val] for val in occurence["Coord"]]
    segments = list(zip(points[::2], points[1::2]))
    dico[occurence["Phoneme"]] = [segments, occurence["Type"]]

# Phonémisation
phrase = input()
resultat = phonemize(phrase, language="fr-fr", backend="espeak").strip()
print(resultat)

# ---------------- Assemblage ----------------
# mots = liste de mots ; un mot = liste d'hexagones {"segments": [...], "cercle": bool}
# "cercle" vaut True quand la voyelle se prononce avant la consonne (V puis C dans le même hexagone)
mots = [[]]
cvControle = ""  # type du phonème qui a ouvert l'hexagone en cours ("" = aucun ou déjà complet)

def completer_voyelle_seule():
    # Une voyelle restée seule est tracée dans un hexagone complet
    if cvControle == "V" and mots[-1]:
        mots[-1][-1]["segments"] = list(espace) + mots[-1][-1]["segments"]

# Découpage en phonèmes : les voyelles nasales sont écrites avec 2 caractères
# (voyelle + tilde combinant U+0303), donc on cherche d'abord la clé la plus longue.
CLES = sorted(dico, key=len, reverse=True)

def phonemes_de(texte):
    i = 0
    while i < len(texte):
        for cle in CLES:
            if texte.startswith(cle, i):
                yield cle
                i += len(cle)
                break
        else:
            yield texte[i]   # espace ou symbole inconnu (accent, allongement...)
            i += 1

for phoneme in phonemes_de(resultat):
    if phoneme == " ":
        completer_voyelle_seule()
        if mots[-1]:
            mots.append([])          # l'espace sépare les mots
        cvControle = ""
    elif phoneme in dico:
        segments, type_ = dico[phoneme]

        if cvControle != "" and cvControle != type_:
            # Voyelle + consonne (ou consonne + voyelle) : même hexagone, on le ferme
            hexa = mots[-1][-1]
            hexa["segments"].extend(segments)
            if cvControle == "V":
                hexa["cercle"] = True    # la voyelle précède la consonne
            cvControle = ""
        else:
            completer_voyelle_seule()
            mots[-1].append({"segments": list(segments), "cercle": False})
            cvControle = type_

completer_voyelle_seule()  # dernier phonème de la phrase
mots = [m for m in mots if m]
if not mots:
    raise SystemExit("Aucun phonème reconnu.")

# ---------------- Disposition en nid d'abeille ----------------
# Directions axiales dans le sens horaire (écran, y vers le bas), en partant de l'est
EST, SUD_EST, SUD_OUEST, OUEST, NORD_OUEST, NORD_EST = (1, 0), (0, 1), (-1, 1), (-1, 0), (0, -1), (1, -1)
PAS_ANNEAU = [SUD_OUEST, OUEST, NORD_OUEST, NORD_EST, EST, SUD_EST]

def anneau(k):
    """Cellules (q, r) de l'anneau k, en partant de la cellule la plus à droite, sens horaire."""
    if k == 0:
        return [(0, 0)]
    q, r = k, 0
    cells = []
    for dq, dr in PAS_ANNEAU:
        for _ in range(k):
            cells.append((q, r))
            q, r = q + dq, r + dr
    return cells

def centre_cellule(q, r):
    # petits hexagones "pointe en haut"
    x = LARGEUR * ESPACEMENT * (q + r / 2)
    y = 1.5 * RAYON * ESPACEMENT * r
    return x, y

def disposition(n):
    """Positions relatives au centre du groupe. Ordre de lecture : anneau extérieur
    d'abord, en commençant à droite, sens horaire, puis anneaux intérieurs."""
    k = 0
    while 3 * k * (k + 1) + 1 < n:
        k += 1
    ordre = []
    for ring in range(k, -1, -1):
        ordre.extend(anneau(ring))
    return [centre_cellule(q, r) for q, r in ordre[:n]]

# ---------------- Cercles des mots ----------------
def preparer_mot(mot):
    """Centre le groupe d'hexagones et calcule le rayon du cercle qui le contient."""
    pos = disposition(len(mot))
    sommets = [(px + x - CENTRE[0], py + y - CENTRE[1])
               for px, py in pos for x, y in (ca, cb, cc, cd, ce, cf)]
    xs, ys = zip(*sommets)
    ox = (min(xs) + max(xs)) / 2
    oy = (min(ys) + max(ys)) / 2
    rayon = max(math.hypot(x - ox, y - oy) for x, y in sommets) + EPAISSEUR / 2 + MARGE_MOT
    return {"mot": mot, "pos": [(px - ox, py - oy) for px, py in pos], "r": rayon}

# ---------------- Cercle de la phrase ----------------
def placer_sur_anneau(rayons, rho):
    """Centres des mots sur un anneau de rayon rho, ou None s'ils se chevauchent.
    Le premier mot est à droite, les suivants dans le sens horaire."""
    n = len(rayons)
    angles = []
    for i in range(n):
        d = rayons[i] + rayons[(i + 1) % n] + ECART_MOTS
        if d > 2 * rho:
            return None
        angles.append(2 * math.asin(d / (2 * rho)))
    reste = 2 * math.pi - sum(angles)
    if reste < 0:
        return None

    centres, a = [], 0.0
    for angle in angles:
        centres.append((rho * math.cos(a), rho * math.sin(a)))  # y vers le bas = horaire
        a += angle + reste / n

    # Un petit mot entre deux grands ne doit pas laisser les grands se toucher
    for i in range(n):
        for j in range(i + 1, n):
            if math.dist(centres[i], centres[j]) < rayons[i] + rayons[j] + ECART_MOTS - 1e-6:
                return None
    return centres

def disposer_phrase(rayons):
    """Renvoie (centres des mots, rayon du grand cercle), relatifs au centre de la phrase."""
    if len(rayons) == 1:
        return [(0, 0)], rayons[0] + MARGE_PHRASE
    if len(rayons) == 2:
        r1, r2 = rayons
        interieur = r1 + r2 + ECART_MOTS / 2
        return [(interieur - r1, 0), (r2 - interieur, 0)], interieur + MARGE_PHRASE

    # Plus petit anneau possible (recherche par dichotomie)
    bas, haut = 0.0, max(rayons) + ECART_MOTS
    while placer_sur_anneau(rayons, haut) is None:
        haut *= 2
    for _ in range(50):
        milieu = (bas + haut) / 2
        if placer_sur_anneau(rayons, milieu) is None:
            bas = milieu
        else:
            haut = milieu
    return placer_sur_anneau(rayons, haut), haut + max(rayons) + MARGE_PHRASE

# ---------------- Dessin ----------------
def trait(draw, p1, p2, epaisseur):
    # Trait épais aux extrémités arrondies
    e = epaisseur * SS
    draw.line([p1, p2], fill=COULEUR, width=int(e))
    r = e / 2
    for (x, y) in (p1, p2):
        draw.ellipse([x - r, y - r, x + r, y + r], fill=COULEUR)

def cercle(draw, centre, rayon, epaisseur):
    e = epaisseur * SS
    x, y = centre
    r = rayon * SS + e / 2
    draw.ellipse([x - r, y - r, x + r, y + r], outline=COULEUR, width=int(e))

def dessiner_glyphe(draw, hexa, cx, cy):
    # le centre local de l'hexagone est (100, 100)
    tx = cx - 100
    ty = cy - 100
    for (x1, y1), (x2, y2) in hexa["segments"]:
        trait(draw, ((x1 + tx) * SS, (y1 + ty) * SS),
                    ((x2 + tx) * SS, (y2 + ty) * SS), EPAISSEUR)
    if hexa["cercle"]:
        cercle(draw, ((CENTRE[0] + tx) * SS, (CENTRE[1] + ty) * SS), RAYON_CERCLE, EPAISSEUR)

infos = [preparer_mot(mot) for mot in mots]
centres, rayon_phrase = disposer_phrase([i["r"] for i in infos])

taille = int(2 * (rayon_phrase + EPAISSEUR + MARGE_IMAGE))
milieu = taille / 2

img = Image.new("RGBA", (taille * SS, taille * SS), (0, 0, 0, 0))
draw = ImageDraw.Draw(img)

# Grand cercle : la phrase
cercle(draw, (milieu * SS, milieu * SS), rayon_phrase, EPAISSEUR)

# Cercles des mots et leurs hexagones
for info, (mx, my) in zip(infos, centres):
    cx, cy = milieu + mx, milieu + my
    cercle(draw, (cx * SS, cy * SS), info["r"], EPAISSEUR)
    for hexa, (px, py) in zip(info["mot"], info["pos"]):
        dessiner_glyphe(draw, hexa, cx + px, cy + py)

# Réduction (anti-aliasing)
img = img.resize((taille, taille), Image.LANCZOS)
img.save("resultat.png")
img.show()