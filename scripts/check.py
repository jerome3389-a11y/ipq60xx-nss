#!/usr/bin/env python3
"""ZWRT build checks: one script, one subcommand per gate.

  check.py repo                                  repo consistency, first build step
  check.py patches [openwrt]                     injected patches vs base patches
  check.py device-packages <cfg> <info> <dev>    DEVICE_PACKAGES selected
  check.py artifact [openwrt]                    manifest/rootfs/preset gate
  check.py verify <images...>                    built image structure
  check.py filter-noise                          stdin noise filter (pipe)
  check.py upstream-watch                        weekly upstream move -> beta
  check.py prepush                               real-repo full gate before push
  check.py dep-closure [openwrt]                 selected-package dependency closure
"""
import base64, glob, hashlib, json, os, re, struct, subprocess, sys, tarfile
import urllib.error, urllib.parse, urllib.request
from datetime import date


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
    git("fetch", "--quiet", "origin", "main")
    def tree(ref):
        r = git("ls-tree", "-r", "--name-only", ref)
        return set(r.stdout.split()) if r.returncode == 0 else None
    br = [] if tree("origin/main") else ["cannot list origin/main"]
    report("branches", br)
    pub = []
    if 'if [ "$IS_BETA" = "true" ]' not in wf or "--prerelease" not in wf:
        pub.append("publish step does not decide latest/prerelease by IS_BETA channel")
    if "$BRANCH" in wf or "BRANCH:" in wf or 'refs/heads/main" ]' in wf:
        pub.append("workflow still decides by branch (single main branch; beta on main breaks publish)")
    # Release-notes gate (2026-12-22, interval widened 2026-12-31):
    # previous release tag (most recent, either channel) must
    # resolve or the release FAILS. The 72/35/14-beta notes silently
    # fell back to git log -10 because "--jq -r" is invalid for gh
    # (-r became the jq expression) and stderr was swallowed.
    wf_code = "\n".join(l for l in wf.splitlines() if not l.lstrip().startswith("#"))
    if "--jq -r" in wf_code:
        pub.append("gh --jq takes the expression directly; --jq -r breaks release list (PREV_TAG root cause)")
    if "git log -10" in wf_code:
        pub.append("release notes must not fall back to git log -10; unresolvable PREV_TAG fails")
    if "FAIL release-notes:" not in wf:
        pub.append("release changelog step has no fail-closed PREV_TAG error (FAIL release-notes:)")
    if "Upstream base updated" not in wf or "No changes in this repository since" not in wf:
        pub.append("beta empty-interval changelog must report upstream base/NSS change, not FAIL")
    if "empty changelog interval" not in wf:
        pub.append("stable-after-stable empty changelog interval must still FAIL")
    if "Stable rebuild of" not in wf:
        pub.append("stable-after-beta empty interval must state the pinned-upstream rebuild, not fail or repeat beta notes")
    if 'case "$t" in *-beta)' in wf_code:
        pub.append("release notes must compare against the most recent release either channel, not same-channel only")
    if "gh release list" in wf and "--exclude-drafts" not in wf:
        pub.append("gh release list must exclude drafts when resolving PREV_TAG")
    report("publish", pub)
    modes = []
    for line in git("ls-files", "-s").stdout.splitlines():
        mode, path = line.split()[0], line.split("\t")[1]
        if (path.startswith("files/etc/init.d/") or
            path.startswith("files/etc/uci-defaults/") or
            path.startswith("files/etc/hotplug.d/") or
            path.startswith("files/usr/sbin/")) and mode != "100755":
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

    # Hard gate (2026-12-23): master ffmpeg defaults LIBDRM and
    # both V4L2 hwaccels on; libdrm depends on VIDEO_SUPPORT,
    # absent on this router target, so libffmpeg is unselectable
    # and defconfig drops minidlna (run 51236859853). Every
    # device config selecting minidlna must explicitly turn all
    # three off. Missing configs dir fails, never passes empty.
    ff = []
    FFMPEG_OFF = ("CONFIG_FFMPEG_LIBDRM", "CONFIG_FFMPEG_V4L2_M2M",
                  "CONFIG_FFMPEG_V4L2_REQUEST")
    if not os.path.isdir("configs"):
        ff.append("configs/ missing (ffmpeg-hwaccel gate cannot pass empty)")
    else:
        checked = 0
        for f in sorted(os.listdir("configs")):
            if not f.endswith(".config"): continue
            text = open(os.path.join("configs", f)).read()
            if "CONFIG_PACKAGE_minidlna=y" not in text: continue
            checked += 1
            for sym in FFMPEG_OFF:
                if f"# {sym} is not set" not in text:
                    ff.append(f"configs/{f}: {sym} not explicitly off "
                              f"(libffmpeg unselectable, minidlna dropped)")
                if re.search(rf"^{sym}=", text, re.M):
                    ff.append(f"configs/{f}: {sym} set on")
        if not checked:
            ff.append("no config selects minidlna (ffmpeg-hwaccel gate empty)")
    report("ffmpeg-hwaccel", ff)

    # Hard gate (2026-12-23): diy.sh must disable the ffmpeg
    # deinterlace_v4l2m2m filter. packages master patch 140 adds
    # it with no configure dependency, so it compiles even with
    # LIBDRM/V4L2 off and fails on drm_fourcc.h (run 51239421510).
    # Comment-only mentions do not count; missing diy.sh fails.
    fd = []
    if not os.path.exists("scripts/diy.sh"):
        fd.append("scripts/diy.sh missing (ffmpeg-deinterlace gate cannot pass empty)")
    else:
        code = "\n".join(l.split("#", 1)[0]
                          for l in open("scripts/diy.sh", errors="ignore"))
        if "FFMPEG_CONFIGURE += --disable-filter=deinterlace_v4l2m2m" not in code:
            fd.append("scripts/diy.sh does not append the deinterlace_v4l2m2m "
                      "disable to FFMPEG_CONFIGURE (the feed Makefile has no "
                      "CONFIGURE_ARGS; master ffmpeg filter compiles "
                      "unconditionally, drm_fourcc.h missing on this target)")
        if "CONFIGURE_ARGS" in code:
            fd.append("scripts/diy.sh references CONFIGURE_ARGS, which the "
                      "ffmpeg feed Makefile does not define (run 51338210876)")
        if "feeds/packages/multimedia/ffmpeg/Makefile" not in code:
            fd.append("scripts/diy.sh does not address the ffmpeg feed Makefile")
    report("ffmpeg-deinterlace", fd)

    # Hard gate (2026-12-24): minidlna must ride libffmpeg-mini,
    # not full libffmpeg. Master minidlna DEPENDS +libffmpeg
    # force-selects the full variant (+5.5MB compressed, build 42)
    # and conflicts with mini; diy.sh section 10 rewrites the
    # dependency, configs select mini explicitly. Either half
    # missing silently ships full ffmpeg or drops minidlna.
    fs = []
    if not os.path.isdir("configs"):
        fs.append("configs/ missing (ffmpeg-slim gate cannot pass empty)")
    else:
        checked = 0
        for f in sorted(os.listdir("configs")):
            if not f.endswith(".config"): continue
            text = open(os.path.join("configs", f)).read()
            if "CONFIG_PACKAGE_minidlna=y" not in text: continue
            checked += 1
            if "CONFIG_PACKAGE_libffmpeg-mini=y" not in text:
                fs.append(f"configs/{f}: libffmpeg-mini not selected "
                          f"(full libffmpeg ships, +5.5MB)")
            if re.search(r"^CONFIG_PACKAGE_libffmpeg=y", text, re.M):
                fs.append(f"configs/{f}: full libffmpeg selected "
                          f"(conflicts with libffmpeg-mini)")
        if not checked:
            fs.append("no config selects minidlna (ffmpeg-slim gate empty)")
    if not os.path.exists("scripts/diy.sh"):
        fs.append("scripts/diy.sh missing (ffmpeg-slim gate cannot pass empty)")
    else:
        code = "\n".join(l.split("#", 1)[0]
                          for l in open("scripts/diy.sh", errors="ignore"))
        if "feeds/packages/multimedia/minidlna/Makefile" not in code:
            fs.append("scripts/diy.sh does not address the minidlna "
                      "feed Makefile (dependency stays full libffmpeg)")
        if 'replace_checked "$MINIDLNA_MAKEFILE"' not in code:
            fs.append("scripts/diy.sh does not run replace_checked on "
                      "the minidlna Makefile (static mentions do not count)")
        if "+libffmpeg-mini" not in code:
            fs.append("scripts/diy.sh does not rewrite minidlna "
                      "dependency to libffmpeg-mini")
    report("ffmpeg-slim", fs)

    # Hard gate (2026-12-24): sing-box naive outbound off, no
    # libcronet. immortalwrt packages master forces naive on via
    # def_bool y (no prompt; build 42 shipped 7.9MB libcronet);
    # diy.sh section 11 flips that stanza to def_bool n and asserts
    # the conditional dependency/tag shape. Configs must not select
    # libcronet or the naive symbol either. Comment mentions do
    # not count; the section must run before DIY OK.
    sn = []
    if not os.path.exists("scripts/diy.sh"):
        sn.append("scripts/diy.sh missing (singbox-naive gate cannot pass empty)")
    else:
        code = "\n".join(l.split("#", 1)[0]
                          for l in open("scripts/diy.sh", errors="ignore"))
        for need, why in (
            ("SING_BOX_BUILD_NAIVE_OUTBOUND", "naive symbol"),
            ("def_bool n", "def_bool n flip"),
            ("+SING_BOX_BUILD_NAIVE_OUTBOUND:libcronet",
             "conditional libcronet dependency assertion"),
            ("$(if $(CONFIG_SING_BOX_BUILD_NAIVE_OUTBOUND),with_naive_outbound)",
             "conditional with_naive_outbound tag assertion"),
        ):
            if need not in code:
                sn.append(f"scripts/diy.sh lacks {why} "
                          f"(naive/libcronet ships again)")
        if "def_bool n" in code and "DIY OK" in code and \
                code.index("def_bool n") > code.index("DIY OK"):
            sn.append("scripts/diy.sh naive flip runs after DIY OK "
                      "(not on the execution path)")
    if not os.path.isdir("configs"):
        sn.append("configs/ missing (singbox-naive gate cannot pass empty)")
    else:
        checked = 0
        for f in sorted(os.listdir("configs")):
            if not f.endswith(".config"): continue
            text = open(os.path.join("configs", f)).read()
            if "CONFIG_PACKAGE_sing-box=y" not in text and "CONFIG_PACKAGE_sing-box-tiny=y" not in text: continue
            checked += 1
            if re.search(r"^CONFIG_PACKAGE_libcronet=y", text, re.M):
                sn.append(f"configs/{f}: libcronet selected")
            if re.search(r"^CONFIG_SING_BOX_BUILD_NAIVE_OUTBOUND=y", text, re.M):
                sn.append(f"configs/{f}: naive outbound selected")
        if not checked:
            sn.append("no config selects sing-box (singbox-naive gate empty)")
    report("singbox-naive", sn)

    # Hard gate (2026-12-24): sing-box unused build tags off
    # (tailscale/cloudflared/openvpn/openconnect/acme/usbip/dhcp).
    # immortalwrt full variant hardcodes them in GO_PKG_TAGS;
    # diy.sh section 12 deletes the seven exact lines and asserts
    # retained quic/utls/gvisor/clash_api/wireguard stay. Configs
    # must not select the tiny-variant symbols for removed tags.
    # Comment mentions do not count; must run before DIY OK.
    st = []
    REMOVED = ("TAILSCALE", "CLOUDFLARED", "OPENVPN", "OPENCONNECT",
               "ACME", "USBIP", "DHCP")
    if not os.path.exists("scripts/diy.sh"):
        st.append("scripts/diy.sh missing (singbox-tags gate cannot pass empty)")
    else:
        code = "\n".join(l.split("#", 1)[0]
                          for l in open("scripts/diy.sh", errors="ignore"))
        for need, why in (
            ("with_tailscale with_cloudflared with_openvpn with_openconnect with_acme with_usbip with_dhcp",
             "removed-tag deletion list"),
            ("with_quic with_utls with_gvisor with_clash_api with_wireguard",
             "retained-tag assertion list"),
            ("ENVIRON[\"TAGLINE\"]", "exact-line deletion mechanism"),
            ("ifeq ($(BUILD_VARIANT),full)", "full-variant anchor assertion"),
        ):
            if need not in code:
                st.append(f"scripts/diy.sh lacks {why} "
                          f"(unused sing-box tags ship silently)")
        if "with_tailscale" in code and "DIY OK" in code and \
                code.index("with_tailscale") > code.index("DIY OK"):
            st.append("scripts/diy.sh tag removal runs after DIY OK "
                      "(not on the execution path)")
    if not os.path.isdir("configs"):
        st.append("configs/ missing (singbox-tags gate cannot pass empty)")
    else:
        checked = 0
        for f in sorted(os.listdir("configs")):
            if not f.endswith(".config"): continue
            text = open(os.path.join("configs", f)).read()
            if "CONFIG_PACKAGE_sing-box=y" not in text and "CONFIG_PACKAGE_sing-box-tiny=y" not in text: continue
            checked += 1
            for sym in REMOVED:
                if re.search(rf"^CONFIG_SING_BOX_TINY_BUILD_{sym}=y", text, re.M):
                    st.append(f"configs/{f}: SING_BOX_TINY_BUILD_{sym} selected "
                              f"(removed sing-box tag back on)")
                if re.search(rf"^CONFIG_SINGBOX_WITH_{sym}=y", text, re.M):
                    st.append(f"configs/{f}: SINGBOX_WITH_{sym} selected "
                              f"(removed sing-box tag back on)")
        if not checked:
            st.append("no config selects sing-box (singbox-tags gate empty)")
    report("singbox-tags", st)
    sysctl = []
    if os.path.exists("scripts/diy.sh") and "set_sysctl()" in open("scripts/diy.sh").read():
        sysctl.append("diy.sh writes sysctl; files/etc/sysctl.conf overlay overwrites it")
    report("sysctl", sysctl)

    # Hard gate (2026-12-24): replace_checked mixed state. Before
    # and after coexisting passed the old post-check while the
    # before text shipped. The helper must assert before-absent
    # after the sed; allow-before is the audited exception class
    # (generic before pattern matching the after text, q6_region).
    rmix = []
    if not os.path.exists("scripts/diy.sh"):
        rmix.append("scripts/diy.sh missing (replace-mixed gate cannot pass empty)")
    else:
        diy_code = "\n".join(
            l for l in open("scripts/diy.sh", errors="ignore").read().splitlines()
            if not l.strip().startswith("#"))
        for need in ('local allow_before="${5:-}"',
                     '[ "$allow_before" != "allow-before" ]',
                     "Before text remains after replacement"):
            if need not in diy_code:
                rmix.append(f"scripts/diy.sh: replace_checked before-absent "
                            f"assertion missing: {need}")
        if diy_code.count("allow-before") > 2:
            rmix.append("scripts/diy.sh: allow-before used beyond the audited "
                        "exception (helper + q6_region call site)")
    report("replace-mixed", rmix)

    # Hard gate (2026-12-23): every third-party package source
    # tracks master. The ipq60xx luci feed on openwrt-25.12 lagged
    # sing-box latest (homeproxy legacy sniff fields, removed in
    # sing-box 1.13, client mode failed to start). Exempt: the
    # pinned NSS core feed and the base tree (not packages), and
    # repos whose default branch is main with no master branch
    # (qosmio/sqm-scripts-nss, NONGFAH/luci-app-athena-led).
    ms = []
    MAIN_DEFAULT = ("sqm-scripts-nss", "luci-app-athena-led")
    if not os.path.exists("feeds.conf"):
        ms.append("feeds.conf missing (master-sources gate cannot pass empty)")
    else:
        for line in open("feeds.conf"):
            line = line.strip()
            if not line.startswith("src-git "): continue
            parts = line.split()
            name = parts[1] if len(parts) > 1 else "?"
            url = parts[2] if len(parts) > 2 else ""
            if name in ("nss", "nss_packages"): continue
            want = ";main" if any(k in url for k in MAIN_DEFAULT) else ";master"
            if not url.endswith(want):
                ms.append(f"feeds.conf {name} not on {want[1:]}: {url}")
    for src in ("scripts/diy.sh", WORKFLOW):
        if not os.path.exists(src): continue
        for line in open(src, errors="ignore"):
            code = line.split("#", 1)[0]
            m = re.search(r"fetch_source\s+(\S+).*?\s(master|main|openwrt-[\w.]+)\s+\w+_COMMIT", code)
            if m:
                want = "main" if any(k in m.group(1) for k in MAIN_DEFAULT) else "master"
                if m.group(2) != want:
                    ms.append(f"{src} fetch_source {m.group(1)} branch {m.group(2)} != {want}")
            if "git clone" in code and ("package/" in code or "immortalwrt/luci" in code):
                if "--branch master" not in code:
                    ms.append(f"{src} package clone not --branch master: {code.strip()[:100]}")
    report("master-sources", ms)

    # Hard gate (2026-12-22): IPv6 PD preset must stay complete in
    # zwrt-boot, wan and lan sides. The 6018 base defaults do not
    # delegate (dhcp.lan.dhcpv6 deleted, ra_flags=none); deleting
    # any one preset line reintroduces that on one project only.
    # Comment lines are stripped first so a mention in a comment
    # cannot pass; a missing or empty file fails, never passes.
    ipv6pd = []
    zb = "files/etc/init.d/zwrt-boot"
    if not os.path.exists(zb):
        ipv6pd.append(f"{zb} missing (IPv6 PD preset gone)")
    else:
        code = "\n".join(l for l in open(zb, errors="ignore").read().splitlines()
                         if not l.strip().startswith("#"))
        if not code.strip():
            ipv6pd.append(f"{zb} empty (IPv6 PD preset gone)")
        for need in ("ipv6_preset() {",
                     "[ -f /etc/zwrt-ipv6pd-done ]",
                     "touch /etc/zwrt-ipv6pd-done",
                     "uci set network.wan.ipv6='1'",
                     "uci set network.wan6.proto='dhcpv6'",
                     "uci set network.wan6.device='@wan'",
                     "uci set network.wan6.reqaddress='try'",
                     "uci set network.wan6.reqprefix='auto'",
                     "uci set network.lan.ip6assign='60'",
                     "uci set dhcp.lan.dhcpv6='server'",
                     "uci set dhcp.lan.ra='server'",
                     "uci set dhcp.lan.ra_slaac='1'",
                     "uci delete dhcp.lan.ra_flags",
                     "uci add_list dhcp.lan.ra_flags='managed-config'",
                     "uci add_list dhcp.lan.ra_flags='other-config'",
                     "uci commit network",
                     "uci commit dhcp"):
            if need not in code:
                ipv6pd.append(f"{zb}: IPv6 PD preset line missing: {need}")
        if "uci delete dhcp.lan.ra_flags" in code and \
           "uci add_list dhcp.lan.ra_flags='managed-config'" in code and \
           code.index("uci delete dhcp.lan.ra_flags") > \
           code.index("uci add_list dhcp.lan.ra_flags='managed-config'"):
            ipv6pd.append(f"{zb}: ra_flags delete must precede add_list "
                          "(stale 'none' flag would survive)")
        if not re.search(r"(?m)^start\(\) \{.*?^\tipv6_preset$.*?^\}",
                         code, re.S):
            ipv6pd.append(f"{zb}: start() does not call ipv6_preset")
        # Marker order (2026-12-24): touch must follow a successful
        # network reload + odhcpd restart, failures logged, or a
        # failed apply is marked done forever with no retry.
        for need in ("if ! /etc/init.d/network reload; then",
                     "if ! /etc/init.d/odhcpd restart; then",
                     "will retry next boot"):
            if need not in code:
                ipv6pd.append(f"{zb}: ipv6_preset failure handling missing: {need}")
        if all(s in code for s in ("touch /etc/zwrt-ipv6pd-done",
                                   "/etc/init.d/network reload",
                                   "/etc/init.d/odhcpd restart")) and \
           code.index("touch /etc/zwrt-ipv6pd-done") < \
           max(code.index("/etc/init.d/network reload"),
               code.index("/etc/init.d/odhcpd restart")):
            ipv6pd.append(f"{zb}: ipv6pd marker written before reload/restart "
                          "(failed apply would never retry)")
    report("ipv6-pd", ipv6pd)

    # Hard gate (2026-12-22): official OpenWrt defaults. The
    # ImmortalWrt base tree's default-config deviations (991/999
    # uci-defaults, odhcpd dhcpv6=disabled, dhcp.conf cache/
    # dns_redirect, config_generate ImmortalWrt/CST-8/NTP branding,
    # fullcone NAT on by default, shellsync/syncdial in ppp,
    # mac80211 CN/ImmortalWrt/open-AP defaults, banner/profile
    # branding, default-settings package) are stripped in
    # scripts/diy.sh section 8 (8i strips banner/profile in the
    # base tree; a files/ overlay bypasses the base-files install
    # SED and shipped literal %PATH%, device-found 2026-12-24),
    # so first boot is official + ZWRT preset + NSS. Deleting any
    # one strip step reintroduces that deviation silently; comment
    # lines are stripped first so a mention cannot pass, and a
    # missing or empty file fails, never passes. The NSS layer
    # (992_set-nss-load, 15_smp_affinity) must stay asserted in
    # diy.sh, and feeds.conf must keep the documented feed choice:
    # NSS feeds present, routing/telephony/video official
    # master, packages/luci immortalwrt master (roy 2026-12-23) (official luci has
    # no homeproxy/arpbind/usb-printer, measured 2026-12-22).
    offd = []
    def code_of(path):
        if not os.path.exists(path):
            offd.append(f"{path} missing (official-defaults strip gone)")
            return ""
        text = "\n".join(l for l in open(path, errors="ignore").read().splitlines()
                         if not l.strip().startswith("#"))
        if not text.strip():
            offd.append(f"{path} empty (official-defaults strip gone)")
        return text
    diy = code_of("scripts/diy.sh")
    # One marker per diy.sh section-8 sub-step (8a-8h), so deleting
    # any single strip/keep step fails here by name; mutation-tested
    # per marker 2026-12-22 (evidence/mutation.txt).
    for need in (# 8a uci-defaults delete + NSS-layer keep asserts
                 "991_set-network.sh", "999_auto-restart.sh",
                 "992_set-nss-load.sh", "15_smp_affinity.sh",
                 "init.d/smp_affinity", "init.d/set-irq-affinity",
                 "sbin/cpuusage",
                 # Operation lines, not just names: deleting the
                 # assert/rm/sed line while the name survives in a
                 # verification grep must also fail (mutation-tested
                 # by line deletion, not only marker corruption).
                 '[ -f "$f" ] || { echo "FAIL NSS-layer file missing: $f"',
                 'rm -f "$f"',
                 # 8b odhcpd.defaults
                 "set dhcp.lan.dhcpv6=$V6MODE",
                 "add_list dhcp.lan.ra_flags=managed-config",
                 "add_list dhcp.lan.ra_flags=other-config",
                 "max_preferred_lifetime=2700",
                 "max_valid_lifetime=5400",
                 # 8c dhcp.conf
                 "min_cache_ttl", "use_stale_cache", "dns_redirect",
                 "sed -i '/option[[:space:]]min_cache_ttl/d; "
                 "/option[[:space:]]use_stale_cache/d; "
                 "/option[[:space:]]dns_redirect/d'",
                 "cachesize[[:space:]]8000", "nonegcache[[:space:]]1",
                 # 8d config_generate
                 "hostname='OpenWrt'", "timezone='GMT0'",
                 "zonename='UTC'",
                 "0.openwrt.pool.ntp.org", "1.openwrt.pool.ntp.org",
                 "2.openwrt.pool.ntp.org", "3.openwrt.pool.ntp.org",
                 # 8e fullconenat whole mechanism
                 "001-firewall4-add-support-for-fullcone-nat.patch",
                 "002-nftables-add-fullcone-expression-support.patch",
                 "config/firewall/patches/fullconenat.patch",
                 "package/network/utils/fullconenat",
                 "package/network/utils/fullconenat-nft",
                 "rm -rf package/network/utils/fullconenat "
                 "package/network/utils/fullconenat-nft",
                 "kmod-nft-fullcone", "flow_offloading",
                 "sed -i '/option[[:space:]]flow_offloading[[:space:]]/d; "
                 "/option[[:space:]]fullcone[[:space:]]/d'",
                 "grep -rqi 'fullcone'",
                 # 8f shellsync/syncdial
                 "package/network/services/shellsync",
                 "rm -rf package/network/services/shellsync",
                 "512-syncppp.patch",
                 r"\+kmod-ppp \+shellsync \+kmod-mppe",
                 "syncdial.config.enabled", "shellsync $ppp_if_cnt",
                 # 8g dropbear/uhttpd/boot/dhcpv6.script
                 "DirectInterface",
                 "sed -i '/option[[:space:]]DirectInterface/d'",
                 "listen_https",
                 "bits[[:space:]]+256", "ec_curve[[:space:]]+P-256",
                 "ec_curve:-P-256",
                 "resolv.conf.auto /tmp/resolv.conf.auto",
                 "sed -i '\\|ln -sf /tmp/resolv.conf.d/resolv.conf.auto "
                 "/tmp/resolv.conf.auto|d'",
                 "hotplug-call dhcpv6",
                 "sed -i '/hotplug-call dhcpv6/d'",
                 # 8h mac80211.uc country/ssid/disabled
                 r'\|\| "CN"', "ssid=.*OpenWrt",
                 r"disabled=.*defaults \? 0 : 1",
                 # 8i banner/profile strip in base tree
                 "package/base-files/files/etc/profile",
                 "package/base-files/files/etc/banner",
                 "BE FREE AND UNAFRAID", "alias ll=",
                 'export PATH="%PATH%"', "%D %V, %C"):
        if need not in diy:
            offd.append(f"scripts/diy.sh: official-defaults step missing: {need}")
    if "s/ImmortalWrt/ZWRT" in diy or "s/OpenWrt/ZWRT" in diy:
        offd.append("scripts/diy.sh: old SSID rename back (base must stay official OpenWrt)")
    # No banner/profile overlay: it bypasses the base-files
    # install SED (%PATH% / %D %V %C stay literal). And no
    # unreplaced %PLACEHOLDER% anywhere under files/.
    for rel in ("files/etc/banner", "files/etc/profile"):
        if os.path.exists(rel):
            offd.append(f"{rel}: overlay back (bypasses install SED, "
                        "ships literal placeholders)")
    for base, _, fnames in os.walk("files"):
        for fn in fnames:
            p = os.path.join(base, fn)
            body = open(p, errors="ignore").read()
            m = re.search(r"%[A-Z][A-Z0-9_-]*%", body)
            if m:
                offd.append(f"{p}: unreplaced placeholder {m.group(0)} "
                            "in overlay")
    feeds = code_of("feeds.conf")
    for need in ("src-git nss_packages ", "src-git sqm_scripts_nss ",
                 "src-git packages https://github.com/immortalwrt/packages.git;master",
                 "src-git luci https://github.com/immortalwrt/luci.git;master",
                 "src-git routing https://github.com/openwrt/routing.git;master",
                 "src-git telephony https://github.com/openwrt/telephony.git;master",
                 "src-git video https://github.com/openwrt/video.git;master"):
        if need not in feeds:
            offd.append(f"feeds.conf: documented feed line missing: {need}")
    for cfgname in ("configs/re-ss-01.config", "configs/re-cs-02.config"):
        cfgtext = code_of(cfgname)
        if re.search(r"^CONFIG_PACKAGE_default-settings(-chn)?=y", cfgtext, re.M):
            offd.append(f"{cfgname}: default-settings selected again (ImmortalWrt defaults)")
    system = code_of("files/etc/config/system")
    for need in ("option hostname 'ZWRT'", "option timezone 'CST-8'",
                 "option ttylogin '0'", "option log_size '128'",
                 "option compat_version '1.0'"):
        if need not in system:
            offd.append(f"files/etc/config/system: preset/official key missing: {need}")
    report("official-defaults", offd)

    # Hard gates for runtime-chain faults found on device (2026-12-16):
    # require order, NSS poll, thermal ACL real path, menu/ACL pairing.
    # Falsification-tested 2026-12-16: padding past a scan window, a
    # poll.add mention in a comment, deleting the NSS block, and
    # removing both thermal paths must all FAIL, not pass silently.
    luci = []
    for base, _, files in os.walk("files/www"):
        for f in files:
            if not f.endswith(".js"): continue
            p = os.path.join(base, f)
            seen_code = False
            in_block = False
            for i, l in enumerate(open(p, errors="ignore").read().splitlines()):
                s = l.strip()
                if in_block:
                    if "*/" in s: in_block = False
                    continue
                if s.startswith("/*"):
                    if "*/" not in s[2:]: in_block = True
                    continue
                if re.match(r"""['"]require\s+[\w./-]+(\s+as\s+\w+)?['"];?$""", s):
                    if seen_code: luci.append(f"require after code {p}:{i+1}")
                elif s and not s.startswith("'use strict'") and not s.startswith('"use strict"') and not s.startswith("//"):
                    seen_code = True
    nss = "files/www/luci-static/resources/view/status/include/16_nss_offload.js"
    if not os.path.exists(nss):
        luci.append("16_nss_offload.js missing (NSS status block gone)")
    elif not re.search(r"(?m)^\s*poll\.add\s*\(", open(nss).read()):
        luci.append("16_nss_offload.js has no poll.add (load never refreshes)")
    thermal_ok = False
    for aclp in glob.glob("files/usr/share/rpcd/acl.d/*.json"):
        t = open(aclp).read()
        if "/sys/devices/virtual/thermal" in t: thermal_ok = True
        if "/sys/class/thermal" in t and "/sys/devices/virtual/thermal" not in t:
            luci.append(f"{aclp}: thermal ACL missing virtual real path")
    if not thermal_ok:
        luci.append("no ACL grants /sys/devices/virtual/thermal (temperature cannot display)")
    for menup in glob.glob("files/usr/share/luci/menu.d/*.json"):
        for aclname in re.findall(r'"(luci-app-[a-z0-9-]+)"', open(menup).read()):
            if not os.path.exists(f"files/usr/share/rpcd/acl.d/{aclname}.json"):
                luci.append(f"{menup}: ACL {aclname} missing")

    # Hard gate (2026-12-17): custom tab titles and verdict words must go
    # through T() with the zh dictionary and document-lang fallback, the
    # same way Service Trim does; _('Firmware Update') shipped English
    # tab titles on all three projects, and CR/807 startup.js lagged JD.
    flash_p = "files/www/luci-static/resources/view/system/flash.js"
    startup_p = "files/www/luci-static/resources/view/system/startup.js"
    for p, need, forbid in (
        (flash_p, ["T('Firmware Update')", "document.documentElement.lang"],
         ["_('Firmware Update')"]),
        (startup_p, ["T('Service Trim')", "T(p[3])", "T('boot')",
                     "T('running')", "document.documentElement.lang",
                     '"unused":', '"used":', '"boot":', '"running":',
                     '"enabled":', '"disabled":', '"yes":', '"no":'],
         ["_('Service Trim')", "_(p[3])"]),
    ):
        if not os.path.exists(p):
            luci.append(f"{p} missing (custom tab page gone)")
            continue
        t = open(p).read()
        for s in need:
            if s not in t: luci.append(f"{p}: i18n marker missing {s}")
        for s in forbid:
            if s in t: luci.append(f"{p}: custom string bypasses T(): {s}")

    # Hard gate (2026-12-17): every fs.read/fs.exec path in overlay JS
    # must be granted in an ACL file; /proc/stat CPU usage shipped
    # without ACL and showed a permanent dash on device.
    acl_text = "".join(open(a).read() for a in glob.glob("files/usr/share/rpcd/acl.d/*.json"))
    for base, _, files in os.walk("files/www"):
        for f in files:
            if not f.endswith(".js"): continue
            p = os.path.join(base, f)
            for path in re.findall(r"fs\.(?:read|exec)\('([^']+)'", open(p, errors="ignore").read()):
                if path not in acl_text and path not in ("/etc/rc.local","/sbin/firstboot","/bin/tar","/sbin/reboot","/sbin/sysupgrade","/usr/bin/wget","/tmp/sysinfo/board_name","/etc/zwrt-version","/etc/sysupgrade.conf"):
                    luci.append(f"{p}: fs path {path} not granted in any ACL")
    report("luci", luci)

    rel = []
    if 'v="${v#*-}"' in wf: rel.append("old version parse v=${v#*-}")
    if "sed -E 's/^(ZWRT-" not in wf: rel.append("release version sed parse missing")
    for pat in re.findall(r'^\s+(\S+\*(?:factory|sysupgrade)\S*)\) echo', wf, re.M):
        if not pat.startswith("ZWRT-*-"): rel.append(f"FILE_LIST pattern not ZWRT-*-: {pat}")
    report("release-name", rel)

    # Hard gates (2026-12-23, three-failure review): mechanisms
    # 2/3-wiring/4/5. Master-izing feeds failed three times in the
    # formal pipeline because (2) the old branch value survived in
    # a second gate, (3) no dependency closure was checked before
    # compiling, (4) no trial build preceded the formal two-device
    # run, (5) Diagnose died on cd before printing anything.
    residue = []
    scan = ["feeds.conf", WORKFLOW, "scripts/check.py"]
    if os.path.exists("scripts/diy.sh"): scan.append("scripts/diy.sh")
    if os.path.isdir("configs"):
        scan += [f"configs/{f}" for f in sorted(os.listdir("configs"))
                 if f.endswith(".config")]
    if not os.path.exists("feeds.conf"):
        residue.append("feeds.conf missing (residue scan cannot pass empty)")
    for p in scan:
        if not os.path.exists(p):
            residue.append(f"{p} missing (residue scan cannot pass empty)")
            continue
        for i, line in enumerate(open(p, errors="ignore"), 1):
            if line.lstrip().startswith("#"): continue
            if re.search(r";openwrt-[0-9]", line):
                residue.append(f"{p}:{i}: old feed-branch policy residue: "
                               f"{line.strip()[:100]}")
            if (re.search(r"--branch\s+openwrt-[0-9]", line)
                    and "immortalwrt.git openwrt" not in line):
                residue.append(f"{p}:{i}: package clone on old branch: "
                               f"{line.strip()[:100]}")
    # Slim residue (2026-12-24): workflow required-sym lists must not
    # demand a slim-banned package (60xx trial failed FORK FEATURE
    # MISSING ca-certificates after slimming deleted it). Parse only
    # 'for sym in ...; do' blocks (continuations joined); comments
    # and sed-strip lines mentioning banned names are not demands.
    _banned_syms = ['ca-certificates', 'kmod-fs-f2fs', 'f2fs-tools']
    _wf_lines = wf.splitlines()
    _i = 0
    while _i < len(_wf_lines):
        _m = re.search(r"for sym in\s+(.*)", _wf_lines[_i])
        if not _m or _wf_lines[_i].lstrip().startswith("#"):
            _i += 1
            continue
        _start = _i + 1
        _chunk = _m.group(1)
        while "; do" not in _chunk and _i + 1 < len(_wf_lines):
            _i += 1
            _chunk += " " + _wf_lines[_i].strip()
        _chunk = _chunk.split("; do")[0]
        for _tok in _chunk.replace("\\", " ").split():
            if _tok in _banned_syms:
                residue.append(f"{WORKFLOW}:{_start}: workflow required-sym "
                               f"list demands slim-banned package: {_tok}")
        _i += 1
    report("policy-residue", residue)

    trial = []
    if wf.count("      trial:") < 2:
        trial.append("workflow trial input missing in dispatch/call "
                     "(Actions trial-build gate gone)")
    rel_head = wf.split("\n  release:", 1)[1].split("steps:", 1)[0] \
        if "\n  release:" in wf else ""
    if "!inputs.trial" not in rel_head:
        trial.append("release job does not exclude trial builds "
                     "(trial must never publish)")
    report("trial-build", trial)

    depw = []
    if "check.py dep-closure openwrt" not in wf:
        depw.append("workflow has no dep-closure step before compiling "
                    "(dependency closure table gate gone)")
    report("dep-closure-wired", depw)

    diag = []
    m = re.search(r"- name: Diagnose failure\n(.*?)(?=\n  release:|\Z)",
                  wf, re.S)
    if not m:
        diag.append("Diagnose failure step missing")
    else:
        block = m.group(1)
        guarded = ("[ -d openwrt ]" in block or "[ ! -d openwrt ]" in block
                   or "cd openwrt ||" in block)
        if not guarded:
            diag.append("Diagnose step cds into openwrt unguarded; a "
                        "pre-clone failure makes Diagnose itself fail "
                        "and masks the main failure")
        if "set +e" not in block and "|| true" not in block:
            diag.append("Diagnose step can fail itself (no set +e / || true)")
    report("diagnose-tolerant", diag)

    # Slim gate (2026-12-24): removed groups must stay removed.
    slim = []
    _cfgs = sorted(glob.glob("configs/*.config"))
    if not _cfgs: slim.append("configs/ missing (slim gate cannot pass empty)")
    for _c in _cfgs:
        _t = open(_c).read()
        for _p in ['ca-certificates', 'kmod-fs-f2fs', 'f2fs-tools']:
            if f"# CONFIG_PACKAGE_{_p} is not set" not in _t:
                slim.append(f"{_c}: slim pin missing for {_p}")
            if re.search(rf"^CONFIG_PACKAGE_{re.escape(_p)}=y", _t, re.M):
                slim.append(f"{_c}: slimmed package {_p} selected again")
        for _p in ['ca-bundle', 'minidlna', 'sing-box', 'luci-theme-argon']:
            if not re.search(rf"^CONFIG_PACKAGE_{re.escape(_p)}=y", _t, re.M):
                slim.append(f"{_c}: kept package {_p} no longer selected (slim gate)")
    report("slim", slim)

    # Hard gate (2026-12-24): update worker must spawn via setsid
    # (32 success chain; 36 dropped it, 6018 eMMC online update
    # then rebooted unflashed). Bare spawn must fail here.
    upd = []
    _upd_p = "files/usr/sbin/zwrt-update"
    if not os.path.isfile(_upd_p) or os.path.getsize(_upd_p) == 0:
        upd.append(f"{_upd_p} missing/empty (update-setsid gate cannot pass empty)")
    else:
        _code = "\n".join(l for l in open(_upd_p).read().splitlines()
                          if not l.lstrip().startswith("#"))
        if not re.search(r'^\s*setsid\s+"\$0"\s+"\$1"\s+"\$2"\s+"\$3"\s+bg\s+</dev/null\s+>>"\$LOG"\s+2>&1\s+&\s*$', _code, re.M):
            upd.append("zwrt-update worker not spawned via setsid (32 success chain)")
        if re.search(r'^\s*"\$0"\s+"\$1".*\bbg\b.*&\s*$', _code, re.M):
            upd.append("zwrt-update worker spawned bare without setsid")
        if not re.search(r'^echo \$\$ > "\$LOCK/pid"$', _code, re.M):
            upd.append("zwrt-update worker does not write own pid (setsid may fork; $! is wrapper)")
        if 'echo $! > "$LOCK/pid"' in _code:
            upd.append("zwrt-update launcher writes $! as worker pid (setsid may fork)")
    # Hard gate (2026-12-24): flash.js handleSysupgrade chain must
    # keep the upstream sysupgrade --test step producing res[2];
    # an empty then swallows [reply,res] and the modal hangs at
    # "Verifying" (6018 device). Catch must hide the modal.
    fc = []
    _fp = "files/www/luci-static/resources/view/system/flash.js"
    if not os.path.isfile(_fp) or os.path.getsize(_fp) == 0:
        fc.append(f"{_fp} missing/empty (flash-chain gate cannot pass empty)")
    else:
        _ft = open(_fp).read()
        if "fs.exec('/sbin/sysupgrade', [ '--test', '/tmp/firmware.bin' ])" not in _ft:
            fc.append("flash.js sysupgrade --test step missing (res[2] dangling)")
        if "reply.push(res); return reply;" not in _ft:
            fc.append("flash.js reply.push(res) missing (chain shape broken)")
        if re.search(r"function\(btn, reply\) \{\s*\}", _ft):
            fc.append("flash.js empty then swallows chain value")
        if "ui.hideModal(); ui.addNotification" not in _ft:
            fc.append("flash.js catch does not hide modal on failure")
    report("flash-chain", fc)
    report("update-setsid", upd)

    # Inline-sed result gate (2026-12-25 sweep): every workflow
    # sed -i must be followed by an assertion on its result, so a
    # silent no-op sed fails the build instead of shipping. The
    # markers are the assertion error strings; deleting an
    # assertion (or its sed) fails here. Mutation-tested.
    ised = []
    for _m in ['nss_ref injection failed', 'NSS firmware swap failed']:
        if _m not in wf:
            ised.append(f"workflow inline-sed result assertion missing: {_m}")
    if wf.count("sed -i") > 3:
        ised.append(f"workflow has {wf.count('sed -i')} inline sed -i, "
                    f"only 3 inline sed gated; "
                    f"add an assertion + marker for the new sed")
    report("inline-sed-results", ised)

    failed = [n for n, p in results if p]
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write("## Repo check\n\n| Check | Result |\n|---|---|\n")
            for n, p in results:
                f.write(f"| {n} | {'FAIL: ' + '; '.join(p) if p else 'PASS'} |\n")

    state_files = [WORKFLOW, "feeds.conf", "scripts/check.py"]
    if os.path.isdir("configs"):
        state_files += [f"configs/{f}" for f in sorted(os.listdir("configs"))
                        if f.endswith(".config")]
    _h = hashlib.sha256()
    _n = 0
    for p in sorted(state_files):
        if os.path.exists(p):
            _h.update(p.encode()); _h.update(open(p, "rb").read()); _n += 1
    print(f"STATE repo-check files={_n} sha256={_h.hexdigest()}")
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


