# Exact retained runtime distribution review — internal work register

Baseline source run 50294160897 and independent archive recovery 50315378845. The accompanying register is derived from verified exact-image SBOM inventories: 4,697 application records and 112 model-sidecar records, total 4,809 (not unique components). 1,315 declarations are missing or incomplete. All records remain in legal review; no redistribution authorization.

## Upstream source/terms review and remaining obligations

| Payload | Upstream evidence and preliminary obligation |
| --- | --- |
| Frappe 16.65.0+lifeline.pdf2 | MIT upstream: https://github.com/frappe/frappe ; retain copyright/license and local changes. |
| ERPNext 16.63.0 | GPL-3.0 upstream: https://github.com/frappe/erpnext/blob/develop/license.txt ; establish exact corresponding source, modification notices and compliant source delivery; counsel to assess combined-work obligations. |
| Qwen3.5-4B GGUF | Pinned unsloth/Qwen3.5-4B-GGUF revision 57b27af253a8de8f961058d404cafeff0ac602a5, declared Apache-2.0: https://huggingface.co/unsloth/Qwen3.5-4B-GGUF ; model SHA-256 00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4. Review exact revision, underlying Qwen license, required notices and modifications. |
| llama.cpp | Built from source commit 7b923e60af99239b876f33c192b736623ab573cf; server SHA-256 4f139759a19afdbc5efcecf4524940860c03e9ce7ea2efbf338898bc4d861781. Review exact source license and bundled dependencies: https://github.com/ggml-org/llama.cpp . |
| whisper.cpp and Whisper small.en weights | Engine source 306c88f4d1286aec1bf96e544632897886af5501; model revision fb5ed9369c26eaf08392504d8446da431e0fffb9; weights SHA-256 c6138d6d58ecc8322097e0f987c32f1be8bb0a18532a3f88f734d1bbf9c41e5d. Upstream engine MIT: https://github.com/ggml-org/whisper.cpp ; upstream code/weights MIT: https://github.com/openai/whisper . Verify converted payload provenance, retained license text and notices. |
| eSpeak NG | GPL v3 or later upstream: https://github.com/espeak-ng/espeak-ng ; review actual Ubuntu package/voice data and applicable source/notice obligations. |
| FFmpeg | https://ffmpeg.org/legal.html ; LGPL/GPL depends on configured build; inspect exact Debian package build flags and bundled libraries. |
| meteorjson 3.13.0 and compatibility package 0.1.0 | https://github.com/trailofbits/meteorjson ; MPL-2.0 with Apache/MIT portions and MPL compatibility package. Retain applicable source-file notices/source, verify exact wheel licenses. Temporary security dependency requires a maintained replacement or supported update path. |
| Restic 0.20.0+lifeline2 | BSD-2-Clause declared; retain exact patched source, build recipe, notices and Go dependency licenses. |
| Lifeline application, fonts, brand, assets | Establish owner's own license, rights to distribute and any third-party terms. Synthetic source currently declares private candidate pending rights review. |

The web references establish upstream license families, not exact conveyed binary permission. Record full applicable texts, copyright notices, exact source revisions and patches, build flags, corresponding-source delivery mechanisms, model/voice terms and any unresolved custom or missing declarations. Distinguish multiple SBOM records for the same component and do not infer permission from an absent declaration. Counsel/authorized legal reviewer must approve the exact distribution method and final payload. The public repository must not receive private binaries or customer data.

Review counts are derived from the source inventory, not a substitute for actual license text review. No license obligations are declared completed by this document.
