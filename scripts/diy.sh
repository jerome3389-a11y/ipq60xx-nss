#!/bin/bash
# DIY script for ipq60xx-nss (run by the workflow's
# "Load custom configuration" step, inside the cloned base tree).
#
# What it does, and only this:
#   1. q6_region 64 MB for RE-SS-01 .
#   2. Fetch Argon theme + argon-config (latest master, like the
#      CR880X project; recorded in third-party-sources.txt).
#   3. Fetch the Athena LED app (latest master — project decision
#      2026-11-06: all plugins/software use the latest version on
#      every build; recorded in third-party-sources.txt).
#   4. Proxy core latest release : the
#      packages feed lags, so resolve the latest release on every
#      build and rewrite the feed package's PKG_VERSION + PKG_HASH
#      in place; recorded in third-party-sources.txt.
#   5. Sysctl tunings: NOT here — files/etc/sysctl.conf overlay
#      (it replaces the base-files file; see section 5).
#   6. Fork rc.local additions (LRU_GEN enable + noatime remount).
#   8. Official OpenWrt defaults (2026-12-22): strip the ImmortalWrt
#      base tree's default-config deviations in the cloned tree so a
#      first boot is official OpenWrt plus the ZWRT preset layer
#      (files/ overlay + zwrt-boot) and the NSS layer, nothing else.
#      Banner/profile deviations are stripped in the base tree
#      (8i); no files/ overlay, so the base-files install SED
#      replaces %PATH% / %D %V %C (an overlay bypasses it and
#      shipped a literal %PATH%, breaking the login shell PATH,
#      found on device 2026-12-24).
#   9. ffmpeg deinterlace_v4l2m2m filter off (2026-12-23): the
#      packages master 140 patch adds the filter with no configure
#      dependency on libdrm/v4l2-m2m, so it compiles unconditionally
#      and fails on this target (no VIDEO_SUPPORT, no drm_fourcc.h).
#
# Standing rule : ALL plugins and
# software use the LATEST version on every build, automatically.
# That is why Argon, Athena LED and the proxy core are all
# fetched at their latest on every build (master / latest release),
# never a pinned commit. The base tree and the NSS feed stay PINNED
# (reproducible core); the other feeds float to their branch HEAD
# on every build .
#
# The proxy is managed in LuCI (homeproxy, from the luci feed);
# no PassWall.
#
# What it deliberately does NOT do (project features left out — see the
# parity table and the notes at the end of this script): no LAN IP /
# hostname change (firmware defaults stay 192.168.1.1 / OpenWrt),
# no LuCI "Built by" injection, no log/cpufreq forcing (the target
# files do not exist in the pinned tree — see §8), no CPU voltage
# change, no GCC 13 pin, no MULTI_PROFILE, no sbwml golang fetch
# (the packages feed's Go already satisfies the proxy core — see §4).
#
# Helpers fetch_source / replace_checked are this project's own
# (verified clone + marker check + resolved-commit recording;
# fail-loud text replacement with before/after verification).
# They implement the same fetch-and-verify pattern as the clone
# helpers in laipeng668/openwrt-ci-roc scripts/Roc-script.sh
# (the upstream). fetch_source gains an optional 6th argument:
# a pinned commit the fetched HEAD must equal.

set -Eeuo pipefail
trap 'status=$?; printf "ERROR: command failed at line %s (exit %s): %s\n" "$LINENO" "$status" "$BASH_COMMAND" >&2; exit "$status"' ERR

fetch_source() {
    local url="$1"
    local destination="$2"
    local marker="$3"
    local ref="$4"
    local env_name="$5"
    local pinned="${6:-}"
    local actual_commit

    if [[ ! "$env_name" =~ ^[A-Z][A-Z0-9_]*$ ]]; then
        printf 'Invalid environment variable name for %s: %s\n' "$url" "$env_name" >&2
        return 1
    fi

    printf 'Fetching latest %s from %s into %s\n' "$ref" "$url" "$destination"
    rm -rf "$destination"
    git init --quiet "$destination"
    git -C "$destination" remote add origin "$url"
    if ! git -C "$destination" fetch --depth=1 origin "$ref"; then
        printf 'Failed to fetch %s from %s\n' "$ref" "$url" >&2
        return 1
    fi
    git -C "$destination" checkout --quiet --detach FETCH_HEAD

    actual_commit="$(git -C "$destination" rev-parse HEAD)"

    if [ ! -f "$destination/$marker" ]; then
        printf 'Source %s is missing expected file: %s\n' "$url" "$marker" >&2
        return 1
    fi

    # Pinned sources must resolve to exactly the recorded commit;
    # a drift fails the build instead of silently changing the image.
    if [ -n "$pinned" ] && [ "$actual_commit" != "$pinned" ]; then
        printf 'PIN MISMATCH for %s: fetched %s, expected %s\n' "$url" "$actual_commit" "$pinned" >&2
        return 1
    fi

    printf 'Resolved %s to %s\n' "$url" "$actual_commit"
    printf '%s=%s\n' "$env_name" "$actual_commit" >> "$GITHUB_ENV"
}

# replace_checked file before after expression [allow-before]
# Mixed state (before and after both present) must not pass: after
# the sed, before must be gone, or a second unconverted occurrence
# ships silently. Sole exception class: before is a generic pattern
# that also matches the after text (q6_region reg value); those
# call sites pass allow-before explicitly. Audited 2026-12-24:
# every other call site's before does not match its after text.
replace_checked() {
    local file="$1"
    local before="$2"
    local after="$3"
    local expression="$4"
    local allow_before="${5:-}"

    if [ ! -f "$file" ]; then
        printf 'Required file not found: %s\n' "$file" >&2
        return 1
    fi

    if grep -Eq -- "$before" "$file"; then
        sed -i -E "$expression" "$file"
    elif ! grep -Eq -- "$after" "$file"; then
        printf 'Expected text not found in %s: %s\n' "$file" "$before" >&2
        return 1
    fi

    if ! grep -Eq -- "$after" "$file"; then
        printf 'Replacement did not take effect in %s: %s\n' "$file" "$after" >&2
        return 1
    fi

    if [ "$allow_before" != "allow-before" ] && grep -Eq -- "$before" "$file"; then
        printf 'Before text remains after replacement in %s: %s\n' "$file" "$before" >&2
        return 1
    fi
}