# No exemptions: every DEVICE_PACKAGES entry for re-ss-01/re-cs-02
# must be selected. (A copied xiaomi_cr8808 entry sat here until
# 2026-12-25; it could never match a JDCloud device.)
ALLOWLIST = {}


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
        # Empty/missing never passes (2026-12-25 sweep): a missing
        # .config means the gate checked nothing.
        print(f"::error::DEVICE-PACKAGE CHECK: .config missing/unreadable: {config_path}")
        return 1
    try:
        with open(targetinfo_path) as f:
            text = f.read()
    except OSError:
        print(f"::error::DEVICE-PACKAGE CHECK: targetinfo missing/unreadable: {targetinfo_path}")
        return 1

    dev_norm = norm(device)
    allowed = ALLOWLIST.get(device, set())
    missing = 0
    matched = 0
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
        if not name:
            continue
        n = norm(name)
        # Enabled profile = its name matches this build's device.
        if not n or (n not in dev_norm and dev_norm not in n):
            continue
        matched += 1
        if not pkgs:
            print(f"::error::DEVICE-PACKAGE CHECK: profile {name} "
                  f"lists no packages (empty result)")
            return 1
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
    if not matched:
        print(f"::error::DEVICE-PACKAGE CHECK: no profile in "
              f"{targetinfo_path} matches device {device} (empty result)")
        return 1
    if missing:
        print(f"device-package check: {missing} device package(s) "
              f"missing for {device}")
        return 1
    print("device-package check: no missing packages")
    return 0




