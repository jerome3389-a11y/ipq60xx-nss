# ZWRT IPQ6018 NSS

ZWRT 是 JDCloud AX1800（RE-SS-01 / RE-CS-02）的 OpenWrt 固件：Qualcomm NSS 硬件加速，GitHub Actions 自动构建 + 发布。

> 状态：最新正式版 #11（6.12-12.5-11-1，2026-12-08 发布，RE-SS-01 构建通过）。#11 只构建验证，未真机验证；RE-CS-02 未真机验证。

## 基础版本

| 组件 | 版本 |
| --- | --- |
| 基础树 | LiBwrt/LibWrt `25.12-nss` @ `4923bfe4`（2026-12-05，pinned） |
| 内核 | 6.12（6.12.118） |
| NSS 固件 | 12.5（12.5-210-MP；可选 12.2） |
| 目标平台 | qualcommax / ipq60xx（DSA） |
| LuCI | Argon 默认主题，语言跟随浏览器（简体中文可用） |

| Feed | 分支 | 版本 |
| --- | --- | --- |
| nss_packages（laipeng668/nss-packages） | NSS-12.5-K6.x | `6c11e733`（pinned，核心驱动 feed） |
| sqm_scripts_nss（qosmio/sqm-scripts-nss） | main | 每次构建取最新 |
| packages（immortalwrt/packages） | openwrt-25.12 | 每次构建取最新 |
| luci（immortalwrt/luci） | openwrt-25.12 | 每次构建取最新 |
| routing（openwrt/routing） | master | 每次构建取最新 |
| telephony（openwrt/telephony） | master | 每次构建取最新 |
| video（openwrt/video） | master | 每次构建取最新 |

## NSS

| 项目 | 说明 |
| --- | --- |
| NSS 加速 | qca-nss-dp + qca-nss-drv + qca-nss-ecm + 全部管理器（bridge/pppoe/vlan 等） |
| NSS 内存档位 | MEDIUM（512 MB 板子默认值） |
| WiFi NSS offload | ath11k NSS（ATH11K_NSS_SUPPORT 默认开） |
| q6_region | 64 MB（基础树默认 55 MB；WiFi 至少需要 54 MB） |
| 802.11s（MESH） | NSS 固件 12.5 不支持 NSS MESH（只有 11.4 支持）；本项目默认 12.5，MESH 默认关闭 |

NSS 栈来自基础树的 qualcommax 默认包：`qca-nss-dp`、`nss-ifb`、`qca-nss-drv`、`qca-nss-ecm` 及全部管理器都在 `target/linux/qualcommax/Makefile` 的 DEFAULT_PACKAGES 里；`ATH11K_NSS_SUPPORT` 默认开，`ATH11K_MEM_PROFILE_512M` 默认，`NSS_MEM_PROFILE` 对 512 MB 板子默认 MEDIUM。

12.5 在 IPQ60xx 上不支持 NSS mesh 卸载，只有 11.4 支持；12.5 和 NSS mesh 是二选一，本项目选 12.5。注意这不是所有 NSS 平台都这样：IPQ5018 上 12.5 可以跑 NSS mesh 卸载，这个限制是 SoC 相关的。

## 固件特性

| 特性 | 支持 | 默认状态 | 实机测试 |
| --- | --- | --- | --- |
| NSS 加速 | 支持 | 默认启用 | 未测试 |
| 双频 WiFi | 支持 | 默认启用 | 未测试 |
| 802.11k（RRM） | 支持 | 默认启用 | 未测试 |
| 802.11v（WNM Sleep + BSS Transition） | 支持 | 默认启用 | 未测试 |
| 802.11r（FT） | 支持 | 默认关闭 | — |
| 802.11s（MESH） | 不支持 NSS 卸载（固件 12.5） | 默认关闭 | — |
| SQM（NSS nssfq_codel） | 支持 | 默认关闭 | — |
| 代理 | 支持 | 已安装，未配置（LuCI 里管理） | 未测试 |
| TTYD 网页终端 | 支持 | 已安装（在 LuCI 里打开） | — |
| SFTP 服务端 | 支持 | 随 SSH 提供 | — |
| ARP 绑定 / USB 打印机 | 支持 | 已安装（在 LuCI 里配置） | — |
| Adblock | 支持 | 默认启用 | 未测试 |
| UPnP | 支持 | 默认关闭 | — |
| 内核流量分载 | 支持 | 默认关闭（必须关，ECM 才是分载路径） | — |
| IGMP snooping | 支持 | 默认关闭 | — |
| zram-swap | 支持 | 默认启用 | 未测试 |
| 5G 160 MHz | RE-SS-01 不支持（硬件上限 80 MHz）；RE-CS-02 支持（QCN9074） | — | 未测试 |

## 出厂默认凭证

| 项目 | 默认值 |
| --- | --- |
| WiFi 2.4G SSID | OpenWrt |
| WiFi 5G SSID | OpenWrt_5G |
| WiFi 密码 | 12345678（WPA2） |
| Root 密码 | password |
| LAN IP | 192.168.1.1（固件默认） |
| 主机名 | OpenWrt（固件默认） |