# --- 1. q6_region 64 MB (RE-SS-01 only) ---
# The base tree's ipq6018-512m.dtsi reserves 55 MB (0x3700000) for the
# Q6 NSS region; the kernel's ipq6018.dtsi default is 85 MB. WiFi needs
# at least 54 MB. laipeng668/openwrt-ci-roc scripts/Roc-script.sh
# lists 64 MB (0x04000000) as one of its q6_region options (commented
# sed); the user ordered the same for this project.
#
# WHY replace_checked here, not a repo dts/ override file:
#   * one-line value change — a full-file override would duplicate the
#     file and go stale silently if upstream changes it;
#   * replace_checked FAILS LOUDLY if upstream changes the default
#     (drift detection), which is the project's text-error lesson;
#   * the 64 MB value is laipeng668/openwrt-ci-roc's own q6_region
#     option (commented sed in scripts/Roc-script.sh).
# SCOPE (verified from the DTS): ipq6018-512m.dtsi is included ONLY by
# ipq6000-re-ss-01.dts (RE-SS-01). RE-CS-02's chain is
# ipq6010-re-cs.dtsi -> kernel ipq6018.dtsi and never touches this
# file, so Athena keeps the kernel default (85 MB) and is untouched.
# NEVER below 54 MB (0x03600000): WiFi would fail.
replace_checked \
    target/linux/qualcommax/files/arch/arm64/boot/dts/qcom/ipq6018-512m.dtsi \
    'reg = <0x0 0x4ab00000 0x0 0x[0-9a-fA-F]+>' 'reg = <0x0 0x4ab00000 0x0 0x04000000>' \
    's/reg = <0x0 0x4ab00000 0x0 0x[0-9a-fA-F]+>/reg = <0x0 0x4ab00000 0x0 0x04000000>/' \
    allow-before

# --- 2. Argon theme + config (latest master, CR880X convention) ---
# Not in the base feeds; cloned into package/ (NOT feeds/luci/):
# the build system picks up package/ automatically, while a manual
# clone into feeds/ warns "No feed for package" and the symbols get
# dropped by defconfig (this failed CR880X run #2; laipeng668/
# openwrt-ci-roc clones into feeds/luci/ and has no defconfig guard,
# so a silent drop there would go unnoticed). Recorded in third-party-sources.txt by the
# workflow step that calls this script.
rm -rf package/luci-theme-argon package/luci-app-argon-config
fetch_source https://github.com/jerrykuku/luci-theme-argon package/luci-theme-argon Makefile master ARGON_THEME_COMMIT
fetch_source https://github.com/jerrykuku/luci-app-argon-config package/luci-app-argon-config Makefile master ARGON_CONFIG_COMMIT
# Disk manager (2026-12-14): luci-app-diskman is not in the feeds.
# Upstream layout is applications/luci-app-diskman + Parted.Makefile;
# flatten into package/ like Argon.
rm -rf package/luci-app-diskman package/parted /tmp/luci-app-diskman-src
fetch_source https://github.com/lisaac/luci-app-diskman /tmp/luci-app-diskman-src applications/luci-app-diskman/Makefile master DISKMAN_COMMIT
cp -r /tmp/luci-app-diskman-src/applications/luci-app-diskman package/luci-app-diskman
mkdir -p package/parted
cp /tmp/luci-app-diskman-src/Parted.Makefile package/parted/Makefile

# --- 3. Athena LED app (latest master — RE-CS-02 only in effect) ---
# Fetched for every build (source only); only the re-cs-02 config
# selects luci-app-athena-led + its zh-cn translation, so the
# RE-SS-01 image never contains it. Latest master per the user's
# 2026-11-06 standing rule (all plugins/software use the latest
# version on every build); the resolved commit is recorded in
# third-party-sources.txt. Installed into package/ (not a feed).
# laipeng668/openwrt-ci-roc does the same chmod +x of the init
# script and helper; kept.
fetch_source https://github.com/NONGFAH/luci-app-athena-led package/luci-app-athena-led Makefile main ATHENA_LED_COMMIT
chmod +x package/luci-app-athena-led/root/etc/init.d/athena_led package/luci-app-athena-led/root/usr/sbin/athena-led

# --- 4. Proxy core latest release  ---
# The proxy core comes from the packages feed (net/sing-box), whose
# version lags (1.12.25 at the feed tip, while the latest release is
# newer). The user ordered all plugins/software to use the latest
# version on every build, so this step resolves the latest release
# on every build (via the /releases/latest redirect — a plain web
# request, no API and no rate limit) and rewrites the feed package's
# PKG_VERSION + PKG_HASH in place. The build then downloads that
# exact tarball via the package's own PKG_SOURCE_URL and verifies it
# against the new hash.
# The feed's Go satisfies the core's go.mod requirement, so no
# golang fetch is needed.
# Fails loudly if the latest version cannot be resolved, the tarball
# cannot be downloaded/hashed, or the Makefile update does not take
# effect. The resolved version is recorded in third-party-sources.txt
# via SINGBOX_VERSION.
SINGBOX_MAKEFILE="feeds/packages/net/sing-box/Makefile"
if [ ! -f "$SINGBOX_MAKEFILE" ]; then
    printf 'Required file not found: %s\n' "$SINGBOX_MAKEFILE" >&2
    exit 1
fi
SINGBOX_LATEST_URL="$(curl -fsSL -o /dev/null -w '%{url_effective}' https://github.com/SagerNet/sing-box/releases/latest)"
SINGBOX_VERSION="${SINGBOX_LATEST_URL##*/v}"
if [ -z "$SINGBOX_VERSION" ] || [ "$SINGBOX_VERSION" = "$SINGBOX_LATEST_URL" ]; then
    printf 'Failed to resolve latest sing-box release from %s\n' "$SINGBOX_LATEST_URL" >&2
    exit 1
