#!/usr/bin/env python3
"""Sync the product-level harness redlines baseline into each repo's redlines.yaml.

The authoritative values live in redlines.base.yaml (this directory). Each repo
keeps its repo-specific keys (risk_patterns / review_required_paths /
static_risk_allowlist) outside the generated block. This script writes only the
marked block; hand edits inside the block are detected by --check.

Usage (from docs repo root or anywhere):
    python3 <docs>/shared/governance/sync.py           # write to all repos
    python3 <docs>/shared/governance/sync.py --check   # verify, no writes

Repo locations default to sibling checkouts of the docs repo; override with
--docs-root / --workspace.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("sync.py: pyyaml is required (pip install pyyaml)", file=sys.stderr)
    sys.exit(2)

BEGIN = "# @sdp-governance BEGIN (generated from docs/shared/governance/redlines.base.yaml; DO NOT EDIT)"
END = "# @sdp-governance END"
REPOS = ("console", "hub", "runner")
BASE_KEYS = (
    "schema_version",
    "forbidden_words",
    "ai_writable_paths",
    "thresholds",
    "protected_paths",
)


def repo_redlines(workspace: Path, repo: str) -> Path:
    return workspace / f"software-distribution-platform-{repo}" / "governance" / "redlines.yaml"


def base_block(base_text: str) -> str:
    """Return the authoritative key section verbatim from redlines.base.yaml.

    Parsing is used only to assert all authoritative keys exist. The generated
    block is a literal slice of the source, so comments, quotes and formatting
    survive intact — generation is transport, not re-interpretation.
    """
    data = yaml.safe_load(base_text)
    for key in BASE_KEYS:
        if key not in data:
            raise ValueError(f"redlines.base.yaml missing authoritative key: {key}")

    lines = base_text.splitlines()
    starts = []
    for key in BASE_KEYS:
        matches = [i for i, ln in enumerate(lines) if ln.startswith(f"{key}:")]
        if len(matches) != 1:
            raise ValueError(f"redlines.base.yaml: expected one top-level '{key}:', found {len(matches)}")
        starts.append(matches[0])
    starts.sort()
    end = len(lines)
    for i in range(starts[-1] + 1, len(lines)):
        if lines[i] and not lines[i][0].isspace() and not lines[i].startswith("#"):
            end = i
            break
    body = "\n".join(lines[starts[0] : end]).rstrip("\n")
    return BEGIN + "\n" + body + "\n" + END + "\n"


def split_repo(text: str) -> tuple[str, str, str]:
    """Split into (prefix, existing_block_or_empty, suffix) around the markers."""
    bi = text.find(BEGIN)
    ei = text.find(END)
    if bi < 0 and ei < 0:
        return text, "", ""
    if bi < 0 or ei < 0 or ei < bi:
        raise ValueError("malformed governance markers (BEGIN/END missing or out of order)")
    return text[:bi], text[bi : ei + len(END)], text[ei + len(END) :]


def merge(base_text: str, repo_text: str) -> str:
    prefix, _old, suffix = split_repo(repo_text)
    block = base_block(base_text)
    # Normalize boundaries: prefix keeps its trailing newlines; suffix starts after END.
    if prefix and not prefix.endswith("\n"):
        prefix += "\n"
    if not prefix.endswith("\n\n"):
        prefix += "\n"
    suffix = suffix.lstrip("\n")
    return prefix + block + "\n" + suffix


def semantic_equal(block_text: str, base_text: str) -> bool:
    """Compare parsed YAML of the block against the baseline, not raw text."""
    try:
        got = yaml.safe_load(block_text)
    except yaml.YAMLError:
        return False
    want = yaml.safe_load(base_text)
    if not isinstance(got, dict):
        return False
    return all(key in got and got[key] == want[key] for key in BASE_KEYS)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="verify only, do not write")
    ap.add_argument("--repo", choices=REPOS, action="append", help="limit to one repo (repeatable); default: all")
    ap.add_argument("--docs-root", type=Path, help="docs repo root (default: parent of this script's dir's parent)")
    ap.add_argument("--workspace", type=Path, help="workspace containing sibling repos (default: docs-root parent)")
    args = ap.parse_args()

    script = Path(__file__).resolve()
    docs_root = args.docs_root or script.parent.parent.parent
    workspace = args.workspace or docs_root.parent
    base_path = docs_root / "shared" / "governance" / "redlines.base.yaml"
    base_text = base_path.read_text(encoding="utf-8")

    # Validate baseline parses and has all authoritative keys before touching repos.
    base_block(base_text)

    problems: list[str] = []
    targets = args.repo or REPOS
    for repo in targets:
        path = repo_redlines(workspace, repo)
        if not path.exists():
            problems.append(f"{repo}: {path} not found")
            continue
        text = path.read_text(encoding="utf-8")
        _prefix, block, _suffix = split_repo(text)
        if not block:
            problems.append(f"{repo}: no governance markers in {path.name}")
            continue
        if not semantic_equal(block, base_text):
            problems.append(f"{repo}: generated block drifted from redlines.base.yaml")
            continue
        if not args.check:
            # Idempotent: only write when byte-level output differs.
            expected = merge(base_text, text)
            if expected != text:
                path.write_text(expected, encoding="utf-8")
                print(f"updated {path.relative_to(workspace)}")

    if problems:
        print("governance sync FAIL:", file=sys.stderr)
        for p in problems:
            print("  -", p, file=sys.stderr)
        print("run `python3 shared/governance/sync.py` to regenerate", file=sys.stderr)
        return 1
    print(f"governance sync {'PASS (check only)' if args.check else 'OK'} ({len(targets)} repos)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
