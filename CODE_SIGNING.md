# Code signing policy (pre-enrollment)

**Status: RELEASE BLOCKED — no approved production signer.** HandoffSeal v0.3.3 was released unsigned; Windows security can block it. Do not switch off Smart App Control, SmartScreen or Defender, import a self-signed root, or use scripts to bypass a block. Unsigned CI artifacts are internal test candidates, not installation instructions.

## Proposed provider

- First choice: the [SignPath Foundation free open-source program](https://signpath.org/apply.html), subject to acceptance, its [published conditions](https://signpath.org/terms), and an approved artifact configuration. HandoffSeal has an MIT license and already has public Windows releases. Approval, contributor MFA, team assignment and the complete redistribution inventory remain to be verified.
- Alternative only with explicit owner agreement: [Microsoft Artifact Signing Public Trust](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart). Account fees and identity verification apply; no billing resource is authorized by this policy.

A certificate or code signing service is not currently available to the project. Do not claim SignPath is the publisher until it explicitly accepts the project.

## Permanent release gates

1. Pass the independent [Privacy and Intellectual Property Protection Gate](PRIVACY.md), including the private owner policy and exact, expiring, cryptographically signed owner review. The detached owner review signature is separate from executable Authenticode signing. Review the source, final Git commit, build workflow and dependency provenance. Use a clean hosted build runner and owner-approved release process. Verify Python, PyInstaller, Tk and installer redistribution license notices; audit the bundled runtime.
2. Configure signer identity and manual release approval in the provider. Keep authentication material in restricted provider/CI secret storage, never in source, logs, or journal. Confirm MFA and distinct contributor/reviewer/approver responsibilities as required by provider policy. Obtain owner approval for all signing requests.
3. Apply version/product metadata consistently. HandoffSeal-owned executable launchers, setup and uninstaller need valid timestamped signatures from the approved publisher. Preserve and verify trusted upstream signatures; **do not sign upstream binaries under a first-party foundation certificate contrary to provider policy.** If upstream files lack suitable signatures, resolve the packaging/provider constraint before publication.
4. Check the exact signed installer and installed executable inventory using `windows/verify-signatures.ps1 -Mode Release` with the provider-approved exact certificate subject. Missing, invalid, untimestamped or unexpected-owner signatures fail closed. Recompute SHA-256 after final signing, including the installer. Audit transient installer components, uninstaller and scripts with the provider's packaging instructions; do not distribute unsigned script launchers as a workaround.
5. Run the platform tests, fresh install, in-place upgrade, same-version repair and installed-app tests on the signed package. Validate protected-device behavior on a supported Windows 11 environment with Smart App Control enabled; CI runner success or Authenticode alone does not establish that every protection policy allows execution.
6. Publish only the verified signed installer, final checksum, version and release evidence after deliberate owner authorization. CI currently builds unsigned candidates and proves release rejection; it cannot publish any candidate. A signing/publishing integration must be reviewed after enrollment.

## Signing application and privacy

Project repository: https://github.com/idkwatimdoing420/HandoffSeal (MIT). Its local Git handoff journal supports checkpoints, evidence review, conflicts, append-only history and scoped client bridges. Windows distribution uses PyInstaller and Inno Setup. The repository owner must confirm signing roles and MFA, approve provider access and signing requests, and complete any account onboarding personally.

HandoffSeal does not send project data to other systems unless the operator explicitly requests an external operation (e.g. GitHub Actions evidence, public update metadata, or an authorized AI client connection). The dashboard binds to loopback. The AI providers' separate policies apply when the operator configures their clients. HandoffSeal does not automatically install updates or grant provider access.