fi
SINGBOX_TARBALL="$(mktemp)"
if ! curl -fsSL -o "$SINGBOX_TARBALL" "https://codeload.github.com/SagerNet/sing-box/tar.gz/v${SINGBOX_VERSION}"; then
    printf 'Failed to download sing-box %s tarball\n' "$SINGBOX_VERSION" >&2
    rm -f "$SINGBOX_TARBALL"
    exit 1
fi
SINGBOX_HASH="$(sha256sum "$SINGBOX_TARBALL" | awk '{print $1}')"
rm -f "$SINGBOX_TARBALL"
if [ -z "$SINGBOX_HASH" ]; then
    printf 'Failed to hash sing-box %s tarball\n' "$SINGBOX_VERSION" >&2
    exit 1
fi
if ! grep -Eq '^PKG_VERSION:=' "$SINGBOX_MAKEFILE"; then
    printf 'PKG_VERSION line not found in %s\n' "$SINGBOX_MAKEFILE" >&2
    exit 1
fi
if ! grep -Eq '^PKG_HASH:=' "$SINGBOX_MAKEFILE"; then
    printf 'PKG_HASH line not found in %s\n' "$SINGBOX_MAKEFILE" >&2
    exit 1
fi
sed -i -E "s/^PKG_VERSION:=.*/PKG_VERSION:=${SINGBOX_VERSION}/" "$SINGBOX_MAKEFILE"
sed -i -E "s/^PKG_HASH:=.*/PKG_HASH:=${SINGBOX_HASH}/" "$SINGBOX_MAKEFILE"
if ! grep -Fq "PKG_VERSION:=${SINGBOX_VERSION}" "$SINGBOX_MAKEFILE"; then
    printf 'sing-box PKG_VERSION update did not take effect in %s\n' "$SINGBOX_MAKEFILE" >&2
    exit 1
fi
if ! grep -Fq "PKG_HASH:=${SINGBOX_HASH}" "$SINGBOX_MAKEFILE"; then
    printf 'sing-box PKG_HASH update did not take effect in %s\n' "$SINGBOX_MAKEFILE" >&2
    exit 1
fi
printf 'sing-box latest: %s (sha256 %s)\n' "$SINGBOX_VERSION" "$SINGBOX_HASH"
printf 'SINGBOX_VERSION=%s\n' "$SINGBOX_VERSION" >> "$GITHUB_ENV"

# --- 5. Sysctl tunings live in files/etc/sysctl.conf (overlay) ---
# The overlay replaces the base-files sysctl.conf in the image, so
# writing sysctl here would be silently overwritten. Do not add
# set_sysctl back; edit the overlay file instead.

# --- 6. Project rc.local additions (fail loudly if the target is absent) ---
# This project's own ensure_rc_command: each command is inserted
# before 'exit 0' exactly once (idempotent on re-runs). The target
# package/base-files/files/etc/rc.local EXISTS in the pinned tree
# and ends with 'exit 0' (verified 2026-11-05), so a missing file
# or a missing 'exit 0' fails the build instead of silently
# skipping the tuning. This does NOT create
# rc.local if it is absent — a missing rc.local means the tree
# changed, and that must fail loudly.
ensure_rc_command() {
    local command="$1"
    local rc_local="package/base-files/files/etc/rc.local"

    if [ ! -f "$rc_local" ]; then
        printf 'Required file not found: %s\n' "$rc_local" >&2
        return 1
    fi

    if ! grep -Fqx -- "$command" "$rc_local"; then
        if ! grep -Fqx 'exit 0' "$rc_local"; then
            printf 'Expected exit 0 in %s\n' "$rc_local" >&2
            return 1
        fi
        sed -i "/^exit 0$/i $command" "$rc_local"
    fi

    grep -Fqx -- "$command" "$rc_local"
}

ensure_rc_command 'echo 7 > /sys/kernel/mm/lru_gen/enabled'
ensure_rc_command 'mount -o remount,noatime,nodiratime /'

# --- 7. Tunings NOT applied (targets absent in the pinned tree) ---
# Log settings (circular, size 64) and the cpufreq performance
# governor are SKIPPED, not silently skipped: the upstream steps guard
# them with `if [ -f ... ]` and print "Skipping…" when the file is
# absent. In the pinned LiBwrt tree there is NO
# package/base-files/files/etc/config/ directory at all, so both
# targets (etc/config/system, etc/config/cpufreq) are absent and
# the upstream steps would have been no-ops on this tree. If a later
# base-tree bump adds those files, add the tunings here with
# replace_checked (fail loud), not with an if-guard.
# Also deliberately NOT added (per the user's 取其精华去其糟粕 rule):
# "Built by Roc" LuCI status injection (upstream author's branding);
# CONFIG_GCC_VERSION_13 pin (risky, no benefit stated); CPU 1.5 GHz
# voltage tweak (commented out in the upstream script itself — not in the user's
# live firmware); MULTI_PROFILE + PER_DEVICE_ROOTFS (the scaffold's
# per-device configs + caller all-default already cover both
# devices); CONFIG_DEFAULT_TCP_CONG (dropped by defconfig; zwrt-boot
# sets BBR at first boot); the upstream's "# CONFIG_FEED_* is not set"
# lines (stale; feeds are enabled via feeds.conf); the disabled
# fs/bluetooth/ikconfig/ir/sound/usb-audio/nfc/hamradio lines
# (no-ops on this tree).

