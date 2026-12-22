# MHGU 1.4.0 · 复合珠子

这里是 **Relink 模组源码**，不是可直接导入的安装包。当前主线是 Series Z 5.0 的「武器之证与猫探险」，保留边境五技与气刃。另有 Newtype、世界／冰原点数、三页技能和独立装饰槽等版本的构建与验证入口。不同版本不要混装。实际使用前请完整备份存档。

- [Series Z 说明模板](skill_world_051015/SeriesZ兼容说明.txt) · [Newtype 说明模板](skill_world_051015/Newtype兼容说明.txt) · [世界／冰原说明](skill_world_051015/世界冰原说明.txt)
- [构建和离线验证源码](skill_world_051015/)：Python 脚本、ARM 汇编、Rust 插件和打包说明模板。`ice_jewels.csv` 是 105 颗珠子的构建映射，孔位与稀有度参考 `MHWorldData/source_data/decorations`。

Series Z 版恢复了 17 种武器的金、银证奖励。杂货店可用 5 金或 10 银兑换 1 张歌券，金银可混用。技能果实改由猫猫探险队带回，不再在商店出售。两种工房版本兑换歌券都要扣证。

## 构建基础复合珠

下文在本目录 `compound-jewels/` 执行。准备 Windows、Python 3.11+ 和 `lz4`。把自己的 GU 1.4.0 数据放在 `local/game/`（下有 `exefs/main` 和 `romfs/`），把原始复合珠包放在 `local/inputs/复合珠子.zip`。也可直接传入这两个目录。输出请选择不存在的文件名。

```powershell
python skill_world_051015/build_compat.py local/game local/inputs dist/compound.zip
```

脚本校验原始输入的 SHA-256，不同版本不能只靠改名替代。`build_mod.py` 是不含复合扩展的基础点数版。独立携带插件需先在 `skill_world_051015/carry99/` 中运行 `cargo forge build --release`，再使用 `build_compat.py --carry-only` 和原版 `道具 99.zip`。

## Series Z 与 Newtype

需要 Rust nightly 和 `rust-src`、`cargo forge`、Arm GNU 工具链（`arm-none-eabi-as.exe`、`arm-none-eabi-ld.exe` 在 PATH，或用 `--prefix` 指定前缀）。请保留各插件自己的 `target/` 位置。SDK 绑定和回放工具使用 [super-wzk/mhgu-mods 的固定版本](https://github.com/super-wzk/mhgu-mods/tree/ede5fde308c021e2d3b2810a59f84e47855260ab)，不是任意同名 SDK：

```powershell
git clone --no-checkout https://github.com/super-wzk/mhgu-mods.git local/mhgu-mods
git -C local/mhgu-mods checkout --detach ede5fde308c021e2d3b2810a59f84e47855260ab
```

| 本地输入 | 用途 |
| --- | --- |
| `local/base.zip` | MHXR 旧珠卸下修复底包（17:42 版，SHA-256 前缀 `a1ff5896c5c8`），**不是**上面的 `compound.zip`。 |
| `local/mhgu-sdk.nro` | Series Z 5.0 随附的 SDK（前缀 `647caaa6c76c`）。Newtype 改用 `mhgu边境Newtype-202612181121.7z`，不加 `--series`。 |
| `local/fz/`、`local/mhfdat-current-v059.bin.decoded` | `--fz` 指向含 `mhfo-hd.dll` 及 `MHFZ*/MHFZ*/zh/` 中文表的目录，`--dat` 指向对应的 0x59 数据表。 |

```powershell
python skill_world_051015/build_newtype.py local/base.zip local/mhgu-sdk.nro dist/series.zip --series
python skill_world_051015/build_newtype.py local/base.zip local/mhgu-sdk.nro dist/series-free.zip --series --allow-free-craft
```

前者限制免素材，后者兼容免素材，安装时二选一。主脚本先生成工房和技能数据，再编译 `jewel_guard` 和 `fz_skills`。不要将生成的表、NRO、安装包或其他模组作为源码提交。

## 验证和其他版本

离线验证另需 `unicorn` 和上面的 SDK 测试目录。不要用 `python -O`，它会禁用断言。`verify_newtype.py --series` 的第二个参数是**测试用模组目录**，不是构建时使用的 NRO。现有用例要求 `load_order.txt` 中有 31 项，第 24 项是包含本次构建版 IPS 的复合珠目录，并与 `local/inputs/` 下的 `mhxr-monsters-MOD (2).zip` 等素材包匹配。

```powershell
$env:PYTHONPATH = (Resolve-Path local/mhgu-mods/plugins/mhgu-sdk-runtime/tests).Path
python skill_world_051015/verify_newtype.py local/base.zip local/mods dist/series.zip --series
python skill_world_051015/verify_fz_skills.py local/base.zip local/mhgu-sdk.nro dist/series.zip
```

- `build_frontier.py`、`build_z30.py`、`build_slots.py` 对应边境扩展、三页和独立槽。`z30` 先自行编译；`build_slots.py` 会生成 `slots/catalog.bin` 再编译插件。独立槽和 `build_ice.py` 需要对应的护石修复底包及同目录的 `三页30技能-工房与珠子-20261220.csv`。
- `build_gu_levels.py`、`build_dual.py` 保留不同的点数与等级规则。各分支对历史输入有独立的版本校验，具体参数看各入口的 `--help`。离线回放不等同于实机验证。
- [旧版技能表排版脚本](tools/reference.mjs) 是独立工具，不参与打包。需另备 Node.js、`@oai/artifact-tool`、`TEMP` 目录下的 `data.json`（`skills`、`jewels`、`cons` 三组行）和 `OUTDIR` 输出目录。

本目录只跟踪源码、必要配置和说明。游戏文件、存档、SDK 源码、第三方模组、提取数据及构建产物由使用者自行准备，放在 `local/`、`dist/` 等忽略目录。仓库许可不替代游戏和第三方作品的授权。
