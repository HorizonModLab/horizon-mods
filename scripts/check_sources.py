"""Inspect sibling repositories without staging files or following SDK links."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib

PARENT = Path(__file__).resolve().parents[2]
PROJECTS = ("iron-chests", "cobble", "baggage", "jei", "twilight", "borya")
SKIP = {"target", ".horizon", ".git", "__pycache__", "node_modules", ".venv"}
PRIVATE = {".jar", ".zip", ".hmod", ".key", ".pem", ".p12", ".pyc", ".log", ".dll", ".so", ".exe"}
# Report only the path and rule, never the matching text.
SENSITIVE = re.compile(rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|github_pat_[A-Za-z0-9_]{40,}|gh[pousr]_[A-Za-z0-9]{35,}|AKIA[A-Z0-9]{16}")
LOCAL = re.compile(rb"(?<![A-Za-z0-9_])/home/[^/\s]+/|/Users/[^/\s]+/|[A-Za-z]:\\Users\\[^\\\s]+\\")


def check(root):
    git = ["git", "-C", str(root)]
    if Path(subprocess.check_output(git + ["rev-parse", "--show-toplevel"], text=True).strip()).resolve() != root.resolve():
        raise ValueError("expected a standalone Git repository")
    names = set(subprocess.check_output(git + ["ls-files", "-z", "--cached", "--others", "--exclude-standard"]).decode().split("\0")) - {""}
    problems = []
    for name in sorted(names):
        p = root / name
        if SKIP.intersection(Path(name).parts) or p.suffix.lower() in PRIVATE or (
            (p.name == ".env" or p.name.startswith(".env.")) and p.name != ".env.example"
        ):
            problems.append(f"local file: {name}")
            continue
        if p.is_symlink() or not p.is_file() or root.resolve() not in p.resolve().parents:
            problems.append(f"link or missing file: {name}")
            continue
        content = p.read_bytes()
        if SENSITIVE.search(content):
            problems.append(f"possible credential: {name}")
        if p.suffix in {".rs", ".toml", ".py", ".md", ".json"} and LOCAL.search(content):
            problems.append(f"local path: {name}")
        if p.suffix == ".json":
            try:
                json.loads(content)
            except ValueError:
                problems.append(f"invalid JSON: {name}")
    for name in ("Cargo.toml", "horizon-mod.toml", ".gitignore", "README.md", "src/lib.rs"):
        if name not in names:
            problems.append(f"missing: {name}")
    package = tomllib.loads((root / "Cargo.toml").read_text(encoding="utf-8"))["package"]
    mod = tomllib.loads((root / "horizon-mod.toml").read_text(encoding="utf-8"))
    if package["version"] != mod["version"]:
        problems.append("version mismatch")
    if mod["id"] == "borya_world":
        for name in ("README.md", "docs/WINDOWS.md"):
            doc = (root / name).read_text(encoding="utf-8")
            if not all(s in doc for s in ("Team Desiignerskii", "https://borya.world/")):
                problems.append(f"missing original credits: {name}")
        for name in names:
            if name in {"src/lines.rs", "assets/borya_world/sounds.json"} or name.startswith(
                ("assets/borya_world/textures/", "assets/borya_world/sounds/")
            ):
                problems.append(f"original asset in source tree for Git: {name}")
    print(f"{root.name} {mod['version']} | {len(names)} files | {len(problems)} findings")
    for item in sorted(problems):
        print(f"  {item}")
    return len(problems)


if __name__ == "__main__":
    failed = False
    for project in PROJECTS:
        try:
            if check(PARENT / (project + "-horizon")):
                failed = True
        except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
            print(f"{project}: {error}", file=sys.stderr)
            failed = True
    sys.exit(int(failed))
