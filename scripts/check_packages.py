"""Check the exact artifacts in six local checkouts and generate SHA256SUMS."""
from hashlib import sha256
from pathlib import Path, PurePosixPath
import argparse
from io import BytesIO
import json
import subprocess
import tomllib
from zipfile import ZipFile

from check_sources import PARENT, PROJECTS, LOCAL, SENSITIVE


def verify_files(archive):
    names = archive.namelist()
    assert len(names) == len(set(names)) and not archive.testzip()
    for name in names:
        path = PurePosixPath(name)
        assert not path.is_absolute() and ".." not in path.parts and "\\" not in name
        assert not {".git", ".horizon", "target", "__pycache__"}.intersection(path.parts)
        assert path.suffix not in {".jar", ".pem", ".key", ".dll", ".exe", ".so", ".log", ".zip"}
        assert not path.name.startswith(".env")
        raw = archive.read(name)
        assert not SENSITIVE.search(raw), name
        if path.suffix in {".toml", ".rs", ".py", ".md", ".json"}:
            assert not LOCAL.search(raw), name
        if path.suffix == ".json":
            json.loads(raw)


def check_package(root, released=False):
    meta = tomllib.loads((root / "horizon-mod.toml").read_text(encoding="utf-8"))
    folder = root / "target/horizon-mod"
    mod = folder / (meta["id"] + ".hmod")
    bundle, = folder.glob(f"*-{meta['version']}-Windows.zip")
    tag = "v" + meta["version"]
    if released:
        rows = json.loads((PARENT/"horizon-mods/releases.json").read_bytes())
        row, = [r for r in rows if r["repo"] == root.name and r["tag"] == tag]
        for path in (mod, bundle, folder/"SHA256SUMS"):
            assert sha256(path.read_bytes()).hexdigest() == row["files"][path.name], path.name
        tree = subprocess.check_output(["git", "-C", str(root), "archive", "--format=zip", tag])
        with ZipFile(BytesIO(tree)) as archive:
            tagged = {n: archive.read(n) for n in archive.namelist() if not n.endswith("/")}

    def expected(name):
        return tagged[name] if released else (root / name).read_bytes()

    with ZipFile(mod) as inner, ZipFile(bundle) as outer:
        verify_files(outer)
        verify_files(inner)
        assert outer.read(mod.name) == mod.read_bytes()
        files = {"Cargo.toml", "horizon-mod.toml"}
        if released:
            files.update(n for n in tagged if n.startswith(("assets/", "data/", "src/")))
        else:
            for path in ("assets", "data", "src"):
                files.update(p.relative_to(root).as_posix() for p in (root/path).rglob("*") if p.is_file())
        assert files.issubset(inner.namelist())
        assert json.loads(inner.read("uses.json"))["made_for"] == meta["native"]["horizon"]
        for name in inner.namelist():
            if name == "uses.json":
                continue
            # The full release is hash-pinned above. Imported Borya resources
            # are deliberately absent from the source repository.
            if released and meta["id"] == "borya_world" and (
                name in {"src/lines.rs", "assets/borya_world/sounds.json"} or
                name.startswith(("assets/borya_world/textures/", "assets/borya_world/sounds/"))
            ):
                continue
            assert inner.read(name) == expected(name), name
        if meta["id"] == "borya_world":
            assert outer.read("BORYA-LICENSE.txt") == expected("docs/BORYA-LICENSE.txt")
            assert b"https://borya.world/" in inner.read("README.md")
            assert b"Team Desiignerskii" in outer.read("WINDOWS.md")
            assert {"src/lines.rs", "assets/borya_world/sounds.json"}.issubset(inner.namelist())
            assert sum(s.endswith(".png") for s in inner.namelist()) == 20
            assert sum(s.endswith(".ogg") for s in inner.namelist()) == 14
        for key, source, target in (("iron_chests", "LICENSE", "GPL-3.0.txt"),
                                    ("cobble_horizon", "COPYING.LESSER", "LGPL-2.1.txt")):
            if key == meta["id"]:
                assert outer.read(target) == expected(source)
    sums = "".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in (bundle, mod))
    if released:
        assert (folder/"SHA256SUMS").read_text(encoding="utf-8") == sums
    else:
        (folder/"SHA256SUMS").write_text(sums, encoding="utf-8", newline="\n")
    print(f"{root.name} | {bundle.name} | {len(files)} source and content files")


def check_history(root):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args])
    if not git("rev-list", "--all"):
        return
    for line in git("rev-list", "--objects", "--all").splitlines():
        obj, _, name = line.partition(b" ")
        if git("cat-file", "-t", obj).strip() != b"blob":
            continue
        data = git("cat-file", "blob", obj)
        assert not SENSITIVE.search(data) and not LOCAL.search(data), name
        assert not name.endswith((b".jar", b".hmod", b".zip", b".env", b".pem", b".key")), name


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--released", action="store_true",
                        help="check published digests and tagged sources without writing checksums")
    args = parser.parse_args()
    for project in PROJECTS:
        root = PARENT / (project + "-horizon")
        check_history(root)
        check_package(root, args.released)
