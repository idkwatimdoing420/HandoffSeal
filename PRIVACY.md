# Privacy and intellectual property protection

HandoffSeal is public open-source software. A checkout, journal, checkpoint, evidence record, note, export or financial/other personal data belonging to its operator is **not** public merely because the software is public. No other project's source, artifacts, proprietary designs or real journal data may be copied into the public software repository, pull requests, issues, logs, releases, demos or benchmarks without separate explicit owner authorization. Use fictional projects and synthetic input for public development and testing.

## Two different decisions

**AI-provider sharing** means sending data to a selected configured client, which may process it on its own systems. A provider connection is not public publication. Connections shows a local per-project, per-profile sharing permission: Deny, Read-only, or Read and record. Deny is the default, including for previously existing journals or registered servers. Setup/installation confirmation is not a sharing grant. Only a separate local dashboard or CLI action grants it. The profile label is not proof of account identity: inspect the actual client account, scope and provider policy. Read and record allows the existing limited MCP progress, claim and checkpoint operations, not changing requirements, permissions, sharing or project selection. Granting access covers current and future journal content for that registered checkout until revoked. Use the least permissive mode. Revocation blocks subsequent requests and invalidates previous write tokens; an in-flight request may finish and already disclosed data cannot be recalled. Forgetting a registered checkout revokes its grants.

**Public publication** means making data publicly reachable. HandoffSeal never publishes journal contents or provides an MCP publication tool. The dashboard shows publication disabled. Exported bundles and copied handoffs are private local data; manually pasting, emailing, committing or uploading them is outside the app's enforcement boundary. A connection or read/write grant cannot authorize public release of any project or content. HandoffSeal's own public distribution separately requires the Privacy and Intellectual Property Protection Gate plus all signing, review and release requirements below. Do not use the same repository, branch, directory, fixtures or CI secrets for private projects and public HandoffSeal development.

## Local operation and limits

The journal, project registry and sharing decisions live in the local application data directory outside tracked checkouts. They are not encrypted by HandoffSeal; protect the OS account and backups. No telemetry or automatic uploads are performed. Explicitly requested public update/evidence queries and authorized client sessions are separate network activities. Provider terms and data retention apply when a client sends data to its provider. Do not store credentials in journal notes. Local app controls govern HandoffSeal's own MCP bridge; an external coding agent with independent filesystem/shell or repository permissions can still access data outside HandoffSeal. The local dashboard session and OS account are the authority for these controls, not an independent authenticated human identity. Restrict local filesystem, app and repository permissions accordingly.

CLI, from the original trusted Git root:

    handoffseal.py privacy status --repo .
    handoffseal.py privacy grant --repo . --provider claude --mode read --confirm-owner
    handoffseal.py privacy revoke --repo . --provider claude --confirm-owner

Register the project locally first; a grant is never recovered from journal text or copied to another checkout. No cloud connection, sign-in, provider setting or financial action is performed by these commands.

## Permanent Privacy and Intellectual Property Protection Gate

Provide only public HandoffSeal source and synthetic test data to public CI. The public build runs the offline scanner on Git history, commit messages, source and candidate unpacked payload plus the exact installer before artifact upload. It rejects recognized credential patterns, private-file types, unsafe or opaque archives (including renamed compressed files), and unreviewed links. ZIP members, including appended ZIP payloads, are inspected without extraction; malformed or ambiguous archive paths block admission. Findings contain rule IDs and location fingerprints, not matched data or file names. No private policy or actual project data is read by pull request CI.

Before **any public source push or pull request**, run `privacy_gate.py --repo <public-checkout> --history --public-source` in a trusted local environment with the private denylist configured. An absent policy, shallow history, tracked changes or finding blocks admission. This is the required owner/developer pre-publication procedure, including API-based pushes; public CI is a second check, not a substitute for the pre-push review because uploaded Git objects may already be public. The scanner does not intercept GitHub's independent web or API publishing permissions. Never push a private checkout or private policy to public GitHub.

Before **any public release**, in a trusted owner-controlled environment, supply a private JSON array of non-secret forbidden project names/markers via the `HANDOFFSEAL_PRIVATE_DENYLIST` environment variable, stored privately outside public source and never printed. Run `privacy_gate.py --repo <public-checkout> --history --artifact <final-installer> --artifact-dir <complete-unpacked-payload>` with that private policy. Include every release file with repeated artifact flags and review the exact build's logs, source, release notes, CI uploads and uncompressed payload. An installer may contain compressed components; a byte scan alone cannot prove absence of private material, so verify build provenance and the final installed inventory. Audit public branches and tags, not just the latest files.

### Authenticated owner review

An unsigned JSON receipt is not approval. In a trusted owner-controlled environment, enroll a **dedicated Ed25519 SSH signing key** kept separate from repository access, AI clients, CI and the production code-signing certificate. Use a passphrase or suitable owner-controlled key protection. Configure `HANDOFFSEAL_OWNER_APPROVAL_KEY` as the path to the trusted **public** key outside the checkout. The owner must establish this trust anchor independently of any candidate, receipt or AI agent. Do not put the private key, receipts or private policy in public GitHub secrets or logs. Replacing the trust anchor is an owner-only decision under the OS/account protection boundary; it is not an app or agent operation. The offline verifier requires OpenSSH with SSH signature support (`ssh-keygen -Y`).

In the same private review environment, with the full source history and all final artifacts/unpacked payload available, use the following three steps. Replace fictional paths and destination; repeat artifact flags for every file proposed for release:

1. Prepare an **unsigned** request (does not approve anything):

       python privacy_gate.py --repo . --history --artifact <installer> --artifact-dir <payload> --target github.com/example/project@v1.2.3 --prepare-approval <private-receipt.json>

2. Inspect the exact artifacts, history, private policy coverage, checksums, destination, evidence, signing and review results. If the owner approves, **the owner** performs the signing action outside the checkout with their dedicated key:

       ssh-keygen -Y sign -f <owner-private-key> -n handoffseal-publication-v1 <private-receipt.json>

3. Verify the detached signature with the separately configured public trust anchor and repeat the identical scan:

       python privacy_gate.py --repo . --history --artifact <installer> --artifact-dir <payload> --target github.com/example/project@v1.2.3 --release --approval <private-receipt.json> --signature <private-receipt.json.sig>

Approval binds the exact commit, reachable history, private policy, artifact and unpacked-payload inventory, destination repository and version. Requests expire after 24 hours; the signature is over the exact receipt bytes. Missing or invalid key, signature, policy, coverage, clean checkout, payload, destination, or approval blocks admission. Changed content or expired review requires a new signed approval. This mechanism cannot establish legal identity, protect against a compromised owner OS/account or prevent independent web/API publication. Use the trusted owner environment and least privilege; never allow an AI agent to choose or replace the trust anchor or sign on the owner's behalf.

A successful `privacy_release_eligible` (legacy alias `release_eligible`) is only the privacy/review gate, **not** code signing or authorization to publish. `publication_authorized` stays false: this tool has no publishing capability. Release remains disabled until trusted production signing, verified signed-package evidence and the protected publication workflow are integrated. The scanner is a necessary guard, not a guarantee against all proprietary data, secrets, encoded content or manual disclosure.

If a suspected leak is detected, halt the affected publication; notify the owner privately with identifiers only, investigate privately, revoke exposed credentials if necessary, and coordinate remediation. Do not paste sensitive matches into issues, PRs, CI logs or chats.
