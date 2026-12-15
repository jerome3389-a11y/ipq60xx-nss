#!/usr/bin/env python3
"""Post-build artifact gate: one compile surfaces every problem at once.
Checks manifest vs selected packages, rootfs overlay presence/mode,
preset quoting, sysctl, hostname, update-check JS. Reports ALL failures."""
import glob, os, re, sys
ow = sys.argv[1] if len(sys.argv) > 1 else "openwrt"
fails, passes = [], []
def check(name, ok, detail=""):
    (passes if ok else fails).append(f"{name} {detail}".strip())
# manifest
mans = glob.glob(f"{ow}/bin/targets/*/*/*.manifest")
check("manifest-exists", bool(mans), str(mans))
manifest = set()
for m in mans:
    for line in open(m, errors="ignore"):
        manifest.add(line.split(" - ")[0].strip())
check("manifest-nonempty", len(manifest) > 50, f"{len(manifest)} packages")
# selected packages present in manifest (skip virtual/config-only)
cfg = open(f"{ow}/.config", errors="ignore").read() if os.path.exists(f"{ow}/.config") else ""
selected = re.findall(r"^CONFIG_PACKAGE_([A-Za-z0-9_.+-]+)=y", cfg, re.M)
missing = [p for p in selected if p.startswith("luci-app-") and "_INCLUDE_" not in p and p not in manifest and p != "luci-app-argon-config"]
# kmod names differ (kmod-foo vs foo); report only non-kmod missing
check("selected-packages-in-manifest", not missing, "missing: " + ",".join(missing[:20]))
# rootfs
roots = glob.glob(f"{ow}/build_dir/target-*/root-*")
check("rootfs-exists", bool(roots))
root = roots[0] if roots else ""
def rf(p): return os.path.join(root, p) if root else ""
for rel in ["etc/init.d/wifi-preset", "etc/uci-defaults/99-custom", "etc/sysctl.conf"]:
    p = rf(rel)
    check(f"rootfs:{rel}", os.path.exists(p))
    if rel.startswith("etc/init.d") and os.path.exists(p):
        check(f"exec:{rel}", os.access(p, os.X_OK))
wp = rf("etc/init.d/wifi-preset")
if os.path.exists(wp):
    t = open(wp, errors="ignore").read()
    check("wifi-preset-no-quoted-uci", not re.search(r"uci set \S+='", t))
    check("wifi-preset-ssid", "ZWRT" in t)
sc = rf("etc/sysctl.conf")
if os.path.exists(sc):
    t = open(sc, errors="ignore").read()
    check("sysctl-bbr", "tcp_congestion_control" in t or "bbr" in t)
uc = rf("etc/uci-defaults/99-custom")
if os.path.exists(uc):
    check("hostname-zwrt", "ZWRT" in open(uc, errors="ignore").read())
js = rf("www/luci-static/resources/view/zwrt/update.js")
check("update-check-js-exists", os.path.exists(js))
if os.path.exists(js):
    t = open(js, errors="ignore").read()
    check("update-check-js", "releases/latest" in t)
for p in passes: print(f"PASS {p}")
for f in fails: print(f"FAIL {f}")
print(f"ARTIFACT CHECK: {'ALL PASS' if not fails else str(len(fails))+' FAIL'} ({len(passes)} pass)")
summary = os.environ.get("GITHUB_STEP_SUMMARY")
if summary:
    with open(summary, "a") as fh:
        fh.write("\n## Artifact check\n\n| Check | Result |\n|---|---|\n")
        for p in passes: fh.write(f"| {p} | PASS |\n")
        for f in fails: fh.write(f"| {f} | FAIL |\n")
sys.exit(1 if fails else 0)
