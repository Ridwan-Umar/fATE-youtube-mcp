"""Repository checks run by CI and ``local-check``: secrets, skills, brain notes and ADRs.

    uv run --locked python scripts/check_repository.py            # every check
    uv run --locked python scripts/check_repository.py secrets    # one or more checks
    uv run --locked python scripts/check_repository.py --strict   # also require all 5 skills

Checks
------

``secrets``  Tracked files must not contain credential-shaped strings (Google API keys,
             OAuth client secrets, access/refresh tokens, private keys, GitHub tokens) and
             must not include local credential or database files. A line containing
             ``secret-scan: allow`` is skipped; use it only for documented fake values.
``skills``   Each ``skills/<name>/SKILL.md`` has YAML frontmatter whose ``name`` equals the
             directory, is lowercase kebab-case (at most 64 characters) and has a nonempty
             ``description`` (at most 1024 characters). The body cites at least one brain
             note that exists. A skill directory without SKILL.md is a warning, or an error
             with ``--strict`` (use strict mode for the final submission check).
``brain``    Notes under ``brain/{inbox,projects,areas,resources,archive}`` have frontmatter
             with ``title``, ``author``, ``date`` (YYYY-MM-DD), ``type``, ``source`` and
             ``related_requirements``. Every ``[[wikilink]]`` and relative Markdown link in
             the brain vault resolves.
``adrs``     Each ``docs/adr/*.md`` cites at least one brain note that exists.

Exit status is 0 when no check reports an error, 1 otherwise. Output goes to standard
output, one line per finding, then one summary line per check. Uses only the standard
library, so it runs before or without ``uv sync``.

The frontmatter reader supports the subset the project uses (``key: value``,
``key: [a, b]`` and ``key:`` followed by ``- item`` lines). It is not a full YAML parser.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_SKILLS = (
    "brain-ingest",
    "brain-query",
    "brain-refine",
    "local-check",
    "video-to-playlist",
)
NOTE_FOLDERS = ("inbox", "projects", "areas", "resources", "archive")
NOTE_KEYS = ("title", "author", "date", "type", "source", "related_requirements")
SKILL_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]")
MD_LINK = re.compile(r"\[[^\]]*\]\(<?([^)>\s]+)>?\)")
ALLOW = "secret-scan: allow"

SECRET_PATTERNS = {
    "Google API key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "Google OAuth client secret": re.compile(r"GOCSPX-[0-9A-Za-z_\-]{20,}"),
    "Google OAuth access token": re.compile(r"ya29\.[0-9A-Za-z_\-]{20,}"),
    "Google OAuth refresh token": re.compile(r"1//0[0-9A-Za-z_\-]{30,}"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"),
    "GitHub token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})"),
}
FORBIDDEN_FILES = (
    (re.compile(r"(^|/)\.env(\.(?!example$)[^/]+)?$"), "environment file"),
    (re.compile(r"(^|/)(client_secret[^/]*|credentials|tokens?)\.json$"), "credential file"),
    (re.compile(r"\.token\.json$"), "stored OAuth token"),
    (re.compile(r"\.(sqlite3?|db)(-[a-z]+)?$"), "local database"),
)
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".docx", ".whl", ".gz", ".zip"}


@dataclass
class Report:
    check: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    examined: int = 0

    @property
    def passed(self) -> bool:
        return not self.errors

    def lines(self) -> list[str]:
        out = [f"ERROR   [{self.check}] {e}" for e in self.errors]
        out += [f"WARNING [{self.check}] {w}" for w in self.warnings]
        status = "PASS" if self.passed else "FAIL"
        out.append(
            f"{status:7} [{self.check}] {self.examined} examined, "
            f"{len(self.errors)} error(s), {len(self.warnings)} warning(s)"
        )
        return out


# Helpers


def tracked_files(root: Path) -> list[str]:
    """Paths Git would commit (tracked plus untracked, not ignored), POSIX-style."""
    try:
        result = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=root,
            capture_output=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        skip = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", "dist"}
        return sorted(
            p.relative_to(root).as_posix()
            for p in root.rglob("*")
            if p.is_file() and not skip & set(p.relative_to(root).parts)
        )
    names = {n for n in result.stdout.decode("utf-8").split("\0") if n}
    return sorted(n for n in names if (root / n).is_file())


def read_frontmatter(text: str) -> dict[str, object] | None:
    """Parse the leading ``---`` block; None if absent or unterminated."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    try:
        end = next(i for i, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration:
        return None
    data: dict[str, object] = {}
    key: str | None = None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"\s+-\s*(.*)$", line)
        if item and key is not None:
            current = data.get(key)
            if not isinstance(current, list):
                current = []
            current.append(_scalar(item.group(1)))
            data[key] = current
            continue
        pair = re.match(r"([A-Za-z_][\w-]*)\s*:\s*(.*)$", line)
        if not pair:
            continue
        key, value = pair.group(1), pair.group(2).strip()
        if value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            data[key] = [_scalar(v) for v in inner.split(",")] if inner else []
        elif value in ("", ">", "|", ">-", "|-"):
            data[key] = "" if value == "" else value
        else:
            data[key] = _scalar(value)
    return data


def _scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def note_names(root: Path) -> set[str]:
    brain = root / "brain"
    return {p.stem for p in brain.rglob("*.md")} if brain.is_dir() else set()