def cmd_device_packages(argv):
    if len(argv) != 4:
        print("usage: check.py device-packages <config> <targetinfo> <device>")
        return 2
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
    _banned = {'f2fs-tools', 'ca-certificates', 'kmod-fs-f2fs'}
    check("result:libcronet-absent", "libcronet" not in manifest)
    check("result:libffmpeg-full-absent", "libffmpeg" not in manifest and "libffmpeg-full" not in manifest)
    check("result:libffmpeg-mini-in-manifest", "libffmpeg-mini" in manifest)
    check("result:minidlna-in-manifest", "minidlna" in manifest)
    check("result:sing-box-in-manifest", "sing-box" in manifest)
    # Fetcher result (2026-12-25 sweep, same as 50/807): online
    # update downloads via uclient-fetch; it must ship. wget-ssl
    # is NOT asserted absent here: argon pulls it in on 60xx
    # (measured in image), unlike the stripped 50/807 builds.
    check("result:uclient-fetch-in-manifest", "uclient-fetch" in manifest)
    check("slim-banned-absent", not (_banned & manifest), "present: " + ",".join(sorted(_banned & manifest)))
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
    # Adblock mirror + update relay result: presets/custom/jsDelivr
    # must ship, dead ghfast must not; missing marker = FAIL.
    for rel, markers in [
        ("www/luci-static/resources/view/adblock/overview.js",
         ["'adb_mirror'", "'adb_mirror_custom'", "jsdelivr-fastly",
          "hk.gh-proxy.org", "cdn.gh-proxy.org"]),
        ("usr/bin/adblock.sh",
         ["adb_map adb_mirror adb_mirror_custom adb_nftallow",
          "ZWRT adb_mirror", "jsdelivr.net/gh/AdguardTeam"]),
        ("etc/config/adblock",
         ["option adb_mirror", "option adb_mirror_custom",
          "option adb_fetchcmd 'uclient-fetch'"]),
        ("etc/init.d/zwrt-boot",
         ["adblock_fetch_fix", "adb_fetchcmd", "stale_migrate", "fix_fstab",
          "/usr/libexec/wget-ssl"]),
        ("www/luci-static/resources/view/system/flash.js",
         ["hk.gh-proxy.org", "gh-proxy.org", "cdn.gh-proxy.org",
          "relayPrefix"]),
    ]:
        p = rf(rel)
        body = open(p, errors="ignore").read() if root and os.path.exists(p) else ""
        check(f"result:relay:{rel}",
              bool(body) and all(m in body for m in markers)
              and "ghfast" not in body)

    _sb = rf("usr/bin/sing-box")
    check("result:sing-box-binary-exists", bool(root) and os.path.exists(_sb))
    if root and os.path.exists(_sb):
        # Tag result from Go build info, not substring presence:
        # sing-box include/*_stub.go (!with_X) embeds "rebuild with
        # -tags with_X" error strings, so the tag name is present in
        # the binary precisely when the tag is OFF (60xx artifact
        # FAIL 2026-12-24, all 8). The build\t-tags= setting is the
        # authoritative record; missing/ambiguous = FAIL.
        _b = open(_sb, "rb").read()
        # Anchor to the ELF .go.buildinfo section (Copilot recheck:
        # an unanchored whole-binary search accepts an ordinary
        # embedded string spoofing the expected tags). No section
        # or no -tags inside it = FAIL, never pass.
        def _buildinfo_section(b):
            try:
                if b[:4] != b"\x7fELF":
                    return b""
                if b[5] not in (1, 2):
                    return b""
                _en = "little" if b[5] == 1 else "big"
                def _int(off, size):
                    return int.from_bytes(b[off:off + size], _en)
                if b[4] == 2:  # ELF64
                    _shoff, _shentsize = _int(40, 8), _int(58, 2)
                    _shnum, _shstrndx = _int(60, 2), _int(62, 2)
                    _off_at, _size_at, _word = 24, 32, 8
                elif b[4] == 1:  # ELF32
                    _shoff, _shentsize = _int(32, 4), _int(46, 2)
                    _shnum, _shstrndx = _int(48, 2), _int(50, 2)
                    _off_at, _size_at, _word = 16, 20, 4
                else:
                    return b""
                def _sh(i):
                    base = _shoff + i * _shentsize
                    return (_int(base, 4),
                            _int(base + _off_at, _word),
                            _int(base + _size_at, _word))
                _, _str_off, _str_size = _sh(_shstrndx)
                _strtab = b[_str_off:_str_off + _str_size]
                for i in range(_shnum):
                    _name_at, _off, _size = _sh(i)
                    _end = _strtab.find(b"\x00", _name_at)
                    if _strtab[_name_at:_end] == b".go.buildinfo":
                        return b[_off:_off + _size]
            except Exception:
                return b""
            return b""
        _bi = _buildinfo_section(_b)
        _tag_sets = [set(t.decode(errors="ignore").split(","))
                     for t in re.findall(rb"build\t-tags=([^\n]+)", _bi)]
        _tags_ok = bool(_tag_sets) and all(_tag_sets) and \
            all(s == _tag_sets[0] for s in _tag_sets)
        check("result:sing-box-build-tags", _tags_ok,
              f"{len(_tag_sets)} build-info tag set(s)")
        _tags = _tag_sets[0] if _tags_ok else set()
        for _tag in ("with_tailscale", "with_cloudflared", "with_openvpn",
                     "with_openconnect", "with_acme", "with_usbip",
                     "with_dhcp", "with_naive_outbound"):
            check(f"result:sing-box-no-{_tag}", _tags_ok and _tag not in _tags)
        for _tag in ("with_quic", "with_utls", "with_gvisor",
                     "with_clash_api", "with_wireguard"):
            check(f"result:sing-box-has-{_tag}", _tag in _tags)
    for rel in ["etc/init.d/zwrt-boot", "etc/sysctl.conf"]:
        p = rf(rel)
        check(f"rootfs:{rel}", os.path.exists(p))
        if rel.startswith("etc/init.d") and os.path.exists(p):
            check(f"exec:{rel}", os.access(p, os.X_OK))
    wp = rf("etc/init.d/zwrt-boot")
    if os.path.exists(wp):
        t = open(wp, errors="ignore").read()
        # Quoted UCI values are only a bug in the wifi preset (the
        # 26-1 unflashable beta); first_boot legitimately quotes
        # timezone/hostname values, so scope the check to the preset.
        preset = re.search(r"apply_iface\(\) \{.*?^\}", t, re.M | re.S)
        preset = preset.group(0) if preset else ""
        for fn in ("wifi_preset", "keep_multicast"):
            m = re.search(fn + r"\(\) \{.*?^\}", t, re.M | re.S)
            preset += m.group(0) if m else ""
        check("zwrt-boot-no-quoted-uci", bool(preset) and not re.search(r"uci set \S+='", preset))
        check("zwrt-boot-ssid", "ZWRT" in t)
    sc = rf("etc/sysctl.conf")
    if os.path.exists(sc):
        t = open(sc, errors="ignore").read()
        check("sysctl-bbr", "tcp_congestion_control" in t or "bbr" in t)
    if os.path.exists(wp):
        check("hostname-zwrt", "hostname='ZWRT'" in open(wp, errors="ignore").read())
    # Official-defaults gate (2026-12-22), rootfs side: the
    # ImmortalWrt deviations stripped in diy.sh section 8 must not
    # be in the image, and the NSS layer must still be there.
    # Missing rootfs files fail via the exists checks, never pass.
    for rel in ("etc/uci-defaults/991_set-network.sh",
                "etc/uci-defaults/999_auto-restart.sh",
                # odhcpd.defaults installs renamed as 15_odhcpd;
                # the source name in rootfs = stale duplicate.
                "etc/uci-defaults/odhcpd.defaults"):
        check(f"official-absent:{rel}", bool(root) and not os.path.exists(rf(rel)))
    for rel in ("etc/uci-defaults/992_set-nss-load.sh",
                "etc/uci-defaults/15_smp_affinity.sh",
                "etc/banner", "etc/profile",
                "etc/config/dhcp", "etc/config/firewall"):
        check(f"official-present:{rel}", bool(root) and os.path.exists(rf(rel)))
    if root and os.path.exists(rf("etc/banner")):
        t = open(rf("etc/banner"), errors="ignore").read()
        check("banner-official", "W I R E L E S S" in t and "ImmortalWrt" not in t
              and not re.search(r"%[DVC]\b", t))
    if root and os.path.exists(rf("etc/profile")):
        t = open(rf("etc/profile"), errors="ignore").read()
        check("profile-official", "alias ll=" not in t and "%PATH%" not in t
              and 'export PATH="/usr/sbin:/usr/bin:/sbin:/bin"' in t)
    if root and os.path.exists(rf("etc/config/dhcp")):
        t = open(rf("etc/config/dhcp"), errors="ignore").read()
        check("dhcp-conf-official",
              "dns_redirect" not in t and "min_cache_ttl" not in t
              and "use_stale_cache" not in t
              and re.search(r"cachesize\s+1000", t) is not None)
    if root and os.path.exists(rf("etc/config/firewall")):
        t = open(rf("etc/config/firewall"), errors="ignore").read()
        check("firewall-no-fullcone", "fullcone" not in t)
    # Stripped-file result assertions (2026-12-24): every diy.sh
    # section-8 strip target checked in the rootfs result, not
    # only by repo markers. Missing file fails, never passes.
    for rel in ("etc/uci-defaults/15_odhcpd",
                "etc/config/dropbear", "etc/config/uhttpd",
                "etc/init.d/uhttpd", "etc/init.d/boot",
                "lib/wifi/mac80211.uc",
                "lib/netifd/proto/ppp.sh",
                "lib/netifd/dhcpv6.script",
                "etc/init.d/smp_affinity",
                "etc/init.d/set-irq-affinity",
                "sbin/cpuusage"):
        check(f"official-present:{rel}",
              bool(root) and os.path.exists(rf(rel)))
    def rf_text(rel):
        return open(rf(rel), errors="ignore").read() \
            if root and os.path.exists(rf(rel)) else ""
    t = rf_text("etc/uci-defaults/15_odhcpd")
    check("odhcpd-defaults-official",
          "dhcp.lan.dhcpv6=$V6MODE" in t
          and "dhcpv6=disabled" not in t
          and "max_preferred_lifetime" not in t
          and "max_valid_lifetime" not in t
          and "ra_flags=managed-config" in t
          and "ra_flags=other-config" in t)
    t = rf_text("etc/config/dropbear")
    check("dropbear-official", bool(t) and "DirectInterface" not in t)
    t = rf_text("etc/config/uhttpd")
    check("uhttpd-config-official",
          re.search(r"(?m)^\s*list\s+listen_https\s+0\.0\.0\.0:443", t) is not None
          and re.search(r"option\s+bits\s+2048", t) is not None
          and re.search(r"option\s+ec_curve\s+P-384", t) is not None)
    t = rf_text("etc/init.d/uhttpd")
    check("uhttpd-init-official",
          "ec_curve:-P-384" in t and "ec_curve:-P-256" not in t)
    t = rf_text("lib/wifi/mac80211.uc")
    check("mac80211-official",
          "ImmortalWrt" not in t and '|| "CN"' not in t
          and "OpenWrt" in t)
    t = rf_text("lib/netifd/proto/ppp.sh")
    check("ppp-official",
          bool(t) and "shellsync" not in t and "syncppp" not in t
          and "syncdial" not in t)
    t = rf_text("etc/init.d/boot")
    check("boot-official",
          bool(t) and "resolv.conf.auto /tmp/resolv.conf.auto" not in t)
    t = rf_text("lib/netifd/dhcpv6.script")
    check("dhcpv6-script-official",
          bool(t) and "hotplug-call dhcpv6" not in t)
    for pkg in ("shellsync", "default-settings", "default-settings-chn",
                "fullconenat", "fullconenat-nft", "kmod-nft-fullcone",
                "iptables-mod-fullconenat"):
        check(f"manifest-absent:{pkg}", pkg not in manifest)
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


