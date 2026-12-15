"""Compile trusted release payloads against a clean, pinned Horizon source tree."""
import argparse
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

from check_downloads import LIMIT, ROOT, public_records
from stable import PIN, check_archive, verify_api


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
        manifest = check_archive(z, name)
        if tag != "v" + manifest["version"]:
            raise ValueError(f"{name} pin or version mismatch")
    return name, raw


def verify(work, engine, local, source):
    verify_api(source)
    api = work / "api"
    with tarfile.open(source, "r:xz") as archive:
        archive.extractall(api, filter="data")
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
    records = public_records()
    archives = []
    for record in records:
        name, raw = payload(record, local)
        path = work / name
        path.write_bytes(raw)
        archives.append(path)
    run(checker, "cargo", "run", "--quiet", "--", *map(str, archives))
    # Keep the three interacting payloads for a joint input test.
    clients = {"iron_chests": "iron-chests-horizon", "baggage": "baggage-horizon", "jei": "jei-horizon"}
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
        (sdk / "api").symlink_to(api, target_is_directory=True)
        run(project, "cargo", "fmt", "--check")
        run(project, "cargo", "build", "--lib")
        # Enable test helpers for these commands only. A packaged feature request
        # makes Launcher 0.2.110 reject the mod before it reaches rustc.
        test_features = ("--features", "horizon-mod-api/testing")
        run(project, "cargo", "test", "--lib", "--locked", *test_features)
        run(project, "cargo", "clippy", "--locked", "--all-targets", *test_features, "--", "-D", "warnings")
        alias = path.stem.removesuffix("_horizon")
        if alias in clients:
            # After the unmodified package passes, point the scratch manifests at
            # one SDK path. Separate symlink paths can give Cargo distinct crate IDs.
            manifest = project / "Cargo.toml"
            manifest.write_text(manifest.read_text().replace('".horizon/sdk/api/', '"../api/'))
            project.rename(work / alias)
        else:
            shutil.rmtree(project)

    # Exercise all three clients in one registry.
    (work / "Cargo.toml").write_text(
        '[package]\nname = "test-containers"\nversion = "0.1.0"\nedition = "2024"\n'
        '[dependencies]\n'
        'horizon-mod-api = { path = "api/crates/horizon-mod-api", features = ["testing"] }\n'
        + "".join(f'{name} = {{ package = "{package}", path = "{name}" }}\n'
                  for name, package in clients.items())
    )
    (work / "src").mkdir()
    shutil.copy(ROOT / "scripts/test_containers.rs", work / "src/main.rs")
    run(work, "cargo", "run", "--quiet")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("horizon", type=Path)
    parser.add_argument("--api-source", type=Path, required=True, help="official api-source.tar.xz")
    parser.add_argument("--local", action="store_true", help="use sibling builds with identical hashes")
    opts = parser.parse_args()
    engine = opts.horizon.resolve()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=engine, text=True).strip()
    if commit != PIN:
        raise SystemExit(f"Check out Horizon {PIN}")
    run(engine, "git", "diff", "--quiet", "HEAD", "--")
    with tempfile.TemporaryDirectory() as temp:
        verify(Path(temp), engine, opts.local, opts.api_source)
