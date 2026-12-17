# Phase 1 model and speech distribution — source review, not clearance

Reviewed 2026-12-17. Scope: the candidate pins in ci/tari_models.py, not proof of what ships in the final image. No redistribution authorization is asserted.

| Component | Source evidence | Required delivery action |
|---|---|---|
| Qwen3.5-4B-Q4_K_M.gguf | https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/57b27af253a8de8f961058d404cafeff0ac602a5 — Apache-2.0 declaration; configured SHA-256 00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4 | Retain applicable Apache license, copyright, NOTICE if provided, modification and quantization attribution. Verify actual bytes and upstream Qwen terms. |
| Whisper weights | https://github.com/openai/whisper — MIT declaration for code and weights; configured GGML source ggerganov/whisper.cpp at 80da2d8bfee42b0e836fc3a9890373e5defc00a6, SHA-256 a03779c86df3323075f5e796cb2ce5029f00ec8869eee3fdfb897afe36c6d002 | Retain upstream license and attribution, verify conversion provenance and actual payload. |
| whisper.cpp | https://github.com/ggml-org/whisper.cpp — MIT project | Bind exact compiled revision and embedded dependencies, retain applicable texts. |
| Piper 1.9.2 | https://github.com/OHF-Voice/piper1-gpl/blob/v1.9.2/COPYING — GPLv3; https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md explains engine and voice terms separately | Include applicable license and corresponding source for conveyed binaries, including modifications and relevant build scripts; review embedded dependencies and combined-work boundaries. |
| LJSpeech medium voice | https://huggingface.co/rhasspy/piper-voices/blob/v1.0.0/en/en_US/ljspeech/medium/MODEL_CARD — public-domain dataset declaration; configured revision b145f2ac26522d6a2ccde0164b7b0e48b1e3199c | Exact configured model card could not be independently retrieved in this review. Retain pinned card, ONNX/config digests, dataset attribution and weight-specific terms; do not infer rights from repository-wide metadata. |

The model server, native speech binaries, embedded language resources, voices, fonts and any fallback engines require separate exact-artifact review. A permissive model does not exempt a GPL engine. ERPNext and modified upstream components remain subject to the existing delivery distribution review.

Before release, generate the paired application/model license inventory from hash-verified evidence, reconcile it with the actual distributed image archives and speech payload manifest, resolve all missing declarations, retain actual license texts and corresponding source where required, and obtain independent legal and release review. Do not include secrets or customer records in the notice bundle. No legal clearance, production qualification or release is claimed.