def _sysupgrade_tar_errors(path):
    """Deep-verify a sysupgrade tar (all three projects ship this
    shape, measured on published images 2026-12-25): exactly one
    sysupgrade-<board>/ dir holding CONTROL (BOARD=<board>),
    kernel (FIT) and root (squashfs), all non-empty. Returns a
    list of errors; empty = pass. Missing/unreadable = error,
    never pass."""
    errs = []
    if not os.path.isfile(path):
        return [f"sysupgrade image missing: {path}"]
    if os.path.getsize(path) < 1024 * 1024:
        errs.append(f"sysupgrade image too small (<1 MiB): {path}")
    try:
        tf = tarfile.open(path)
        members = tf.getmembers()
    except Exception as e:
        return errs + [f"sysupgrade is not a readable tar: {path}: {e}"]
    with tf:
        files = {m.name.rstrip("/"): m for m in members if m.isfile()}
        boards = sorted({n.split("/")[0] for n in files
                         if n.startswith("sysupgrade-")})
        if len(boards) != 1:
            errs.append(f"sysupgrade tar board dirs {boards}, expected exactly one")
            return errs
        board_dir = boards[0]
        board = board_dir[len("sysupgrade-"):]
        for leaf, magic, label in (("kernel", bytes.fromhex("d00dfeed"), "FIT"),
                                   ("root", b"hsqs", "squashfs")):
            m = files.get(f"{board_dir}/{leaf}")
            if m is None or m.size < 1024 * 1024:
                errs.append(f"sysupgrade {leaf} missing/too small "
                            f"({0 if m is None else m.size} bytes)")
                continue
            head = tf.extractfile(m).read(4)
            if head != magic:
                errs.append(f"sysupgrade {leaf} is not {label} "
                            f"(magic {head.hex()})")
        m = files.get(f"{board_dir}/CONTROL")
        if m is None or m.size == 0:
            errs.append("sysupgrade CONTROL missing/empty")
        else:
            body = tf.extractfile(m).read().decode(errors="ignore")
            if f"BOARD={board}" not in body.splitlines():
                errs.append(f"sysupgrade CONTROL BOARD mismatch: {body!r} "
                            f"vs dir {board_dir}")
    return errs


