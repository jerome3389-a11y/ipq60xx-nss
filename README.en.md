# ZWRT IPQ60xx NSS

OpenWrt firmware for JDCloud/京东云 AX1800 (RE-SS-01) / AX6600 (RE-CS-02) with Qualcomm NSS hardware acceleration.

[简体中文](README.md) · English

Overview, features, download: [zwrt.us.ci](https://zwrt.us.ci) · [Releases](https://github.com/jerome3389-a11y/ipq60xx-nss/releases)

> Status: RE-SS-01 flash-tested on hardware (6.18 beta, 2026-12-15); RE-CS-02 not yet verified.
>
> Upstream: [laipeng668/immortalwrt](https://github.com/laipeng668/immortalwrt)

## Supported boards

| Board | Device | Status |
|---|---|---|
| RE-SS-01 | JDCloud/京东云 AX1800 亚瑟 (5 GHz up to 80 MHz) | Not yet verified |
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

## Known log messages (harmless, from upstream)

These come from the upstream kernel, drivers, or services and do not affect function; this project does not patch them out:

- `hostapd: rmdir[ctrl_interface=/var/run/hostapd]: Permission denied`: netifd creates the directory, unprivileged hostapd cannot remove it; WiFi is unaffected
- `procd: Got unexpected signal 1`: SIGHUP reload, normal mechanism
- USB phy `supply ... not found, using dummy regulator`: upstream DTS declares no supplies; USB works via dummy regulators
- `gpio_button_hotplug: loading out-of-tree module taints kernel`, `nat46: module loaded`, `qca-ssdk ... INFO`: module load notices
- `ath11k: htt event 48 not handled`: unhandled driver event notice
- `overlayfs: null uuid detected`, `check access for rdinit=/init failed`: normal squashfs/initramfs boot
- `odhcpd: no public prefix on lan ... ra_lifetime to 0`: correct behavior when the carrier delegates no IPv6 prefix (CGNAT)