> 这些是公开的出厂默认值，刷机后请立即修改 Root 密码和 WiFi 密码。

## 支持的板本

| 固件（profile） | 支持的设备 | 芯片 | 状态 |
| --- | --- | --- | --- |
| `jdcloud_re-ss-01` | JDCloud RE-SS-01 | IPQ6000 + QCA8075；2.4G IPQ6000 内置；5G QCN6122（80 MHz 上限） | 未真机验证 |
| `jdcloud_re-cs-02` | JDCloud RE-CS-02 | IPQ6010 + QCN9074（5G，160 MHz）；2.4G IPQ6010 内置 | 未真机验证 |
| — | 其他所有型号 | — | 不支持，刷错变砖 |

RE-SS-01 和 RE-CS-02 是不同硬件，固件不可互刷。

## 刷机与首次开机

- **首次安装（先刷 U-Boot，再刷固件）**：原厂 web 刷不了第三方固件。拆机走高通 9008：进 9008 模式后用 QSaharaServer 传 SBL1（临时引导），再把 CDT、DEVCFG、QSEE、RPM 和对应板本的 U-Boot 写进 eMMC；然后进 U-Boot 网页（192.168.1.1，电脑设 192.168.1.2）刷 `factory.bin`。老固件（JDCOS r4308 及更早）可免拆开 telnet，把 U-Boot 写进 p13/p14 两个槽、清 p2/p3 后进 U-Boot 网页。RE-SS-01 和 RE-CS-02 的固件与 U-Boot 都不可互刷，刷错开不了机。
- **分区**：原厂分区表给 rootfs 留的空间小；本固件不到 40 MB，不改分区表能刷，但装不了太多软件。要装得多，先在 U-Boot 网页刷 2G GPT 模板再刷 `factory.bin`（两个板本的 GPT 文件不同，别刷错）；刷 GPT 后原 plugin/log/swap/storage 分区消失，需进系统重建。
- **升级（已有 OpenWrt/ImmortalWrt 在运行）**：用 `sysupgrade.bin`，LuCI（系统 → 备份/升级）或命令行 `sysupgrade` 刷入。升级保留配置可选（建议首次升级不保留，从干净状态开始）。
- **刷回官方系统**：U-Boot 网页也能刷回官方固件（按住 reset 上电进 U-Boot 网页，选官方固件）。
- **恢复**：构建产物包含 `initramfs` 镜像（workflow artifact 里），可用于 TFTP 启动恢复（未实测）。
- **首次开机**：双频 WiFi 默认开启，SSID/密码见上表；5G 启动可能较慢（自动信道扫描 + DFS 检测，最长约 10 分钟），属正常现象，不是故障。
- **DNS**：默认 dnsmasq 缓存 1000 条，监听 lan 接口。

## 编译

手动触发（`workflow_dispatch`）或上游变动自动触发测试版：每周一 01:00 UTC 检查上游（底包与 NSS feed），有变动就自动在 `test` 分支构建测试版。

| 输入 | 选项 | 默认 |
| --- | --- | --- |
| device | `all` / `re-ss-01` / `re-cs-02` | `all`（两个设备同一 run、同一 HEAD 并行编） |
| firmware | `12.5` / `12.2` | `12.5` |
| base_ref | LiBwrt 25.12-nss commit | `4923bfe4`（pinned） |

- 正式版与测试版两条线：`main` 分支出正式版，`test` 分支出测试版（prerelease）；正式版由 `main` 构建。
- 每次构建发一个 Release（tag `内核-NSS-运行号-尝试号`，如 `6.12-12.5-12-1`，测试版加 `-beta` 后缀）：先发 draft，下载 draft 验远端摘要通过后再发布，坏版永不公开；一个 Release 里有 RE-SS-01 与 RE-CS-02 两个设备的固件（`factory.bin` + `sysupgrade.bin`），正文写明哪个文件对应哪个设备。
- 构建证据（config.buildinfo、feeds.buildinfo、full.config、third-party-sources.txt、sha256sums.txt）随 workflow artifact 保存。

## 注意事项

- 基础树和 NSS feed 是 pinned 的；其他 feed 不 pin，每次构建取分支最新。插件和软件每次构建自动用最新版（Argon、Athena LED、代理核心）。
- LuCI 语言：简体中文已安装，默认跟随浏览器（auto）。
- NSS 固件版本是单选：12.5 和 12.2 只能选一个；12.5 不支持 NSS MESH。
- RE-CS-02 未真机验证，无线配置由 DTS 推导。

## 合规

- 本项目基于 LiBwrt/LibWrt（GPLv2）及 OpenWrt/ImmortalWrt 相关组件构建；固件仅供个人学习与自用。每次编译的 `config.buildinfo` 与 `feeds.buildinfo` 随 workflow artifact 保存
- NSS 固件是专有二进制 blob，不是开源软件；caldata 来自设备自己的 ART 分区
