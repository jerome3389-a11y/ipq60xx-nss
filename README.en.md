# ZWRT IPQ60xx NSS

OpenWrt firmware for JDCloud/京东云 AX1800 (RE-SS-01) / AX6600 (RE-CS-02) with Qualcomm NSS hardware acceleration.

[简体中文](README.md) · English

[![downloads](https://img.shields.io/github/downloads/jerome3389-a11y/ipq60xx-nss/total)](https://github.com/jerome3389-a11y/ipq60xx-nss/releases) [![release](https://img.shields.io/github/v/release/jerome3389-a11y/ipq60xx-nss)](https://github.com/jerome3389-a11y/ipq60xx-nss/releases) [![build](https://github.com/jerome3389-a11y/ipq60xx-nss/actions/workflows/build-ipq60xx.yml/badge.svg)](https://github.com/jerome3389-a11y/ipq60xx-nss/actions/workflows/build-ipq60xx.yml)

> Status: RE-SS-01 flash-tested on hardware (6.18 beta, 2026-12-15); RE-CS-02 not yet verified.
>
> Upstream: [laipeng668/immortalwrt](https://github.com/laipeng668/immortalwrt)

## Supported boards

| Board | Device | Status |
|---|---|---|
| RE-SS-01 | JDCloud/京东云 AX1800 亚瑟 (5 GHz up to 80 MHz) | Device-verified |
| RE-CS-02 | JDCloud/京东云 AX6600 雅典娜 (5 GHz 160 MHz) | Not yet verified |
| Other models | — | Not supported — wrong flash bricks it |

Firmware and U-Boot are not interchangeable between the two boards.

## Flashing

First install: flash U-Boot, then flash `factory.bin` in the U-Boot web page (192.168.1.1); stock web UI cannot flash third-party firmware. Upgrades use `sysupgrade.bin` in LuCI. The U-Boot page can also flash stock firmware back.

## Default credentials

| Item | Default |
|---|---|
| Wi-Fi SSID | ZWRT / ZWRT_5G |
| Wi-Fi password | 12345678 (WPA2) |
| Root password | password |

Public defaults — change them right after flashing.

## Building

Base laipeng668/immortalwrt `openwrt-25.12` (pinned), kernel 6.18, NSS firmware 12.5. Manual dispatch, or automatic beta builds when upstream moves (checked Mondays); `main` publishes stable, `test` publishes beta.

| Input | Options | Default |
|---|---|---|
| `device` | `all` / `re-ss-01` / `re-cs-02` | `all` |
| `firmware` | `12.5` / `12.2` | `12.5` |

## Notes

- Kernel flow offloading must stay off, or NSS acceleration stops working
- NSS firmware 12.5 has no Mesh hardware acceleration (only 11.4 does)
- NSS firmware is a proprietary binary blob; caldata comes from the device's own ART partition

## Known issues

Produced upstream and not patched by this project. Severity: none = log noise only; low = limited function, documented.

| Known issue | Severity | Scope |
|---|---|---|
| Online update check works, online upgrade XHR timeout (background-script fix pushed, not device-verified) | medium | online upgrade |
| Old devices WiFi disconnect `excessive missing ACKs`, new devices fine; multicast-to-unicast, 802.11k/v, channel, interference excluded; suspected ath11k closed firmware compatibility, unfixable | low | old device WiFi |
| `block: unable to load configuration (fstab: Entry not found)` | 无 | 日志 |
| Online update check works, online upgrade XHR timeout (background-script fix pushed, not device-verified) | medium | online upgrade |
| Old devices WiFi disconnect `excessive missing ACKs`, new devices fine; multicast-to-unicast, 802.11k/v, channel, interference excluded; suspected ath11k closed firmware compatibility, unfixable | low | old device WiFi |
| `block: unable to load configuration (fstab: Entry not found)` | none | log |
| `hostapd: rmdir[ctrl_interface=/var/run/hostapd]: Permission denied`: netifd creates the directory, unprivileged hostapd cannot remove it | none | log only; WiFi unaffected |
| `procd: Got unexpected signal 1`: SIGHUP reload | none | log only |
| USB phy `supply ... not found, using dummy regulator`: upstream DTS declares no supplies | none | log only; USB works |
| `gpio_button_hotplug: loading out-of-tree module taints kernel`, `nat46: module loaded`, `qca-ssdk ... INFO`: module load notices | none | log only |
| `ath11k: htt event 48 not handled`: unhandled driver event notice | none | log only |
| `overlayfs: null uuid detected`, `check access for rdinit=/init failed`: normal squashfs/initramfs boot | none | log only |
| NSS firmware 12.5 has no Mesh/WDS hardware offload (only 11.4 does) | low | Mesh/WDS uses software forwarding |
| First install requires U-Boot first, then the factory image; stock web UI cannot flash third-party firmware | low | install flow |
| USB storage has no btrfs support (ext4/vfat/exfat work) | low | USB storage |
