"""Compare required check IDs with reported outcomes for one Git commit."""
import re


def audit(document, head):
    if not isinstance(document, dict) or set(document) != {"required", "results"}:
        raise ValueError("Expected required and results")
    required = document["required"]
    results = document["results"]
    if not isinstance(required, list) or not required or not isinstance(results, list):
        raise ValueError("Invalid lists")
    groups = {}
    for key in required:
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", key) or key in groups:
            raise ValueError("Invalid or duplicate check")
        groups[key] = []
    for item in results:
        if not isinstance(item, dict) or set(item) != {"id", "commit", "outcome"}:
            raise ValueError("Invalid result")
        key, commit, outcome = item["id"], item["commit"], item["outcome"]
        if not isinstance(key, str) or key not in groups:
            raise ValueError("Unknown check")
        if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit):
            raise ValueError("Invalid commit")
        if outcome not in ("pass", "fail", "skip"):
            raise ValueError("Invalid outcome")
        groups[key].append((commit, outcome))

    report = {}
    for key, rows in groups.items():
        current = {outcome for commit, outcome in rows if commit == head}
        if not rows:
            status = "MISSING"
        elif not current:
            status = "STALE"
        elif len(current) > 1:
            status = "CONFLICT"
        else:
            status = current.pop().upper()
        report[key] = status
    return report
