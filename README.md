# JDH-Chess

JDH-Chess is a Python chess game with a Pygame interface, character-themed opponents,
chess analysis, opening books and PGN repertoires.

## Requirements

- Python 3.10 or newer
- The packages listed in `requirements.txt`
- Windows is recommended for the bundled `.exe` chess engines. If an engine is
  unavailable, some engine-powered features may be unavailable.

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

## Run

From the project root:

```bash
python main.py
```

The original entry point is also supported:

```bash
python ch.py
```

## Tests

```bash
python -m pytest tests
```

## Project layout

- `src/core/` — application state, settings, runtime and main loop
- `src/chess/` — chess geometry, move evaluation, openings and repertoire logic
- `src/ai/` — bot behavior, personality and position analysis
- `src/interface/` — Pygame screens and rendering
- `src/characters/` — dialogue and character-specific behavior
- `src/audio/` — sound playback and asset loading
- `pictures/` — game images (kept together)
- `sounds/` — music and sound effects (kept together)
- `assets/fonts/` and `assets/data/` — shared fonts and auxiliary data
- `engine/` — bundled engines, opening books and Stockfish sources
- `opening_repertoires/` — editable PGN repertoires
- `tools/` — offline calibration and validation scripts
- `tests/` — automated tests

The root `ch.py` launcher is intentionally retained. Internal imports now use the
`src.*` package structure. Image and sound files have not been split into additional
subfolders or renamed. Engine paths and the existing `engine/` layout are preserved.

## Opening theory and Game Review commentary

See [docs/OPENING_THEORY.md](docs/OPENING_THEORY.md) for how Polyglot books and the named-opening catalogue work, how to add another book or opening variation, a recommended human-readable theory reference, and the Elo-1400+ opening sanity guard.
