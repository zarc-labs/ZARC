# Owner signing key enrollment

Status: pending owner action. This procedure does not sign a decision or approve a baseline.

## Local setup (Windows PowerShell)

Use a dedicated filename outside the repositories. Run these commands on your own computer, not on a shared runner. If the file exists, stop; do not overwrite an existing key. Set a strong unique passphrase when prompted.

```powershell
$key = Join-Path $HOME '.ssh\zarc_approval_ed25519'
if (Test-Path $key -ErrorAction Stop) { throw 'Signing key already exists; do not overwrite it.' }
New-Item -ItemType Directory -Force (Split-Path $key) | Out-Null
ssh-keygen -t ed25519 -a 100 -C 'ZARC owner approval' -f $key
```

Back up the passphrase-protected private key to owner-controlled encrypted offline storage; keep the passphrase separately. Do not copy the private key into Git, cloud shared folders, email or chat. Do not use the GitHub authentication key for this purpose.

## Public enrollment material only

```powershell
Get-Content "$key.pub"
ssh-keygen -lf "$key.pub" -E sha256
```

The `.pub` file and SHA-256 fingerprint may be shared for enrollment. Confirm the named owner, fingerprint, proof of possession and scope through an authenticated channel. Do not send the file without `.pub`. Do not send the passphrase. No historical trust anchor is automatically carried forward. The current ZARC draft and Studio approval records remain unsigned. A verified signature does not establish independent assessment or product acceptance.
