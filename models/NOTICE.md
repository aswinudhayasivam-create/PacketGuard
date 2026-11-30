# Model attribution

PacketGuard uses one third-party model, run fully on-device. It is never
called over the network at runtime.

- Model: `Xenova/all-MiniLM-L6-v2` (ONNX export of
  `sentence-transformers/all-MiniLM-L6-v2`)
- Source: https://huggingface.co/Xenova/all-MiniLM-L6-v2
- License: Apache License 2.0 (declared on the model card). The full license
  text is in `LICENSE-2.0.txt` in this directory. The upstream repository
  does not ship its own LICENSE file; the license identifier comes from the
  model card metadata.
- Files downloaded 2026-11-30:
  - `onnx/model_quantized.onnx`
    SHA-256 afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1
  - `tokenizer.json`
    SHA-256 da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0
- Use in PacketGuard: cosine similarity between a question's extracted
  digital text and human-written syllabus unit descriptions. The score is
  not a probability and never assigns a unit by itself; a person confirms
  every unit.
