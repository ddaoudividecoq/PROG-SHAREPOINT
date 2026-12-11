# « Les prochains shows » — landing page BtB Accor Arena (Delight)

- La landing page contient un bloc HTML (`bloc_prochains_shows.html`) qui lit, à chaque affichage,
  https://ddaoudividecoq.github.io/PROG-SHAREPOINT/lp-accor.json et n'affiche que les dates à venir (heure de Paris).
- Ce flux est reconstruit 2 fois par jour par `.github/workflows/lp-accor.yml` à partir de l'API publique
  d'accorarena.com (spectacles publiés, non annulés).
- Catégories : `lp_genres_accor.json` (nom du spectacle sur le site → catégorie). Un nouveau spectacle absent
  de ce fichier est rangé par une règle automatique et listé dans `a_classer` du flux : pour le corriger,
  ajouter son nom dans `noms`.
- Les catégories sans spectacle à venir (ex. MMA) n'affichent pas de bouton.
