# HandoffSeal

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

Use trusted local repositories. HandoffSeal reads Git state and user-supplied JSON. It does not fetch CI results, execute handoff notes, authorize actions, or determine whether a test actually ran. A SHA-256 checksum can detect accidental edits. Anyone able to rewrite the record can recompute it. A matching commit does not prove repository identity. Ignored files and changes between samples can escape detection. A person can omit required checks or supply false results. Review the original evidence before relying on a report.

This early preview uses the MIT license. See [contributing](CONTRIBUTING.md) and [security](SECURITY.md).
