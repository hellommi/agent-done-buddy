# 设备屏幕模拟

用手机拍 1.14 寸的小屏很难拍清楚。这个脚本按固件的画法，把屏幕重画成 1080×1920 的竖屏视频（屏幕 135×240 放大 8 倍），带提示音，适合做演示视频。

画面里的东西都照设备来：
- 动画用的是角色包里的 GIF，默认是 `firmware/characters/mew/`，和刷进设备的是同一批文件；`--pack` 可以换成别的角色包。
- 字体是固件用的 6×8 点阵字（`glcdfont.json`，即 Adafruit GFX 的 glcdfont）。
- 位置、颜色（按 RGB565 换算）、提示条、批准界面、时钟、时钟里 4:3 缩小的规则、动画播放规则（一个动画不到 5 秒就重放、换下一个前停 0.8 秒、爱心 2 秒、小剧场放完回原状态），都照 `firmware/src/main.cpp` 和 `character.cpp` 写。
- 提示音的音高和间隔和固件、BuddyPing 一样，用方波合成。

做不到的：Claude 的消息内容（可以用 `msg` 自己填），以及按真实时间轮换的待机动画（这里从你指定的那个开始按规则轮换）。StickS3 上没有可见的提示灯，所以画面里也不画灯。

## 用法

需要 Python 3 和 `numpy`、`Pillow`、`imageio-ffmpeg`：

```powershell
pip install numpy pillow imageio-ffmpeg
python sim/sim_screen.py sim/demo.json demo.mp4
python sim/sim_screen.py sim/demo.json demo_shell.mp4 --shell   # 屏幕套在画出来的设备外壳里
python sim/sim_screen.py sim/demo.json frame.png --still 10     # 只出第 10 秒那一帧
python sim/sim_screen.py sim/readme_demo.json docs/demo.gif --scale 2 --fps 15   # README 里的动图（没有声音）
```

输出文件名以 `.gif` 结尾时出没有声音的动图，连续相同的帧会合并，文件小很多。

`--shell` 把屏幕放进画出来的 StickS3 正面（`shell.py`）：屏幕放大 4 倍，机身按官方尺寸 48 × 24 mm，屏幕下面是蓝色长条键，两侧露出一点侧键和电源键，不画商标。不加 `--shell` 时屏幕铺满整个画面。

其他选项：`--scale 8`（放大倍数）、`--fps 30`、`--pack 角色包文件夹`。

## 时间线格式

一个 JSON 列表，每项一个事件，`t` 是秒：

| `do` | 其他字段 | 效果 |
|---|---|---|
| `state` | `state`（idle、sleep、busy…），可选 `rot`（从这个状态的第几个动画开始，0 起） | 切换基础状态 |
| `ping` | `kind`（ask / done）、`from`（Codex、Antigravity、WorkBuddy…）、`text`，可选 `notes` | 外部提醒：提示条，done 冒爱心，按 agent 的音高响 |
| `claude_ask` | `tool`、`hint` | Claude 要批准：批准界面、一声 1200 Hz、角色进入 attention |
| `approve` | 可选 `clear_after`（秒，默认 0.6） | 按正面键批准，5 秒内批完冒爱心 |
| `claude_done` | — | Claude 跑完的两声 |
| `trick` | `gif`（如 `trick_wave.gif`；角色包里没有这个文件时，按包里 `tricks` 列表轮流放） | 长按右侧键放小剧场 |
| `shake` | — | 摇一下：晕 2 秒 |
| `msg` | `text` 或 `lines`（最多显示后 3 行） | 底部的消息 |
| `clock` | `datetime`（如 `2026-11-30T21:54:10`），或 `on: false` | 充电时钟画面，按这个时间走，作息规则照固件 |
| `end` | — | 视频在这里结束 |

`demo.json` 是现成的例子（51 秒）：Claude 要批准 → Codex 要批准 → Codex、Antigravity、WorkBuddy 依次完成 → 三个小剧场 → 时钟。
