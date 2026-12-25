# 复合珠子 · MHGU Compound Jewels

**点数珠 0.9.4 · Point Jewels** · MHGU 1.4.0 · MHGUXX-Relink · WASM

[中文](#中文) · [English](#english)

## 中文

[下载源码](https://github.com/a3905579045-alt/MHGU-Relink-mods/archive/refs/heads/main.zip) · [发布页](https://github.com/a3905579045-alt/MHGU-Relink-mods/releases) · [0.9.4 源码](compound-jewels/skill_world_051015/wasm_points/)

复合珠和冰原珠按点数发动，最多同时发动 30 个装备技能。工房共 474 条珠子配方。原版 242 条沿用原条件，新增 232 条按任务完成记录解锁。免素材不能跳过狩猎条件。符合条件的 G 位任务会发歌姬票，杂货店可用 1 张票换 1 张技能歌券，共 34 种。技能果实由猫猫探险队带回。

在加工店选「纹章制作」，再到道具箱 → 更改·出售装备 →「纹章装备」。同类别、同型号的武器共享 3 个纹章孔，不占装饰品孔。**0.9.4 起每种纹章只能装 1 枚。** 同一配方即使词条不同也算同种，［皇］和［极］可以各装 1 枚。旧档按纹章箱顺序保留第一枚，其余重复纹章退回箱内，数值不变。想换更好的，先回收再装备。

「限制免素材」和「允许免素材」只装一个。允许版本身不提供免素材；检测到外部免素材补丁时，新增珠子和纹章免材料，兑换歌券免票，制作费照收。限制版遇到该补丁会拒绝制作本包的珠子和纹章，兑换歌券仍需歌姬票。

**安装前完全退出游戏，备份整个存档目录、模组和启用列表。** 解压构建好的 ZIP，把 `runtime_mods/gu-levels` 放进 Relink 的 `runtime_mods`，不要放进 `mods`。升级时先把旧的 `gu-levels`、`frontier-sdk` 和 `gu-song-tickets` 移出备份。编辑 `runtime_mods/enabled.txt`，将这三项合并为一行 `gu-levels`，保留其他条目和旧档依赖的普通模组。

本版只加载一个 WASM 模组。重启后在「运行时模组」检查启用状态。若日志没有 `GU skills ready (WASM)`，或装备、库存异常，请勿保存。Windows 离线测试覆盖纹章换装、旧档去重和任务结算。Android 0.5.38 只核对了 APK 接口，未做安卓真机和联机测试。

### 从源码构建

上方下载的是源码，不能直接安装。按 [构建说明](compound-jewels/README.md) 准备两份原版 0.9.2 点数制底包、Relink WASM SDK、Python 和 `lz4`，将 Clang 和 `wasm-ld` 加入 `PATH`。在仓库根目录运行以下命令，一次生成两个 0.9.4 安装包：

```powershell
Set-Location compound-jewels
python -B skill_world_051015/build_wasm_points.py local/MHGUXX-Relink dist/0.9.4
```

## English

[Download source](https://github.com/a3905579045-alt/MHGU-Relink-mods/archive/refs/heads/main.zip) · [Release page](https://github.com/a3905579045-alt/MHGU-Relink-mods/releases) · [0.9.4 source](compound-jewels/skill_world_051015/wasm_points/)

Compound and Iceborne jewels use skill points. Up to 30 equipment skills can be active at once. The Smithy has 474 jewel recipes: 242 keep their original requirements and 232 unlock through quest clears. Free crafting does not bypass those unlocks. Eligible G-Rank quests award Diva Tickets. Trade one at the shop for any of 34 skill songs. Palico expeditions bring back Skill Fruits.

Craft sigils at the Smithy and equip them from the Item Box equipment menu. Weapons of the same type and model share three sigil slots, separate from decoration slots. **As of 0.9.4, you can equip only one sigil per recipe.** Different rolls still count as the same recipe, but ［皇］ and ［极］ can coexist. When loading an older save, the first copy in box order stays equipped. The others return to the box with their rolls intact. Unequip the first one to swap in a better roll.

Install only one build. The compatible build (允许免素材) does not enable free crafting by itself. With an external no-material patch, it waives materials for new jewels and sigils and the ticket cost for songs. Crafting fees still apply. The restricted build (限制免素材) blocks crafting these jewels and sigils while that patch is active and always charges a ticket for each song.

**Close the game and back up your entire save folder, mods and enabled list.** Extract the built ZIP to place `gu-levels` in Relink’s `runtime_mods`, not `mods`. When upgrading, first move the old `gu-levels`, `frontier-sdk` and `gu-song-tickets` folders outside `runtime_mods`. Replace their entries in `runtime_mods/enabled.txt` with a single `gu-levels` line. Keep other entries and any regular mods your save depends on.

This build loads one WASM module. Restart and check Runtime Mods. If the log lacks `GU skills ready (WASM)` or your gear or inventory looks wrong, quit without saving. Windows offline tests covered sigil swaps, duplicate recovery and quest rewards. Android 0.5.38 was checked against the APK interfaces only. Android devices and multiplayer have not been tested.

### Build from source

The source ZIP is not an installable mod. Follow the [build guide](compound-jewels/README.md) to prepare both original 0.9.2 point kits, the Relink WASM SDK, Python and `lz4`. Add Clang and `wasm-ld` to `PATH`. Run this from the repository root to build both 0.9.4 packages:

```powershell
Set-Location compound-jewels
python -B skill_world_051015/build_wasm_points.py local/MHGUXX-Relink dist/0.9.4
```

## 许可证 · License

本仓库的原创代码采用[木兰宽松许可证，第 2 版（MulanPSL-2.0）](https://license.coscl.org.cn/MulanPSL2)。中英文全文见 [LICENSE](LICENSE)。边境相关代码保留[原 MIT 许可声明](compound-jewels/skill_world_051015/runtime_mods/frontier-sdk/LICENSE)。游戏资源和第三方作品不在木兰许可范围内。

Original code in this repository is licensed under the [Mulan Permissive Software License, Version 2](LICENSE). The [MIT notice for Frontier code](compound-jewels/skill_world_051015/runtime_mods/frontier-sdk/LICENSE) is retained. Game assets and third-party works are excluded from the Mulan license.
