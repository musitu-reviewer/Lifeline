"""Verify a single Linux/amd64 Docker-save archive without loading or extracting it.
Checks the config digest and ordered uncompressed layer digests. This is not a
runtime rehearsal, security scan, or independent evidence provenance check.
"""
import gzip
import hashlib
import json
import pathlib
import re
import sys
import tarfile

MAX_METADATA = 8 * 1024 * 1024
DIGEST = re.compile(r'sha256:[0-9a-f]{64}\Z')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha_stream(stream):
    h = hashlib.sha256()
    while chunk := stream.read(1024 * 1024):
        h.update(chunk)
    return 'sha256:' + h.hexdigest()


def valid_path(name):
    return (isinstance(name, str) and bool(name) and not name.startswith('/')
            and '\\' not in name and all(p not in ('', '.', '..') for p in name.split('/')))


def verify(path, expected_image):
    path = pathlib.Path(path)
    require(path.is_file() and not path.is_symlink(), 'Archive absent or invalid')
    with path.open('rb') as stream:
        return verify_stream(stream, expected_image)


def verify_stream(stream, expected_image):
    require(isinstance(expected_image, str) and DIGEST.fullmatch(expected_image), 'Invalid expected image ID')
    hex_id = expected_image.split(':')[1]
    config_paths = {hex_id + '.json', 'blobs/sha256/' + hex_id}
    metadata = {}
    seen = set()
    try:
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode='r|gz') as archive:
            for member in archive:
                if member.isdir():
                    continue
                require(valid_path(member.name) and member.name not in seen, 'Invalid or duplicate archive member')
                seen.add(member.name)
                if member.name in config_paths | {'manifest.json'}:
                    require(member.isfile() and 0 < member.size <= MAX_METADATA, 'Invalid image metadata')
                    with archive.extractfile(member) as f:
                        metadata[member.name] = f.read()
        manifest = json.loads(metadata['manifest.json'])
        require(isinstance(manifest, list) and len(manifest) == 1 and isinstance(manifest[0], dict), 'Expected exactly one saved image')
        entry = manifest[0]
        config_name = entry.get('Config')
        require(config_name in config_paths and config_name in metadata, 'Expected image config absent')
        config = metadata[config_name]
        require('sha256:' + hashlib.sha256(config).hexdigest() == expected_image, 'Image config digest mismatch')
        data = json.loads(config)
        require(data.get('os') == 'linux' and data.get('architecture') == 'amd64', 'Unexpected image platform')
        root = data['rootfs']
        layers = entry.get('Layers')
        diffs = root.get('diff_ids')
        require(root.get('type') == 'layers' and isinstance(layers, list) and isinstance(diffs, list)
                and len(layers) == len(diffs) and len(layers) > 0, 'Invalid rootfs layer list')
        require(all(valid_path(n) and n not in metadata for n in layers)
                and all(isinstance(d, str) and DIGEST.fullmatch(d) for d in diffs), 'Invalid layer reference')
        expected = {}
        for name, diff in zip(layers, diffs, strict=True):
            require(name not in expected or expected[name] == diff, 'Inconsistent repeated layer')
            expected[name] = diff
        found = {}
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode='r|gz') as archive:
            for member in archive:
                if member.name not in expected:
                    continue
                require(member.isfile() and member.name not in found and member.size > 0, 'Invalid layer member')
                with archive.extractfile(member) as f:
                    if f.peek(2)[:2] == b'\x1f\x8b':
                        with gzip.GzipFile(fileobj=f) as unpacked:
                            digest = sha_stream(unpacked)
                    else:
                        digest = sha_stream(f)
                require(digest == expected[member.name], 'Uncompressed layer digest mismatch')
                found[member.name] = digest
        require(found == expected, 'Missing image layer')
    except (tarfile.TarError, OSError, EOFError, KeyError, TypeError, AttributeError, ValueError) as exc:
        raise ValueError(f'Archive identity verification refused: {exc}') from exc
    return {'classification':'SCOPED_DOCKER_SAVE_CONTENT_IDENTITY_NOT_RELEASE', 'image_id':expected_image,
            'platform':'linux/amd64','layers':len(layers),'layer_digests':'PASS','runtime_reimport':'NOT_RUN',
            'independent_evidence_provenance':'NOT_VERIFIED','release_authorized':False}


if __name__ == '__main__':
    try:
        require(len(sys.argv) == 3, 'Usage: verify_delivery_image_archive.py ARCHIVE IMAGE_ID')
        print(json.dumps(verify(sys.argv[1], sys.argv[2]), sort_keys=True))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
