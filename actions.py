"""Read public GitHub Actions push runs. No credentials or redirects."""
import json
import re
from urllib.request import HTTPRedirectHandler, Request, build_opener


def unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return obj


def parse(data):
    return json.loads(data, object_pairs_hook=unique_fields)


class DirectOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("GitHub redirected the request. Check the repository name.")


def fetch(path):
    request = Request("https://api.github.com/repos/" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "HandoffSeal/0.2"
    })
    with build_opener(DirectOnly).open(request, timeout=15) as response:
        raw = response.read(8_000_001)
    if len(raw) > 8_000_000:
        raise ValueError("GitHub response too large")
    return parse(raw)


def validate_policy(policy):
    if not isinstance(policy, dict) or set(policy) != {"repository", "workflow", "jobs"}:
        raise ValueError("Expected repository, workflow and jobs")
    repo, workflow, jobs = (policy[k] for k in ("repository", "workflow", "jobs"))
    if not isinstance(repo, str) or not re.fullmatch(r"[\w-]+/[\w-][\w.-]*", repo, re.ASCII):
        raise ValueError("Expected owner/repository")
    if not isinstance(workflow, str) or not re.fullmatch(r"\.github/workflows/[\w.-]+\.ya?ml", workflow):
        raise ValueError("Invalid workflow path")
    if not isinstance(jobs, dict) or not jobs:
        raise ValueError("Specify required jobs and test steps")
    for job, step in jobs.items():
        if any(not isinstance(v, str) or not v.strip() for v in (job, step)):
            raise ValueError("Empty job or step name")


def read_jobs(path, run, get):
    rows = []
    ids = set()
    total = None
    for page in range(1, 11):
        data = get(f"{path}/attempts/{run['run_attempt']}/jobs?per_page=100&page={page}")
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise ValueError("Invalid job page")
        if total is None:
            total = data.get("total_count")
        if type(total) is not int or not 0 <= total <= 1000 or data.get("total_count") != total:
            raise ValueError("Invalid or changing job count (maximum 1000)")
        for job in data["jobs"]:
            if (not isinstance(job, dict) or type(job.get("id")) is not int
                    or job["id"] in ids or job.get("run_id") != run["id"]
                    or job.get("run_attempt") != run["run_attempt"]
                    or job.get("head_sha") != run["head_sha"]
                    or not isinstance(job.get("name"), str)):
                raise ValueError("Inconsistent or duplicate job")
            rows.append(job)
            ids.add(job["id"])
        if len(rows) == total:
            return rows
        if not data["jobs"] or len(rows) > total:
            break
    raise ValueError("Incomplete job list")


def outcome(rows, name, step):
    matches = [j for j in rows if j["name"] == name]
    if len(matches) != 1:
        return "CONFLICT" if matches else "MISSING"
    job = matches[0]
    if job.get("status") != "completed" or job.get("conclusion") != "success":
        return "JOB_NOT_SUCCESSFUL"
    steps = job.get("steps")
    if not isinstance(steps, list) or any(not isinstance(s, dict) for s in steps):
        raise ValueError("Missing job step data")
    found = [s for s in steps if s.get("name") == step]
    if len(found) != 1:
        return "STEP_CONFLICT" if found else "STEP_MISSING"
    if found[0].get("status") != "completed" or found[0].get("conclusion") != "success":
        return "STEP_NOT_SUCCESSFUL"
    return "PASS"


def inspect_run(policy, run_id, head, get=fetch):
    validate_policy(policy)
    if type(run_id) is not int or run_id < 1:
        raise ValueError("Expected a positive run ID")
    repo = policy["repository"]
    path = f"{repo}/actions/runs/{run_id}"
    run = get(path)
    if (not isinstance(run, dict) or run.get("id") != run_id
            or type(run.get("run_attempt")) is not int or run["run_attempt"] < 1
            or not isinstance(run.get("head_sha"), str)
            or not re.fullmatch("[0-9a-f]{40}", run["head_sha"])):
        raise ValueError("Invalid run identity")
    for key in ("repository", "head_repository"):
        source = run.get(key)
        if not isinstance(source, dict) or source.get("full_name") != repo:
            raise ValueError("Repository mismatch")
    issues = []
    report = {"url": "https://github.com/" + path, "attempt": run["run_attempt"],
              "commit": run["head_sha"], "issues": issues, "jobs": {}}
    if run["head_sha"] != head:
        issues.append("STALE")
    if run.get("event") != "push" or run.get("path") != policy["workflow"]:
        issues.append("UNEXPECTED_WORKFLOW_OR_EVENT")
    if run.get("status") != "completed":
        issues.append("INCOMPLETE")
    if issues:
        return report
    if run.get("conclusion") != "success":
        issues.append("RUN_NOT_SUCCESSFUL")
    rows = read_jobs(path, run, get)
    for name, step in policy["jobs"].items():
        report["jobs"][name] = outcome(rows, name, step)
    if set(report["jobs"].values()) != {"PASS"}:
        issues.append("CHECKS_UNRESOLVED")
    latest = get(path)
    keys = ("id", "head_sha", "path", "event", "run_attempt", "status", "conclusion", "updated_at")
    if not isinstance(latest, dict) or any(latest.get(k) != run.get(k) for k in keys):
        issues.append("RUN_CHANGED")
    return report
