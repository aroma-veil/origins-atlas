# Badlands SMP

A static catalogue of Origins (for the Minecraft mod). Python 3.10+, no dependencies.

## Admin panel

From the project root:

    python scripts/admin.py

It opens `http://127.0.0.1:8000/admin` (use `--port` if 8000 is busy). There you can:

- choose your datapacks folder, then run the crawler and generator;
- add origins by hand, remove them, and restore removed crawled ones;
- write a "Tips and Tricks" section for any origin (Markdown with a live preview);
- add and remove tags. A tag's colour comes from its name, ignoring case.

Every change rebuilds the site. Then publish it:

    git add -A
    git commit -m "Update origins"
    git push

## Publishing from the panel

Needs Git 2.31 or newer. Open "GitHub settings", paste a fine-grained token limited
to the repository with "Contents: Read and write", save, then press Publish. Without
a token, your computer's existing Git login is used. Settings are stored in
`~/.origins-atlas/github.json` (plain text, outside the project).

The panel works only on your computer; it cannot be used on GitHub Pages.

## Command line

    python scripts/origins_datapack_crawler.py ./datapacks -o data/origins.json --pretty
    python scripts/generate.py --all --clean
    python scripts/validate.py

## Data

- `data/origins.json`: crawler output, overwritten on each run.
- `data/metadata.json`: tags, manual origins, removals, icons and drawback flags.
  It survives crawler runs. Commit it.
- `.admin/`: your last chosen datapacks folder. Not committed.
- `data/changelog.json`: known origins and the dated changelog. Commit it.

The catalogue loads `data/cards.json` and `data/search.json`, so preview it through `python scripts/admin.py` (or any web server). Opened straight from disk, it only shows the first 12 origins.