# --- 8. Official OpenWrt defaults (2026-12-22) ---
# The base tree is ImmortalWrt; its default configuration deviates
# from official OpenWrt openwrt-25.12 in the places below (measured
# file by file against the official tree). ZWRT's own defaults live
# in the preset layer (files/etc/config/system hostname ZWRT /
# CST-8 / Asia/Shanghai / NTP, zwrt-boot first_boot + ipv6_preset,
# wifi_preset SSID/country), so the base layer must be official:
# first boot then equals official + ZWRT preset + NSS, and the
# preset values are the only deviations a user sees. Every step
# verifies its result and fails the build on drift; a step whose
# deviation upstream has already removed (beta builds track the
# latest upstream) passes on the official text being present.
# Kept on purpose (NSS/performance layer, not default config):
#   992_set-nss-load.sh + sbin/cpuusage — LuCI CPU load shows the
#     NSS/ECM counters instead of plain top output.
#   15_smp_affinity.sh + init.d/smp_affinity + set-irq-affinity —
#     EDMA (NSS datapath) IRQ pinning and RPS/XPS masks; official
#     ipq807x ships the same smp_affinity mechanism.
# Their presence is asserted so an upstream rename fails loudly
# instead of silently dropping the NSS tuning.
for f in target/linux/qualcommax/base-files/etc/uci-defaults/992_set-nss-load.sh \
         target/linux/qualcommax/base-files/etc/uci-defaults/15_smp_affinity.sh \
         target/linux/qualcommax/base-files/etc/init.d/smp_affinity \
         target/linux/qualcommax/base-files/etc/init.d/set-irq-affinity \
         target/linux/qualcommax/base-files/sbin/cpuusage; do
    [ -f "$f" ] || { echo "FAIL NSS-layer file missing: $f"; exit 1; }
done

# 8a. uci-defaults that rewrite the network defaults: delete.
# 991_set-network deletes dhcp.lan.dhcpv6, sets ra_flags=none,
# ra=hybrid, ip6assign=64 and deletes the ULA prefix — the reason
# this project did not delegate IPv6 PD by default. 999_auto-restart
# restarts network/odhcpd/rpcd during first boot to apply 991.
# Official has neither; odhcpd.defaults (8b) then yields the
# official dhcpv6=server + managed/other-config RA flags.
# zwrt-boot ipv6_preset stays as the one-time repair for devices
# upgrading with a kept config; fresh installs no longer need it.
for f in target/linux/qualcommax/base-files/etc/uci-defaults/991_set-network.sh \
         target/linux/qualcommax/base-files/etc/uci-defaults/999_auto-restart.sh; do
    rm -f "$f"
    [ ! -e "$f" ] || { echo "FAIL deviation uci-defaults still present: $f"; exit 1; }
done

# 8b. odhcpd.defaults: dhcpv6 back to the official $V6MODE (server
# on a static LAN), RA flags back, ImmortalWrt lifetimes out.
ODHCPD_DEFAULTS=package/network/services/odhcpd/files/odhcpd.defaults
replace_checked "$ODHCPD_DEFAULTS" \
    'set dhcp\.lan\.dhcpv6=disabled' 'set dhcp\.lan\.dhcpv6=\$V6MODE' \
    's/set dhcp\.lan\.dhcpv6=disabled/set dhcp.lan.dhcpv6=$V6MODE/'
replace_checked "$ODHCPD_DEFAULTS" \
    'set dhcp\.lan\.max_preferred_lifetime=2700' 'add_list dhcp\.lan\.ra_flags=managed-config' \
    's/set dhcp\.lan\.max_preferred_lifetime=2700/add_list dhcp.lan.ra_flags=managed-config/'
replace_checked "$ODHCPD_DEFAULTS" \
    'set dhcp\.lan\.max_valid_lifetime=5400' 'add_list dhcp\.lan\.ra_flags=other-config' \
    's/set dhcp\.lan\.max_valid_lifetime=5400/add_list dhcp.lan.ra_flags=other-config/'

# 8c. dhcp.conf (dnsmasq defaults): official cache values, no
# min/stale TTL, no dns_redirect. The dnsmasq.init nft hijack code
# stays dormant (option absent = off, official behaviour);
# zwrt-boot first_boot still writes dns_redirect=0 explicitly so a
# kept config from an old build is repaired once.
DHCP_CONF=package/network/services/dnsmasq/files/dhcp.conf
[ -f "$DHCP_CONF" ] || { echo "FAIL missing $DHCP_CONF"; exit 1; }
sed -i '/option[[:space:]]min_cache_ttl/d; /option[[:space:]]use_stale_cache/d; /option[[:space:]]dns_redirect/d' "$DHCP_CONF"
replace_checked "$DHCP_CONF" \
    'option[[:space:]]cachesize[[:space:]]8000' 'option[[:space:]]cachesize[[:space:]]1000' \
    's/(option[[:space:]]cachesize[[:space:]])8000/\11000/'
replace_checked "$DHCP_CONF" \
    'option[[:space:]]nonegcache[[:space:]]1' 'option[[:space:]]nonegcache[[:space:]]0' \
    's/(option[[:space:]]nonegcache[[:space:]])1/\10/'
if grep -Eq 'min_cache_ttl|use_stale_cache|dns_redirect' "$DHCP_CONF"; then
    echo "FAIL dhcp.conf deviation remains in $DHCP_CONF"; exit 1
fi

# 8d. config_generate system defaults: official hostname/timezone/
# NTP. The shipped files/etc/config/system overlay is non-empty, so
# generate_static_system is skipped on this firmware and the ZWRT
# preset values win; this keeps the base layer official for any
# path that does generate (and stops ImmortalWrt branding leaking
# if the overlay ever goes away).
CONFIG_GENERATE=package/base-files/files/bin/config_generate
replace_checked "$CONFIG_GENERATE" \
    "hostname='ImmortalWrt'" "hostname='OpenWrt'" \
    "s/hostname='ImmortalWrt'/hostname='OpenWrt'/"
replace_checked "$CONFIG_GENERATE" \
    "timezone='CST-8'" "timezone='GMT0'" \
    "s/timezone='CST-8'/timezone='GMT0'/"
replace_checked "$CONFIG_GENERATE" \
    "zonename='Asia/Shanghai'" "zonename='UTC'" \
    "s|zonename='Asia/Shanghai'|zonename='UTC'|"
replace_checked "$CONFIG_GENERATE" \
    "server='ntp\.tencent\.com'" "server='0\.openwrt\.pool\.ntp\.org'" \
    "s/server='ntp\.tencent\.com'/server='0.openwrt.pool.ntp.org'/"
replace_checked "$CONFIG_GENERATE" \
    "server='ntp\.aliyun\.com'" "server='1\.openwrt\.pool\.ntp\.org'" \
    "s/server='ntp\.aliyun\.com'/server='1.openwrt.pool.ntp.org'/"
