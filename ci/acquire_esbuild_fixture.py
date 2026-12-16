"""Acquire and verify only the exact public publisher npm esbuild wrappers."""
import base64,hashlib,json,pathlib,tarfile,urllib.request
ROOT=pathlib.Path("esbuild-inputs")
ROOT.mkdir()
VERS="0.14.54"
EXPECTED={"esbuild":"Cy9llcy8DvET5uznocPyqL3BFRrFXSVqbgpMJ9Wz8oVjZlh/zUSNbPRbov0VX7VxN2JH1Oa0uNxZ7eLRb62pJA==","esbuild-linux-64":"EgjAgH5HwTbtNsTqQOXWApBaPVdDn7XcK+/PtJwZLT1UmpLoznPd8c5CxqsH2dQK3j05YsB3L17T8vE7cp4cCg=="}
for name,integrity in EXPECTED.items():
    url=f"https://registry.npmjs.org/{name}/-/{name}-{VERS}.tgz"
    with urllib.request.urlopen(url,timeout=60) as response:
        if response.geturl()!=url:raise ValueError("Unexpected npm redirect")
        raw=response.read(64*1024*1024+1)
    if len(raw)>64*1024*1024 or base64.b64encode(hashlib.sha512(raw).digest()).decode()!=integrity:raise ValueError("Original lock integrity mismatch")
    p=ROOT/(name+".tgz");p.write_bytes(raw)
    dest=ROOT/name;dest.mkdir()
    with tarfile.open(p) as archive:archive.extractall(dest,filter="data")
    m=json.loads((dest/"package/package.json").read_text())
    if m["name"]!=name or m["version"]!=VERS:raise ValueError("Publisher package identity mismatch")
