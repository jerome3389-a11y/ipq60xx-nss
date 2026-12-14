# ZWRT IPQ6018 NSS

JDCloud（RE-SS-01 / RE-CS-02）的 OpenWrt 固件，Qualcomm NSS 硬件加速。

简体中文 · [English](README.en.md)

介绍、特性、下载：[zwrt.us.ci](https://zwrt.us.ci) · [Releases 下载](https://github.com/jerome3389-a11y/jdcloud-ipq6018-nss/releases)

> 状态：最新正式版 #11（6.12-12.5-11-1，2026-12-08 发布）。只构建验证，未真机验证。
>
> 上游：[laipeng668/openwrt-ci-roc](https://github.com/laipeng668/openwrt-ci-roc)（LibWrt）

## 支持的板本

| 板本 | 设备 | 状态 |
|---|---|---|
| RE-SS-01 | JDCloud RE-SS-01（5G 上限 80 MHz） | 未真机验证 |
| RE-CS-02 | JDCloud RE-CS-02（5G 160 MHz） | 未真机验证 |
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

底包 laipeng668/immortalwrt `openwrt-25.12`（pinned），内核 6.18，NSS 固件 12.5。手动触发或上游变动自动构建测试版（每周一检查）；`main` 出正式版，`test` 出测试版。

| 输入 | 可选值 | 默认 |
|---|---|---|
| `device` | `all` / `re-ss-01` / `re-cs-02` | `all` |
| `firmware` | `12.5` / `12.2` | `12.5` |

## 注意事项

- 内核 flow offloading 必须关，否则 NSS 加速失效
- NSS 固件 12.5 不支持 Mesh 硬件加速（只有 11.4 支持）
- NSS 固件是专有二进制 blob；caldata 来自设备自己的 ART 分区
