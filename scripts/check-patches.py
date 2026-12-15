#!/usr/bin/env python3
"""Pre-compile patch gate: our injected patches must not duplicate or
break base-tree patches. For each patches/*.patch, find base patches
touching the same file; if a base patch already makes our change
(same added line) or removes a line our context needs, FAIL before
compiling instead of撞墙 two hours in."""
import glob, os, re, sys
repo, ow = ".", (sys.argv[1] if len(sys.argv)>1 else "openwrt")
fails=[]
def lines(p, sign):
    return [l[1:].strip() for l in open(p,errors="ignore") if l.startswith(sign) and not l.startswith(sign*3)]
base_patches = glob.glob(f"{ow}/package/**/patches/*.patch", recursive=True)+glob.glob(f"{ow}/target/**/patches*/*.patch", recursive=True)
base_targets = {}
for base in base_patches:
    bt = re.findall(r'^\+\+\+ b/(.+)$', open(base,errors="ignore").read(), re.M)
    base_targets[base] = set(os.path.basename(t) for t in bt)
for patch in sorted(glob.glob("patches/*.patch")):
    added, removed = lines(patch,'+'), lines(patch,'-')
    targets = re.findall(r'^\+\+\+ b/(.+)$', open(patch,errors="ignore").read(), re.M)
    # base patches anywhere in tree with same target basename
    tnames = set(os.path.basename(t) for t in targets)
    for base in base_patches:
        if os.path.basename(base)==os.path.basename(patch): continue
        if not tnames & base_targets[base]: continue
        b_added, b_removed = lines(base,'+'), lines(base,'-')
        dup=[a for a in added if len(a.strip())>12 and a in b_added]
        broken=[r for r in removed if len(r.strip())>12 and r in b_removed]
        if dup: fails.append(f"{patch} duplicates {base}: {dup[:2]}")
        if broken: fails.append(f"{patch} context broken by {base}: {broken[:2]}")
for f in fails: print("FAIL",f)
print(f"PATCH CHECK: {'ALL PASS' if not fails else str(len(fails))+' FAIL'}")
sys.exit(1 if fails else 0)
