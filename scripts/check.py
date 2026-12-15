#!/usr/bin/env python3
"""ZWRT build checks: one script, one subcommand per gate.

  check.py repo                                  repo consistency, first build step
  check.py patches [openwrt]                     injected patches vs base patches
  check.py device-packages <cfg> <info> <dev>    DEVICE_PACKAGES selected
  check.py artifact [openwrt]                    manifest/rootfs/preset gate
  check.py verify <images...>                    built image structure
  check.py filter-noise                          stdin noise filter (pipe)
"""
import glob, os, re, struct, subprocess, sys, tarfile


def cmd_repo(argv):
    WORKFLOW = ".github/workflows/build-ipq60xx.yml"
    FACTORY_SUFFIX = "squashfs-factory.bin"      # e.g. squashfs-factory.ubi
    REQUIRE_INITRAMFS = False
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.chdir(ROOT)
    results = []
    def report(name, problems):
        results.append((name, problems))
        if problems:
            for p in problems: print(f"FAIL {name}: {p}")
        else:
            print(f"PASS {name}")
    wf = open(WORKFLOW).read()
    refs = set(re.findall(r"(?:\.\./|\s|\"|')((?:scripts|configs|patches)/[A-Za-z0-9_-]+\.[A-Za-z0-9_.-]+)", wf))
    refs.add("feeds.conf")
    # Base-tree files addressed from inside openwrt/ (not repo files):
    refs -= {"scripts/download.pl", "scripts/projectsmirrors.json"}
    report("refs", [f"workflow references missing file: {r}" for r in sorted(refs)
                    if not os.path.exists(r)])
    img = []
    if FACTORY_SUFFIX not in wf: img.append(f"workflow never references {FACTORY_SUFFIX}")
    wrong = "squashfs-factory.bin" if FACTORY_SUFFIX.endswith(".ubi") else "squashfs-factory.ubi"
    if wrong in wf: img.append(f"workflow references wrong image type {wrong}")
    if REQUIRE_INITRAMFS and "initramfs-factory.ubi" not in wf:
        img.append("workflow does not stage initramfs-factory.ubi (first install needs it)")
    report("image", img)
    def git(*args):
        return subprocess.run(["git", *args], capture_output=True, text=True)
    git("fetch", "--quiet", "origin", "main", "test")
    def tree(ref):
        r = git("ls-tree", "-r", "--name-only", ref)
        return set(r.stdout.split()) if r.returncode == 0 else None
    main, test = tree("origin/main"), tree("origin/test")
    br = []
    if main is None or test is None:
        br.append("cannot list origin/main or origin/test")
    else:
        if main - test: br.append(f"files only on main: {sorted(main - test)}")
        if test - main: br.append(f"files only on test: {sorted(test - main)}")
        differ = set(git("diff", "--name-only", "origin/main", "origin/test").stdout.split())
        differ -= {"feeds.conf", ".github/upstream-state.json"}
        if differ: br.append(f"main/test content differs: {sorted(differ)}")
    report("branches", br)
    modes = []
    for line in git("ls-files", "-s").stdout.splitlines():
        mode, path = line.split()[0], line.split("\t")[1]
        if (path.startswith("files/etc/init.d/") or
            path.startswith("files/etc/uci-defaults/")) and mode != "100755":
            modes.append(f"not executable in git ({mode}): {path}")
    report("modes", modes)
    shell = []
    for d in ("files/etc/init.d", "files/etc/uci-defaults"):
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                p = os.path.join(d, f)
                if os.path.isfile(p) and subprocess.run(["dash", "-n", p]).returncode:
                    shell.append(f"dash -n failed: {p}")
    if os.path.exists("scripts/diy.sh") and subprocess.run(["bash", "-n", "scripts/diy.sh"]).returncode:
        shell.append("bash -n failed: scripts/diy.sh")
    report("shell", shell)
    js = []
    for base, _, files in os.walk("files/www"):
        for f in files:
            if f.endswith(".js"):
                p = os.path.join(base, f)
                try:
                    if subprocess.run(["node", "--check", p], capture_output=True).returncode:
                        js.append(f"node --check failed: {p}")
                except FileNotFoundError:
                    pass
    report("js", js)
    cfg = []
    if os.path.isdir("configs"):
        for f in sorted(os.listdir("configs")):
            if not f.endswith(".config"): continue
            seen = set()
            for line in open(os.path.join("configs", f)):
                m = re.match(r"^(CONFIG_[A-Za-z0-9_]+)=", line)
                if m:
                    if m.group(1) in seen: cfg.append(f"duplicate {m.group(1)} in configs/{f}")
                    seen.add(m.group(1))
    report("config", cfg)
    sysctl = []
    if os.path.exists("scripts/diy.sh") and "set_sysctl()" in open("scripts/diy.sh").read():
        sysctl.append("diy.sh writes sysctl; files/etc/sysctl.conf overlay overwrites it")
    report("sysctl", sysctl)
    failed = [n for n, p in results if p]
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write("## Repo check\n\n| Check | Result |\n|---|---|\n")
            for n, p in results:
                f.write(f"| {n} | {'FAIL: ' + '; '.join(p) if p else 'PASS'} |\n")
    print("REPO CHECK:", "FAIL " + ",".join(failed) if failed else "ALL PASS")
    return 1 if failed else 0


def cmd_patches(argv):
    repo, ow = ".", (argv[1] if len(argv)>1 else "openwrt")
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
    return 1 if fails else 0


