"""Verify the public downloads against the SHA-256 digests in the catalog."""
from hashlib import sha256
import json
from pathlib import Path
import re
from io import BytesIO
from urllib.request import urlopen
from zipfile import ZipFile

from stable import check_archive

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 16 * 1024 * 1024
PUBLIC = {"iron-chests-horizon", "baggage-horizon", "cobble-horizon", "twilight-horizon", "jei-horizon"}


def public_records():
    records = json.loads((ROOT / "releases.json").read_text(encoding="utf-8"))
    if len(records) != len(PUBLIC) or {r["repo"] for r in records} != PUBLIC:
        raise ValueError("Check the list of public projects before downloading files")
    return records


def check(repo, tag, files):
    if not re.fullmatch(r"[a-z0-9-]+-horizon", repo) or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError("Invalid repository or version")
    base = f"https://github.com/HorizonModLab/{repo}/releases/download/{tag}"
    data = {}
    for filename, digest in files.items():
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+", filename):
            raise ValueError(filename)
        with urlopen(f"{base}/{filename}", timeout=45) as response:
            raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT or sha256(raw).hexdigest() != digest:
            raise ValueError(f"{repo}: unexpected download for {filename}")
        data[filename] = raw
    bundle, = [name for name in data if name.endswith(".zip")]
    mod, = [name for name in data if name.endswith(".hmod")]
    expected = "".join(f"{files[name]}  {name}\n" for name in (bundle, mod))
    if data["SHA256SUMS"].decode() != expected:
        raise ValueError(f"{repo}: SHA256SUMS mismatch")
    with ZipFile(BytesIO(data[mod])) as native:
        if "v" + check_archive(native, mod)["version"] != tag:
            raise ValueError(f"{repo}: version mismatch")
    with ZipFile(BytesIO(data[bundle])) as archive:
        if archive.read(mod) != data[mod]:
            raise ValueError(f"{repo}: mismatched .hmod inside {bundle}")
    print(repo, tag, "verified ZIP, .hmod and SHA256SUMS", flush=True)


if __name__ == "__main__":
    for record in public_records():
        check(**record)
