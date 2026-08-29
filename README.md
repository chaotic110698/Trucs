# Plaque logo sanglier — 50 × 50 × 5 mm

Modèle 3D imprimable en **deux couleurs**, généré à partir du logo noir et blanc
(`scripts/logo-source.png`).

![Aperçu](models/preview.png)

## Le fichier

**[`models/plaque-sanglier-50x50x5.3mf`](models/plaque-sanglier-50x50x5.3mf)**

| | |
|---|---|
| Format | 3MF (millimètres) |
| Encombrement | 50,00 × 50,00 × 5,00 mm |
| Rayon des angles | 5 mm |
| Logo | 43,00 × 39,89 mm, centré |
| Profondeur d'incrustation | 0,6 mm |

Le fichier contient **deux corps distincts**, nommés et déjà colorés :

| Corps | Couleur par défaut | Volume |
|---|---|---|
| `Base` | `#F2F0EA` (crème) | 12 121,7 mm³ |
| `Logo` | `#1A1A1A` (noir) | 270,8 mm³ |

Le logo n'est pas posé *sur* la plaque : il est **encastré dans la face
supérieure**. La base est creusée sur les 0,6 mm du haut, et le logo remplit
exactement ce creux. Les deux corps se touchent sans jamais se chevaucher — la
somme de leurs volumes est égale au volume de la plaque pleine à 10⁻⁴ mm³ près.
L'épaisseur totale reste donc exactement 5 mm et la face du dessus est plane.

## Impression

1. Ouvrir le `.3mf` dans le trancheur (PrusaSlicer, OrcaSlicer, Bambu Studio…).
   S'il demande si les pièces forment un seul objet, répondre **oui**.
2. Assigner un filament à `Base` et un autre à `Logo`.
3. Imprimer à plat, **logo vers le haut**. Le changement de couleur n'intervient
   que sur les 0,6 mm supérieurs, soit les dernières couches.

Sans imprimante multi-matériaux, la même chose est possible avec un changement
de filament manuel à Z = 4,4 mm — mais seule la couleur du logo changera, le
fond de la face supérieure passera aussi en seconde couleur. Pour un vrai
bicolore il faut un AMS/MMU ou un outil multi-buses.

### Finesse des détails

Le tracé est fidèle au dessin d'origine, y compris la couronne, les fleurs de
lys et les pinceaux. À cette échelle :

- 97 % de la surface noire fait au moins 0,4 mm de large ;
- 98 % des espaces entre les traits font au moins 0,4 mm.

Une buse de 0,4 mm passe donc quasiment tout. Une buse de 0,2 mm restituera les
poils les plus fins du pinceau et les hachures de la fourrure.

## Régénérer le modèle

```sh
pip install numpy opencv-python-headless shapely trimesh manifold3d mapbox_earcut scipy networkx lxml rtree
python3 scripts/make_logo_plaque.py scripts/logo-source.png models/plaque-sanglier-50x50x5.3mf
python3 scripts/render_preview.py models/plaque-sanglier-50x50x5.3mf models/preview.png
```

`scripts/make_logo_plaque.py` vectorise les pixels sombres de l'image
(`cv2.findContours` + simplification Shapely), met le contour à l'échelle,
supprime les points isolés trop petits pour être imprimés, extrude les deux
corps et écrit le 3MF. Les dimensions se règlent par les constantes en haut du
fichier (`PLATE_SIZE`, `PLATE_THICK`, `CORNER_R`, `INLAY_DEPTH`, `LOGO_FIT`).

Le script vérifie à chaque exécution que les deux maillages sont *watertight* et
que leurs volumes se complètent exactement.
