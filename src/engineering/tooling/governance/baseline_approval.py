"""Sign and freeze the requirements baseline, or say plainly that it is not signed.

`docs/verify_requirements.py` already verifies an approval: it recomputes the
decision's digests, requires the exact canonical bytes and checks the SSH
signature against `.github/allowed-signers`. Nothing produced that signature, so
the baseline carried `NOT RECORDED` for the formal signature, the independent
review and the freeze, and the route to closing them lived in a person's memory.

This is the producing half. `sign` builds the exact decision object the verifier
recomputes, signs its canonical bytes with the delegate key in the
`zarc-requirements-approval` namespace, verifies the result against the
allowed-signers file *before* writing anything, and only then writes
`approval.json`. `freeze` refuses unless that approval verifies, then creates the
annotated signed tag and binds it into `docs/architecture/baseline.json`.
`status` reports what is recorded and exits non-zero when asked to require it.

None of this can approve the baseline by itself. It needs the private key, it
refuses a signature that does not verify, and it never writes an approval the
verifier would reject. Product acceptance and the independent review are not
producible here and are reported as found.

Run:  python -m engineering governance baseline-approval status
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from engineering.tooling import diagnostics, run_bounded

# Every external process this gate starts is bounded: a hung git or ssh-keygen must
# surface as a named timeout inside this run, not as an unexplained stall.
GIT_TIMEOUT_SECONDS = 120
SIGNATURE_TIMEOUT_SECONDS = 120
# The requirements verifier is itself a gate, so it gets the largest budget here.
VERIFIER_TIMEOUT_SECONDS = 1800

APPROVAL = Path("docs/requirements/approval.json")
MANIFEST = Path("docs/requirements/manifest.json")
BASELINE_RECORD = Path("docs/architecture/baseline.json")
SIGNERS = Path(".github/allowed-signers")
VERIFIER = Path("docs/verify_requirements.py")
NAMESPACE = "zarc-requirements-approval"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(decision):
    """The bytes the verifier reconstructs and the signature must cover."""
    return json.dumps(decision, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def external(command, **kwargs):
    """Run an external command, turning its failure shapes into this tool's refusals.

    `git` and OpenSSH are documented prerequisites of the repository (README.md), not
    guaranteed programs, and every act here is supposed to answer with a refusal it
    owns: `main` prints `refused: ...` and exits 2 for anything raised as a ValueError.
    Two failure shapes escaped that contract and dropped a traceback into the middle of
    an approval act - the tool being absent (`FileNotFoundError`), and `git` exiting
    non-zero under `check=True` (`subprocess.CalledProcessError`). Both are mapped here
    to a named refusal that states which command is missing or failed, so nothing about
    the refusal depends on the host having a particular program installed.

    The run itself is the shared bound wrapper from engineering.tooling (PRD-333): a child that
    never exits must not hang an approval act either, so a timeout is mandatory and
    TimeoutExpired joins the mapped failure shapes rather than surfacing as a traceback.
    """
    name = Path(command[0]).name
    try:
        return run_bounded(command, **kwargs)
    except FileNotFoundError as error:
        raise ValueError(
            f"{name} is not installed or not on PATH, so this act cannot run it "
            f"(needed for: {' '.join(str(part) for part in command[:3])})") from error
    except subprocess.CalledProcessError as error:
        detail = error.stderr.strip() if isinstance(error.stderr, str) else ""
        raise ValueError(
            f"{name} exited {error.returncode} for: "
            f"{' '.join(str(part) for part in command[1:3])}"
            + (f" - {detail}" if detail else "")) from error
    except subprocess.TimeoutExpired as error:
        raise ValueError(
            f"{name} did not finish inside {error.timeout} seconds, so this act cannot "
            f"answer from it: {' '.join(str(part) for part in command[:3])}") from error


def git(root, *arguments):
    return external(["git", *arguments], cwd=root, text=True,
                    capture_output=True, check=True,
                    timeout=GIT_TIMEOUT_SECONDS).stdout.strip()


def verify_signature(decision, signature, signers):
    """Check a detached SSH signature the way the requirements verifier does."""
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "decision.sig"
        path.write_text(signature, encoding="utf-8")
        check = external(
            ["ssh-keygen", "-Y", "verify", "-f", str(signers), "-I", decision["signer"],
             "-n", NAMESPACE, "-s", str(path)],
            check=False, input=canonical(decision), capture_output=True,
            timeout=SIGNATURE_TIMEOUT_SECONDS)
    return check


def status(root):
    """What the controlled records say about signature, review and freeze."""
    root = Path(root)
    approval = load(root / APPROVAL)
    decision = approval["decision"]
    signed = decision.get("status") == "APPROVED" and isinstance(approval.get("signature"), str)
    result = {
        "requirements_baseline": decision.get("baseline"),
        "formal_requirements_signature": "RECORDED" if signed else "NOT RECORDED",
        "signer": decision.get("signer"),
        "approved_at": decision.get("approved_at"),
        "signature_verification": "NOT RUN",
        "independent_review": "NOT RECORDED",
        "formal_freeze": "NOT RECORDED",
        "product_acceptance": "NOT RUN",
    }
    if signed:
        signers = root / SIGNERS / str(decision.get("baseline"))
        if signers.is_file():
            check = verify_signature(decision, approval["signature"], signers)
            result["signature_verification"] = "PASS" if check.returncode == 0 else "FAIL"
        # The verifier is the authority; it recomputes digests as well as the signature.
        verifier = root / VERIFIER
        if verifier.is_file():
            run = external([sys.executable, str(verifier), "--require-approved"], cwd=root,
                         check=False, capture_output=True,
                         timeout=VERIFIER_TIMEOUT_SECONDS)
            result["signature_verification"] = "PASS" if run.returncode == 0 else "FAIL"
    baseline = root / BASELINE_RECORD
    if baseline.is_file():
        record = load(baseline)
        result["independent_review"] = record.get("maintainer_approval", {}).get(
            "independent_review", "NOT RECORDED")
        result["formal_freeze"] = record.get("requirements_baseline", {}).get("tag") or "NOT RECORDED"
    return result


def render(result):
    lines = ["# Baseline approval status", "",
             f"Requirements baseline: `{result['requirements_baseline']}`", "",
             "| Act | State |", "| --- | --- |"]
    for act in ("formal_requirements_signature", "signature_verification",
                "independent_review", "formal_freeze", "product_acceptance"):
        lines.append(f"| {act.replace('_', ' ').capitalize()} | {result[act]} |")
    if result["signer"]:
        lines.append(f"| Signer | {result['signer']} at {result['approved_at']} |")
    lines += ["",
              "A signature this tool records covers the exact canonical decision object;",
              "anything else in the record - the independent review, the freeze and product",
              "acceptance - needs the person or body named in the register.", ""]
    return "\n".join(lines)


def sign(root, key, signer, scope, approved_at=None):
    """Write an approval whose signature verifies, or refuse to write one."""
    root = Path(root)
    key = Path(key)
    require(isinstance(scope, str) and scope.strip(),
            "state the scope the signer is approving; it is not inferred")
    approval = load(root / APPROVAL)
    decision = approval["decision"]
    require(approval.get("signature") is None,
            "the baseline already carries a signature; withdraw it explicitly before replacing it")
    manifest_bytes = (root / MANIFEST).read_bytes()
    digest = hashlib.sha256(manifest_bytes).hexdigest()
    require(decision.get("manifest_sha256") == digest,
            "the decision was written for another manifest; the snapshot changed since it was prepared")
    signers = root / SIGNERS / str(decision["baseline"])
    require(signers.is_file(), f"no allowed-signers file at {signers}")
    require(key.is_file(), f"no private key at {key}")
    decision = decision | {"status": "APPROVED", "signer": signer,
                           "approved_at": approved_at or utc_now(),
                           "selected_scope": scope.strip()}
    with tempfile.TemporaryDirectory() as temp:
        payload = Path(temp) / "decision.json"
        payload.write_bytes(canonical(decision))
        signed = external(
            ["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", NAMESPACE, str(payload)],
            check=False, capture_output=True, text=True, timeout=SIGNATURE_TIMEOUT_SECONDS)
        require(signed.returncode == 0, "ssh-keygen could not sign: " + signed.stderr.strip())
        signature = Path(str(payload) + ".sig").read_text(encoding="utf-8")
        check = verify_signature(decision, signature, signers)
        # Nothing is written unless the allowed-signers file already accepts the result.
        require(check.returncode == 0,
                "the signature does not verify for that signer against " + str(signers))
    record = {"decision": decision, "signature": signature}
    (root / APPROVAL).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                                 encoding="utf-8")
    return decision


def freeze(root, tag):
    """Tag the approved snapshot and bind the tag into the baseline record."""
    root = Path(root)
    result = status(root)
    require(result["signature_verification"] == "PASS",
            "the baseline approval does not verify, so there is nothing to freeze")
    require(result["formal_freeze"] == "NOT RECORDED", "the baseline record already names a tag")
    require(git(root, "status", "--porcelain") == "",
            "the tree is not clean; a freeze binds one exact commit")
    existing = external(["git", "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}"],
                        cwd=root, check=False, capture_output=True)
    require(existing.returncode != 0, f"tag {tag} already exists")
    created = external(
        ["git", "tag", "-s", tag, "-m", f"{tag}: signed requirements baseline"],
        check=False, cwd=root, capture_output=True, text=True)
    require(created.returncode == 0,
            "git could not create a signed tag; configure the signing key first: " +
            created.stderr.strip())
    commit = git(root, "rev-parse", f"{tag}^{{commit}}")
    record = load(root / BASELINE_RECORD)
    record["requirements_baseline"]["tag"] = tag
    record["requirements_baseline"]["tag_commit"] = commit
    (root / BASELINE_RECORD).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                                        encoding="utf-8")
    return tag, commit


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "sign", "freeze"), nargs="?", default="status")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[4])
    parser.add_argument("--require-recorded", action="store_true",
                        help="exit non-zero unless signature, review and freeze are recorded")
    parser.add_argument("--key", type=Path, help="private key that signs the decision")
    parser.add_argument("--signer", default=None, help="principal named in the allowed-signers file")
    parser.add_argument("--scope", default=None, help="the scope the signer is approving")
    parser.add_argument("--approved-at", default=None, help="UTC timestamp; defaults to now")
    parser.add_argument("--tag", default=None, help="tag name for a freeze")
    parser.add_argument("--json-report", type=Path, default=None,
                        help="emit the zarc.gate-result/1 sidecar for this run to PATH")
    args = parser.parse_args(argv)
    run = diagnostics.begin("baseline-approval", argv, root=args.root)

    def seal(verdict, codes, detail, code):
        if args.json_report is not None:
            diagnostics.write(diagnostics.finish(run, verdict, codes, detail), args.json_report)
        return code

    try:
        if args.action == "sign":
            require(args.key and args.signer and args.scope,
                    "sign needs --key, --signer and --scope")
            decision = sign(args.root, args.key, args.signer, args.scope, args.approved_at)
            print(render(status(args.root)))
            approved = decision["status"] == "APPROVED"
            return seal("PASS" if approved else "FAIL",
                        () if approved else ("RECORDS_NOT_RECORDED",),
                        "decision status " + decision["status"], 0 if approved else 1)
        if args.action == "freeze":
            require(args.tag, "freeze needs --tag")
            tag, commit = freeze(args.root, args.tag)
            print(f"froze {tag} at {commit}")
            return seal("PASS", (), f"froze {tag} at {commit}", 0)
        result = status(args.root)
        print(render(result))
        if args.require_recorded:
            missing = [act for act in ("formal_requirements_signature", "signature_verification",
                                       "independent_review", "formal_freeze")
                       if result[act] not in ("RECORDED", "PASS")]
            if missing:
                print("not recorded: " + ", ".join(missing))
                return seal("FAIL", ("RECORDS_NOT_RECORDED",),
                            "not recorded: " + ", ".join(missing), 1)
        return seal("PASS", (), None, 0)
    except ValueError as error:
        print(f"refused: {error}")
        return seal("REFUSED", (diagnostics.classify(error),), error, 2)
    except subprocess.TimeoutExpired as stalled:
        # The bound is the point: a hung git or ssh-keygen reports as a named reason code
        # inside this run instead of a job that never finishes.
        print("refused: an external process exceeded its bound: " + str(stalled.cmd))
        return seal("ERROR", ("PROCESS_TIMEOUT",), stalled.cmd, 3)


if __name__ == "__main__":
    raise SystemExit(main())
