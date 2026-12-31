"""Scan source files or the exact Git index, never print matched text."""
import argparse
from pathlib import Path, PurePosixPath
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 10 * 1024 * 1024
SKIP = {".git", "__pycache__", ".pytest_cache", "build", ".venv"}
TEXT = {".py", ".toml", ".md", ".json", ".yaml", ".yml", ".ps1", ".sh", ".css", ".html", ".js"}
RULES = {
    "absolute path": re.compile(r"(?i)(?:\b[a-z]:[\\/]|/(?:home|Users|mnt|tmp)/[^\s/]+/)"),
    "credential": re.compile(r"(?i)(?:-----BEGIN [A-Z ]*PRIVATE KEY|(?:api[_-]?key|password|token)\s*[:=]\s*['\x22]?[a-z0-9_.-]{12,}|gh[pousr]_[a-z0-9]{25,}|sk-[a-z0-9_-]{20,})"),
    "private data": re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?<!\d)1[3-9]\d{9}(?!\d)|[0-9a-f]{2}-course-\d{4}|核听[原]文|人工核听[稿]"),
}


def inspect(name, content):
    path = PurePosixPath(name)
    issues = []
    if path.name not in {".gitignore", "LICENSE", "NOTICE"} and path.suffix.lower() not in TEXT:
        issues.append("unapproved file type")
    if path.name.lower() == "project.yaml" or {"sources", "runs", "workspace", "backups"} & set(name.lower().split("/")):
        issues.append("course or workspace data")
    if content is None or len(content) > LIMIT:
        return issues + ["over 10 MiB"]
    if b"\0" in content or content.startswith(b"version https://git-lfs."):
        return issues + ["binary or LFS pointer"]
    try:
        data = content.decode("utf8")
    except UnicodeDecodeError:
        return issues + ["not UTF-8"]
    for label, rule in RULES.items():
        scanned = data
        # A legacy CSV column lookup is code. Keep matching the label in
        # actual records, comments, literals and all other files.
        if label == "private data" and name == "src/dharma_scribe/review/legacy.py":
            scanned = re.sub(r'r\["独立核听[原]文"\]', 'r["field"]', data)
        if rule.search(name) or rule.search(scanned):
            issues.append(label)
    return issues


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def candidates(index):
    if index:
        if git("rev-parse", "--show-prefix").strip():
            raise ValueError("run from a standalone software repository")
        for entry in git("ls-files", "--stage", "-z").split(b"\0"):
            if not entry:
                continue
            info, raw = entry.split(b"\t", 1)
            mode, oid, stage = info.split()
            name = raw.decode("utf8")
            if mode not in (b"100644", b"100755") or stage != b"0":
                raise ValueError(f"unsupported index entry {name}")
            size = int(git("cat-file", "-s", oid.decode()))
            yield name, size, git("cat-file", "blob", oid.decode()) if size <= LIMIT else None
    else:
        for p in ROOT.rglob("*"):
            rel = p.relative_to(ROOT)
            if any(x in SKIP or x.endswith(".egg-info") for x in rel.parts):
                continue
            if p.is_symlink() or getattr(p, "is_junction", lambda: False)():
                raise ValueError(f"link {rel}")
            if p.is_file():
                size = p.stat().st_size
                yield rel.as_posix(), size, p.read_bytes() if size <= LIMIT else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", action="store_true", help="scan all staged blobs instead of source tree")
    args = parser.parse_args()
    count = total = 0
    largest = (0, "")
    failed = False
    try:
        for name, size, data in candidates(args.index):
            total += size
            count += 1
            largest = max(largest, (size, name))
            issues = inspect(name, data)
            if issues:
                failed = True
                print(name, ", ".join(issues))
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        print("Scan incomplete", e)
        return 2
    print(f"{count} files, {total} bytes, largest {largest}")
    if total > 30 * 1024 * 1024:
        print("Over initial 30 MiB budget")
        failed = True
    return int(failed or not count)


if __name__ == "__main__":
    raise SystemExit(main())
