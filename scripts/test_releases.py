"""Compile trusted release payloads against a clean, pinned Horizon source tree."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib
from urllib.request import urlopen
from zipfile import ZipFile

from check_downloads import LIMIT, ROOT

PIN = "f4216ecd81025f6749d16a7eeee58aed6bc058a5"


def run(cwd, *args):
    subprocess.run(args, cwd=cwd, check=True)


def payload(record, local):
    name, = [f for f in record["files"] if f.endswith(".hmod")]
    repo, tag = record["repo"], record["tag"]
    if local:
        raw = (ROOT.parent / repo / "target/horizon-mod" / name).read_bytes()
    else:
        address = f"https://github.com/HorizonModLab/{repo}/releases/download/{tag}/{name}"
        with urlopen(address, timeout=60) as response:
            raw = response.read(LIMIT + 1)
    if len(raw) > LIMIT or sha256(raw).hexdigest() != record["files"][name]:
        raise ValueError(f"{name} checksum mismatch")
    with ZipFile(BytesIO(raw)) as z:
        manifest = tomllib.loads(z.read("horizon-mod.toml").decode())
        if manifest["native"]["horizon"] != PIN or tag != "v" + manifest["version"]:
            raise ValueError(f"{name} pin or version mismatch")
    return name, raw


def verify(work, engine, local):
    os.environ["CARGO_TARGET_DIR"] = str(work / "build")
    checker = work / "checker"
    checker.mkdir()
    (checker / "upstream").symlink_to(engine, target_is_directory=True)
    (checker / "Cargo.toml").write_text(
        '[package]\nname = "verify-package"\nversion = "0.1.0"\nedition = "2024"\n'
        '[dependencies]\nhorizon-mod-package = { path = "upstream/crates/horizon-mod-package" }\n'
    )
    (checker / "src").mkdir()
    shutil.copy(ROOT / "scripts/verify_package.rs", checker / "src/main.rs")
    records = json.loads((ROOT / "releases.json").read_text())
    archives = []
    for record in records:
        name, raw = payload(record, local)
        path = work / name
        path.write_bytes(raw)
        archives.append(path)
    run(checker, "cargo", "run", "--quiet", "--", *map(str, archives))
    project = work / "project"
    for path in archives:
        print("Checking", path.name, flush=True)
        project.mkdir()
        with ZipFile(path) as z:
            for info in z.infolist():
                parts = Path(info.filename).parts
                if not parts or parts[0] not in {"Cargo.toml", "src", "data", "assets", "horizon-mod.toml"}:
                    continue
                if ".." in parts or "\\" in info.filename:
                    raise ValueError(info.filename)
                z.extract(info, project)
        sdk = project / ".horizon/sdk"
        sdk.mkdir(parents=True)
        (sdk / "api").symlink_to(engine, target_is_directory=True)
        run(project, "cargo", "fmt", "--check")
        run(project, "cargo", "build", "--lib")
        run(project, "cargo", "test", "--lib", "--locked")
        run(project, "cargo", "clippy", "--locked", "--all-targets", "--", "-D", "warnings")
        shutil.rmtree(project)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("horizon", type=Path)
    parser.add_argument("--local", action="store_true", help="use sibling builds with identical hashes")
    opts = parser.parse_args()
    engine = opts.horizon.resolve()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=engine, text=True).strip()
    if commit != PIN:
        raise SystemExit(f"Check out Horizon {PIN}")
    run(engine, "git", "diff", "--quiet", "HEAD", "--")
    with tempfile.TemporaryDirectory() as temp:
        verify(Path(temp), engine, opts.local)
