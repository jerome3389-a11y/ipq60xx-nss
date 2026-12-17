# AGENTS.md

ZWRT firmware (ipq50xx-nss / ipq60xx-nss / ipq807x-nss). Hard rules from past failures. Every rule below exists because it was broken and cost a flash or a build.

## Before changing anything
- Enumerate the full set first: all three projects, main+test, zh+en, README, promo page, scripts, workflows. Fix the whole class, not the instance in front of you.
- Read the true source, exact version, line by line, including the part that says no. A "no" in code/driver/DTS vetoes the change.
- Copying between projects: verify the target's true source first (package exists in target feed, symbol exists in target tree, hardware condition holds). Never copy a row blindly.
- Write patches only against the real file of the exact version; dry-run locally.
- UCI option names: verify in LuCI source, generation script, and schema. All three must agree.
- Do not optimize working code. Optimization must net-improve in real conditions, whole chain counted.

## Verification (not black box)
- Every change needs a checkpoint proving it took effect, designed so one compile surfaces all problems with the failed step named.
- Run `python3 scripts/check.py repo` before pushing; any FAIL blocks. Gates must be falsification-tested: deliberate breakage must FAIL, normal input must PASS, missing target must FAIL not pass silently.
- Verification must falsify, not only confirm. Static pass is not device pass; say "static passed, device unverified".
- After every build: read the full log and report item by item, classify every warning with counts, verify version/size/partition fit. CONFIG_TESTING_KERNEL=y means kernel is KERNEL_TESTING_PATCHVER.
- Dissect the image and check the whole runtime chain line by line: JS require order, poll wiring, ACL true paths after symlink, preset original text, service autostart, file modes. Not mere file presence.
- Grep locates one known error only. Same-class/full-set checks enumerate everything.

## LuCI
- require block before all var declarations.
- Status blocks must wire poll.add and re-read; a static value is a bug.
- Every fs.read/fs.exec path needs an ACL grant; rpcd matches the true path after symlink resolution.
- Tab/section titles via T() with inline zh dictionary; body-only i18n is incomplete. Compare sibling pages side by side.
- Long operations (download/flash) run in background script + status file polling; never hold an XHR open. Verify sha256 digest and sysupgrade --test before flashing, exactly once.
- Native LuCI/Argon style only.

## Firmware presets
- WiFi preset in START=99 init.d service, never uci-defaults (wireless config does not exist yet there). Never bake a whole wireless config.
- Default SSID/hostname: fix generation source or preset in image; check the actual generation file in the build tree (mac80211.uc, not .sh) and fail loud if not found.
- init.d/uci-defaults/hotplug scripts need mode 100755 in git. Contents-API pushes create 100644.
- Push path is the repo path; it does not rename. Verify pushes by path+mode+size+blob.
- Config deletion: trace select chains (INCLUDE_* defaults); manifest without the package is the proof.
- Structural problems are fixed in firmware, never by on-device commands.

## Builds and releases
- Beta from test, stable from main only after device flash test; stable rebuilt, never re-tag beta.
- One branch compiles at a time per project; merge compiles main only; check 1 minute after triggering.
- Batch successive fixes, local-check, push once.
- Release notes English only, same-channel comparison (main vs main, beta vs beta), list actual changes item by item, tag pinned to build commit.
- Cache cleanup: scope to current ref, delete by id; identical keys across refs must not delete the kept cache.
- Workflow concurrency groups keyed by device cancel queued runs of the other branch; sequence triggers.
- IPQ807x: no builds until explicitly ordered.

## Consistency surfaces
- Status Firmware Version, footer, login footer, top-bar logo/hostname, menu+ACL, wifi preset, adblock body+UI, NSS status, update check, sysupgrade, plugin set by hardware, README known-issues table, promo page.
- Hardware differences are real: what the 256 MB board omits must exist where hardware allows; a fix for a condition one product lacks is not copied for symmetry.
- Official model names everywhere, zh+en both. CR880X uppercase. Brand ZWRT.
- No fork-of-a-fork: trace to original upstream; attribute only after verifying presence.
