# ZWRT IPQ6018 NSS

OpenWrt firmware for JDCloud (RE-SS-01 / RE-CS-02) with Qualcomm NSS hardware acceleration.

[简体中文](README.md) · English

Overview, features, download: [zwrt.us.ci](https://zwrt.us.ci) · [Releases](https://github.com/jerome3389-a11y/jdcloud-ipq6018-nss/releases)

> Status: latest stable #11 (6.12-12.5-11-1, released 2026-12-08). Build-verified only, not yet verified on hardware.
>
> Upstream: [laipeng668/openwrt-ci-roc](https://github.com/laipeng668/openwrt-ci-roc) (LibWrt)

## Supported boards

| Board | Device | Status |
|---|---|---|
| RE-SS-01 | JDCloud RE-SS-01 (5 GHz up to 80 MHz) | Not yet verified |
| RE-CS-02 | JDCloud RE-CS-02 (5 GHz 160 MHz) | Not yet verified |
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
