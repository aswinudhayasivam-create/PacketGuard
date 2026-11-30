# Build trail

## Purpose

Built 2026-11-30 for the Agents that Act hackathon (StudentChakra) as a
working local prototype of the "checked question-paper packet" idea:
checked paper clips -> model unit suggestions -> human review -> gated,
versioned export with undo. The build was approved by the user; naming a
pilot, publishing a repository, and submitting anything were not approved
and have not happened.

## Decisions

| Decision | Choice | Why |
| --- | --- | --- |
| Stack | Flask + vanilla JS, no build step | Runs anywhere with Python; reviewable source |
| PDF handling | PyMuPDF; export embeds original page content | The packet shows the real question, not re-typed text |
| Model | Xenova/all-MiniLM-L6-v2 quantized ONNX on CPU | Free, local, 22 MB, no GPU, no network at runtime |
| Ranking contract | candidate/abstain, thresholds 0.30 score + 0.06 margin | A weak or ambiguous match must say so |
| Completeness | human assertion per clip, continuation states | The app cannot prove completeness; it records who checked |
| Release gate | blockers + exact-fingerprint approval, atomic version dir | No silent changes; any edit invalidates approval |
| Undo | pointer move only, files kept | Honest: exported copies cannot be recalled |
| Deletion | none; exclusion with reasons | Evidence trail survives mistakes |
| Fixtures | four synthetic PDFs, generated locally | No real exam content needed for a demo |

## AI assistance disclosure

The application code, tests, fixtures and documentation were drafted by an
AI assistant (Instinct) at the user's direction, then executed and verified
on the user's machine. The idea, scope decisions, and review of this build
are the user's. Test results in docs/TESTING.md are real runs, including
the observed model failure.

## Verification evidence

- 27 pytest cases passing, 16-step real-browser flow passing (both on this
  machine, 2026-11-30).
- Screenshots of the running app were taken locally and are not in this repo.

- The model's observed misclassification is encoded as a permanent
  regression test, not a prose claim.

## Not done (awaiting user review)

- No public repository, no submission, no pilot named.
- Pilot eligibility question (may the builder be the pilot?) is unresolved.
