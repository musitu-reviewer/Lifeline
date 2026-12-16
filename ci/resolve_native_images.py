"""Resolve historical publisher image tags to verified immutable linux/amd64 digests.
Public Docker Hub reads only; no publishing, runtime startup or release decision.
"""
import hashlib
import json
import pathlib
import re
import urllib.parse
import urllib.request

CANDIDATES = {
    'erpnext': ('frappe/erpnext', 'v16.63.0'),
    'mariadb': ('library/mariadb', '11.8.10'),
    'redis': ('library/redis', '6.2.24-alpine'),
}
ACCEPT = ', '.join(('application/vnd.oci.image.index.v1+json',
                   'application/vnd.docker.distribution.manifest.list.v2+json',
                   'application/vnd.oci.image.manifest.v1+json',
                   'application/vnd.docker.distribution.manifest.v2+json'))
DIGEST = re.compile(r'sha256:[0-9a-f]{64}\Z')
MAX_MANIFEST = 8*1024*1024


def verified_json(raw, digest):
    if not isinstance(digest,str) or not DIGEST.fullmatch(digest) or 'sha256:'+hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError('Registry manifest digest mismatch')
    value=json.loads(raw)
    if not isinstance(value,dict): raise ValueError('Invalid registry JSON')
    return value


def select_amd64(index):
    choices=[x['digest'] for x in index['manifests'] if x.get('platform',{}).get('os')=='linux' and x.get('platform',{}).get('architecture')=='amd64' and x.get('platform',{}).get('variant') in (None,'','v1')]
    if len(choices)!=1 or not DIGEST.fullmatch(choices[0]):
        raise ValueError('Unambiguous linux/amd64 manifest required')
    return choices[0]


def bounded_read(request):
    with urllib.request.urlopen(request,timeout=30) as response:
        raw=response.read(MAX_MANIFEST+1)
        if len(raw)>MAX_MANIFEST: raise ValueError('Registry response too large')
        return raw,response.headers


def resolve(repository,tag):
    # Fixed publisher namespaces from the recovered engineering evidence.
    if (repository,tag) not in CANDIDATES.values(): raise ValueError('Unexpected publisher image')
    params=urllib.parse.urlencode({'service':'registry.docker.io','scope':f'repository:{repository}:pull'})
    raw,_=bounded_read(urllib.request.Request('https://auth.docker.io/token?'+params))
    token=json.loads(raw)['token']
    def fetch(reference):
        request=urllib.request.Request(f'https://registry-1.docker.io/v2/{repository}/manifests/{reference}',headers={'Accept':ACCEPT,'Authorization':'Bearer '+token})
        body,headers=bounded_read(request)
        digest=headers.get('Docker-Content-Digest')
        if reference.startswith('sha256:') and reference!=digest: raise ValueError('Registry returned another manifest')
        return digest,verified_json(body,digest)
    index_digest,index=fetch(tag)
    if 'manifests' not in index:
        # An image manifest alone does not establish platform. Fail closed.
        raise ValueError('Publisher platform index required for exact platform lock')
    manifest_digest=select_amd64(index)
    actual,manifest=fetch(manifest_digest)
    if actual!=manifest_digest or manifest.get('schemaVersion')!=2: raise ValueError('Invalid image manifest')
    config=manifest['config']['digest'];layers=[x['digest'] for x in manifest['layers']]
    if not DIGEST.fullmatch(config) or not layers or any(not DIGEST.fullmatch(x) for x in layers):
        raise ValueError('Invalid config or layer digest')
    return {'tag':f'docker.io/{repository}:{tag}','platform':'linux/amd64','index_digest':index_digest,
            'manifest_digest':manifest_digest,'image':f'docker.io/{repository}@{manifest_digest}',
            'config_digest':config,'layer_digests':layers}


def main():
    out=pathlib.Path('foundation-evidence');out.mkdir(exist_ok=True)
    report={'classification':'PUBLISHER_IMAGE_MANIFEST_LOCK_ONLY','images':{},'release_authorized':False,'native_acceptance':'NOT_RUN'}
    for name,(repo,tag) in CANDIDATES.items():
        report['images'][name]=resolve(repo,tag)
        (out/'native-image-lock.json').write_text(json.dumps(report,indent=2)+'\n')
        print(name,report['images'][name]['image'],flush=True)
    print('All three platform manifests verified; native runtime not executed.')

if __name__=='__main__':main()
