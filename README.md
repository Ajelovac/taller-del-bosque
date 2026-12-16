# El pequeño taller del bosque

A personal, non-commercial Spanish summary of miniature sewing and knitting tutorials from the
French forum [Les Petits Malins](https://lespetitsmalins.forumactif.com/t1176-encyclopedie-des-tutos-de-couture-en-tout-genre).
Photos, patterns and original instructions belong to their authors.

## Updating

1. Edit the text in `contenido/` (the format is described at the top of `scripts/build.py`).
2. Rebuild: `python3 -I scripts/build.py`
3. Commit and push. GitHub Pages serves the `docs/` folder.

Do not edit the HTML in `docs/` by hand: the build overwrites it. `docs/estilo.css`,
`docs/app.js` and `docs/manifest.webmanifest` are edited directly (rebuild afterwards so
phones pick up the change).

The build needs `raw/`, which is not in the repository. Recreate it with
`python3 -I scripts/scrape.py`.
