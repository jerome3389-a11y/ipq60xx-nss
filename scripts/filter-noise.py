#!/usr/bin/env python3
"""Filter known build noise from a command's output (stdin -> stdout).

Dropped, with a one-line count at the end instead of a screenful:
  * "WARNING: Makefile ... dependency on ... does not exist" —
    feeds scan warnings for packages we do not select; their optional
    deps are absent from the feed index by design.
  * kconfig "recursive dependency detected" blocks from feed
    packages we do not select (qt5/qt6, netatalk, ...).
Everything else passes through unchanged. Exit code is the
producer's (pipefail), this filter always exits 0.
"""
import re, sys
DROP = re.compile(r"^(WARNING: (Makefile .* (build )?dependency on .* does not exist|No feed for package .* found)|.*does not support (CSS|JavaScript|Lua) source minification)$")
count = 0
skip_block = False
for line in sys.stdin:
    if "error: recursive dependency detected" in line:
        skip_block = True; count += 1; continue
    if skip_block:
        if line.strip() == "" or line.startswith(("tmp/", "feeds/", "\t", "For a resolution", "subsection")):
            continue
        skip_block = False
    line = re.sub(r"(done)WARNING: Makefile .* does not exist", r"\1", line)
    if DROP.match(line.strip()):
        count += 1; continue
    sys.stdout.write(line)
if count:
    print(f"(filtered {count} known feed-scan noise lines; see scripts/filter-noise.py)")
