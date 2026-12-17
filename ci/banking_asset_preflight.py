"""Sanitize bounded synthetic browser static-asset diagnostics."""
import re

_ASSET = re.compile(r"/assets/erpnext/banking/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.(?:js|css|mjs|woff2?|svg|png)\Z")

def failed_assets(rows):
    if not isinstance(rows,list) or len(rows)>1024:
        raise ValueError("Invalid bounded resource inventory")
    found=set()
    for row in rows:
        if not isinstance(row,dict):
            continue
        path,status=row.get("path"),row.get("status")
        if (isinstance(path,str) and len(path)<=256 and _ASSET.fullmatch(path)
                and type(status) is int and 400<=status<=599):
            found.add((path,status))
    return [{"path":path,"status":status} for path,status in sorted(found)]


def entry_assets(root):
    """Inventory direct entries and all emitted JS/CSS; browser still proves import execution."""
    import hashlib
    import pathlib
    from html.parser import HTMLParser
    root=pathlib.Path(root).resolve()
    index=root/"index.html"
    if not index.is_file() or index.is_symlink() or not 0<index.stat().st_size<=2*1024*1024:
        raise ValueError("Missing bounded banking index")
    class Entries(HTMLParser):
        def __init__(self):
            super().__init__(); self.paths=[]
        def handle_starttag(self,tag,attrs):
            a=dict(attrs)
            if tag=="script" and a.get("type")=="module" and "src" in a:
                self.paths.append(a["src"])
            if tag=="link" and a.get("rel") in ("stylesheet","modulepreload") and "href" in a:
                self.paths.append(a["href"])
    parsed=Entries()
    parsed.feed(index.read_text(encoding="utf-8"))
    if not 0<len(parsed.paths)<=256 or not any(isinstance(p,str) and p.endswith((".js",".mjs")) for p in parsed.paths):
        raise ValueError("Missing bounded module entry")
    paths=set(parsed.paths)
    for p in root.rglob("*"):
        if p.suffix.lower() not in (".js", ".mjs", ".css"):
            continue
        if p.is_symlink() or not p.is_file():
            raise ValueError("Invalid emitted banking code asset")
        paths.add("/assets/erpnext/banking/"+p.relative_to(root).as_posix())
        if len(paths)>256:
            raise ValueError("Too many banking code assets")
    records=[]
    for url in sorted(paths):
        if not isinstance(url,str) or len(url)>256 or not _ASSET.fullmatch(url):
            raise ValueError("Unexpected banking entry asset path")
        p=(root/url.removeprefix("/assets/erpnext/banking/")).resolve()
        if not p.is_relative_to(root) or not p.is_file() or not 0<p.stat().st_size<=64*1024*1024:
            raise ValueError("Banking entry asset missing or outside public root")
        with p.open("rb") as stream:
            records.append({"path":url,"sha256":hashlib.file_digest(stream,"sha256").hexdigest(),"bytes":p.stat().st_size})
    return records
