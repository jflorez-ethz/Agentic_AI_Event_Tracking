"""List CHAD_Videos.zip entries by reading only its central directory with HTTP range requests.

    .venv/bin/python -I experiments/cv_filter/chad_zipindex.py auto data/chad/videos_zip_index.json
"""
import io, json, sys, urllib.request, zipfile


class RangeFile(io.RawIOBase):
    def __init__(self, url, size):
        self.url, self.size, self.pos, self.fetched = url, size, 0, 0

    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos

    def seek(self, off, whence=0):
        self.pos = {0: off, 1: self.pos + off, 2: self.size + off}[whence]
        return self.pos

    def readinto(self, buf):
        n = len(buf)
        if n == 0 or self.pos >= self.size:
            return 0
        end = min(self.size, self.pos + n) - 1
        req = urllib.request.Request(self.url, headers={"Range": f"bytes={self.pos}-{end}", "User-Agent": "curl/8"})
        data = urllib.request.urlopen(req, timeout=60).read()
        buf[:len(data)] = data
        self.pos += len(data)
        self.fetched += len(data)
        return len(data)


FILE_ID = "13am4hfhicErcozAYgkmQm02_K-cCmtkQ"  # CHAD_Videos.zip, main link of the CHAD README
SIZE = 87967801766


def drive_url(file_id=FILE_ID):
    """Google Drive's direct URL for a large file, after its virus-scan confirmation page (fresh uuid each call)."""
    import re
    page = urllib.request.urlopen(f"https://drive.usercontent.google.com/download?id={file_id}&export=download",
                                  timeout=60).read().decode("utf-8", "replace")
    uuid = re.search(r'name="uuid" value="([^"]*)"', page).group(1)
    return f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t&uuid={uuid}"


def main():
    url, out = (sys.argv[1] if sys.argv[1] != "auto" else drive_url()), sys.argv[2]
    size = SIZE
    f = RangeFile(url, size)
    z = zipfile.ZipFile(io.BufferedReader(f, buffer_size=1 << 20))
    rows = [{"name": i.filename, "compressed": i.compress_size, "size": i.file_size, "method": i.compress_type,
             "offset": i.header_offset, "crc": i.CRC} for i in z.infolist()]
    json.dump(rows, open(out, "w"), indent=1)
    mp4 = [r for r in rows if r["name"].endswith(".mp4") and "__MACOSX" not in r["name"]]
    print("entries", len(rows), "mp4", len(mp4), "bytes fetched to read the index", f.fetched)
    print("methods", {r["method"] for r in mp4}, "total mp4 GB", round(sum(r["compressed"] for r in mp4) / 1e9, 2))
    print(mp4[:3])


if __name__ == "__main__":
    main()
