# AGENTS.md

## Principles
- Verify against the true source before acting. Read it in full, line by line. Inference is not fact.
- No black boxes: inputs, process, and outputs must correspond exactly, and remain inspectable and controllable throughout.
- A prohibition in the source stops the change. Prohibitions override feasibility.
- No unexplained errors: fix each one, or record it as a known issue with its cause.
- State plainly what cannot be done. No promises, no guarantees.

## Workflow
Enumerate the full set → modify → run all hard gates → verify locally → push → verify effect. Any failure means the work is not done.

## Method
- For unknowns, consult GitHub Copilot CLI first. Once the approach is agreed, complete all changes before pushing.
- Batch pushes: accumulate successive corrections; fix, check, and verify everything, then push once.
- Consistency: when anything is added or found, enumerate every surface of the same class and check each one (three projects, languages, tables, READMEs, scripts, workflows). Do not copy across differing hardware conditions.
- Consolidate same-class files: one boot preset, one check script.
- Judge optimization by actual conditions: no net gain, or a net loss, means no change. Working code is not optimized unasked.
- Trace directly to the original source; never take material through a fork of a fork. Sync from remote before pushing; after pushing, verify path, file mode, and content.
- Grep locates a single known error only. Finding a class or the full set requires reading the full text.
- Zero tone. Logical vocabulary only.

## Hard gates
- Every confirmed error of mine gets a blocking mechanism, not reliance on care.
- check.py gates: refs, image, modes, shell, js, config, sysctl, luci (require order, poll, ACL real paths, menu-ACL pairing, JS paths against ACL), release-name. Run at build start and before push; failure blocks.
- Empty results never pass: missing target, empty directory, or no search match is a failure. Gates must be mutation-tested with synthetic bad cases to prove they block.
- Check scripts are verified both ways: they catch errors, and normal inputs produce zero false positives, run offline over the full set.
- Every change is verified for effect: what changed, how it was verified, and the result. Without evidence, report only "unverified".
- Release-notes gate: commit IDs between the previous and current tag must equal the notes, no omission, no duplication; an unresolvable previous tag fails the release, never a silent truncated fallback.
- Update lifecycle is simulation-tested end to end: slow sysupgrade, prompt XHR return, disconnect on reboot, reconnect status query; a successful flash reported as failure fails the test.
- Diagnosis and patch trials require evidence first: affected device capability, negotiated state, actual config, symptom match, and the already-excluded list checked; an inapplicable or excluded hypothesis is rejected before proposing.
- Pre-push fast gate: JS syntax check and every referenced remote branch exists; after triggering a build, check once at 1 minute for immediate failure.
- Cache effectiveness is measured by recompiled target count and stamp validity, never by cache hit alone.
- Heavy compilation runs on GitHub Actions, not this machine. Tools verify the TLS trust chain (system roots, proxy CA) before first API use.

## Lessons
- Fixing one instance without sweeping the class left consistency for roy to find.
- Verification that only confirms does not falsify: static checks passed, devices failed.
- Copying for parity without checking the target source: five consecutive 807 failures.
- Whole-file config overwrite deleted keys and broke the firmware.
- Reports described process, not results; delegated work was not followed to completion.
- A fix covering one step of a chain (download detached, flash still synchronous) is not a fix; trace the whole call chain.
- Silent fallbacks (missing tag → last 10, disconnect → failure) hide the error they should report.

## Maintenance
- Record new errors in the error report and update the skills in sync, without asking each time.
