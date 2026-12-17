# 用一张像素图生成角色包（皮卡丘、伊布、耿鬼）

`make_sprite_pack.py` 只用一张动态像素图，不画新图，借用梦幻包（`tools/mew-pack/make_mew_states.py`）里“只移动、缩放、翻转”的那些动画，生成一个完整角色包：飘、绕圈、冲刺、蹦跳、比心、转晕等。梦幻专用的大脸、仰躺、蜷着睡这几个重画过的姿势没有。

- 每个包 23 个 GIF 加 `manifest.json`：睡觉 2、待机 9、忙碌 3、提醒 2、庆祝 3、眩晕 2、爱心 2。
- 长按侧键的小剧场借用待机里的两个（探头 `idle_6`、瞬移 `idle_4`）。
- 原图的深色描边会被固件当成黑背景，所以脚本把接近黑色的像素稍微提亮。
- `preview.png` 是三只在屏幕上的样子（爱心状态和平时各一张）。

## 原图出处

`sources/*_bw_anim.gif` 是 [PokeAPI/sprites](https://github.com/PokeAPI/sprites) 里黑白代（Black/White）的动态像素图，原样保存：

| 文件 | PokeAPI/sprites 里的位置 |
|---|---|
| `pikachu_bw_anim.gif` | `sprites/pokemon/versions/generation-v/black-white/animated/25.gif` |
| `eevee_bw_anim.gif` | `sprites/pokemon/versions/generation-v/black-white/animated/133.gif` |
| `gengar_bw_anim.gif` | `sprites/pokemon/versions/generation-v/black-white/animated/94.gif` |

`sources/*_base.gif` 是脚本生成的中间图（去透明、放上黑底、裁边、放大）。

> 宝可梦形象的版权归 Nintendo、Creatures、GAME FREAK 所有。这里的图是同人用途，不在 MIT 许可内，见各角色文件夹里的 `NOTICE.md`。

## 重新生成

在仓库根目录运行（需要 Python 3、Pillow 和 numpy）：

```powershell
python tools/sprite-pack/make_sprite_pack.py tools/sprite-pack/sources/pikachu_bw_anim.gif firmware/characters/pikachu pikachu "#F6D33C" 2
```

```powershell
python tools/sprite-pack/make_sprite_pack.py tools/sprite-pack/sources/eevee_bw_anim.gif firmware/characters/eevee eevee "#C8955A" 2
```

```powershell
python tools/sprite-pack/make_sprite_pack.py tools/sprite-pack/sources/gengar_bw_anim.gif firmware/characters/gengar gengar "#7B5BA6" 1.4
```

参数依次是：原图、输出文件夹、角色名、文字颜色、放大倍数。耿鬼原图本来就大，所以只放大 1.4 倍，三只都在 100 像素左右。脚本会先删掉输出文件夹里原有的 GIF 和 `manifest.json`，再把中间图写到原图旁边。

想做别的角色：找一张黑底或透明底的小动态像素图（几十像素见方），照上面的格式跑一遍，换个名字和颜色。包的总大小要在 1.8 MB 以内。
