"""Fail closed unless dynamically linked codecs belong to the distribution."""
import re
from pathlib import PurePosixPath

REQUIRED = {'libavcodec', 'libavformat', 'libavutil', 'libswscale'}
CODEC = re.compile(r'^(lib(?:avcodec|avformat|avutil|avfilter|avdevice|swscale|swresample|postproc))(?:-[A-Za-z0-9_]+)?\.so(?:\.[0-9]+)*$')

def verify(links, owners, bundled_paths):
    if any(CODEC.fullmatch(PurePosixPath(p).name) for p in bundled_paths):
        raise ValueError('Bundled codec library remains in candidate')
    families = set()
    verified = []
    for name, location in links.items():
        match = CODEC.fullmatch(name)
        if not match:
            continue
        family = match.group(1)
        path = PurePosixPath(location)
        if path.parent not in (PurePosixPath('/usr/lib/x86_64-linux-gnu'), PurePosixPath('/lib/x86_64-linux-gnu')):
            raise ValueError('Codec is not in distribution library directory')
        if not re.fullmatch(re.escape(family) + r'\.so\.[0-9]+(?:\.[0-9]+)*', path.name):
            raise ValueError('Unexpected codec file name')
        owner = owners.get(location, '').split(':', 1)[0]
        if not re.fullmatch(re.escape(family) + r'[0-9]+(?:t64)?', owner):
            raise ValueError('Codec package ownership is missing or incorrect')
        families.add(family)
        verified.append(name)
    if not REQUIRED.issubset(families):
        raise ValueError('Required dynamic codec families missing')
    return sorted(verified)
