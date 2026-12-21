# ZWRT IPQ60xx NSS

JDCloud/京东云 AX1800 亚瑟（RE-SS-01）/ AX6600 雅典娜（RE-CS-02）的 OpenWrt 固件，Qualcomm NSS 硬件加速。

简体中文 · [English](README.en.md)

[![downloads](https://img.shields.io/github/downloads/jerome3389-a11y/ipq60xx-nss/total)](https://github.com/jerome3389-a11y/ipq60xx-nss/releases) [![release](https://img.shields.io/github/v/release/jerome3389-a11y/ipq60xx-nss)](https://github.com/jerome3389-a11y/ipq60xx-nss/releases) [![build](https://github.com/jerome3389-a11y/ipq60xx-nss/actions/workflows/build-ipq60xx.yml/badge.svg)](https://github.com/jerome3389-a11y/ipq60xx-nss/actions/workflows/build-ipq60xx.yml)

> 状态：RE-SS-01 已真机刷机测试（6.18 beta，2026-12-15）；RE-CS-02 未真机验证。
>
> 上游：[laipeng668/immortalwrt](https://github.com/laipeng668/immortalwrt)

## 支持的板本

| 板本 | 设备 | 状态 |
|---|---|---|
| RE-SS-01 | JDCloud/京东云 AX1800 亚瑟（5G 上限 80 MHz） | 真机验证 |
| RE-CS-02 | JDCloud/京东云 AX6600 雅典娜（5G 160 MHz） | 未真机验证 |
| 其他型号 | — | 不支持，刷错变砖 |

两个板本固件与 U-Boot 都不可互刷。

## 刷机

首次安装先刷 U-Boot，再在 U-Boot 网页（192.168.1.1）刷 `factory.bin`；原厂 web 刷不了第三方固件。升级用 `sysupgrade.bin`，LuCI 里刷。U-Boot 网页也能刷回官方固件。

## 出厂默认凭证

| 项目 | 默认值 |
|---|---|
| WiFi SSID | ZWRT / ZWRT_5G |
| WiFi 密码 | 12345678（WPA2） |
| Root 密码 | password |

公开默认值，刷机后请立即修改。

## 编译

底包 laipeng668/immortalwrt `openwrt-25.12`（pinned），内核 6.18，NSS 固件 12.5。单分支 `main`，构建时以 `channel` 输入选正式版（stable）或测试版（beta）；手动触发为正式版，上游变动时自动构建测试版（每周一检查）。

| 输入 | 可选值 | 默认 |
|---|---|---|
| `channel` | `stable` / `beta` | `stable` |
| `device` | `all` / `re-ss-01` / `re-cs-02` | `all` |
| `firmware` | `12.5` / `12.2` | `12.5` |

## 注意事项

- 内核 flow offloading 必须关，否则 NSS 加速失效
- NSS 固件 12.5 不支持 Mesh 硬件加速（只有 11.4 支持）
- NSS 固件是专有二进制 blob；caldata 来自设备自己的 ART 分区

## 已知问题

上游产生、本项目不做修改的问题。严重程度：无 = 仅日志噪音；低 = 功能受限但有说明。

| 已知问题 | 严重程度 | 影响范围 |
|---|---|---|
| 在线升级可用；刷机重启时曾误报 XHR 失败，修复已推未实机验证 | 低 | 在线升级 |
| 老设备 WiFi 断连 `excessive missing ACKs`，新设备正常。已试无效：关组播转单播、关 802.11k/v、换信道、上行 OFDMA/MU-MIMO 禁用补丁、TQM 固件丢帧补丁（均 IPQ6018 实测无效已撤）；已排除干扰、弱信号；`disassoc_low_ack 0` 只改日志不治断。疑 ath11k 驱动/闭源射频固件兼容，无法解决 | 低 | 老设备 WiFi |
| `block: unable to load configuration (fstab: Entry not found)` | 无 | 日志 |
| `hostapd: rmdir[ctrl_interface=/var/run/hostapd]: Permission denied`，netifd 建目录、hostapd 降权后删不掉 | 无 | 日志；WiFi 不受影响 |
| `procd: Got unexpected signal 1`，SIGHUP 重载信号 | 无 | 日志 |
| USB phy `supply ... not found, using dummy regulator`，上游 DTS 不声明供电 | 无 | 日志；USB 正常 |
| `gpio_button_hotplug: loading out-of-tree module taints kernel`、`nat46: module loaded`、`qca-ssdk ... INFO`，模块加载信息 | 无 | 日志 |
| `ath11k: htt event 48 not handled`，驱动未处理的事件通知 | 无 | 日志 |
| `overlayfs: null uuid detected`、`check access for rdinit=/init failed`，squashfs/initramfs 启动常规 | 无 | 日志 |
| NSS 固件 12.5 不支持 Mesh/WDS 硬件加速（只有 11.4 支持） | 低 | Mesh/WDS 走软件转发 |
| 首次安装必须先刷 U-Boot 再刷 factory 镜像，原厂 web 刷不了第三方固件 | 低 | 安装流程 |
| USB 存储不支持 btrfs（ext4/vfat/exfat 正常） | 低 | USB 存储 |
