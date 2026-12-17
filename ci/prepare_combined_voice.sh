#!/bin/bash
# Prepare public pinned speech payload in a credential-free builder, before scan.
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$GITHUB_REPOSITORY" = musitu-reviewer/Lifeline
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "$GITHUB_REF" = refs/heads/integration/hospitality-v4-github-20261216
test "$GITHUB_WORKFLOW" = 'Hospitality V4 Ubuntu patched service image integration'
test "$GITHUB_JOB" = exact_python_install
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
test "$#" = 1
target=$(realpath "$1")
test "$(basename "$target")" = runtime-context
test ! -e "$target/voice-payload"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/src" "$target/voice-payload"
git -C "$work/src" init -q
git -C "$work/src" fetch --no-tags --depth=1 https://github.com/ggml-org/whisper.cpp.git 306c88f4d1286aec1bf96e544632897886af5501
git -C "$work/src" checkout --detach FETCH_HEAD
test "$(git -C "$work/src" rev-parse HEAD)" = 306c88f4d1286aec1bf96e544632897886af5501
curl --fail --location --retry 2 --max-time 240 -o "$target/voice-payload/small.en.bin" https://huggingface.co/ggerganov/whisper.cpp/resolve/fb5ed9369c26eaf08392504d8446da431e0fffb9/ggml-small.en.bin
printf '%s  %s\n' c6138d6d58ecc8322097e0f987c32f1be8bb0a18532a3f88f734d1bbf9c41e5d "$target/voice-payload/small.en.bin" | sha256sum -c -
docker build --platform linux/amd64 -f ci/Dockerfile.tari-models -t lifeline-voice-builder:qualification ci
docker run --rm --network none --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges -e HOME=/tmp -v "$work/src:/build:rw" --entrypoint /bin/bash lifeline-voice-builder:qualification -ec 'cmake -S /build -B /build/build -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_EXAMPLES=ON; cmake --build /build/build --target whisper-cli -j 2'
install -m 0555 "$work/src/build/bin/whisper-cli" "$target/voice-payload/whisper-cli"
install -m 0444 "$work/src/LICENSE" "$target/voice-payload/whisper-license.txt"
chmod 0444 "$target/voice-payload/small.en.bin"
(cd "$target/voice-payload" && sha256sum whisper-cli small.en.bin whisper-license.txt > SHA256SUMS)
printf '%s\n' '{"classification":"SCOPED_PINNED_VOICE_BUILD_NOT_RELEASE","whisper_source":"306c88f4d1286aec1bf96e544632897886af5501","whisper_model_revision":"fb5ed9369c26eaf08392504d8446da431e0fffb9","offline_compile":true,"release_authorized":false}' > "$target/voice-payload/provenance.json"
