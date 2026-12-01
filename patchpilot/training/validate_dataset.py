import argparse
import json
import subprocess
import tempfile
from pathlib import Path


def validate_patch(diff: str) -> bool:
    if "--- " not in diff or "+++ " not in diff or "@@" not in diff:
        return False
    with tempfile.TemporaryDirectory(prefix="patchpilot-dataset-") as directory:
        root = Path(directory)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        patch = root / "candidate.patch"
        patch.write_text(diff, encoding="utf-8")
        result = subprocess.run(
            ["git", "apply", "--check", str(patch)],
            cwd=root,
            capture_output=True,
            text=True,
        )
        return result.returncode == 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("--train-output", default="training/train.jsonl")
    parser.add_argument("--val-output", default="training/val.jsonl")
    args = parser.parse_args()
    accepted = []
    rejected = 0
    with open(args.input, encoding="utf-8") as handle:
        for line in handle:
            sample = json.loads(line)
            assistant = sample["messages"][-1]["content"]
            if "```diff" not in assistant:
                rejected += 1
                continue
            diff = assistant.split("```diff", 1)[1].rsplit("```", 1)[0].strip()
            if validate_patch(diff):
                accepted.append(sample)
            else:
                rejected += 1
    split = int(len(accepted) * 0.9)
    for path, rows in ((args.train_output, accepted[:split]), (args.val_output, accepted[split:])):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps({
        "accepted": len(accepted),
        "rejected": rejected,
        "train": split,
        "validation": len(accepted) - split,
    }, indent=2))


if __name__ == "__main__":
    main()
