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

## 动画逻辑

角色有七个状态，固件按设备当时的情况选一个，每个状态配几个 GIF，按顺序轮流放：

| 状态 | 什么时候 | 梦幻包里放什么 |
|---|---|---|
| 待机 | 连着电脑但没什么事，或者没连电脑 | 飘浮、8 字、钻出来（大脸）、绕圈、横穿、瞬移、远近缩放、溜过、弹墙、仰躺偷笑、翻跟头，一轮约 80 秒 |
| 睡觉 | 屏幕刚亮的头几秒；时钟画面的夜里和周末 | 蜷着睡的呼吸动画 |
| 忙碌 | 同时有 3 个以上会话在跑 | 冲刺、之字形、绕圈 |
| 提醒 | 有会话在等你批准 | 冲向屏幕、跳 |
| 庆祝 | 会话刚完成；升级时 | 翻跟头撒彩纸、跳、转 |
| 眩晕 | 摇晃设备时；时钟画面晚上 10 点后偶尔 | 晃悠冒星星 |
| 爱心 | 5 秒内批准；时钟画面中午和周末偶尔 | 大爱心跳两下 |

时钟画面（插着电、时间已同步、没有会话时）按钟点换状态：夜里 1–7 点睡觉，周末大多睡觉，中午偶尔冒爱心，周五下午 3 点后偶尔庆祝，晚上 10 点后偶尔晕乎。

固件播放规则和这些动画为什么这样做，见 [tools/mew-pack/README.md](tools/mew-pack/README.md)。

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

换回梦幻就是不带 `--pack` 的 `--pack-only`。装了 Claude 桌面版的，也可以在 Open Hardware Buddy 窗口里把角色文件夹拖进去传给设备（原版功能，见 [firmware/README.md](firmware/README.md)），不用进下载模式。

皮卡丘、伊布、耿鬼各用一张原图做成，动作借用梦幻包里只移动、缩放、翻转的那些（飘、绕圈、冲刺、蹦跳、比心、转晕等），没有梦幻专用的大脸、仰躺和蜷着睡；长按侧键的小剧场有两个。**这三个包在屏幕模拟里看过，还没刷进真机试过。** 怎么生成的、原图出处见 [tools/sprite-pack/README.md](tools/sprite-pack/README.md)。

## 和原版相比改了什么

源码在 `firmware/`。

1. **任务完成提示音**：正在运行的会话数变少时响两声上扬的短音。断线、刚连上、demo 模式、会话停下来等批准时不响。受设备 settings → sound 控制。
2. **时钟改用系统时间**：StickS3 没有实时时钟芯片，原版去读它只会得到无效值（时钟显示 `42949`）。现在时间存在芯片的系统时钟里，电脑连上时同步，重启后要等下一次同步。
3. **星期查表加越界保护**：原版横放显示时钟时会用无效的星期值查表，导致崩溃重启。
4. **时钟画面里的角色放大**：从一半改成四分之三大小，缩小时被舍掉的行列并进相邻像素，细线不容易断。
5. **锁定编译平台和库版本**：`espressif32` 锁在 6.x（8.x 编译不过），M5Unified、M5GFX、AnimatedGIF、ArduinoJson 锁在实测可用的版本。
6. **长按侧键放小剧场**：放哪几个由角色包 `manifest.json` 里的 `tricks` 列表决定；没有这个列表的角色包，长按只响一声低音。短按侧键改成松手时才翻页。
7. **外部提醒**：能收 `{"ping":"done"|"ask","from":"Codex","text":"…","notes":[1319,1760]}` 这种消息。收到后按 `notes` 的音高响几声（最多 4 声），亮屏，底部显示 “Codex is done / needs you” 加一行说明（done 6 秒并冒爱心，ask 12 秒）。这条消息不改 Claude 的会话数、批准请求和消息记录。受 settings → sound 控制。

蓝牙协议没有改动，设备照样能和 Claude 桌面版配对。

## 提醒是怎么工作的

各 agent 的钩子在本机运行 `BuddyPing.exe`，它通过蓝牙给设备写一行 JSON（上面第 7 条）。不调用任何模型，不花 token，也不影响等级（等级只按 Claude 的输出 token 算）。Claude 桌面版开着时它和 Claude 共用同一条蓝牙连接；没开、没装也能发，只要设备和 Windows 配对过（第 3 步）、电脑蓝牙开着、设备在附近。

