# Fading Canvas

A single field of deep pigment on raw linen. Each time someone looks at it, a little of that colour thins, irreversibly, and the ground shows through. There is no undo. The live instance never keeps a restorable original: only the present, already slightly older surface remains.

```bash
PYTHONPATH=src python3 -m fading_canvas
```

Then open http://127.0.0.1:8765/ in a browser. Each visit to the page (or to `/canvas.png`) leaves a permanent mark.

## En français

Un tableau abstrait : un seul champ de pigment, d'un rouge profond, presque brun, posé sur une toile de lin. Rien d'autre. À chaque regard, un peu de cette couleur s'efface, doucement, et la toile apparaît. On ne peut pas revenir en arrière. Le projet sert une petite page en local : l'œuvre, le nombre de visites, et une seconde image, dans la même couleur, qui rassemble ce que les regards ont enlevé. L'image de départ n'est pas une œuvre existante ; elle est peinte par le programme lui-même.

## Artistic intent

Digital images are usually indifferent to being seen. They can be copied without loss, refreshed without cost, and restored from a file that is identical to the first version. Fading Canvas takes the opposite position. Looking is a physical act, even when the work is made of pixels.

The painting itself is deliberately spare: one field of colour, a narrow breath of raw linen at the edge, a slight inner light. There is no figure to look at, only pigment. Each viewing thins that pigment in a soft, local way, as a hand or a gaze might wear a fresco. Over time the linen opens where people have looked most, and the erosion pattern becomes the work. A second image, shown beneath the painting and made of the same pigment on the same ground, gathers those traces into a single stain: a print of the collective gaze.

The decay is deterministic for a given seed and a given number of views, so the history can be replayed as a document. The live server still offers no restoration. Once a visit has been recorded, that unique instance can only grow older.

Related works already explore images that degrade when they are viewed, often by recompressing a photograph or by corrupting bytes, and some of them offer a reset. This piece treats looking as the slow removal of colour. Wear is local and soft; it accumulates as visitor traces; and the history of looking is treated as the artwork itself.

The fresh painting:

![The unworn field of pigment](docs/preview.png)

A documentation strip, generated from the same rules and not from a live instance, shows the work after 0, 100, 1,000, 5,000 and 10,000 views, with the corresponding traces underneath:

![The painting and its traces after 0, 100, 1,000, 5,000 and 10,000 views](docs/decay-strip.png)

## How it works

On the first run, the program paints a colour-field canvas from a numeric seed: a deep oxblood laid on a warm linen ground, with a living edge and a very quiet inner light. No external image is used.

Each counted viewing applies one small, irreversible thinning of the pigment, biased toward the centre of the field, where a gaze would rest. The mark is soft. There is no undo, and no stored copy of the fresh surface. A wear map is updated at the same time and later rendered as a stain of the same pigment on linen.

The place and the strength of each mark are derived from the seed and the view number, so two runs with the same history produce the same surface. The server stores only the current painting, the wear map, and the view count.

Opening the page counts as one viewing and embeds the current images, so the page and the painting cannot drift apart. `/canvas.png` also counts as a viewing. `/wear.png` and `/status.json` can be read without adding wear. `HEAD` requests do not add wear.

## Usage

Python 3.10 or newer. No third-party packages.

```bash
cd fading-canvas
PYTHONPATH=src python3 -m fading_canvas
```

An optional editable install gives the `fading-canvas` command:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
fading-canvas serve
```

| Command | Meaning |
| --- | --- |
| `python3 -m fading_canvas` or `... serve` | Start the local server |
| `--host 127.0.0.1` | Bind address (this machine only, the default) |
| `--port 8765` | Bind port |
| `--data-dir data` | Directory for the live worn state (created on the first viewing) |
| `--seed 161803` | Numeric seed of the painting |
| `python3 -m fading_canvas preview` | Write `docs/preview.png`, the fresh, unworn painting |
| `python3 -m fading_canvas strip` | Write `docs/decay-strip.png` from the seed, without touching live state |
| `python3 -m fading_canvas strip --views 0,100,1000,5000,10000 -o docs/decay-strip.png` | Same, with explicit milestones |

The first start may take a few seconds while the field is painted. After that, each viewing is quick. The live state in `data/` is local to that instance: deleting it does not restore a saved original, because none is kept; a new instance would only begin again from the seed, as a different life of the same motif.

A global limit of five wear events per second applies. Requests over that limit still receive the current image, and do not add further wear.

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

The project uses only the Python standard library. There is no third-party JavaScript, no content-delivery network, and no external API.

## Security

See [SECURITY.md](SECURITY.md). The server binds to localhost by default, does not accept file paths from the viewer, and does not collect personal data.
