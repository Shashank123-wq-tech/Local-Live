import argparse
import hashlib
import json
import statistics
from collections import Counter
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_lines(path):
    return [
        json.loads(line)
        for line in Path(path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evaluation", required=True)
    parser.add_argument("--traces", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--k", type=int, default=3)
    args = parser.parse_args()

    if args.k < 1:
        raise ValueError("k must be positive")

    root = Path(args.evaluation)
    reference_path = root / "references.jsonl"
    refs = load_lines(reference_path)
    manifest = load(root / "reference_manifest.json")

    reference_hash = hashlib.sha256(
        reference_path.read_bytes()
    ).hexdigest()

    if reference_hash != manifest["references_sha256"]:
        raise ValueError("Reference hash mismatch")

    rows = []
    modes = set()

    for ref in refs:
        path = Path(args.traces) / f"{ref['id']}.json"
        row = {"id": ref["id"], "status": "missing_trace"}

        if not path.exists():
            rows.append(row)
            continue

        trace = load(path)

        if trace.get("reference_sha256") != reference_hash:
            raise ValueError(f"{ref['id']}: reference mismatch")

        snapshot_hash = trace.get("snapshot_sha256")
        if (
            snapshot_hash is not None
            and snapshot_hash != ref["snapshot_sha256"]
        ):
            raise ValueError(f"{ref['id']}: snapshot mismatch")

        if trace.get("mode"):
            modes.add(trace["mode"])

        row["status"] = trace.get("status", "unknown")
        searches = trace.get("category_searches", [])
        retrievals = trace.get("retrievals", [])

        row["category_calls"] = len(searches)
        row["retrieval_calls"] = len(retrievals)

        if searches:
            categories = searches[0].get(
                "ordered_collections", []
            )
            acceptable = set(ref["acceptable_collections"])

            ranks = [
                position
                for position, category in enumerate(
                    categories[:3], start=1
                )
                if category in acceptable
            ]

            row["hit_at_1"] = int(
                bool(categories)
                and categories[0] in acceptable
            )
            row["hit_at_3"] = int(bool(ranks))
            row["rr_at_3"] = (
                1.0 / min(ranks) if ranks else 0.0
            )

        if retrievals:
            ordered = retrievals[0].get(
                "ordered_document_ids", []
            )

            # Duplicate IDs do not earn repeated relevance credit.
            selected = ordered[:args.k]
            relevant = set(ref["reference_document_ids"])
            hits = len(set(selected) & relevant)

            row["retrieved_count"] = len(ordered)
            row["precision_at_k"] = hits / args.k
            row["recall_at_k"] = (
                hits / len(relevant) if relevant else None
            )
            row["duplicate_ids_in_top_k"] = (
                len(selected) - len(set(selected))
            )

        rows.append(row)

    if len(modes) > 1:
        raise ValueError("Mixed evaluation modes")

    summary = {
        "queries": len(rows),
        "k": args.k,
        "status_counts": dict(
            Counter(row["status"] for row in rows)
        ),
        "unreviewed_references": sum(
            ref.get("reviewed") is not True for ref in refs
        ),
        "metrics": {},
        "definitions": {
            "scope": "First category search and first retrieval",
            "precision": "Fixed k denominator",
            "recall": "All qualifying reference IDs",
            "missing_stage": "Not scored; coverage reported",
            "empty_relevance_set": "Recall undefined",
        },
    }

    for source, name in [
        ("hit_at_1", "hit_at_1"),
        ("hit_at_3", "hit_at_3"),
        ("rr_at_3", "mrr_at_3"),
        ("precision_at_k", "precision_at_k"),
        ("recall_at_k", "recall_at_k"),
    ]:
        values = [
            row[source]
            for row in rows
            if row.get(source) is not None
        ]
        summary["metrics"][name] = {
            "mean": statistics.mean(values) if values else None,
            "scored_n": len(values),
            "total_n": len(rows),
        }

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=False)

    (out / "results.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8",
    )
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()