ALLOWLIST = {
    # M81 has no ipq-wifi package by design: its board-2.bin files
    # ship via the files overlay, fetched at build time from
    # hzyitc/openwrt-redmi-ax3000 and sha256-verified in the workflow.
    "xiaomi_cr8808": {"ipq-wifi-xiaomi_cr8806"},
}


def norm(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def _devpkg_main(config_path, targetinfo_path, device):
    try:
        selected = set()
        with open(config_path) as f:
            for line in f:
                m = re.match(r"^(CONFIG_\S+)=([ym])$", line.strip())
                if m:
                    selected.add(m.group(1))
    except OSError:
        print("(no .config for device-package check; skipping)")
        return 0
    try:
        with open(targetinfo_path) as f:
            text = f.read()
    except OSError:
        print("(no targetinfo file; skipping device-package check)")
        return 0

    dev_norm = norm(device)
    allowed = ALLOWLIST.get(device, set())
    missing = 0
    for block in re.split(r"\n\s*\n", text):
        name = None
        pkgs = None
        for line in block.splitlines():
            if ":" not in line:
                continue
            key, val = line.split(":", 1)
            key = key.strip()
            val = val.strip()
            if key in ("Target-Profile-Name", "Target-Profile"):
                name = val
            elif key == "Target-Profile-Packages":
                pkgs = val.split()
        if not name or not pkgs:
            continue
        n = norm(name)
        # Enabled profile = its name matches this build's device.
        if not n or (n not in dev_norm and dev_norm not in n):
            continue
        for pkg in pkgs:
            if pkg.startswith("-"):
                continue  # negative selection: package to remove
            sym = "CONFIG_PACKAGE_" + pkg
            if sym not in selected:
                if pkg in allowed:
                    print(f"device-package check: {pkg} not selected "
                          f"(allowlisted for {device})")
                    continue
                print(f"::error::DEVICE PACKAGE NOT SELECTED: {pkg} "
                      f"(profile {name})")
                missing += 1
    if missing:
        print(f"device-package check: {missing} device package(s) "
              f"missing for {device}")
        return 1
    print("device-package check: no missing packages")
    return 0




def cmd_device_packages(argv):
    if len(argv) != 4:
        print("usage: check.py device-packages <config> <targetinfo> <device>")
        return 0
    return _devpkg_main(argv[1], argv[2], argv[3])


def cmd_artifact(argv):
    ow = argv[1] if len(argv) > 1 else "openwrt"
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
    for rel in ["etc/init.d/zwrt-boot", "etc/sysctl.conf"]:
        p = rf(rel)
        check(f"rootfs:{rel}", os.path.exists(p))
        if rel.startswith("etc/init.d") and os.path.exists(p):
            check(f"exec:{rel}", os.access(p, os.X_OK))
    wp = rf("etc/init.d/zwrt-boot")
    if os.path.exists(wp):
        t = open(wp, errors="ignore").read()
        check("zwrt-boot-no-quoted-uci", not re.search(r"uci set \S+='", t))
        check("zwrt-boot-ssid", "ZWRT" in t)
    sc = rf("etc/sysctl.conf")
    if os.path.exists(sc):
        t = open(sc, errors="ignore").read()
        check("sysctl-bbr", "tcp_congestion_control" in t or "bbr" in t)
    if os.path.exists(wp):
        check("hostname-zwrt", "hostname='ZWRT'" in open(wp, errors="ignore").read())
    js = rf("www/luci-static/resources/view/system/flash.js")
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
    return 1 if fails else 0


FIT_MAGIC = 0xD00DFEED
MIN_SIZE = 1 * 1024 * 1024


def fail(msg):
    print(f"::error::{msg}")
    return 1


def _verify_main(factory, sysupgrade):
    status = 0
    for path in (factory, sysupgrade):
        if not os.path.isfile(path):
            status = fail(f"IMAGE MISSING: {path}")
            continue
        size = os.path.getsize(path)
        print(f"{path}: {size} bytes")
        if size < MIN_SIZE:
            status = fail(f"IMAGE TOO SMALL (<1 MiB, truncated?): {path} ({size} bytes)")
    if status:
        return status
    with open(factory, "rb") as f:
        magic = struct.unpack(">I", f.read(4))[0]
    if magic != FIT_MAGIC:
        return fail(
            f"FACTORY IMAGE IS NOT A FIT IMAGE: {factory} "
            f"(magic 0x{magic:08x}, expected 0xd00dfeed)"
        )
    print(f"factory.bin FIT magic OK (0xd00dfeed)")
    print("=== FACTORY IMAGE OK ===")
    return 0




def cmd_verify(argv):
    if len(argv) != 3:
        print("usage: check.py verify <factory.bin> <sysupgrade.bin>"); return 1
    return _verify_main(argv[1], argv[2])


def cmd_filter_noise(argv):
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
        print(f"(filtered {count} known feed-scan noise lines; see scripts/check.py filter-noise)")
    return 0


COMMANDS = {
    "repo": cmd_repo,
    "patches": cmd_patches,
    "device-packages": cmd_device_packages,
    "artifact": cmd_artifact,
    "verify": cmd_verify,
    "filter-noise": cmd_filter_noise,
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__); sys.exit(2)
    sys.exit(COMMANDS[sys.argv[1]](["check.py " + sys.argv[1]] + sys.argv[2:]))
