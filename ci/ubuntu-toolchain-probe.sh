#!/bin/bash
# Independent Ubuntu candidate functionality; no Frappe closure or security claim.
set -euo pipefail
umask 077
[ "${CI:-}" = true ] && [ "${CI_PROJECT_ID:-}" = 90373863 ]
. /etc/os-release
[ "$ID" = ubuntu ] && [ "$VERSION_ID" = 26.04 ]
out="$PWD/toolchain-evidence"; mkdir -p "$out"
export DEBIAN_FRONTEND=noninteractive
apt-get -y --no-remove upgrade
apt-get -y --no-remove --no-install-recommends install python3.14 python3-lxml python3-opencv ffmpeg nodejs restic ca-certificates
apt-get check
work=$(mktemp -d /tmp/lifeline-toolchain.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
dpkg-query -W -f='${binary:Package}\t${Version}\t${source:Package}\t${db:Status-Status}\n' > "$out/dpkg-inventory.tsv"
python3.14 --version > "$out/python-version.txt"
node --version > "$out/node-version.txt"
ffmpeg -version > "$out/ffmpeg-version.txt"
restic version > "$out/restic-version.txt"
# Local deterministic video input, no remote media or codec downloads.
ffmpeg -hide_banner -loglevel error -f lavfi -i 'testsrc=size=64x48:rate=5:duration=2' -threads 1 -pix_fmt yuv420p -c:v mpeg4 -q:v 5 "$work/test.mp4"
python3.14 - "$work" "$out" <<'PY'
import hashlib,json,pathlib,subprocess,sys
from lxml import etree
import cv2
import numpy as np
work,out=map(pathlib.Path,sys.argv[1:])
node=etree.fromstring(b'<folio><amount>15.00</amount></folio>')
assert node.xpath('string(amount)')=='15.00'
xml=etree.XSLT(etree.XML(b'<xsl:stylesheet xmlns:xsl="http://www.w3.org/1999/XSL/Transform" version="1.0"><xsl:template match="/"><ok><xsl:value-of select="folio/amount"/></ok></xsl:template></xsl:stylesheet>'))
assert xml(node).getroot().text=='15.00'
xml_link=subprocess.check_output(['ldd',etree.__file__],text=True)
assert 'libxml2.so.16' in xml_link
(out/'lxml-linkage.txt').write_text(xml_link)
image=np.arange(64*48*3,dtype=np.uint8).reshape(48,64,3)
ok,buf=cv2.imencode('.png',image);assert ok
decoded=cv2.imdecode(buf,cv2.IMREAD_COLOR);assert np.array_equal(image,decoded)
cap=cv2.VideoCapture(str(work/'test.mp4'),cv2.CAP_FFMPEG)
assert cap.isOpened() and cap.getBackendName()=='FFMPEG'
frames=0
while True:
    ok,frame=cap.read()
    if not ok: break
    assert frame.shape==(48,64,3)
    frames+=1
    assert frames<=10
cap.release();assert frames==10
cvpath=pathlib.Path(cv2.__file__)
if cvpath.suffix!='.so':
    paths=list(cvpath.parent.glob('cv2*.so'));assert len(paths)==1;cvpath=paths[0]
links=subprocess.check_output(['ldd',str(cvpath)],text=True)
(out/'opencv-linkage.txt').write_text(links)
(out/'opencv-build-information.txt').write_text(cv2.getBuildInformation())
assert 'libavcodec.so' in links and 'libavformat.so' in links
report={'classification':'SCOPED_UBUNTU_PYTHON_CODEC_FUNCTIONS','lxml_version':etree.LXML_VERSION,'libxml_runtime':etree.LIBXML_VERSION,'libxml_compiled':etree.LIBXML_COMPILED_VERSION,'opencv':cv2.__version__,'png_roundtrip':'PASS','ffmpeg_video_frames':frames,'release_authorized':False}
(out/'python-codec.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
PY
node - <<'JS' > "$out/node-native.json"
const assert=require('node:assert/strict'), crypto=require('node:crypto');
const expected='2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824';
assert.equal(crypto.createHash('sha256').update('hello').digest('hex'),expected);
console.log(JSON.stringify({classification:'SCOPED_NODE_NATIVE_CRYPTO',versions:process.versions,sha256:'PASS',frappe_assets:'NOT_RUN',release_authorized:false}));
JS
mkdir "$work/source"
printf '%s\n' 'synthetic invoice 15.00 USD' > "$work/source/folio.txt"
cp "$work/test.mp4" "$work/source/codec.mp4"
python3.14 -c 'import secrets;print(secrets.token_urlsafe(32))' > "$work/restic-password"
export RESTIC_PASSWORD_FILE="$work/restic-password"
restic -r "$work/backup" init > "$out/restic-init.txt"
restic -r "$work/backup" backup "$work/source" > "$out/restic-backup.txt"
restic -r "$work/backup" check --read-data > "$out/restic-check.txt"
restic -r "$work/backup" restore latest --target "$work/restored" > "$out/restic-restore.txt"
cmp "$work/source/folio.txt" "$work/restored$work/source/folio.txt"
cmp "$work/source/codec.mp4" "$work/restored$work/source/codec.mp4"
printf '%s\n' '{"classification":"SCOPED_ENCRYPTED_BACKUP_RESTORE","same_version":"PASS","cross_version":"NOT_RUN","independent_scanners":"NOT_RUN","release_authorized":false}' > "$out/restic-summary.json"