- **找设备**：先看 `--addr` 参数，再看环境变量 `BUDDYPING_ADDR`，再看记住的地址（`%LOCALAPPDATA%\claudebuddy\device.txt`），都没有就找名叫 `Claude-XXXX` 的蓝牙设备并记下来（已配对的优先）。换了设备运行一次 `BuddyPing.exe --find`，它会列出找到的设备和是否已配对。有多台设备时用 `--addr` 或 `BUDDYPING_ADDR` 指定。
- **不拖慢 agent**：蓝牙那部分交给后台的一个副本去做，钩子立刻返回。从触发到响大约半秒。
- **Antigravity** 没有“要你批准”的钩子，只有结束提示；你自己取消的那一轮不响。
- **WorkBuddy** 也只有结束提示。它在沙箱里跑钩子，看不到 `%LOCALAPPDATA%`，还会在钩子结束时关掉子进程，所以安装脚本放了一份到 `~\.local\share\claudebuddy`，钩子加了 `--inline`（当场发完再退出）。
- 设备字体只有英文，中文说明会被去掉。
- 每次发送都记在 `%LOCALAPPDATA%\claudebuddy\ping.log`（WorkBuddy 的在 `~\.local\share\claudebuddy\ping.log`）。没响先看这里，`Unreachable` 一般是设备关着、在下载模式或离得太远；带 `not paired with this PC yet` 的是还没配对，照第 3 步配一次。
- 改声音：默认音高在 `windows\BuddyPing.cs` 的 `DefaultNotes`，改完重新运行 `install.ps1`；也可以在钩子命令后面加 `--notes 880-1320`（200–8000 Hz，用 `-` 分隔）。

## 其他

- **改动画、重新生成梦幻包**：[tools/mew-pack/README.md](tools/mew-pack/README.md)。**用一张像素图做新角色**：[tools/sprite-pack/README.md](tools/sprite-pack/README.md)。角色包格式见 [firmware/README.md](firmware/README.md)。
- **屏幕模拟**（录演示视频用）：[sim/README.md](sim/README.md)。
- **自己编译固件**：装 PlatformIO（`pip install platformio`），在 `firmware/` 里运行 `pio run`；角色包镜像：把 `characters/mew`（或别的角色文件夹，一次只放一个）复制到 `data/characters/` 下，再运行 `pio run -t buildfs`。生成的文件在 `firmware/.pio/build/m5stick-s3/`。

### 发布前的隐私检查

`python scripts/privacy_scan.py` 会查仓库里有没有个人电脑路径、邮箱、蓝牙地址和设备名。你自己的用户名、设备编号这类词，写进一个放在仓库外面的文件，用 `--denylist 那个文件` 一起查；在 GitHub 上可以存成名为 `PRIVACY_DENYLIST` 的仓库 secret，在线编译前会先查一遍。提交时建议用 GitHub 提供的 noreply 邮箱，别把私人邮箱写进提交记录。

## 许可和声明

- 代码：MIT，见 [LICENSE](LICENSE)，保留了 Anthropic 原版的版权声明。
- `firmware/characters/bufo/`：原版自带的第三方表情图，不在 MIT 许可内，见该文件夹的 README。
- `firmware/characters/mew/` 和 `tools/mew-pack/` 里的梦幻图：**同人作品，非官方，不收费，不用于商业**。宝可梦和梦幻的版权归 Nintendo、Creatures、GAME FREAK 所有，这些图不在 MIT 许可内。底图那只小梦幻不是本项目画的；睡觉、大脸、仰躺和三个小剧场的姿势由 Google Gemini 照着底图生成。权利人如有异议，会删除这部分。
- `firmware/characters/pikachu/`、`eevee/`、`gengar/` 和 `tools/sprite-pack/` 里的图：同样是**同人作品，非官方，不收费，不用于商业**，不在 MIT 许可内。原图来自 [PokeAPI/sprites](https://github.com/PokeAPI/sprites) 里黑白代的 25 号、133 号、94 号动态像素图，形象版权归 Nintendo、Creatures、GAME FREAK 所有。权利人如有异议，会删除这部分。
- `sim/glcdfont.json` 是 Adafruit GFX 库的 6×8 字体（BSD 许可）。
- 本项目和 Anthropic、OpenAI、Google、腾讯、Nintendo 都没有关系。
