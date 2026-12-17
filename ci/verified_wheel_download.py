"""Exact wheel transfer primitive; caller supplies the authenticated response."""
import hashlib


def download(target, row, open_stream):
    size = 0
    digest = hashlib.sha256()
    with open_stream() as stream, target.open("xb") as dest:
        while chunk := stream.read(1024 * 1024):
            size += len(chunk)
            if size > row["size"]:
                raise ValueError("Wheel exceeds declared size")
            digest.update(chunk)
            dest.write(chunk)
    if size != row["size"] or digest.hexdigest() != row["sha256"]:
        raise ValueError("Wheel digest mismatch")
