"""The CI repository validators in scripts/check_repository.py, on temporary trees.

Secret-shaped values are assembled at run time so this file itself never matches.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_repository.py"
_spec = importlib.util.spec_from_file_location("check_repository", SCRIPT)
checks = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = checks  # dataclasses look the module up while it executes
_spec.loader.exec_module(checks)

NOTE = """---
title: {title}
author: Kkshiteej
date: 2026-11-29
type: research
source:
  - https://example.org/reference
related_requirements: [AT-07]
---

# {title}

{body}
"""


def write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def skill(name: str, *, description="Does one thing.", body="See [[quota-note]].") -> str:
    return f"---\nname: {name}\ndescription: {description}\n---\n\n# {name}\n\n{body}\n"


@pytest.fixture
def repo(tmp_path):
    """A minimal valid tree: one note, one ADR, all five skills."""
    write(tmp_path, "brain/index.md", "# Brain\n\n- [[quota-note]]\n")
    write(tmp_path, "brain/resources/quota-note.md", NOTE.format(title="Quota", body="Text."))
    write(
        tmp_path, "docs/adr/001-x.md", "# ADR\n\nSee [note](../../brain/resources/quota-note.md)."
    )
    for name in checks.REQUIRED_SKILLS:
        write(tmp_path, f"skills/{name}/SKILL.md", skill(name))
    return tmp_path


def run(repo, *names, strict=False):
    return {name: checks.CHECKS[name](repo, strict) for name in names}


def test_valid_tree_passes_every_check_even_strict(repo, capsys):
    assert checks.main(["--strict"], root=repo) == 0
    out = capsys.readouterr().out
    assert out.count("PASS") == 4 and "FAIL" not in out


@pytest.mark.parametrize(
    "secret",
    [
        "AIza" + "B" * 35,
        "GOCSPX-" + "c" * 28,
        "ya29." + "d" * 40,
        "1//0" + "e" * 40,
        "-----BEGIN " + "PRIVATE KEY-----",
        "ghp_" + "f" * 36,
    ],
)
def test_secret_values_fail_without_echoing_them(repo, secret):
    write(repo, "src/settings.py", f'VALUE = "{secret}"\n')
    report = run(repo, "secrets")["secrets"]
    assert not report.passed
    assert report.errors[0].startswith("src/settings.py:1: possible")
    assert all(secret not in line for line in report.lines())


def test_allow_pragma_skips_a_documented_fake_value(repo):
    fake = "AIza" + "B" * 35
    write(repo, "docs/example.md", f"key = {fake}  <!-- {checks.ALLOW} -->\n")
    assert run(repo, "secrets")["secrets"].passed


@pytest.mark.parametrize(
    "name",
    [".env", ".env.local", "client_secret_123.json", "main.token.json", "data/quota.sqlite3"],
)
def test_credential_and_database_files_fail(repo, name):
    write(repo, name, "{}")
    assert not run(repo, "secrets")["secrets"].passed


def test_env_example_and_placeholders_pass(repo):
    write(repo, ".env.example", "YOUTUBE_API_KEY=\n")
    write(repo, "tests/t.py", 'token = {"client_secret": "client-secret"}\n')
    assert run(repo, "secrets")["secrets"].passed


def test_missing_skill_is_a_warning_unless_strict(repo):
    (repo / "skills/local-check/SKILL.md").unlink()
    assert run(repo, "skills")["skills"].passed
    assert run(repo, "skills")["skills"].warnings
    assert not run(repo, "skills", strict=True)["skills"].passed


@pytest.mark.parametrize(
    ("text", "fragment"),
    [
        ("# no frontmatter\n", "missing YAML frontmatter"),
        (skill("other-name"), "differs from directory"),
        (skill("local-check", description=""), "'description' is required"),
        (skill("local-check", description="x" * 1025), "exceeds 1024"),
        (skill("local-check", body="No citation."), "cites no existing brain note"),
        (skill("local-check", body="See [[missing-note]]."), "cites no existing brain note"),
    ],
)
def test_invalid_skill_metadata(repo, text, fragment):
    write(repo, "skills/local-check/SKILL.md", text)
    report = run(repo, "skills")["skills"]
    assert not report.passed
    assert any(fragment in error for error in report.errors)


def test_skill_name_must_be_kebab_case(repo):
    write(repo, "skills/Bad_Name/SKILL.md", skill("Bad_Name"))
    report = run(repo, "skills")["skills"]
    assert any("kebab-case" in error for error in report.errors)


def test_note_without_required_frontmatter_fails(repo):
    write(repo, "brain/resources/bare.md", "---\ntitle: Bare\ndate: 29-11-2026\n---\n# Bare\n")
    errors = run(repo, "brain")["brain"].errors
    for key in ("author", "type", "source", "related_requirements"):
        assert any(f"'{key}' is required" in error for error in errors)
    assert any("YYYY-MM-DD" in error for error in errors)


def test_broken_wikilinks_and_relative_links_fail(repo):
    write(repo, "brain/log.md", "# Log\n\n- [[nowhere]] and [doc](../docs/missing.md)\n")
    errors = run(repo, "brain")["brain"].errors
    assert any("[[nowhere]]" in error for error in errors)
    assert any("missing.md" in error for error in errors)


def test_wikilink_alias_and_heading_resolve(repo):
    write(repo, "brain/log.md", "# Log\n\n[[quota-note|the note]] [[quota-note#Quota]]\n")
    assert run(repo, "brain")["brain"].passed


def test_index_and_log_need_no_frontmatter_but_templates_are_not_link_checked(repo):
    write(repo, "brain/templates/research-note.md", "---\ntitle: <title>\n---\n[[<link>]]\n")
    assert run(repo, "brain")["brain"].passed


def test_adr_without_brain_citation_fails(repo):
    write(repo, "docs/adr/002-y.md", "# ADR\n\nNo note.\n")
    report = run(repo, "adrs")["adrs"]
    assert report.errors == ["docs/adr/002-y.md: cites no brain note"]


def test_unknown_check_name_is_a_usage_error(repo):
    with pytest.raises(SystemExit) as exit_info:
        checks.main(["nonsense"], root=repo)
    assert exit_info.value.code == 2


def test_frontmatter_reader_handles_the_project_subset():
    meta = checks.read_frontmatter(
        "---\na: plain\nb: 'quoted'\nc: [x, y]\nd:\n  - one\n  - two\n---\nbody"
    )
    assert meta == {"a": "plain", "b": "quoted", "c": ["x", "y"], "d": ["one", "two"]}
    assert checks.read_frontmatter("no frontmatter") is None
    assert checks.read_frontmatter("---\nunterminated: yes\n") is None