def _fit_errors(path):
    """FDT/FIT header structure check. The factory image is a FIT
    (kernel) with the rootfs appended, so totalsize < file size is
    expected; every header offset must land inside totalsize.
    size_dt_struct exists only in FDT v17+ (Copilot 2026-12-25)."""
    errs = []
    data = open(path, "rb").read(64)
    if len(data) < 40:
        return [f"factory image shorter than an FDT header: {path}"]
    (magic, totalsize, off_struct, off_strings, off_rsvmap,
     version, last_comp, _cpuid, size_strings) = struct.unpack(">9I", data[:36])
    size_struct = struct.unpack(">I", data[36:40])[0] if version >= 17 else None
    fsize = os.path.getsize(path)
    if magic != FIT_MAGIC:
        errs.append(f"factory is not a FIT image (magic 0x{magic:08x})")
    if not (40 <= totalsize <= fsize):
        errs.append(f"FIT totalsize {totalsize} outside [40, file size {fsize}]")
    if version not in (16, 17) or last_comp > version:
        errs.append(f"FIT version {version}/{last_comp} not 16/17")
    for label, off, size in (("dt_struct", off_struct, size_struct),
                             ("dt_strings", off_strings, size_strings),
                             ("mem_rsvmap", off_rsvmap, 16)):
        if off >= totalsize or (size is not None and off + size > totalsize):
            errs.append(f"FIT {label} [{off}, +{size}) outside totalsize {totalsize}")
    return errs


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
    # Content, not just magic/size (2026-12-25 sweep): factory FIT
    # header structure + sysupgrade tar members.
    for e in _fit_errors(factory):
        status = fail(e)
    for e in _sysupgrade_tar_errors(sysupgrade):
        status = fail(e)
    if status:
        return status
    print("=== FACTORY FIT + SYSUPGRADE TAR OK ===")
    return 0