replace_checked "$CONFIG_GENERATE" \
    "server='ntp\.ntsc\.ac\.cn'" "server='2\.openwrt\.pool\.ntp\.org'" \
    "s/server='ntp\.ntsc\.ac\.cn'/server='2.openwrt.pool.ntp.org'/"
replace_checked "$CONFIG_GENERATE" \
    "server='cn\.ntp\.org\.cn'" "server='3\.openwrt\.pool\.ntp\.org'" \
    "s/server='cn\.ntp\.org\.cn'/server='3.openwrt.pool.ntp.org'/"
if grep -q 'ImmortalWrt' "$CONFIG_GENERATE"; then
    echo "FAIL ImmortalWrt branding remains in $CONFIG_GENERATE"; exit 1
fi

# 8e. FullCone NAT: official firewall4 has no fullcone; the base
# tree enables it by default (option fullcone 1 in the shipped
# firewall config, via the firewall4 patch). Remove the whole
# mechanism, not just the default, so the NAT path is the official
# masquerade one ECM classifies: firewall4 patch 001 (002, the SYN
# flood isolation, is unrelated and stays), nftables expression
# patch, iptables fullconenat patch, both fullconenat packages
# (neither is selected by our configs), the kmod-nft-fullcone
# dependency, and the default options in firewall.config.
rm -f package/network/config/firewall4/patches/001-firewall4-add-support-for-fullcone-nat.patch \
      package/network/utils/nftables/patches/002-nftables-add-fullcone-expression-support.patch \
      package/network/config/firewall/patches/fullconenat.patch
rm -rf package/network/utils/fullconenat package/network/utils/fullconenat-nft
replace_checked package/network/config/firewall4/Makefile \
    '\+kmod-nft-nat \+kmod-nft-fullcone' '\+kmod-nft-nat[[:space:]]*\\$' \
    's/\+kmod-nft-nat \+kmod-nft-fullcone/+kmod-nft-nat/'
FW_CONFIG=package/network/config/firewall/files/firewall.config
[ -f "$FW_CONFIG" ] || { echo "FAIL missing $FW_CONFIG"; exit 1; }
sed -i '/option[[:space:]]flow_offloading[[:space:]]/d; /option[[:space:]]fullcone[[:space:]]/d' "$FW_CONFIG"
if grep -rqi 'fullcone' package/network/config/firewall4 package/network/config/firewall/files \
        package/network/utils/nftables/patches 2>/dev/null; then
    echo 'FAIL fullcone remains in firewall4/firewall/nftables'; exit 1
fi
[ ! -e package/network/utils/fullconenat ] && [ ! -e package/network/utils/fullconenat-nft ] || {
    echo 'FAIL fullconenat package remains'; exit 1; }

# 8f. shellsync / syncdial: concurrent-PPPoE synchronisation. The
# ppp package depends on shellsync and ppp.sh probes
# syncdial.config on every PPPoE setup; no syncdial package is
# selected here, so the probe only logs an error. Official ppp has
# none of it: drop the dependency (and the mppe dependency official
# ppp does not carry either; ppp-mod-pptp still pulls kmod-mppe),
# the ppp.sh block, the syncppp pppd patch and the package.
rm -rf package/network/services/shellsync
rm -f package/network/services/ppp/patches/512-syncppp.patch
replace_checked package/network/services/ppp/Makefile \
    '\+kmod-ppp \+shellsync \+kmod-mppe' 'DEPENDS:= \+USE_GLIBC:libcrypt-compat \+kmod-ppp$' \
    's/\+kmod-ppp \+shellsync \+kmod-mppe/+kmod-ppp/'
python3 - <<'PYEOF'
import sys
p = "package/network/services/ppp/files/ppp.sh"
t = open(p).read()
block = """#By \u8748\u8748\uff1a\u5e76\u53d1\u62e8\u53f7\u540c\u6b65\u7684\u524d\u671f\u51c6\u5907
\tsyncppp_option=""
\t[ "$(uci get syncdial.config.enabled)" -eq "1" ] && {
\t\tppp_if_cnt=$(uci show network | grep -c "\\.proto=\\'pppoe\\'$")
\t\tsyncppp_option="syncppp $ppp_if_cnt"
\t\tshellsync $ppp_if_cnt 10
\t}

"""
if block in t:
    t = t.replace(block, "")
    t = t.replace('\t\t$syncppp_option \\\n', "")
    open(p, "w").write(t)
elif "shellsync" in t or "syncppp" in t:
    print("FAIL ppp.sh syncdial block changed shape; refusing to guess", file=sys.stderr)
    sys.exit(1)
PYEOF
if grep -qE 'shellsync|syncppp|syncdial' package/network/services/ppp/files/ppp.sh package/network/services/ppp/Makefile; then
    echo 'FAIL shellsync/syncdial remains in ppp'; exit 1
fi
[ ! -e package/network/services/shellsync ] || { echo 'FAIL shellsync package remains'; exit 1; }

# 8g. Small default deviations in shipped configs/scripts.
# dropbear: official listens on all interfaces (no DirectInterface).
DROPBEAR_CONFIG=package/network/services/dropbear/files/dropbear.config
[ -f "$DROPBEAR_CONFIG" ] || { echo "FAIL missing $DROPBEAR_CONFIG"; exit 1; }
sed -i '/option[[:space:]]DirectInterface/d' "$DROPBEAR_CONFIG"
grep -q 'DirectInterface' "$DROPBEAR_CONFIG" && { echo 'FAIL DirectInterface remains'; exit 1; }
# uhttpd: official HTTPS listeners on, RSA 2048, EC P-384.
# zwrt-boot first_boot still deletes listen_https (ZWRT preset:
# HTTP-only LuCI), so the effective result is unchanged; the base
# config and cert defaults become official.
UHTTPD_CONFIG=package/network/services/uhttpd/files/uhttpd.config
replace_checked "$UHTTPD_CONFIG" \
    '#[[:space:]]list[[:space:]]listen_https' '^[[:space:]]list[[:space:]]listen_https[[:space:]]0\.0\.0\.0:443' \
    's/^([[:space:]]*)#[[:space:]]list([[:space:]]listen_https)/\1list\2/'
