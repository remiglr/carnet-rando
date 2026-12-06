# Carnet de rando – Hérault (→ Occitanie)

Carte perso : sommets & cols, cabanes/abris/campings, points d'eau, aires van,
règles chiens, réserves naturelles, + tes propres lieux (bivouacs, spots van, balades chien).

## Lancer
Double-clique `lancer.bat` (il faut Python) → la carte s'ouvre sur http://localhost:8734

## Mettre à jour / ajouter un département
    python outils/fetch_osm.py FR-34          (Hérault)
    python outils/fetch_osm.py FR-11 FR-30    (Aude, Gard…)
    python outils/fetch_osm.py --only routes FR-34   (une partie seulement : points, zones, chiens, routes)
Puis ajoute dans index.html, à côté de `data/FR-34.js` :
    <script src="data/FR-11.js"></script>

Codes Occitanie : FR-09 Ariège, FR-11 Aude, FR-12 Aveyron, FR-30 Gard, FR-31 Haute-Garonne,
FR-32 Gers, FR-34 Hérault, FR-46 Lot, FR-48 Lozère, FR-65 Hautes-Pyrénées,
FR-66 Pyrénées-Orientales, FR-81 Tarn, FR-82 Tarn-et-Garonne

## Trouver ma rando
Onglet « Trouver » : sommets/cols filtrés par altitude, itinéraire balisé, chien
(sentiers interdits, en laisse, réserves traversées), parking relié par le sentier
(distance, hauteur de ton van) et tes repères. L'analyse est calculée par
`outils/fetch_osm.py` (parkings : `--only parkings`).

## Préparer la sortie
- « Profil & temps » sur un itinéraire ou une trace : profil d'altitude IGN, distance, D+/D−,
  temps de marche (méthode DIN 33466 : 4 km/h, 300 m/h en montée, 500 m/h en descente, sans pauses).
- « Météo » sur un sommet ou un lieu : 4 jours Open-Meteo corrigés pour l'altitude, rafales, soleil.
- « Tracer » (bouton sur la carte) : pose des points, le tracé suit les sentiers (BRouter),
  puis enregistre-le dans tes traces (synchronisé, exportable en GPX).

## Traces AllTrails
Dans AllTrails (abonnement requis) : ouvre un itinéraire → Télécharger / Exporter → GPX.
Dans la carte : onglet « Mes lieux » → « Importer des fichiers GPX ». La trace s'affiche en rose
et les sommets à moins de 250 m sont reconnus (fiche du sommet ↔ fiche de la trace).

## Tes données
Tes lieux et repères (favori / à faire / fait) sont dans le navigateur :
onglet « Mes lieux » → Exporter pour sauvegarder un fichier .json, Importer pour le recharger.
