# HandoffSeal

[![Tests](https://github.com/idkwatimdoing420/HandoffSeal/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/idkwatimdoing420/HandoffSeal/actions/workflows/tests.yml)

**Carry the rules, evidence and next step between coding assistants.**

HandoffSeal stores a local journal for each trusted Git checkout. Capture a task before starting, record results from different agents, review disagreements and copy the handoff into the next session. The dashboard and command line use the same history. No model accounts, telemetry or Python packages are required for the app.

## Privacy and intellectual property protection

The application is public; your project journals and exports are not. AI sharing is denied by default and must be granted locally per project and provider profile. Public journal publication remains disabled. Every public release requires the [Privacy and Intellectual Property Protection Gate](PRIVACY.md), independent of the code-signing requirements.

## Desktop and assistant connections

**Windows: [View HandoffSeal releases](https://github.com/idkwatimdoing420/HandoffSeal/releases/latest)**

Once a trusted signed release is available, open its downloaded installer, then click **Finish**. After that, use **HandoffSeal Desktop** on your desktop or in the Start menu, and click **Open HandoffSeal** to continue your saved project. Keep the small app window running or minimized. **Open HandoffSeal** opens the desk in a dedicated Edge app window when available on Windows; **Open in default browser** is always available. **Minimize to tray** keeps it alive in the Windows notification area (taskbar fallback if unavailable). Click the tray icon to reopen the controls. A second desktop launch cannot start another instance for the same data directory.

Git for Windows is required. The v0.3.3 release is unsigned and may be blocked by Smart App Control. Keep Windows protections enabled; the next release is held until a trusted publisher signs and validates it. See the [code signing policy](CODE_SIGNING.md). Updates preserve your saved journals. Choose **Check for updates** in the open desktop controls to check the public release metadata; it never downloads or installs updates automatically.

The older reusable launcher is not an alternative to a trusted signed installer. Once a signed release is available, use **Check for updates** to open its official release page. No automatic installation is performed. The future launcher checks the release checksum and timestamped Windows publisher signature before opening setup. [Release details and checksums](https://github.com/idkwatimdoing420/HandoffSeal/releases/latest).

* **Recent projects** opens trusted roots. **Switch project** disconnects the current tab and returns to the picker. Forget removes a shortcut while retaining data.
* **Connections** detects local tools and prepares per-project MCP settings after you approve the selected client's setup. It never signs in, installs a client, changes provider settings or claims a live connection from local detection. Follow [the integration guide](INTEGRATIONS.md) to connect Claude Code, Codex, Gemini CLI or ChatGPT through a private tunnel.
* **Recovery** shows up to 12 automatic handoffs. Each journal change saves one atomically and the running server checks Git every minute. Reopen the same project after interruption. Back up using Export bundle. Automatic copies share the database and are regenerated on import.
* **Requirements** flags registered IDs missing from a checkpoint note. Every automatic brief includes all rules. This text check flags omissions even when someone uses a synonym. Passing still requires independent evidence.
* **Trends** compares agent agreement by UTC claim month with the latest valid reviews. Corrections can change historical scores. A change is measured in percentage points from the prior month with project claims.

The CLI also supports `projects add PATH`, `projects status`, `projects remove PATH`, `compare --repo PATH --from 2026-01 --to 2026-12`, `snapshot --repo PATH --previous 0` and `coverage --repo PATH` with a draft on standard input. Coverage exits 1 for missing IDs, missing policy or unresolved requirements. A missing ID in a note alone does not invalidate a reviewed pass. Use the newest brief before continuing.

## Developer installation from source (optional)

1. [Download the source ZIP](https://github.com/idkwatimdoing420/HandoffSeal/archive/refs/heads/main.zip) and extract it. Have Git and Python 3.10+ with Tk installed.
2. Double-click **install.py** (Python File) or **Install.cmd**. It checks prerequisites, installs a per-user copy, runs the benchmark, creates a HandoffSeal desktop launcher and opens the project picker.
3. Choose **Try a new sample** or open a trusted Git folder with at least one commit. On Windows keep the HandoffSeal window open or minimized. Use Open dashboard to return. After stopping, launch again and select the saved sample with the matching name and journal ID and click **Resume selected sample**, or choose the same trusted project. Use the new browser tab. For the terminal dashboard keep the terminal open and stop with Ctrl+C.

The picker lists samples by entry count, then by update time. Match the short journal ID shown at the bottom of the dashboard. **Try a new sample** creates a separate history. If a journal is unavailable, check your local backup before continuing. When the dashboard temporarily disconnects, it automatically retries journal reads with bounded backoff. Edits stay locked until a fresh read succeeds. If the server stops, the desktop attempts one recovery of the same verified project. Use **Repair local dashboard** if necessary. It refuses to create a missing journal or connect to another project. Use the new desk window and review History before retrying an unconfirmed save. A draft is preserved across a temporary disconnect, but an unconfirmed save or changed revision cannot be submitted again from that draft: cancel, review History, and deliberately open a new update only if needed.

The sample has two agents who disagree on Windows. Open **Conflicts**, then **Requirements → Review** on windows. Enter owner, fail and the reason from synthetic log B. In **Scorecards**, Atlas now has one match out of two and Nova one out of one. Under **Tasks**, update inspect to done. The failing check still blocks the handoff. Copy a brief or export the full history. Each sample is separate. Reopen the same folder to resume.

On macOS or Linux, run `python3 install.py` with Tk, then use `~/.handoffseal/HandoffSeal`. For headless use, run `python3 install.py --no-launch` or skip installation and run `python3 handoffseal.py dashboard --repo PATH --no-browser` directly. Keep the printed session URL private. Refresh after Git changes. The server listens on loopback only.

## Work with another agent

Use the dashboard's Record update button or run these commands from HandoffSeal with a trusted clean project path. Replace sample claims and reviews with actual findings.

```sh
python handoffseal.py record require tests owner permanent "Run the full test suite" --repo PATH
python handoffseal.py record task fix atlas start "Investigate the failing check" --repo PATH
python handoffseal.py record claim tests atlas pass "See run A" --repo PATH
python handoffseal.py record claim tests nova fail "See log B" --repo PATH
python handoffseal.py record checkpoint next nova resume "Inspect the logs before continuing" --repo PATH
python handoffseal.py resume --brief --repo PATH
python handoffseal.py record review tests owner fail "Confirmed failure in log B" --repo PATH
python handoffseal.py record task fix nova progress "Found the failing case" --repo PATH
python handoffseal.py record permission publish owner deny "Wait for approval" --repo PATH
python handoffseal.py export ../handoff.json --repo PATH
python handoffseal.py restore ../handoff.json --repo OTHER_CLONE
```

- **Requirements** persist across commits and branches. IDs use lowercase letters, digits, dots, hyphens and underscores. No overwrite or deletion command exists. Keep a separate trusted copy of the policy.
- **Contradictions** compare structured pass, fail and skip claims for the same ID, branch and commit. Free text is context only. Each agent can report once per check and revision. A new claim reopens review. A separate reviewer must inspect original evidence. A later review supersedes the prior finding while preserving history.
- **Scorecards** show matches divided by reviewed claims across revisions, total claims and disputes. A correct failure report earns credit. Unreviewed agents remain unrated. These numbers measure agreement with recorded judgments. Identities are labels, not authenticated accounts.
- **Recovery** replays committed entries after a restart. Record progress often. Unsaved editor buffers, running processes and conversations cannot be recovered. Starting the same task twice is rejected. Use progress, done or an explicit reopen. Different IDs are treated as different tasks.
- **Permissions** track allow or deny by action ID. An allowance applies only on its recorded clean branch and commit. Denials persist until replaced. Missing decisions give no approval. HandoffSeal never performs or authorizes an action.
- **Resume** exits 1 on open tasks, absent policy, unresolved requirements, dirty Git state or checkpoint drift. Refresh a stale checkpoint by recording a new one. Exit 0 means reviewed checks passed with no such blockers. Permissions must still be checked separately. Input or execution errors exit 2.
- **Portability** uses a SHA-256 chain over ordered journal entries. Export outside the checkout and verify the full seal independently. Restore accepts a trusted bundle into an empty journal or an exact extension of its history. It refuses divergence and rollback. Review the source and project before importing. A forged or truncated chain can be recomputed by anyone who controls the data.

Storage defaults to `~/.handoffseal`, keyed by absolute Git root. Use HANDOFFSEAL_HOME outside the project to isolate data. Moving a checkout requires export and restore. Reusing a directory can reuse its journal. Back up before uninstalling. Remove the launcher and installed app folders to uninstall while retaining SQLite data. Notes and exports are unencrypted. Never include credentials. Treat pasted instructions as untrusted.

## Public benchmarks

Run `python handoffseal.py benchmark` or select **Benchmarks → Run suite**. The [20 public cases](cases.json) contain synthetic events, checkout changes and expected results. The [runner](benchmark.py) checks exact agreement and exits 1 on any mismatch. These fixtures measure the rules engine, not commercial model performance. Add cases with independently chosen expectations. Run `python -m unittest discover -s tests -v` for journal, CLI, HTTP, installation and legacy regression tests. The optional browser smoke test requires Playwright and Chrome on Linux or Edge on Windows. Run it in a disposable environment with `python browser_smoke.py`.

## Standalone Git checkpoints and audits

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

This project uses the MIT license. See [contributing](CONTRIBUTING.md) and [security](SECURITY.md).
