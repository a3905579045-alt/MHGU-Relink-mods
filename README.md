# 复合珠子 · MHGU Compound Jewels

**2026-12-22** · MHGU 1.4.0 · Relink · Series Z 5.0 · Forge 2.0.0

[中文](#中文) · [English](#english)

## 中文

[下载源码](https://github.com/a3905579045-alt/MHGU-Relink-mods/archive/refs/heads/main.zip) · [发布页](https://github.com/a3905579045-alt/MHGU-Relink-mods/releases)

工房新增复合珠和《世界》《冰原》的 105 种珠子，连同原版共 474 条配方，分 60 页。玩太刀可以试试第 60 页的气刃珠【2】。每颗 +5，装上两颗就能凑齐 10 点，发动「气刃」，练气槽每次的增长量翻倍。

技能列表分三页，每页 10 项，最多同时发动 30 个技能。把光标移到第 10 行或第 20 行，再向下按一次即可翻页。GU 和冰原的技能点数分开累计；同类 GU 技能或包含该效果的复合技能发动时，优先使用 GU 效果。

本版恢复了 17 种武器的金证和银证。符合条件的任务会在结算时按所用武器发证。杂货店购买列表末尾有 34 种歌券，每张需 5 金或 10 银。不同武器的金银证可以混用，比如 3 金加 4 银正好换一张。技能果实不再出售，改由猫猫探险队每次从 31 种果实中随机带回 1 颗，另有 3% 的概率再带回 1 颗。

**安装前退出游戏，备份整个 `Saves/save_0` 目录。** 箱中的扩展珠数量保存在 SDK 存档里，只备份 `system` 和 `system_backup` 不够。更新时只停用旧复合珠整合包，把构建生成的 ZIP 作为新模组导入，放回原加载位置。保留 Series Z 5.0 自带的 `0-mhgu-sdk`，让它先于复合珠加载，不要换用 Newtype 的 SDK。

「限制免素材」和「允许免素材」只装一个。允许版兼容外部免素材模组，本身不提供免费制作。两版兑换歌券都要扣证。部分配方还需要配套的怪物素材模组。

两版均通过离线数据检查和 ARM／SDK 回放，覆盖工房制作、技能发动、武器证结算、歌券兑换、猫猫探险和存档读写。未做实机或联机测试。首次读档请先核对装备、箱中珠子和工房配方。如有异常，请勿保存，退出游戏后恢复整份备份。

### 从源码构建

上方下载的是源码，不能直接导入 Relink。构建需要 Windows、Python 3.11 或更新版本、`lz4`、Rust nightly、`rust-src`、`cargo forge` 和 Arm GNU 工具链。将 `arm-none-eabi-as.exe` 和 `arm-none-eabi-ld.exe` 加入 `PATH`。

按 [构建说明](compound-jewels/README.md) 准备自己的 GU 1.4.0 游戏数据、MHXR 旧珠卸下修复底包（17:42 版）、Series Z 5.0 随附的 SDK、边境数据和 [固定版本的 SDK 绑定](https://github.com/super-wzk/mhgu-mods/tree/ede5fde308c021e2d3b2810a59f84e47855260ab)。从仓库根目录运行，选择一个版本，输出文件名不要与已有文件重复。

```powershell
Set-Location compound-jewels
# 限制免素材
python skill_world_051015/build_newtype.py local/base.zip local/mhgu-sdk.nro dist/series.zip --series
# 允许免素材：改用下面这条命令
# python skill_world_051015/build_newtype.py local/base.zip local/mhgu-sdk.nro dist/series-free.zip --series --allow-free-craft
```

## English

[Download source](https://github.com/a3905579045-alt/MHGU-Relink-mods/archive/refs/heads/main.zip) · [Release page](https://github.com/a3905579045-alt/MHGU-Relink-mods/releases)

Craft compound jewels and 105 decorations from Monster Hunter: World and Iceborne at the Smithy. There are 474 recipes across 60 pages. If you use a Long Sword, try crafting two 气刃珠【2】 jewels on page 60. Each gives 5 points. At 10 points, the skill doubles the amount of Spirit Gauge you gain with each hit.

You can activate up to 30 skills at once. Each page lists 10 skills. Press Down on row 10 or 20 to turn the page. GU and Iceborne skill points count separately. If a GU skill or a compound skill already grants the same effect, the GU effect takes priority.

This update restores Gold and Silver Proofs for 17 weapon types. Eligible quests award proofs for the weapon you used. Scroll to the bottom of the shop list to exchange them for any of 34 song tickets. Each ticket costs 5 Gold or 10 Silver. You can combine proofs from different weapons. For example, 3 Gold and 4 Silver buy one ticket. Skill Fruits are no longer sold in shops. Each Palico expedition brings back one fruit chosen at random from 31 varieties, with a 3% chance of a second fruit.

**Close the game and back up the entire `Saves/save_0` folder before installing.** The SDK stores your extra jewel counts separately from `system` and `system_backup`. When updating, disable only the old Compound Jewels bundle. Import the ZIP you built as a new mod and put it in the same load order position. Load the `0-mhgu-sdk` bundled with Series Z 5.0 before Compound Jewels. Do not replace it with the Newtype SDK.

Install only one build. The default build enforces material costs. The alternative supports external no-material mods but does not enable free crafting on its own. Both builds consume proofs for song tickets. Some recipes require materials from additional monster mods.

Both builds passed offline data checks and ARM/SDK replays covering crafting, skill activation, quest rewards, ticket exchanges, Palico expeditions and save handling. Neither build has been tested in-game or in multiplayer. Check your equipment, jewel counts and Smithy recipes before saving. If anything looks wrong, quit without saving and restore the full backup.

### Build from source

The source ZIP above cannot be imported directly into Relink. You need Windows, Python 3.11 or later, `lz4`, Rust nightly, `rust-src`, `cargo forge` and the Arm GNU toolchain. Add `arm-none-eabi-as.exe` and `arm-none-eabi-ld.exe` to `PATH`.

Follow the [build guide](compound-jewels/README.md) to prepare your own GU 1.4.0 game files, the MHXR jewel removal fix archive (17:42 build), the SDK bundled with Series Z 5.0, Frontier data and the [pinned SDK bindings](https://github.com/super-wzk/mhgu-mods/tree/ede5fde308c021e2d3b2810a59f84e47855260ab). Start at the repository root, choose one build and use a new output filename.

```powershell
Set-Location compound-jewels
# Enforce material costs
python skill_world_051015/build_newtype.py local/base.zip local/mhgu-sdk.nro dist/series.zip --series
# For compatibility with no-material mods, use this command instead:
# python skill_world_051015/build_newtype.py local/base.zip local/mhgu-sdk.nro dist/series-free.zip --series --allow-free-craft
```

## 许可证 · License

本仓库的原创代码采用[木兰宽松许可证，第 2 版（MulanPSL-2.0）](https://license.coscl.org.cn/MulanPSL2)。中英文全文见 [LICENSE](LICENSE)。游戏资源及第三方作品不在此授权范围内。

Original code in this repository is licensed under the [Mulan Permissive Software License, Version 2](LICENSE). This license does not cover game assets or third-party works.
