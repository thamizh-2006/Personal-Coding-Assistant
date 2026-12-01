import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

from git import Repo

SYSTEM_PROMPT = "You are PatchPilot, a code-debugging assistant."
FIX_PATTERN = re.compile(r"\b(fix|bug|crash|null|error|exception)\b", re.I)


def changed_lines(commit) -> int:
    stats = commit.stats.total
    return stats.get("lines", 0)


def mine_repo(repo_url: str, output: Path, limit: int = 400):
    with tempfile.TemporaryDirectory(prefix="patchpilot-mine-") as directory:
        repo = Repo.clone_from(repo_url, directory, depth=1)
        repo.git.fetch("--unshallow")
        clean = []
        for commit in repo.iter_commits():
            if not FIX_PATTERN.search(commit.message):
                continue
            if len(commit.parents) != 1:
                continue
            changed = commit.stats.files
            if len(changed) > 2 or changed_lines(commit) > 40:
                continue
            diff = commit.diff(commit.parents[0], create_patch=True)
            patch = "".join(part.diff.decode("utf-8", errors="replace") for part in diff)
            if not patch:
                continue
            old_chunks = "\n".join(
                f"### FILE: {path}\n{commit.parents[0].tree / path}"
                for path in list(changed)[:2]
                if path
            )
            clean.append({
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": f"BUG REPORT:\n{commit.message.strip()}\n\nCODE CONTEXT:\n{old_chunks[:3500]}"},
                    {"role": "assistant", "content": f"## Location\nUnknown\n\n## Root Cause\nGenerated root cause requires the teacher LLM.\n\n## Patch\n```diff\n{patch}\n```"},
                ]
            })
            if len(clean) >= limit:
                break
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w", encoding="utf-8") as handle:
            for sample in clean:
                handle.write(json.dumps(sample, ensure_ascii=False) + "\n")
        print(f"Wrote {len(clean)} candidate samples to {output}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("repo_urls", nargs="+")
    parser.add_argument("--output", default="training/dataset.jsonl")
    parser.add_argument("--limit", type=int, default=400)
    args = parser.parse_args()
    combined = Path(args.output)
    combined.unlink(missing_ok=True)
    for url in args.repo_urls:
        mine_repo(url, combined, args.limit)


if __name__ == "__main__":
    main()
