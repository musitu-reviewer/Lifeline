"""Review-only validation of an exact-image package provenance receipt.

The trusted build must acquire packages through authenticated APT. This
validator checks the receipt's consistency; it does not verify signatures
independently or authorize a release.
"""
import hashlib
import re
from pathlib import Path

VERSION = '1:4.17.4-2ubuntu3.2'
PACKAGES = ('passwd', 'login.defs')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    require(path.is_file() and not path.is_symlink(), 'Missing or unsafe evidence: ' + path.name)
    return path.read_text()


def stanzas(raw):
    for para in raw.strip().split('\n\n'):
        fields = {}
        for line in para.splitlines():
            if line.startswith((' ', '\t')):
                continue
            key, sep, value = line.partition(':')
            require(sep and key not in fields, 'Malformed APT metadata')
            fields[key] = value.strip()
        yield fields


def verify(root):
    root = Path(root)
    proof = root / 'shadow-provenance'
    require(proof.is_dir() and not proof.is_symlink(), 'Missing proof directory')
    image = read(root / 'image-id.txt').strip()
    require(re.fullmatch(r'sha256:[0-9a-f]{64}', image) and read(proof / 'image-id.txt').strip() == image, 'Different image identity')
    require(read(proof / 'version.txt').strip() == VERSION, 'Different package version')
    require(read(proof / 'dpkg-verify-exit.txt').strip() == '0' and not read(proof / 'dpkg-verify.txt').strip(), 'Installed integrity check failed')
    receipts = {}
    for p in PACKAGES:
        sha = read(proof / f'{p}-deb-sha256.txt').strip()
        require(re.fullmatch(r'[a-f0-9]{64}', sha), 'Invalid package digest')
        rows = [r for r in stanzas(read(proof / f'{p}-apt-metadata.txt')) if r.get('Package') == p and r.get('Version') == VERSION]
        require(rows and all(r.get('SHA256') == sha and r.get('Source', '').split()[:1] == ['shadow'] and r.get('Architecture') == 'amd64' for r in rows), 'Package digest or metadata mismatch')
        downloaded = read(proof / f'{p}-download-md5sums.txt')
        installed = read(proof / f'{p}-installed-md5sums.txt')
        require(downloaded == installed and downloaded.strip(), 'Installed package manifest mismatch')
        require(all(re.fullmatch(r'[a-f0-9]{32}  [^\r\n]+', line) for line in downloaded.splitlines()), 'Invalid package file manifest')
        receipts[p] = {'deb_sha256': sha, 'file_manifest_sha256': hashlib.sha256(downloaded.encode()).hexdigest()}
    return {'classification': 'EXACT_IMAGE_SHADOW_RECEIPT_REVIEW_ONLY', 'image_id': image,
            'package_version': VERSION, 'packages': receipts, 'release_authorized': False,
            'independent_review': 'REQUIRED', 'receipt_consistency': 'PASS'}
