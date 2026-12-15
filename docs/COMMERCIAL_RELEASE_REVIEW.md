# Commercial release review — Project Hub

The Control Center now preserves full GitHub SHAs, requires fresh exact-commit
CI and host evidence, and exposes **Prepare release review** only for a locally
recorded candidate. The native bridge accepts no file path from the webview.
Select a directory containing package.zip plus build.json, native.json,
security.json, host.json, artifact.json and licenses.json. The native
reviewer checks a fixed GitHub API host, exact repository/run/SHA, successful
completion within 24 hours, exact nonexpired artifact/run association and
SHA-256/size of the selected package. Each evidence file is bounded and hashed.
The export contains hashes and release metadata only, never evidence contents,
absolute paths, credentials or signing keys. File name is content-addressed;
existing files are not overwritten. Evidence files are not interpreted as
proof that tests passed; this unsigned packet is input to the independent
reviewer, not the SkellCore authorization itself.

The current lane supports Windows x64 VST3 and the exact GitHub artifact ZIP
bytes only. A nested package with a different digest is refused. Private
repositories or missing artifact digest fail closed (no GitHub credentials
configured in Project Hub). The independent verifier must revalidate evidence,
product mapping, provenance, package contents and run/check identities, then
construct the existing SkellCore Candidate and sign with an independent key.
Owner approval and restricted publisher vault stay outside Project Hub.
No release, grant, customer data or live provider action is exposed.

An unsigned review receipt is recorded in the local workspace after native export. It contains the digest, version, run/artifact and commit, not signatures or paths. Changing recorded source/CI invalidates its current status. The historical receipt remains evidence of export only. The inherited final 'Publish signed-off release and assets' task remains in its checklist but is excluded from the pre-publication gate to avoid a circular dependency. No task is automatically marked done.

Signed status import is read-only. Set SKELL_RELEASE_STATUS_PUBLIC_KEY to the separately provisioned Ed25519 public key (never a secret). Select the original exported review folder containing release-status.json from SkellCore. Native code verifies the signature, exact original review hash, canonical manifest identity and 15-minute freshness. Workspace status is a last imported snapshot, not current live availability or a grant. The UI rejects older/conflicting observations and attempts to regress withdrawn/disabled state. This local workspace is editable and not an authorization database. No automatic network sync or production status signer is deployed.
