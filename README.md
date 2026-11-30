# PacketGuard

**Exact questions. Visible evidence.** A local study tool that assembles a
question packet from PDF question papers you are allowed to use, with every
question traceable to its source page, every syllabus unit confirmed by a
person, and every release gated, versioned and reversible.

It is a study tool, not an answer generator. It never writes questions,
never answers them, never messages anyone, and never sends your documents
anywhere. Everything runs on your machine.

## What it does

1. **Sources** - Import digital PDFs (question papers). Each is hashed
   (SHA-256), page-counted, and classified by you as question paper,
   assignment, or unknown. Assignments and unknowns must be excluded, with a
   reason, before a packet can be made. Replacing a source invalidates every
   review tied to it.
2. **Clips** - You drag a rectangle over a question on the rendered page.
   The original PDF content of that rectangle is what gets exported, not
   re-typed text. Extracted digital text is used only for topic ranking.
3. **Model suggestion, human decision** - A local MiniLM model
   (ONNX, CPU, no network) ranks the clip against your syllabus units and
   shows scores with an explicit "candidate, not confirmed" or "abstained"
   label. Cosine similarity is not a probability. The model never assigns a
   unit; you confirm or override every one.
4. **Completeness** - You assert, per clip, that you checked the full
   question including symbols, diagrams and every part, and whether a part
   continues elsewhere. "Included elsewhere" requires a note naming the
   other clip/page. This is a human assertion; the app does not claim to
   detect completeness automatically.
5. **Release** - A packet can be written only when there are no blockers
   and you have approved the exact workspace fingerprint. Any edit
   invalidates the approval. The export writes `packet.pdf` plus a
   `manifest.json` (sources, hashes, clips, reviews, exclusions, approval,
   limits) as a new version. Identical re-release is idempotent. Undo moves
   the current-version pointer back; it cannot recall files already
   downloaded or shared.

## Quickstart

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python setup_model.py          # downloads ~22 MB model, checksum-verified
python -m app.server           # http://127.0.0.1:5000
```

Open the printed URL in your browser. Four synthetic demo PDFs live in
`fixtures/` (regenerate with `python tests/make_fixtures.py`); the UI can
fetch them via the "Load a synthetic example" affordance or you can upload
them from the Sources tab.

## Tests

```bash
python -m pytest -q tests      # 27 unit/API tests
python tests/e2e_browser.py    # 16-step real-browser flow (needs the server on :5011 and Chrome)
```

See `docs/TESTING.md` for results, including the observed model failure and
its recovery, and `docs/LIMITATIONS.md` for what this tool does not do.

## Security stance

- Localhost only; the server rejects non-local Host headers and cross-origin
  API reads, and serves a strict Content-Security-Policy.
- Mutating API calls require a per-run token issued by `GET /api/state`.
- No remote calls at runtime: no CDNs, no fonts, no analytics, no model API.
- PDF limits: 12 sources, 15 MB / 40 pages each, encrypted PDFs refused.
- Text extracted from a PDF is data. It is shown and ranked, never executed.
  The demo fixture contains an injection-style sentence to prove this.

## Layout

```
app/core.py       state, blockers, release/undo, audit log (atomic state.json)
app/ranker.py     local ONNX MiniLM embedder, cosine ranking, abstention
app/server.py     Flask localhost API + static UI
app/static/       vanilla JS/CSS single-page UI (no build step)
tests/            unit/API tests, browser end-to-end, fixture generator
fixtures/         synthetic demo PDFs (original, fictional)
models/           local model files + attribution (see NOTICE.md)
docs/             screenshots, LIMITATIONS.md, TESTING.md, BUILD-TRAIL.md
```
