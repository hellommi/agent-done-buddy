# agent-done-buddy

AI agent 干完活、或者等你批准时，桌上这只小宠物会叫你，不用一直盯着屏幕等。Claude、Codex、Antigravity、WorkBuddy 各有各的提示音；Claude 要你批准时，还可以直接在设备上按键批准。没事的时候，它就自己在屏幕里玩。

硬件是 M5Stack StickS3：一块带屏幕、蜂鸣器和按键的小开发板（型号里的 S3 指它用的 ESP32-S3 芯片）。

固件基于 Anthropic 的 [claude-desktop-buddy](https://github.com/anthropics/claude-desktop-buddy)（MIT）的 StickS3 社区移植版 [openalchemy/claude-desktop-buddy-s3](https://github.com/openalchemy/claude-desktop-buddy-s3)（提交 `1304483`）。仓库里带梦幻、皮卡丘、伊布、耿鬼四个角色包，都是同人作品，见文末[声明](#许可和声明)。

<p align="center"><img src="docs/demo.gif" width="270" alt="设备屏幕演示：Claude 要批准、按键批准后冒爱心、Codex 要批准、Codex / Antigravity / WorkBuddy 依次完成、超能爆发小剧场"></p>

<p align="center"><sub>屏幕模拟画面（按固件画法重画，没有声音）：Claude 要批准 → 批准后冒爱心 → Codex 要批准 → 三家依次完成 → 小剧场</sub></p>

*English: a desk pet that chimes when your AI coding agents finish a turn or need your approval, with a different tone for Claude, Codex, Antigravity and WorkBuddy. It runs on the M5Stack StickS3, and Claude Desktop approval prompts can be answered on the device. Based on the community StickS3 port of Anthropic's MIT-licensed claude-desktop-buddy. Ships four fan-made character packs (Mew by default, plus Pikachu, Eevee and Gengar built from PokeAPI/sprites); they are not covered by the MIT license. Quick start below: download the release, flash with `scripts/flash.py`, pair it (in Claude Desktop, or without Claude in Windows Bluetooth settings by typing the 6-digit code the stick shows), run `windows\install.ps1`.*

## 能做什么

| 谁 | 什么时候 | 声音 | 屏幕 |
|---|---|---|---|
| Claude | 要你批准 | 一声 1200 Hz | 批准界面，按正面键批准、按侧键拒绝 |
| Claude | 会话跑完 | 两声上扬 | — |
| Codex | 要你批准 | 两声低音 | “Codex needs you”，下面是工具和命令 |
| Codex | 一轮结束 | 两声上扬（比 Claude 低） | “Codex is done”，下面是项目文件夹名，冒爱心 |
| Antigravity | 一轮结束 | 三声上扬 | “Antigravity is done” |
| WorkBuddy | 一轮结束 | 四声上扬 | “WorkBuddy is done” |

平时它自己玩：待机时轮流放十几个动画，摇一下会晕，屏幕朝下扣着会打盹，长按侧键放小剧场，插着电变成带作息的时钟。用 Claude 越多，等级越高。

## 需要什么

- M5Stack StickS3 和一根能传数据的 USB-C 线。
- 一台带蓝牙的 Windows 10/11 电脑。设备本身和 Claude 桌面版在 macOS 上也能用，但 Codex、Antigravity、WorkBuddy 的提醒小程序目前只支持 Windows。
- 刷机用的 Python 3.10 或更新版本。
- 想用 Claude 那部分，要装 Claude 桌面版。只用 Codex、Antigravity、WorkBuddy 的话不用装，见第 3 步的“不装 Claude”。

## 快速开始

### 1. 下载固件

到 [Releases](../../releases) 下载最新版的全部文件，放进一个文件夹：`firmware.bin`、`littlefs.bin`（梦幻角色包）、`littlefs-pikachu.bin` / `littlefs-eevee.bin` / `littlefs-gengar.bin`（另外三个角色包）、`bootloader.bin`、`partitions.bin`、`boot_app0.bin`、`flash.py`（`SHA256SUMS.txt` 是校验值）。这些文件由 GitHub 在线编译（见 `.github/workflows/build.yml`）。还没有发布版时，可以登录 GitHub，在 Actions 页最近一次成功的 build 里下载 `agent-done-buddy-firmware`，下载的是 zip，先解压。

### 2. 刷进设备

```powershell
pip install "esptool>=5"
python flash.py 下载的文件夹 --first-time
```

运行后按提示进下载模式：用数据线连电脑，长按侧面电源键 2 到 5 秒，看到机身里的绿灯快速闪烁就松手，屏幕会黑。脚本认出设备后自动写入、整段回读核对，最后让设备重启。

- `--first-time` 会连引导程序和分区表一起写，第一次刷（比如设备还是出厂固件）时用。以后更新只要 `python flash.py 文件夹`（固件 + 角色包），或 `--pack-only`、`--firmware-only`。
- 默认刷梦幻。想要别的角色加 `--pack pikachu`（或 `eevee`、`gengar`），见下面的[换角色](#换角色)。
- 设置、统计和蓝牙配对存在另一块区域，刷机不会动它们。
- 每次刷机都要先进下载模式：这个固件占用了一根 USB 数据线，设备正常运行时电脑没法通过 USB 刷它。

### 3. 和电脑配对

设备只收加密的蓝牙消息，所以要先和电脑配对一次：配对时设备会亮屏、响一声，屏幕上出现 6 位数字，在电脑上输入它。配对信息存在设备里，以后重刷固件不用再配。菜单里的恢复出厂会清掉配对（也会清掉角色包，要用 `--pack-only` 重刷），之后先在 Windows 蓝牙设置里删掉旧的 `Claude-XXXX`，再重新配对。配对前确认设备没被别的电脑连着。下面两种方式任选一种。

**用 Claude 桌面版**：在 Claude 桌面版里打开 帮助 → 故障排查 → 启用开发者模式，然后 开发者 → Open Hardware Buddy，连接名叫 `Claude-XXXX` 的设备，按提示输入设备上的数字。连上后设备会显示会话数、批准请求和消息。

**不装 Claude（只用 Codex / Antigravity / WorkBuddy）**：打开 Windows 设置 → 蓝牙和其他设备 → 添加设备 → 蓝牙，等列表里出现 `Claude-XXXX`（固件沿用原版的蓝牙名，和 Claude 账号无关），点它，在弹出的框里输入设备屏幕上的 6 位数字，再点连接。显示“已配对”就好；之后变成“未连接”也正常，BuddyPing 发提醒时会自己连上。

> **这条路线还没在真机上实测。** 它是按代码推出来的：固件对任何发起配对的电脑都会显示配对码，BuddyPing 只要求设备和 Windows 配对过，不在乎是谁配的。目前测过的设备都是经 Claude 桌面版配对的。如果添加设备时没让你输入数字，或者配对失败，欢迎提 issue。

不装 Claude 时少了三样：在设备上批准（只有 Claude 有）、时钟画面（时间由 Claude 桌面版同步）、等级增长（按 Claude 的 token 算）。待机动画、摇晃、扣着打盹、小剧场和各家的提醒都照常。

### 4. 装 Codex / Antigravity / WorkBuddy 的提醒（Windows）

下载或克隆这个仓库，在仓库根目录运行：

```powershell
powershell -ExecutionPolicy Bypass -File windows\install.ps1
```

它会编译 `BuddyPing.exe`（用 Windows 自带的 C# 编译器，不用装 SDK），自动找到你的设备并记住地址，告诉你设备有没有配对，再把装了的那几个 agent 的钩子写好。只想配其中几个：`-Agents codex,antigravity`。三个配置文件改前都会备份成 `*.bak-日期时间`，其他设置和钩子不动。请照上面这条用 Windows 自带的 `powershell` 运行（在 PowerShell 7 里运行时，编译这一步会自动转交给它）。

- **Codex**：还要在 Codex 里打开 设置 → Hooks，把这两个钩子设为信任，否则不会运行。
- 卸载：`windows\uninstall.ps1`，加 `-RemoveFiles` 连程序和日志一起删。

试发一条（设备会响两声）：

```powershell
& "$env:LOCALAPPDATA\claudebuddy\BuddyPing.exe" done Codex --text test --wait
```

## 按键

| 操作 | 效果 |
|---|---|
| 正面键 | 下一屏；有批准请求时 = 批准 |
| 侧键 | 翻看消息；有批准请求时 = 拒绝 |
| 长按正面键 | 菜单（设置、关机 turn off、帮助、demo……），菜单里短按正面键移动、按侧键确认 |
| 长按侧键（主画面） | 放一个小剧场 |
| 短按电源键 | 关屏 / 亮屏 |
| 长按电源键 2–5 秒 | 进下载模式（不是关机，关机走菜单） |
| 摇一摇 | 晕 2 秒 |
| 屏幕朝下扣着 | 打盹 |

批准请求出现后 5 秒内批准，会冒一下爱心。

## 换角色

<p align="center"><img src="tools/sprite-pack/preview.png" width="540" alt="皮卡丘、伊布、耿鬼在屏幕上的样子"></p>

| 角色 | 文件夹 | 刷机用的文件 |
|---|---|---|
| 梦幻（默认） | `firmware/characters/mew/` | `littlefs.bin` |
| 皮卡丘 | `firmware/characters/pikachu/` | `littlefs-pikachu.bin` |
| 伊布 | `firmware/characters/eevee/` | `littlefs-eevee.bin` |
| 耿鬼 | `firmware/characters/gengar/` | `littlefs-gengar.bin` |

设备上一次只放一个角色。换成皮卡丘（只刷角色包，固件、设置和配对不动）：

```powershell
python flash.py 下载的文件夹 --pack-only --pack pikachu
```

换回梦幻就是不带 `--pack` 的 `--pack-only`。装了 Claude 桌面版的，也可以在 Open Hardware Buddy 窗口里把角色文件夹拖进去传给设备，不用进下载模式。

这三只没有梦幻专用的大脸、仰躺和蜷着睡，长按侧键的小剧场有两个。**它们只在屏幕模拟里看过，还没刷进真机试过。**

## 没响怎么办

每次发送都记在 `%LOCALAPPDATA%\claudebuddy\ping.log`（WorkBuddy 的在 `~\.local\share\claudebuddy\ping.log`），先看这里：

- `Unreachable`：设备关着、在下载模式，或者离电脑太远。
- 带 `not paired with this PC yet`：还没配对，照第 3 步配一次。
- 没有新记录：钩子没运行。Codex 要在 设置 → Hooks 里把钩子设为信任。

其他情况：

- 换了设备，或者有好几台：运行一次 `& "$env:LOCALAPPDATA\claudebuddy\BuddyPing.exe" --find` 重新找。
- Antigravity 和 WorkBuddy 只有“干完了”的提醒，没有“要你批准”；你自己取消的那一轮不响。
- 设备只显示英文，中文说明会被去掉。

## 许可和声明

- 代码：MIT，见 [LICENSE](LICENSE)，保留了 Anthropic 原版的版权声明。
- `firmware/characters/bufo/`：原版自带的第三方表情图，不在 MIT 许可内，见该文件夹的 README。
- `firmware/characters/mew/` 和 `tools/mew-pack/` 里的梦幻图：**同人作品，非官方，不收费，不用于商业**。宝可梦和梦幻的版权归 Nintendo、Creatures、GAME FREAK 所有，这些图不在 MIT 许可内。底图那只小梦幻不是本项目画的；睡觉、大脸、仰躺和三个小剧场的姿势由 Google Gemini 照着底图生成。权利人如有异议，会删除这部分。
- `firmware/characters/pikachu/`、`eevee/`、`gengar/` 和 `tools/sprite-pack/` 里的图：同样是**同人作品，非官方，不收费，不用于商业**，不在 MIT 许可内。原图来自 [PokeAPI/sprites](https://github.com/PokeAPI/sprites) 里黑白代的 25 号、133 号、94 号动态像素图，形象版权归 Nintendo、Creatures、GAME FREAK 所有。权利人如有异议，会删除这部分。
- `sim/glcdfont.json` 是 Adafruit GFX 库的 6×8 字体（BSD 许可）。
- 本项目和 Anthropic、OpenAI、Google、腾讯、Nintendo 都没有关系。
