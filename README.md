# MotionScript Studio

MotionScript is a small compiler project. It translates English-like animation commands (`.ms`) into a compact
binary program (`.msc`) and plays that program in a virtual machine on a canvas. The editor shows the output of
every compiler phase.

```
CREATE CIRCLE BALL AT (50, 100) RADIUS 20
COLOR BALL RED
MOVE BALL TO (250, 100) IN 2 SECONDS
MOVE BALL TO (250, 200) IN 1 SECOND
WAIT 1 SECOND
```

This 143-byte source becomes a 50-byte file that plays for 4 seconds.

## Run it

You need Python 3.9 or newer. On Windows, double-click `start.bat`. On any system:

```
python -m pip install -r requirements.txt
python run.py
```

The editor opens in your browser. Node.js is not needed, because the built editor is included in `frontend/dist`.

Keep the black window open while you use the editor, and don't click inside it: selecting text there pauses the
app. If the browser doesn't open, go to the address shown in that window (normally http://127.0.0.1:8765).

| Key | Action |
|---|---|
| Ctrl+Enter | Run |
| Ctrl+B | Compile |
| Ctrl+S | Save |

Saved programs go to the `projects` folder, which is created on first use.

## Folders

| Path | Contents |
|---|---|
| `backend/compiler/` | The compiler, one file per phase: `lexer`, `parser`, `semantic`, `ir`, `optimizer`, `codegen` |
| `backend/app.py`, `storage.py` | HTTP service, and project storage (files and SQLite) |
| `frontend/src/vm/` | Loader, virtual machine, renderer, player and GIF/video export |
| `frontend/src/components/` | Editor, preview and inspector |
| `frontend/dist/` | The built editor that `run.py` serves |
| `examples/` | Sample programs, including one with deliberate errors |
| `tests/`, `frontend/tests/` | Compiler, service and runtime tests |
| `docs/` | Technical report and a project guide (every file, every flow, how to run) |

## Language

| Statement | Example |
|---|---|
| Create | `CREATE CIRCLE BALL AT (50, 100) RADIUS 20` |
| | `CREATE RECTANGLE BOX AT (160, 125) SIZE (60, 40)` |
| | `CREATE TEXT TITLE AT (160, 40) SIZE 24 VALUE "Hello"` |
| Color | `COLOR BALL RED` |
| Move | `MOVE BALL TO (100 + 150, 50 * 2) IN 2 SECONDS` |
| Smooth path | `MOVE BALL THROUGH (100, 50), (200, 150) IN 1500 MS` |
| Rotate, scale | `ROTATE BOX BY 90 DEGREES IN 1 SECOND`, `SCALE BOX TO 150 PERCENT IN 1 SECOND` |
| Easing | Add `EASE IN`, `EASE OUT` or `EASE INOUT` after any movement |
| Wait | `WAIT 500 MS` |
| Repeat | `REPEAT 3 TIMES` … `END` |
| Parallel | `PARALLEL` … `END`, containing actions or `TRACK` … `END` blocks |
| Function | `DEFINE HOP(WHO, X)` … `END`, then `CALL HOP(BALL, 80)` |

Capital letters are optional. `#` starts a comment. Positions refer to the center of an object. The full grammar is
at the top of `backend/compiler/parser.py`.

## Command line

```
python -m backend.compiler examples/ball.ms --dump
```

## Tests

```
python -m pytest tests
python -m tests.evaluate
cd frontend && npm install && npm test
```

The last line needs Node.js 20.19 or newer. To change the editor, edit `frontend/src` and run `npm run build`.
