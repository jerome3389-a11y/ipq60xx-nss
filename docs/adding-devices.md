# 加设备：RE-SS-01 / RE-CS-02 / RE-CS-07

本仓库目前只有 RE-SS-01 和 RE-CS-02 两个配置。加新设备时按下面
顺序做，不要跳步，尤其不要把 RE-SS-01 的镜像改个名就当成别板
子的固件发出去。

> 前提：本仓库只放脚本和配置，设备 profile/DTS 在底包
> （laipeng668/immortalwrt，分支 `openwrt-25.12`）里。加设备 = 先在底包
> 侧把 profile 做出来（或确认底包里已经有），再回本仓库加配
> 置和矩阵。
>
> JDCloud 的三台设备（RE-SS-01、RE-CS-02、RE-CS-07）底包侧
> 都有 profile，所以本项目加设备一般不需要改底包；只在底包
> 侧还没有目标 profile 时，才需要先在底包侧做 profile（fork
> 底包或给底包提 PR），再回本仓库。

## 第 0 步：先把硬件定义清楚（不做这步，后面全是猜）

RE-SS-01 / RE-CS-02 / RE-CS-07 都是 JDCloud AX1800 系列，
IPQ6018，但 SoC 档位、射频、内存、闪存可能不同。动手之前，
对每一台样机记录：

1. 型号与 profile 名：RE-SS-01（`jdcloud_re-ss-01`）、RE-CS-02
   （`jdcloud_re-cs-02`）、RE-CS-07（底包里有，本仓库不是构建
   目标）。以底包里实际的 profile 名为准，不要凭型号猜。
2. SoC 档位：RE-SS-01 是 ipq6000，RE-CS-02 是 ipq6010。档位
   不同，固件不通用。
3. 射频：RE-CS-02 带 QCN9074（5G 射频），RE-SS-01 不带。选错
   镜像的直接后果就是 WiFi 异常。
4. 内存：都是 512 MB，NSS 内存档位用 MEDIUM，不要照搬
   CR880X 的 LOW（那是 256 MB 板子的档位）。
5. 闪存：eMMC，不是 NAND。分区与刷机方式跟 NAND 板子不同，
   不要套 CR880X 的流程。
6. ART/caldata：从设备自己的 ART 分区 dump 一份存档。
   **不要把别的板子的 caldata 拷进新板子的镜像。**
7. 原厂固件版本和闪存布局：确认 eMMC 分区表，**必须实测，
   不能直接套 RE-SS-01 的。**

## 第 1 步：确认底包侧有 profile

在底包（laipeng668/immortalwrt，分支 `openwrt-25.12`）里确认目标设备
的 profile 和 DTS 已经存在：

1. DTS 里有该设备的节点，且包含 NSS 相关节点（`qca-nss-drv`
   能 probe；如果 NSS 节点缺失，驱动静默失败——能开机、能
   ping、LAN 互通都正常，只是没有任何流量进 NSS）。
2. 核对 GMAC / phys_if 对应关系：phys_if N 就是 GMAC N。
3. LED、按键、闪存分区按实测写进 DTS，不要从 RE-SS-01 复制
   后不验证。

如果底包侧没有该 profile，先在底包侧做出来（fork 底包或给
底包提 PR），再回本仓库。

## 第 2 步：回本仓库加配置

1. 复制 `configs/re-ss-01.config` 为新文件（例如
   `configs/re-cs-07.config`），只改设备符号那一行，例如：
   `CONFIG_TARGET_qualcommax_ipq60xx_DEVICE_jdcloud_re-cs-07=y`
   （符号名以底包里实际的 profile 名为准）。
2. 所有 JDCloud 设备都是 512 MB，必须保留
   `CONFIG_NSS_MEM_PROFILE_MEDIUM=y`；不要因为“就加几个包”
   放宽内存。
3. 按设备特性调整包：带 QCN9074 的板子（如 RE-CS-02）要选
   `luci-app-athena-led`；不带的不要选。
4. 每个包加之前先算内存账。

## 第 3 步：往 workflow 矩阵里加一行

两处要改（都在 `.github/workflows/build-ipq60xx.yml` 里）：

1. `workflow_dispatch` 的 `device` 选项里加新 profile 名。
2. `strategy.matrix.device` 列表里加新 profile 名（注释里有例子）。
3. “Apply device config”那一步的 `case` 里加一行映射，例如：
   `re-cs-07) CONFIG_FILE="re-cs-07.config" ;;`

## 第 4 步：真机冒烟测试（每块板子、每次首发都跑）

先按 RE-SS-01 的首次安装方式走一遍（factory.bin 刷机，之后
sysupgrade.bin），但**先按自己板子实测的分区布局来**，不要
照搬 RE-SS-01 的步骤。启动后依次确认：

```sh
ls /etc/rc.d | grep -i nss
# 应该有 nss 相关服务

logread -e nss
# 应该看到 NSS 启动、ECM 上线的日志

# 跑 iperf 流量时，ECM 加速计数应该 > 0
cat /sys/kernel/debug/ecm/ecm_nss_ipv4/tcp_accelerated_count

grep -m1 ipv4_rx_pkts /sys/kernel/debug/qca-nss-drv/stats/ipv4
# 应该持续上涨

nft list flowtables
# 应该什么都不输出（有输出说明 flow offloading 还开着）

# LuCI 能打开，语言跟随浏览器，简体中文可用
# WiFi 两个频段都能起来，5G 按需确认 160 MHz
# 满速流量下 top 的 idle 应该保持在高位
```

> 注意：上面 debugfs 路径（`/sys/kernel/debug/ecm/...`、
> `/sys/kernel/debug/qca-nss-drv/...`）是 qca-nss-drv + ECM
> 栈的标准路径，JDCloud 尚未真机验证过；首次真机时先确认
> 这些路径存在，再按上面核对。ipq60xx 走 qca-nss-dp，不走
> ipq50xx 的 dwmac，不要套 CR880X 的 dwmac 检查项。
