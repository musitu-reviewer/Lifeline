"""Acquire and verify the exact public model revision used by the qualification run."""
import hashlib
import json
import shutil
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download

REPOSITORY = "Qwen/Qwen2.5-0.5B-Instruct-GGUF"
REVISION = "9217f5db79a29953eb74d5343926648285ec7e67"
FILENAME = "qwen2.5-0.5b-instruct-q4_k_m.gguf"
EXPECTED_SHA256 = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
EXPECTED_BYTES = 491400032


def main() -> None:
    src = hf_hub_download(
        repo_id=REPOSITORY,
        filename=FILENAME,
        revision=REVISION,
        token=False,
    )
    destination = Path(sys.argv[1]) / "model.gguf"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, destination)
    with destination.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    size = destination.stat().st_size
    if digest != EXPECTED_SHA256 or size != EXPECTED_BYTES:
        raise RuntimeError("downloaded model bytes do not match the release manifest")
    print(json.dumps({
        "repository": REPOSITORY,
        "revision": REVISION,
        "filename": FILENAME,
        "sha256": digest,
        "bytes": size,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