def cmd_verify(argv):
    if len(argv) != 3:
        print("usage: check.py verify <factory.bin> <sysupgrade.bin>"); return 1
    return _verify_main(argv[1], argv[2])


def cmd_filter_noise(argv):
    DROP = re.compile(r"^(WARNING: (Makefile .* (build )?dependency on .* does not exist|No feed for (?:source )?package (?:['\"][^'\"]+['\"]|[^\s]+) found\.?)|.*does not support (CSS|JavaScript|Lua) source minification|ERROR: please fix feeds/packages/\S+/Makefile - see logs/feeds/packages/\S+/dump\.txt for details)$")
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


# --- upstream watch (was .github/scripts/upstream-watch.py) ---

WATCH_API = "https://api.github.com"
WATCH_STATE_PATH = ".github/upstream-state.json"

WATCH_BASE = {
    "repo": "laipeng668/immortalwrt",
    "branch": "openwrt-25.12",
    "label": "base tree (laipeng668/immortalwrt)",
}
WATCH_NSS = {
    "repo": "laipeng668/nss-packages",
    "branch": "NSS-12.5-K6.x",
    "label": "WATCH_NSS feed (laipeng668/nss-packages)",
    # feeds.conf line: src-git nss_packages https://github.com/laipeng668/nss-packages.git^<sha>
    "feeds_re": re.compile(
        r"(src-git\s+nss_packages\s+https://github\.com/laipeng668/nss-packages\.git\^)[0-9a-f]{40}"),
}


