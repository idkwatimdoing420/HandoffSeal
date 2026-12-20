# HandoffSeal

[![Tests](https://github.com/idkwatimdoing420/HandoffSeal/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/idkwatimdoing420/HandoffSeal/actions/workflows/tests.yml)

**Which checks still apply when someone else picks up your branch?**

HandoffSeal is a local Python CLI for developers switching between coding assistants or handing work to a teammate. Save a next step with a Git checkpoint, then check the branch, commit and working tree before resuming. Compare a list of required checks against reported results for the current commit.

## Try it in a clean clone

Use Python 3.10+ and Git. Run from the project root. No Python dependencies, model accounts or API keys are required. On Windows you can substitute `py -3` for `python`.

```sh
python -m unittest discover -s tests -v
python handoffseal.py capture --next-step "Review the skipped Windows check" --output ../example.checkpoint.json
python handoffseal.py verify ../example.checkpoint.json
python handoffseal.py audit examples/mixed.json
```

The final command deliberately exits 1. The example has an old synthetic commit for Linux and no Windows evidence. Expect Linux STALE and Windows MISSING. To use a different trusted project, append `--repo PATH` to each HandoffSeal command. Save checkpoint files outside the checkout. Existing files are never overwritten.

## Check a public GitHub Actions run

A previous handoff says all tests passed. Did the required step succeed for this commit on each platform? Use the numeric ID at the end of the GitHub Actions run URL. Choose a **push** run for your current commit. In a clean HandoffSeal clone you can use the following example to check a historical run.

```sh
python handoffseal.py actions examples/actions.json 50637538182
```

That run belongs to commit `4354ddc`. A newer checkout should return **STALE** and exit 1. To see a passing report, replace the number with a completed successful push run for your checkout from [Tests](https://github.com/idkwatimdoing420/HandoffSeal/actions/workflows/tests.yml?query=event%3Apush).

For another project, copy [the policy](examples/actions.json) outside the checkout. Set the exact public owner/repository and workflow path. Map each required job name to one required step name as GitHub displays it. Use a policy you reviewed independently. Pass the policy file instead of the example and append `--repo PATH` for the local Git directory.

The command requests public metadata from api.github.com without credentials. It sends the repository, run and attempt IDs and pagination parameters. No code, branch names or local commit hashes are uploaded. Other commands stay offline. A full audit normally takes three GET requests. Network errors, rate limits and invalid responses exit 2. Redirects and more than 1,000 jobs are unsupported.

An exit of 0 requires a stable clean checkout, a matching commit and source repository, a successful push workflow, and one successful instance of every required job and named step. An unresolved check exits 1. The JSON report includes the run link, attempt and per-job outcomes. A rerun observed during collection blocks the result. Partial reruns may omit required jobs, in which case rerun the full workflow.

This checks the selected run's latest attempt. Other runs, earlier attempts and branch protections are outside its scope. GitHub's success flag cannot establish test coverage, detect suppressed failures or prove what a workflow checked out. Inspect the workflow and logs before trusting them. Local repository identity is compared by commit only.

## Audit format

Copy [the example](examples/mixed.json) outside your checkout. List every required check once. For each reported run, supply its check ID, full lowercase Git commit hash and outcome (`pass`, `fail` or `skip`). Use distinct IDs for different platforms. Only use a hash from the actual run. Keep your requirements under independent review.

| Report | What to do |
| --- | --- |
| MISSING | Obtain a result for the check. |
| STALE | Obtain results for the current revision. |
| CONFLICT | Reconcile different outcomes for this commit before continuing. |
| SKIP or FAIL | Investigate why the check skipped or failed. |
| PASS | Confirm the source of the reported success. |

Identical outcomes count once. When current results exist, older results are ignored. An audit exits 0 only when every required check reports PASS on a clean, stable checkout. Verification exits 0 for a matching clean checkpoint. Either command exits 1 for an unresolved state, and 2 for input or execution errors. Capturing a dirty checkout is allowed but it cannot verify successfully.

## Trust and limits

Use trusted local repositories. The offline audit relies on supplied reports. HandoffSeal never executes notes or authorizes actions. A SHA-256 checksum can detect accidental edits. Anyone able to rewrite the record can recompute it. A matching commit does not prove repository identity. Ignored files and changes between samples can escape detection. A person can omit required checks or supply false results. Review the original evidence before relying on a report.

This early preview uses the MIT license. See [contributing](CONTRIBUTING.md) and [security](SECURITY.md).
