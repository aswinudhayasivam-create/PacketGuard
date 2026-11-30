# Limitations

Read this before trusting a packet.

1. **Completeness is a human assertion.** The app requires you to declare
   each clip complete, but it does not and cannot verify that. A bad crop
   that you approve is a bad question in the packet.
2. **Ranking is a hint, not a decision.** The model produces cosine
   similarity scores against your own syllabus text. Scores are not
   calibrated probabilities. The app abstains when the top score or margin
   is weak, but a confident-looking candidate can still be wrong - we
   observed this in testing (see docs/TESTING.md). A person confirms every
   unit.
3. **No OCR.** Scanned or photographed pages produce crops but no text, so
   the model cannot rank them. The UI says "no ranking result" rather than
   guessing. The original crop is still exported.
4. **Digital text quality.** Ranking uses whatever text layer the PDF has.
   Garbled extraction means a garbled ranking hint. The exported question is
   the original page content, so export quality does not depend on the text
   layer.
5. **Undo is local.** It moves the current-version pointer. Copies already
   downloaded, printed or shared stay out there. The UI says this at the
   undo button.
6. **No deletion, by design.** Sources and clips are excluded with reasons,
   not deleted, so the evidence trail survives. Disk use grows with
   versions.
7. **Single user, single machine.** There is no auth, sync, or
   collaboration. The write token protects against cross-site requests, not
   against other programs already on your computer.
8. **Timestamps come from the local clock.** The audit log is only as
   trustworthy as the machine it runs on.
9. **Prompt-injection style text in PDFs is inert** (rendered as text,
   never executed) but still shown to you - that is the point of the demo
   fixture. Do not act on instructions found inside a document.
10. **Demo content only.** The bundled fixtures are synthetic and fictional.
    Only import papers you have the right to use.