def _watch_api(method, url, token, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def _watch_latest_commit(repo, branch, token):
    url = (f"{WATCH_API}/repos/{repo}/commits"
           f"?sha={branch}&per_page=1")
    commits = _watch_api("GET", url, token)
    return commits[0]["sha"] if commits else None


def _watch_commits_between(repo, base_sha, head_sha, token, limit=20):
    url = (f"{WATCH_API}/repos/{repo}/compare/{base_sha}...{head_sha}")
    try:
        cmp_ = _watch_api("GET", url, token)
    except urllib.error.HTTPError:
        return []
    out = []
    for c in (cmp_.get("commits") or [])[:limit]:
        out.append({
            "sha": c["sha"][:12],
            "date": c["commit"]["committer"]["date"][:10],
            "msg": c["commit"]["message"].splitlines()[0],
            "url": c["html_url"],
        })
    return out


def _watch_get_ref(repo_full, branch, token):
    return _watch_api("GET", f"{WATCH_API}/repos/{repo_full}/git/refs/heads/{branch}", token)


def _watch_update_ref(repo_full, branch, sha, token, force=True):
    return _watch_api("PATCH", f"{WATCH_API}/repos/{repo_full}/git/refs/heads/{branch}",
               token, {"sha": sha, "force": force})


def _watch_get_file(repo_full, path, ref, token):
    url = (f"{WATCH_API}/repos/{repo_full}/contents/{urllib.parse.quote(path)}"
           f"?ref={urllib.parse.quote(ref)}")
    return _watch_api("GET", url, token)


def _watch_put_file(repo_full, path, branch, content, sha, message, token):
    url = f"{WATCH_API}/repos/{repo_full}/contents/{urllib.parse.quote(path)}"
    return _watch_api("PUT", url, token, {
        "message": message, "content": base64.b64encode(
            content.encode()).decode(),
        "sha": sha, "branch": branch,
    })


def _watch_output(changed, new_base="", new_nss=""):
    out = os.environ.get("GITHUB_OUTPUT", "")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"changed={'true' if changed else 'false'}\n")
            f.write(f"base_ref={new_base}\n")
            f.write(f"nss_ref={new_nss}\n")