def cited_notes(text: str, source: Path, root: Path) -> list[str]:
    """Brain notes the text cites by wikilink or by a relative link into brain/."""
    names = note_names(root)
    found = [n.strip() for n in WIKILINK.findall(text) if n.strip() in names]
    for target in MD_LINK.findall(text):
        if "://" in target or target.startswith("#"):
            continue
        path = (source.parent / target.split("#", 1)[0]).resolve()
        try:
            relative = path.relative_to((root / "brain").resolve())
        except ValueError:
            continue
        if path.is_file() and path.suffix == ".md":
            found.append(relative.as_posix())
    return found


# Checks


def check_secrets(root: Path) -> Report:
    report = Report("secrets")
    for name in tracked_files(root):
        report.examined += 1
        for pattern, kind in FORBIDDEN_FILES:
            if pattern.search(name):
                report.errors.append(f"{name}: {kind} must not be committed")
        path = root / name
        if path.suffix.lower() in BINARY_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if ALLOW in line:
                continue
            for kind, pattern in SECRET_PATTERNS.items():
                if pattern.search(line):
                    # Never echo the matched value.
                    report.errors.append(f"{name}:{number}: possible {kind}")
    return report


def check_skills(root: Path, *, strict: bool = False) -> Report:
    report = Report("skills")
    skills_dir = root / "skills"
    present = sorted(p for p in skills_dir.iterdir() if p.is_dir()) if skills_dir.is_dir() else []
    for expected in REQUIRED_SKILLS:
        if not (skills_dir / expected / "SKILL.md").is_file():
            message = f"skills/{expected}/SKILL.md is missing (required skill)"
            (report.errors if strict else report.warnings).append(message)
    for directory in present:
        skill = directory / "SKILL.md"
        if not skill.is_file():
            if directory.name not in REQUIRED_SKILLS:
                report.warnings.append(f"skills/{directory.name}/ has no SKILL.md")
            continue
        report.examined += 1
        where = f"skills/{directory.name}/SKILL.md"
        text = skill.read_text(encoding="utf-8")
        meta = read_frontmatter(text)
        if meta is None:
            report.errors.append(f"{where}: missing YAML frontmatter")
            continue
        name = meta.get("name")
        if not isinstance(name, str) or not name:
            report.errors.append(f"{where}: frontmatter 'name' is required")
        else:
            if name != directory.name:
                report.errors.append(f"{where}: name '{name}' differs from directory")
            if not SKILL_NAME.fullmatch(name) or len(name) > 64:
                report.errors.append(f"{where}: name must be lowercase kebab-case, max 64")
        description = meta.get("description")
        if not isinstance(description, str) or not description.strip():
            report.errors.append(f"{where}: frontmatter 'description' is required")
        elif len(description) > 1024:
            report.errors.append(f"{where}: description exceeds 1024 characters")
        if not cited_notes(text, skill, root):
            report.errors.append(f"{where}: cites no existing brain note")
    return report


def check_brain(root: Path) -> Report:
    report = Report("brain")
    brain = root / "brain"
    if not brain.is_dir():
        report.errors.append("brain/ is missing")
        return report
    names = note_names(root)
    for path in sorted(brain.rglob("*.md")):
        relative = path.relative_to(root).as_posix()
        parts = path.relative_to(brain).parts
        text = path.read_text(encoding="utf-8")
        report.examined += 1
        if len(parts) > 1 and parts[0] in NOTE_FOLDERS:
            meta = read_frontmatter(text)
            if meta is None:
                report.errors.append(f"{relative}: missing YAML frontmatter")
            else:
                for key in NOTE_KEYS:
                    value = meta.get(key)
                    if value in (None, "", []):
                        report.errors.append(f"{relative}: frontmatter '{key}' is required")
                date = meta.get("date")
                if isinstance(date, str) and date and not DATE.fullmatch(date):
                    report.errors.append(f"{relative}: date must be YYYY-MM-DD")
        if parts[0] == "templates":
            continue  # templates hold placeholder links
        for target in WIKILINK.findall(text):
            if target.strip() not in names:
                report.errors.append(f"{relative}: broken wikilink [[{target.strip()}]]")
        for target in MD_LINK.findall(text):
            if "://" in target or target.startswith(("#", "mailto:")):
                continue
            if not (path.parent / target.split("#", 1)[0]).exists():
                report.errors.append(f"{relative}: broken link {target}")
    return report


def check_adrs(root: Path) -> Report:
    report = Report("adrs")
    for path in sorted((root / "docs" / "adr").glob("*.md")):
        report.examined += 1
        if not cited_notes(path.read_text(encoding="utf-8"), path, root):
            report.errors.append(f"{path.relative_to(root).as_posix()}: cites no brain note")
    return report


CHECKS = {
    "secrets": lambda root, strict: check_secrets(root),
    "skills": lambda root, strict: check_skills(root, strict=strict),
    "brain": lambda root, strict: check_brain(root),
    "adrs": lambda root, strict: check_adrs(root),
}


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("checks", nargs="*", metavar="check", help=", ".join(CHECKS))
    parser.add_argument("--strict", action="store_true", help="require all five skills")
    args = parser.parse_args(argv)
    unknown = [name for name in args.checks if name not in CHECKS]
    if unknown:
        parser.error(f"unknown check(s): {', '.join(unknown)}; choose from {', '.join(CHECKS)}")
    reports = [CHECKS[name](root, args.strict) for name in (args.checks or CHECKS)]
    for report in reports:
        for line in report.lines():
            print(line)
    return 0 if all(r.passed for r in reports) else 1


if __name__ == "__main__":
    sys.exit(main())
