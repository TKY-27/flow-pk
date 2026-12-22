"""Read single files out of remote HSRD-100 archives with HTTP range requests, so a 500 MB scan is not needed to list it.

python -I pipeline/characters/hsrd.py list POSE KIND            KIND: Scan, Scan-LOD0, Scan-LOD1, Scan-LOD2, Photos
python -I pipeline/characters/hsrd.py get  POSE KIND OUTDIR [SUBSTRING]
"""
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

BASE = "https://huggingface.co/datasets/digitalrealitylab/HSRD-100/resolve/main/data"


class HttpFile(io.RawIOBase):
    def __init__(self, url):
        self.url, self.pos = url, 0
        r = urllib.request.urlopen(urllib.request.Request(url, method="HEAD"))
        self.url, self.size = r.url, int(r.headers["Content-Length"])

    def seekable(self):
        return True

    def readable(self):
        return True

    def seek(self, off, whence=0):
        self.pos = {0: 0, 1: self.pos, 2: self.size}[whence] + off
        return self.pos

    def tell(self):
        return self.pos

    def readinto(self, b):
        if self.pos >= self.size or not len(b):
            return 0
        end = min(self.size, self.pos + len(b)) - 1
        data = urllib.request.urlopen(urllib.request.Request(self.url, headers={"Range": f"bytes={self.pos}-{end}"})).read()
        b[: len(data)] = data
        self.pos += len(data)
        return len(data)


def open_zip(pose, kind):
    sub = "source" if kind in ("Photos", "RealityCapture") else "scans"
    return zipfile.ZipFile(io.BufferedReader(HttpFile(f"{BASE}/{pose.split('-')[0]}/{pose}/{sub}/{pose}-{kind}.zip"), 1 << 22))


def main():
    cmd, pose, kind, *rest = sys.argv[1:]
    z = open_zip(pose, kind)
    want = rest[1] if len(rest) > 1 else ""
    for i in z.infolist():
        if i.is_dir() or want not in i.filename:
            continue
        name = Path(i.filename).name  # flatten: archive paths are untrusted
        print(f"{i.file_size / 1e6:9.1f} MB  {name}")
        if cmd == "get":
            out = Path(rest[0]) / name
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, open(out, "wb") as dst:
                while chunk := src.read(1 << 22):
                    dst.write(chunk)


if __name__ == "__main__":
    main()