def _watch_main():
    token = os.environ.get("GITHUB_TOKEN", "")
    repo_full = os.environ.get("GITHUB_REPOSITORY", "")
    if not repo_full or not token:
        print("GITHUB_TOKEN / GITHUB_REPOSITORY not set", file=sys.stderr)
        return 1

    try:
        with open(WATCH_STATE_PATH, encoding="utf-8") as f:
            state = json.load(f)
    except FileNotFoundError:
        print("No state file; nothing to compare.", file=sys.stderr)
        return 1
    old_base = state.get("base_sha")
    old_nss = state.get("nss_sha")
    if not old_base or not old_nss:
        print("State file incomplete.", file=sys.stderr)
        return 1

    new_base = _watch_latest_commit(WATCH_BASE["repo"], WATCH_BASE["branch"], token)
    new_nss = _watch_latest_commit(WATCH_NSS["repo"], WATCH_NSS["branch"], token)
    if not new_base or not new_nss:
        print("Could not read upstream HEADs.", file=sys.stderr)
        return 1

    base_moved = new_base != old_base
    nss_moved = new_nss != old_nss
    print(f"base: {old_base[:12]} -> {new_base[:12]} moved={base_moved}")
    print(f"nss:  {old_nss[:12]} -> {new_nss[:12]} moved={nss_moved}")
    if not base_moved and not nss_moved:
        print("No upstream changes.")
        _watch_output(False)
        return 0

    # No dispatch here: a build dispatched with GITHUB_TOKEN gets a
    # token whose release creation is refused (403, observed
    # 2026-12-21). The caller workflow builds the beta in the same
    # run via workflow_call; this script only reports the move.
    _watch_output(True, new_base, new_nss)

    # 4. Open an Issue listing the upstream changes.
    lines = [
        "Upstream moved; a beta prerelease build runs in the same "
        "upstream-watch run on `main` (channel=beta, latest upstream HEADs).",
        "",
        "This is a beta prerelease only; stable pins are unchanged. "
        "Flash and test it; updating the stable pins needs your "
        "confirmation after testing.",
        "",
    ]
    if base_moved:
        lines.append(f"## {WATCH_BASE['label']}")
        lines.append(f"{old_base[:12]} -> {new_base[:12]}")
        for c in _watch_commits_between(WATCH_BASE["repo"], old_base, new_base, token):
            lines.append(f"- {c['date']} `{c['sha']}` {c['msg']} ({c['url']})")
        lines.append("")
    if nss_moved:
        lines.append(f"## {WATCH_NSS['label']}")
        lines.append(f"{old_nss[:12]} -> {new_nss[:12]} (beta built with this NSS HEAD)")
        for c in _watch_commits_between(WATCH_NSS["repo"], old_nss, new_nss, token):
            lines.append(f"- {c['date']} `{c['sha']}` {c['msg']} ({c['url']})")
        lines.append("")
    body = "\n".join(lines)
    title = f"Upstream moved, beta triggered ({date.today().isoformat()})"
    try:
        _watch_api("POST", f"{WATCH_API}/repos/{repo_full}/labels", token, {
            "name": "upstream-watch", "color": "0e8a16",
            "description": "Upstream source moved; beta triggered",
        })
    except urllib.error.HTTPError:
        pass
    issue = _watch_api("POST", f"{WATCH_API}/repos/{repo_full}/issues", token, {
        "title": title, "body": body, "labels": ["upstream-watch"],
    })
    print(f"Issue opened: {issue.get('html_url')}")

    # 5. Record the new HEADs.
    with open(WATCH_STATE_PATH, "w", encoding="utf-8") as f:
        json.dump({"base_sha": new_base, "nss_sha": new_nss}, f, indent=2)
        f.write("\n")
    return 0


def cmd_upstream_watch(argv):
    return _watch_main()



def cmd_prepush(argv):
    """Mechanism 1 (2026-12-23): before pushing, run the FULL repo
    gate on the REAL tree and record the checked state (STATE line
    from cmd_repo). A synthetic/incomplete tree fails here instead
    of passing mutation tests that never touched real files."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    required = ["feeds.conf", "configs", "files", ".github/workflows",
                "scripts/check.py"]
    missing = [r for r in required
               if not os.path.exists(os.path.join(root, r))]
    cfg = os.path.join(root, "configs")
    if os.path.isdir(cfg) and not any(f.endswith(".config")
                                      for f in os.listdir(cfg)):
        missing.append("configs/*.config (none)")
    if missing:
        print("FAIL prepush: incomplete/synthetic tree, real-repo "
              f"full gate cannot run: {', '.join(missing)}")
        return 1
    rc = cmd_repo(argv)
    print("PREPUSH:", "FAIL push blocked" if rc
          else "PASS real-repo full gate")
    return rc


def cmd_dep_closure(argv):
    """Mechanism 3 (2026-12-23): dependency closure table for the
    packages the device configs explicitly select, against the
    actual feed tree. Catches the run-51236859853 class statically:
    a selected package whose config defaults select a package that
    needs a target capability this router lacks (ffmpeg LIBDRM ->
    libdrm -> VIDEO_SUPPORT), unless the device config explicitly
    turns that config symbol off. Unindexed packages (generated
    variants) are listed, not failed; an empty index or empty
    selection fails. Static narrowing only -- the trial build
    (mechanism 4) is the compile proof."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tree = argv[1] if len(argv) > 1 else "openwrt"
    if not os.path.isabs(tree):
        tree = os.path.join(os.getcwd(), tree)
    cfgdir = os.path.join(root, "configs")
    configs = sorted(f for f in os.listdir(cfgdir)
                     if f.endswith(".config")) if os.path.isdir(cfgdir) else []
    if not configs:
        print("FAIL dep-closure: no configs/*.config (cannot pass empty)")
        return 1
    if not os.path.isdir(tree):
        print(f"FAIL dep-closure: feed tree missing: {tree}")
        return 1
    CAPS = ("@VIDEO_SUPPORT", "@DISPLAY_SUPPORT")
    index = {}          # pkg -> {"deps": [...], "caps": [...]}
    default_selects = {}  # pkg -> [(config_sym, selected_pkg)]
    mkfiles = []
    for base in (os.path.join(tree, "feeds"), os.path.join(tree, "package")):
        for dirpath, _dirs, files in os.walk(base):
            if "Makefile" in files:
                mkfiles.append(os.path.join(dirpath, "Makefile"))
            for f in files:
                if f.endswith(".mk"):
                    mkfiles.append(os.path.join(dirpath, f))
    for mk in mkfiles:
        try:
            text = open(mk, errors="ignore").read()
        except OSError:
            continue
        text = text.replace("\\\n", " ")
        for name, is_cfg, body in re.findall(
                r"define (?:Package|KernelPackage)/([A-Za-z0-9_.+-]+)"
                r"(/config)?\n(.*?)\nendef", text, re.S):
            pkg = name
            if is_cfg:
                for sym, chunk in re.findall(
                        r"(?m)^\s*config\s+([A-Z0-9_]+)\s*$(.*?)(?=^\s*config\s|\Z)",
                        body, re.S):
                    if re.search(r"(?m)^\s*default\s+y\b", chunk):
                        for sel in re.findall(r"select\s+PACKAGE_([A-Za-z0-9_.+-]+)",
                                              chunk):
                            default_selects.setdefault(pkg, []).append((sym, sel))
                continue
            entry = index.setdefault(pkg, {"deps": [], "caps": []})
            dm = re.search(r"(?m)^\s*DEPENDS\s*[:+]?=\s*(.*)$", body)
            if dm:
                for tok in dm.group(1).split():
                    if tok in CAPS:
                        entry["caps"].append(tok)
                    elif tok.startswith(("+", "@")) or re.match(
                            r"^[A-Za-z0-9_.+-]+$", tok):
                        entry["deps"].append(tok)
            pm = re.search(r"(?m)^\s*PROVIDES\s*[:+]?=\s*(.*)$", body)
            if pm:
                for alias in pm.group(1).split():
                    index.setdefault(alias, entry)
    if not index:
        print("FAIL dep-closure: package index empty (no feed Makefiles)")
        return 1
    problems = []
    for cfgname in configs:
        text = open(os.path.join(cfgdir, cfgname)).read()
        selected = sorted(set(re.findall(
            r"(?m)^CONFIG_PACKAGE_([A-Za-z0-9_.+-]+)=y$", text)))
        off = set(re.findall(r"(?m)^# CONFIG_([A-Z0-9_]+) is not set$", text))
        if not selected:
            problems.append(f"configs/{cfgname}: no package selected "
                            "(dep-closure cannot pass empty)")
            continue
        reached, queue, unindexed = set(), list(selected), set()
        while queue:
            pkg = queue.pop()
            if pkg in reached:
                continue
            reached.add(pkg)
            entry = index.get(pkg)
            if entry is None:
                unindexed.add(pkg)
                continue
            for cap in entry["caps"]:
                problems.append(
                    f"configs/{cfgname}: {pkg} needs {cap}, absent on "
                    "this router target (unselectable, defconfig drops it)")
            for tok in entry["deps"]:
                dep = tok.lstrip("+")
                if ":" in dep:
                    cond, dep = dep.split(":", 1)
                    if cond.replace("PACKAGE_", "") in off or cond in off:
                        continue
                if dep.startswith("@") or "$" in dep:
                    continue
                queue.append(dep)
            for sym, sel in default_selects.get(pkg, []):
                if sym in off:
                    continue
                sel_entry = index.get(sel)
                if sel_entry and sel_entry["caps"]:
                    problems.append(
                        f"configs/{cfgname}: {pkg} config {sym} defaults "
                        f"on and selects {sel} needing "
                        f"{','.join(sel_entry['caps'])}, absent on this "
                        f"target; turn CONFIG_{sym} off explicitly or "
                        "the package is unselectable")
                queue.append(sel)
        print(f"DEP-CLOSURE configs/{cfgname}: selected={len(selected)} "
              f"reached={len(reached)} unindexed={len(unindexed)}")
        for pkg in selected:
            entry = index.get(pkg)
            deps = ",".join(entry["deps"]) if entry else "(unindexed)"
            print(f"  {pkg} -> {deps}")
        if unindexed:
            print(f"  unindexed (generated variants, listed not failed): "
                  f"{','.join(sorted(unindexed))}")
    for p in problems:
        print(f"FAIL dep-closure: {p}")
    print("DEP-CLOSURE:", "FAIL" if problems else "PASS")
    return 1 if problems else 0


COMMANDS = {
    "repo": cmd_repo,
    "patches": cmd_patches,
    "device-packages": cmd_device_packages,
    "artifact": cmd_artifact,
    "verify": cmd_verify,
    "filter-noise": cmd_filter_noise,
    "upstream-watch": cmd_upstream_watch,
    "prepush": cmd_prepush,
    "dep-closure": cmd_dep_closure,
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__); sys.exit(2)
    sys.exit(COMMANDS[sys.argv[1]](["check.py " + sys.argv[1]] + sys.argv[2:]))