replace_checked "$UHTTPD_CONFIG" \
    'option[[:space:]]bits[[:space:]]+256' 'option[[:space:]]bits[[:space:]]+2048' \
    's/(option[[:space:]]bits[[:space:]]+)256/\12048/'
replace_checked "$UHTTPD_CONFIG" \
    'option[[:space:]]ec_curve[[:space:]]+P-256' 'option[[:space:]]ec_curve[[:space:]]+P-384' \
    's/(option[[:space:]]ec_curve[[:space:]]+)P-256/\1P-384/'
replace_checked package/network/services/uhttpd/files/uhttpd.init \
    'ec_paramgen_curve:\$\{ec_curve:-P-256\}' 'ec_paramgen_curve:\$\{ec_curve:-P-384\}' \
    's/ec_paramgen_curve:\$\{ec_curve:-P-256\}/ec_paramgen_curve:${ec_curve:-P-384}/'
# boot: extra /tmp/resolv.conf.auto symlink official does not make.
BOOT_INIT=package/base-files/files/etc/init.d/boot
[ -f "$BOOT_INIT" ] || { echo "FAIL missing $BOOT_INIT"; exit 1; }
sed -i '\|ln -sf /tmp/resolv.conf.d/resolv.conf.auto /tmp/resolv.conf.auto|d' "$BOOT_INIT"
grep -q 'resolv.conf.auto /tmp/resolv.conf.auto' "$BOOT_INIT" && { echo 'FAIL resolv.conf.auto symlink remains'; exit 1; }
# odhcp6c script: extra dhcpv6 hotplug event official does not emit.
DHCPV6_SCRIPT=package/network/ipv6/odhcp6c/files/dhcpv6.script
[ -f "$DHCPV6_SCRIPT" ] || { echo "FAIL missing $DHCPV6_SCRIPT"; exit 1; }
sed -i '/hotplug-call dhcpv6/d' "$DHCPV6_SCRIPT"
grep -q 'hotplug-call dhcpv6' "$DHCPV6_SCRIPT" && { echo 'FAIL dhcpv6 hotplug-call remains'; exit 1; }

# 8h. Wireless generation defaults: official country unset, SSID
# OpenWrt, radio disabled until configured. The ZWRT wifi_preset
# (country CN, SSID ZWRT/ZWRT_5G, enabled, key) is the preset layer
# on top, so the effective first-boot result is unchanged, but no
# open ImmortalWrt AP is broadcast before the preset runs. This
# replaces the old SSID rename at the end of this script.
MAC80211_UC=package/network/config/wifi-scripts/files/lib/wifi/mac80211.uc
[ -f "$MAC80211_UC" ] || { echo "FAIL missing $MAC80211_UC"; exit 1; }
replace_checked "$MAC80211_UC" \
    '\|\| "CN"' "\|\| ''" \
    "s/\\|\\| \"CN\"/|| ''/"
replace_checked "$MAC80211_UC" \
    'ssid=.*ImmortalWrt' 'ssid=.*OpenWrt' \
    's/ImmortalWrt/OpenWrt/'
replace_checked "$MAC80211_UC" \
    "disabled='0'" 'disabled=.*defaults \? 0 : 1' \
    "s/disabled='0'/disabled='\\\${defaults ? 0 : 1}'/"
if grep -q 'ImmortalWrt' "$MAC80211_UC"; then
    echo "FAIL ImmortalWrt SSID remains in $MAC80211_UC"; exit 1
fi

# 8i. banner/profile: strip the ImmortalWrt deviations in the
# base-files source, keep the %PATH% / %D %V %C placeholders for
# the upstream install SED. Measured against the pinned base
# (71395dd8) 2026-12-24: profile differs from official only by
# the alias/mkshrc/arp/ldd block below; banner differs in the
# whole ASCII art (BE FREE AND UNAFRAID vs WIRELESS FREEDOM),
# the %D %V, %C line is identical. A files/ overlay of the
# official templates bypassed the SED and shipped literal
# %PATH% (login shell had no PATH; scripts were unaffected).
BASE_PROFILE=package/base-files/files/etc/profile
BASE_BANNER=package/base-files/files/etc/banner
[ -f "$BASE_PROFILE" ] || { echo "FAIL missing $BASE_PROFILE"; exit 1; }
[ -f "$BASE_BANNER" ] || { echo "FAIL missing $BASE_BANNER"; exit 1; }
python3 - <<'PYEOF'
import sys
p = "package/base-files/files/etc/profile"
t = open(p).read()
block = """[ -x /bin/more ] || alias more='less'
[ -x /usr/bin/vim ] && alias vi='vim' || alias vim='vi'

alias l='ls -lF'
alias la='ls -a'
alias ll='ls -alF'
alias ls='ls --color=auto'

[ -z "$KSH_VERSION" -o \\! -s /etc/mkshrc ] || . /etc/mkshrc

[ -x /usr/bin/arp -o -x /sbin/arp ] || arp() { cat /proc/net/arp; }
[ -x /usr/bin/ldd ] || ldd() { LD_TRACE_LOADED_OBJECTS=1 $*; }

"""
if block in t:
    open(p, "w").write(t.replace(block, ""))
elif any(s in t for s in ("alias ", "mkshrc", "arp()", "ldd()")):
    print("FAIL profile deviation block changed shape; refusing to guess", file=sys.stderr)
    sys.exit(1)
PYEOF
grep -qF 'export PATH="%PATH%"' "$BASE_PROFILE" || {
    echo 'FAIL profile %PATH% placeholder missing; install SED would have nothing to replace'; exit 1; }
if grep -qE 'alias |mkshrc|arp\(\)|ldd\(\)|ImmortalWrt' "$BASE_PROFILE"; then
    echo "FAIL profile deviation remains in $BASE_PROFILE"; exit 1
