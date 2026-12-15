"""One reviewed Stable target for local builds and published packages."""
import argparse
from hashlib import sha256
from pathlib import Path
import json
import re
import tomllib
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
TARGET = json.loads((ROOT / "stable.json").read_bytes())
PIN = TARGET["native"]["horizon"]
if (TARGET["channel"] != "Stable" or not re.fullmatch("[a-f0-9]{40}", PIN)
        or not re.fullmatch(r"\d+\.\d+\.\d+", TARGET["rust"])
        or not re.fullmatch("[a-f0-9]{64}", TARGET["api_source_sha256"])):
    raise ValueError("Invalid Stable target")


def check_manifest(manifest):
    for key in ("api", "native"):
        if manifest[key] != TARGET[key]:
            raise ValueError(f"{manifest['id']} needs {key} for Stable {PIN}")


def check_cargo(cargo, name):
    """Match Launcher 0.2.110's SDK option checks, including dev and target tables."""
    sdk = {"horizon-mod-api", "horizon-mod-points", "horizon-internals"}
    kinds = ("dependencies", "dev-dependencies", "build-dependencies",
             "dev_dependencies", "build_dependencies")
    if cargo.get("features"):
        raise ValueError(f"E_NATIVE_FEATURES: {name} declares Cargo features")
    for table in (cargo, *cargo.get("target", {}).values()):
        for kind in kinds:
            for alias, dep in table.get(kind, {}).items():
                if isinstance(dep, dict) and dep.get("package", alias) in sdk:
                    if dep.get("features") or dep.get("default-features") is False:
                        raise ValueError(f"E_NATIVE_FEATURES: {name} requests SDK options in {kind}.{alias}")


def check_archive(archive, name):
    manifest = tomllib.loads(archive.read("horizon-mod.toml").decode())
    check_manifest(manifest)
    check_cargo(tomllib.loads(archive.read("Cargo.toml").decode()), name)
    uses = json.loads(archive.read("uses.json"))
    if (name != manifest["id"] + ".hmod" or uses["schema"] != 1
            or uses["made_for"] != PIN or not uses["entries"]):
        raise ValueError(f"{name} has the wrong identity or API table for Stable {PIN}")
    return manifest


def verify_api(path):
    if sha256(path.read_bytes()).hexdigest() != TARGET["api_source_sha256"]:
        raise ValueError(f"Wrong API SDK for Stable {PIN}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("projects", nargs="*", type=Path, help="local mod folders to validate")
    args = parser.parse_args()
    for project in args.projects:
        manifest = tomllib.loads((project / "horizon-mod.toml").read_text(encoding="utf-8"))
        check_manifest(manifest)
        check_cargo(tomllib.loads((project / "Cargo.toml").read_text(encoding="utf-8")), project.name)
        sdk = project / ".horizon/sdk"
        index = json.loads((sdk / "sdk.json").read_bytes())
        if ((sdk / "build").read_text().strip() != PIN or index["build"]["commit"] != PIN
                or index["build"]["game"] != TARGET["native"]["game"]
                or index["mixins"]["rev"] != TARGET["native"]["mixins"]
                or index["content_api"] != TARGET["api"] or index["toolchain"]["rust"] != TARGET["rust"]):
            raise ValueError(f"{project} uses the wrong SDK")
        name = manifest["id"] + ".hmod"
        with ZipFile(project / "target/horizon-mod" / name) as archive:
            if check_archive(archive, name) != manifest:
                raise ValueError(f"{project} needs a rebuild")
        print(project.name, manifest["version"], "OK")
    print(f"pin={PIN}")
    print(f"rust={TARGET['rust']}")
