"""Local comparison. Only aggregate metrics leave the process."""

import argparse, json
from pathlib import Path
from blip_architect.quality import profile, benchmark


def compare_files(reference, files):
    human = json.loads(reference.read_bytes())

    def summary(data):
        return {k: data[k] for k in ("states", "conditions", "waits", "actions")} | {
            "unique_texts": len(data["text_hashes"])
        }

    results = []
    for file in files:
        comp = benchmark(json.loads(file.read_bytes()), human)
        results.append(
            dict(
                **summary(comp["candidate"]),
                common_texts=comp["common_texts"],
                missing_actions=comp["missing_actions"]
            )
        )
    return dict(reference=summary(profile(human)), candidates=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("reference", type=Path)
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare_files(args.reference, args.files), indent=2))