fi
if grep -q 'BE FREE AND UNAFRAID' "$BASE_BANNER"; then
    cat > "$BASE_BANNER" <<'BANNEREOF'
  _______                     ________        __
 |       |.-----.-----.-----.|  |  |  |.----.|  |_
 |   -   ||  _  |  -__|     ||  |  |  ||   _||   _|
 |_______||   __|_____|__|__||________||__|  |____|
          |__| W I R E L E S S   F R E E D O M
 -----------------------------------------------------
 %D %V, %C Dave's Guitar
 -----------------------------------------------------
BANNEREOF
elif ! grep -q 'W I R E L E S S' "$BASE_BANNER"; then
    echo "FAIL banner is neither ImmortalWrt nor official shape: $BASE_BANNER"; exit 1
fi
grep -qF '%D %V, %C' "$BASE_BANNER" || {
    echo 'FAIL banner %D %V %C placeholder missing; install SED would have nothing to replace'; exit 1; }
if grep -qE 'ImmortalWrt|BE FREE AND UNAFRAID' "$BASE_BANNER"; then
    echo "FAIL banner deviation remains in $BASE_BANNER"; exit 1
fi

# --- 9. ffmpeg deinterlace_v4l2m2m filter off (2026-12-23) ---
# packages master patch 140-vf-deinterlace-v4l2m2m adds the filter
# source and registration but no configure dependency declaration,
# so with all filters enabled it compiles unconditionally and
# vf_deinterlace_v4l2m2m.c needs libdrm's drm_fourcc.h. This target
# has no VIDEO_SUPPORT, libdrm cannot be selected, and
# --disable-libdrm/--disable-v4l2-m2m do not stop the filter (run
# 51239421510, both models). minidlna only probes metadata with
# libffmpeg; the filter is a local-playback hwaccel, unused here.
# The feed Makefile (immortalwrt/packages master, byte-identical to
# openwrt/packages master, verified 2026-12-23) has no CONFIGURE_ARGS:
# configure runs via FFMPEG_CONFIGURE (:= at line 369, += appends,
# Build/Configure executes $(FFMPEG_CONFIGURE)). Append the disable
# to FFMPEG_CONFIGURE before the first BuildPackage eval, and fail
# loudly if the Makefile structure drifts (no FFMPEG_CONFIGURE, a
# Build/Configure that ignores it, or no BuildPackage anchor)
# instead of silently not taking effect. (First attempt used
# CONFIGURE_ARGS and failed the DIY step, run 51338210876.)
FFMPEG_MAKEFILE="feeds/packages/multimedia/ffmpeg/Makefile"
if [ ! -f "$FFMPEG_MAKEFILE" ]; then
    printf 'Required file not found: %s\n' "$FFMPEG_MAKEFILE" >&2
    exit 1
fi
if ! grep -Eq '^FFMPEG_CONFIGURE[[:space:]]*\+?=' "$FFMPEG_MAKEFILE"; then
    printf 'FFMPEG_CONFIGURE not found in %s; ffmpeg configure structure changed\n' "$FFMPEG_MAKEFILE" >&2
    exit 1
fi
if grep -Eq '^define Build/Configure' "$FFMPEG_MAKEFILE" && \
   ! awk '/^define Build\/Configure/,/^endef/' "$FFMPEG_MAKEFILE" | grep -q 'FFMPEG_CONFIGURE'; then
    printf 'Custom Build/Configure in %s ignores FFMPEG_CONFIGURE; deinterlace disable would not take effect\n' "$FFMPEG_MAKEFILE" >&2
    exit 1
fi
if ! grep -Fqx 'FFMPEG_CONFIGURE += --disable-filter=deinterlace_v4l2m2m' "$FFMPEG_MAKEFILE"; then
    if ! grep -Eq '^\$\(eval \$\(call BuildPackage' "$FFMPEG_MAKEFILE"; then
        printf 'BuildPackage anchor not found in %s\n' "$FFMPEG_MAKEFILE" >&2
        exit 1
    fi
    FFMPEG_EVAL_LINE="$(grep -n -m1 -E '^\$\(eval \$\(call BuildPackage' "$FFMPEG_MAKEFILE" | cut -d: -f1)"
    sed -i "${FFMPEG_EVAL_LINE}i FFMPEG_CONFIGURE += --disable-filter=deinterlace_v4l2m2m" "$FFMPEG_MAKEFILE"
fi
if ! grep -Fqx 'FFMPEG_CONFIGURE += --disable-filter=deinterlace_v4l2m2m' "$FFMPEG_MAKEFILE"; then
    printf 'deinterlace_v4l2m2m disable did not take effect in %s\n' "$FFMPEG_MAKEFILE" >&2
    exit 1
fi
printf 'ffmpeg deinterlace_v4l2m2m filter disabled in %s\n' "$FFMPEG_MAKEFILE"

# --- 10. minidlna on libffmpeg-mini, not full libffmpeg (2026-12-24) ---
# packages master restructured ffmpeg 9.1: libffmpeg is the full
# configurable variant (defaults GPL/PROGRAMS/LIBDAV1D/LIBOPUS/LAME
# on) and PROVIDES the old libffmpeg-audio-dec name; libffmpeg-mini
# is the fixed minimal variant (small decoder/demuxer set, file
# protocol, no avfilter/swscale/programs) and the successor of the
# slim variant build 36 shipped. Master minidlna DEPENDS +libffmpeg,
# which force-selects the full variant (build 42 image +5.5MB
# compressed) and conflicts with mini, so config alone cannot pick
# mini. minidlna only probes metadata (avformat/avcodec/avutil);
# rewrite its dependency to libffmpeg-mini. Fail loudly if the
# feed Makefile drifts instead of silently shipping full ffmpeg.
MINIDLNA_MAKEFILE="feeds/packages/multimedia/minidlna/Makefile"
replace_checked "$MINIDLNA_MAKEFILE" \
    '\+libffmpeg([[:space:]]+\\)' \
    '\+libffmpeg-mini([[:space:]]+\\)' \
    's/\+libffmpeg([[:space:]]+\\)/+libffmpeg-mini\1/'
if grep -Eq '\+libffmpeg([[:space:]]+\\)' "$MINIDLNA_MAKEFILE"; then
    printf 'minidlna still depends on full libffmpeg in %s\n' "$MINIDLNA_MAKEFILE" >&2
    exit 1
