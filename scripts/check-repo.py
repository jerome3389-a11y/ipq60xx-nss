#!/usr/bin/env python3
"""Repository consistency check — first build step, also runnable locally:
    python3 scripts/check-repo.py
Prints one PASS/FAIL line per check so a failure is readable at a
glance in the job log and in the step summary. Exits 1 on any FAIL.

Checks (the failure classes that have actually broken these builds):
  refs       every repo file the workflow references exists here
  image      factory image suffix matches the device image type
  branches   main/test file lists identical; content may differ only
             in feeds.conf (pin) and .github/upstream-state.json
  modes      overlay init.d/uci-defaults scripts executable in git
  shell      overlay scripts parse (dash), diy.sh parses (bash)
  js         LuCI overlay JS parses (node --check, if node exists)
  config     no duplicate CONFIG_ symbols in configs/*.config
  sysctl     diy.sh does not write sysctl (overlay file overwrites it)
"""
import os, re, subprocess, sys
WORKFLOW = ".github/workflows/build-jdcloud.yml"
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
sys.exit(1 if failed else 0)
