# Testing

All results below were produced on this machine on 2026-11-30 with the
shipped code. Reproduce with:

```bash
python -m pytest -q tests        # 27 passed
python tests/e2e_browser.py      # 16/16 passed
```

## Unit and API tests (pytest, 27)

Covers: PDF import/hash/limits, non-PDF and oversize rejection, encrypted
PDF rejection, source classification and exclusion reasons, crop bounds and
page validation, text extraction from crops, real ONNX inference ranking,
abstention on ambiguous text, review validation (unit must exist,
completeness required, unresolved continuation blocked, cross-page notes
required), release blocking without approval, full release writing PDF +
manifest, edit-after-approval invalidation, idempotent re-release, source
replacement invalidation, on-disk tamper detection (hash mismatch blocks),
syllabus change invalidation, syllabus validation, simulated failure
preserving the previous release, undo pointer semantics, empty-workspace
release refusal, HTTP guards (Host header, Origin, write token, CSP),
malformed JSON and path traversal rejection, and prompt-injection text
staying inert.

## Browser end-to-end (Playwright + Chrome, 16 steps)

Real UI flow: upload source, classify, save syllabus, drag a crop on the
rendered page (asserts the drag produces real PDF coordinates, not
defaults), add clip, rank with the real model, save a human review,
approve, release, idempotent re-release, simulated failure with prior
pointer kept, undo clearing the pointer while files survive, artifact
serving, exported PDF text verification, manifest provenance, a 390px
mobile render, and zero uncaught JS errors.

Screenshots from these runs were taken locally and are not committed to this repo.

## Observed model failure and recovery (real, not staged)

Held-out check: an operating-systems question ("A monitor protects access to
a shared buffer...") was ranked against a digital-logic syllabus that has no
operating-systems unit. The model still returned **Sequential logic** as a
candidate (score 0.314, margin 0.249) - above both thresholds, and wrong.

Evidence: `tests/test_packetguard.py::test_observed_model_failure_is_caught_by_human_gate`
asserts the wrong candidate on every run.

Recovery, as designed: the model never assigns the unit. The UI labels it
"candidate, not confirmed"; the reviewer leaves the unit unset and excludes
the clip with the reason "Operating systems, outside syllabus". The release
gate accepts the human decision. This failure is why the "candidate" label,
the abstention thresholds, and the mandatory human unit exist.

A second genuine case: a crop spanning two questions (Q1 Boolean + Q2
counter) produced Sequential 0.539 vs Combinational 0.538, margin 0.001,
and the app abstained - recorded in the local test run.

## Breaking cases exercised

- Simulated disk failure mid-release: prior current version and files kept,
  no half-written version declared current.
- Source bytes replaced on disk behind the app's back: hash mismatch blocks
  release until the source is re-imported and clips re-reviewed.
- Edit after approval (review change, syllabus change, source replace):
  approval invalidated, release refused.

## Known unfixed edges

- Audit timestamps follow the local clock.
- A failed commit can in principle leave an orphan temp directory under
  `releases/` (name starts with `.release-`). It is never declared current
  and can be deleted manually; the UI never shows it.