fi
printf 'minidlna dependency rewritten to libffmpeg-mini in %s\n' "$MINIDLNA_MAKEFILE"

# --- 11. sing-box naive outbound off, no libcronet (2026-12-24) ---
# immortalwrt packages master sing-box full variant forces naive on:
# config SING_BOX_BUILD_NAIVE_OUTBOUND is def_bool y (no prompt, so
# config cannot turn it off), DEPENDS pulls libcronet (+7.9MB
# uncompressed / ~2.9MB compressed in build 42), the full tag set
# conditionally adds with_naive_outbound and -lcronet. roy does not
# want the naive protocol. Flip that one stanza to def_bool n; the
# conditional dependency, tag and ldflag then all drop. Fail loudly
# on any drift (stanza shape, unconditional naive/cronet, a
# select/imply resurrecting the symbol) instead of silently
# shipping libcronet again.
if grep -Eq '^[[:space:]]*(select|imply)[[:space:]]+SING_BOX_BUILD_NAIVE_OUTBOUND' "$SINGBOX_MAKEFILE"; then
    printf 'sing-box naive symbol is select/imply-ed in %s\n' "$SINGBOX_MAKEFILE" >&2
    exit 1
fi
if ! grep -Fq '+SING_BOX_BUILD_NAIVE_OUTBOUND:libcronet' "$SINGBOX_MAKEFILE"; then
    printf 'sing-box libcronet dependency is not conditional on the naive symbol in %s\n' "$SINGBOX_MAKEFILE" >&2
    exit 1
fi
if ! grep -Fq '$(if $(CONFIG_SING_BOX_BUILD_NAIVE_OUTBOUND),with_naive_outbound)' "$SINGBOX_MAKEFILE"; then
    printf 'sing-box with_naive_outbound tag is not conditional on the naive symbol in %s\n' "$SINGBOX_MAKEFILE" >&2
    exit 1
fi
NAIVE_DEFAULT="$(awk '/config SING_BOX_BUILD_NAIVE_OUTBOUND/{getline; print $2; exit}' "$SINGBOX_MAKEFILE")"
case "$NAIVE_DEFAULT" in
    y)
        sed -i '/config SING_BOX_BUILD_NAIVE_OUTBOUND/{n;s/def_bool y/def_bool n/}' "$SINGBOX_MAKEFILE"
        ;;
    n)
        ;;
    *)
        printf 'sing-box naive stanza not in expected def_bool shape in %s (got: %s)\n' "$SINGBOX_MAKEFILE" "$NAIVE_DEFAULT" >&2
        exit 1
        ;;
esac
NAIVE_DEFAULT="$(awk '/config SING_BOX_BUILD_NAIVE_OUTBOUND/{getline; print $2; exit}' "$SINGBOX_MAKEFILE")"
if [ "$NAIVE_DEFAULT" != "n" ]; then
    printf 'sing-box naive default still not n in %s (got: %s)\n' "$SINGBOX_MAKEFILE" "$NAIVE_DEFAULT" >&2
    exit 1
fi
printf 'sing-box naive outbound off (def_bool n), libcronet dropped in %s\n' "$SINGBOX_MAKEFILE"

# --- 12. sing-box unused build tags off (2026-12-24) ---
# immortalwrt packages master sing-box full variant hardcodes its
# GO_PKG_TAGS, including tailscale/cloudflared/openvpn/openconnect/
# acme/usbip/dhcp, which roy does not want (tailscale alone is
# several MB). Delete exactly those seven full-variant lines
# (tab + tag + space + backslash, exact-line awk match, no regex);
# the tiny variant conditional lines stay untouched (tiny is not
# selected, and check.py bans selecting those symbols).
# Retained: quic/utls/gvisor/clash_api/wireguard, each exactly once.
# Fail loudly on drift instead of silently shipping the tags.
if ! grep -Fqx 'ifeq ($(BUILD_VARIANT),full)' "$SINGBOX_MAKEFILE"; then
    printf 'sing-box full-variant anchor missing in %s; tag layout changed\n' "$SINGBOX_MAKEFILE" >&2
    exit 1
fi
for tag in with_quic with_utls with_gvisor with_clash_api with_wireguard; do
    count="$(grep -Fxc "$(printf '	%s \' "$tag")" "$SINGBOX_MAKEFILE" || true)"
    if [ "$count" != "1" ]; then
        printf 'sing-box retained tag %s exact-line count %s != 1 in %s
' "$tag" "$count" "$SINGBOX_MAKEFILE" >&2
        exit 1
    fi
done
for tag in with_tailscale with_cloudflared with_openvpn with_openconnect with_acme with_usbip with_dhcp; do
    TAGLINE="$(printf '	%s \' "$tag")" awk 'BEGIN{line=ENVIRON["TAGLINE"]} $0 != line' "$SINGBOX_MAKEFILE" > "$SINGBOX_MAKEFILE.tmp"
    mv "$SINGBOX_MAKEFILE.tmp" "$SINGBOX_MAKEFILE"
done
for tag in with_tailscale with_cloudflared with_openvpn with_openconnect with_acme with_usbip with_dhcp; do
    if grep -F "$tag" "$SINGBOX_MAKEFILE" | grep -qvF '$(if $(CONFIG_'; then
        printf 'sing-box removed tag %s appears outside a conditional in %s
' "$tag" "$SINGBOX_MAKEFILE" >&2
        exit 1
    fi
done
for tag in with_quic with_utls with_gvisor with_clash_api with_wireguard; do
    count="$(grep -Fxc "$(printf '	%s \' "$tag")" "$SINGBOX_MAKEFILE" || true)"
    if [ "$count" != "1" ]; then
        printf 'sing-box retained tag %s lost in %s (count %s)
' "$tag" "$SINGBOX_MAKEFILE" "$count" >&2
        exit 1
    fi
done
printf 'sing-box unused tags removed (tailscale/cloudflared/openvpn/openconnect/acme/usbip/dhcp) in %s\n' "$SINGBOX_MAKEFILE"

echo "=== DIY OK ==="
