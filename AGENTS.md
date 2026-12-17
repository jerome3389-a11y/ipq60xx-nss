# AGENTS.md

ZWRT firmware. Rules for any coding agent working in this repo:

- Enumerate the full set before changing anything. Sweep same-class surfaces: all three projects (ipq50xx-nss, ipq60xx-nss, ipq807x-nss), main+test, zh+en.
- Verify against the true source file, exact version, line by line. A "no" in code/driver/DTS vetoes the change. Label inference as inference.
- Every change needs a checkpoint proving it took effect. Run `python3 scripts/check.py repo` before pushing; any FAIL blocks.
- LuCI: require block before all var; poll must be wired; every fs.read/fs.exec path needs ACL grant (true path after symlink); tab titles via T(), not _().
- One branch compiles at a time; merge compiles main only. Check 1 minute after triggering a build.
- Beta from test, stable from main only after device flash test. Never re-tag beta as stable.
- Batch fixes, push once after local verification.
- Do not optimize working code. Optimization must net-improve in real conditions.
- Release notes English only, same-channel comparison, list actual changes.
- No fork-of-a-fork: trace to original upstream.
