# MHGU 1.4.0 · 复合珠子

## 点数珠 0.9.4 · WASM

[构建脚本](skill_world_051015/build_wasm_points.py) · [WASM 入口](skill_world_051015/wasm_points/points.c) · [纹章](skill_world_051015/wasm_points/sigils.h) · [装备菜单](skill_world_051015/wasm_points/menus.h) · [存档](skill_world_051015/wasm_points/storage.h) · [安装和玩法](../README.md#中文)

下文从 `compound-jewels/` 目录执行。两版使用同一份 C 源码。脚本校验底包，读取配方、技能和解锁表，生成临时 `tables.h`，再编译为 `runtime_mods/gu-levels/points.wasm`。无需先编译旧 Lua、Rust 或 Forge 版本。源码目录里的 `runtime_mods/` 用于旧版构建，不能直接安装。

### 构建输入

- Windows、Python 3.11+ 和 `lz4`。请勿使用 `python -O`。将支持 `wasm32` 的 Clang 和 `wasm-ld` 放入 `PATH`，也可通过 `--clang` 指定编译器路径。
- [MHGUXX-Relink 的 Runtime Mod SDK](https://github.com/MHRelink/MHGUXX-Relink/tree/43991c75deffc8276c4578e88e7dceeae1fd27ba/sdk/runtime-mod)（`43991c75`）。以下命令假设头文件在 `local/MHGUXX-Relink/sdk/runtime-mod/wasm/rmod_wasm.h`。
- 自备下面两份未经修改的 0.9.2 点数制 ZIP，保留文件名和压缩格式。仓库不包含底包、游戏资源或 SDK。两份底包都放在 `dist/边境纹章-强壁珠全面格挡修复-0.9.2/`：

| 文件 | SHA-256 |
| --- | --- |
| `MHGU-0.9.2-点数制-允许免素材.zip` | `81c6801480ba32f7d9bdf1b0b6ce14e6028711b05471387f3e63a19e4c5e1aef` |
| `MHGU-0.9.2-点数制-限制免素材.zip` | `7b610210c6bcf54bfd67a99000ca3f34dc1559f9bc46c089af9f4cd86613d7ef` |

```powershell
python -B skill_world_051015/build_wasm_points.py local/MHGUXX-Relink dist/0.9.4
Get-FileHash dist/0.9.4/*.zip -Algorithm SHA256
```

使用 Python 3.15.2、`lz4` 4.4.5、MSYS2 UCRT64 Clang 和 `wasm-ld` 23.1.6 重建的结果如下。工具版本不同可能改变哈希。脚本不覆盖已有文件，重建时请改用新目录。

| 输出文件（二选一安装） | SHA-256 |
| --- | --- |
| `MHGU-0.9.4-WASM-点数制-允许免素材.zip` | `d113b1c33c7e7e03e2e9e9fd30d65f3efaaa2b6ef07db88b069352d3dfdd355c` |
| `MHGU-0.9.4-WASM-点数制-限制免素材.zip` | `767d99b5b26246ddd62f3940d3fa35133bcbd899763f46ee693cc7a03525afd8` |

### 验证点数珠 0.9.4

[离线回归](skill_world_051015/verify_wasm_points.py) 会重新编译并比对两版文件，调用 `rmod_check.py` 和 [Node.js 测试](skill_world_051015/verify_wasm_points.cjs)，检查纹章配方、同种限一、旧档回收、保存和回滚。另需自己的 GU 1.4.0 数据、带 `generated/main/main_table.c` 的匹配 Relink 工程、Android 0.5.38 APK、Node.js（含 `zlib.crc32`）、Python `unicorn`，以及下方 Series Z 段落的固定版 `mhgu-mods` 测试工具。静态 APK 检查不代表安卓真机测试。

```powershell
$env:PYTHONPATH = (Resolve-Path local/mhgu-mods/plugins/mhgu-sdk-runtime/tests).Path
python -B skill_world_051015/verify_wasm_points.py local/game local/MHGUXX-Relink local/Android-MHGUXX-Relink.0.5.38.apk dist/0.9.4
```

`live_song_tickets.py` 和 `probe_runtime_*.lua` 只用于隔离的 Windows 测试副本，运行目录须为 `local/fixtures/` 下的新目录。不要用于正式存档或作为模组安装。`jewel_sheet/build.mjs` 用于生成解锁表，需要 `@oai/artifact-tool`、`jszip`、图鉴库及带 `SHA256.txt` 的双版成品目录，不参与模组编译。

## 历史版本

`build_jewel_levels.py`、`build_frontier_1439.py`、`build_song_tickets.py` 和 `build_runtime_levels.py` 分别保留等级制、边境 1439、歌姬票和 Lua 运行时版本。它们依赖各自版本的 `dist/` 输入，不是 0.9.4 的构建入口。边境相关代码保留 [MIT 声明](skill_world_051015/runtime_mods/frontier-sdk/LICENSE)。

- [Series Z 说明模板](skill_world_051015/SeriesZ兼容说明.txt) · [Newtype 说明模板](skill_world_051015/Newtype兼容说明.txt) · [世界／冰原说明](skill_world_051015/世界冰原说明.txt)
- [构建和离线验证源码](skill_world_051015/)：Python 脚本、ARM 汇编、Rust 插件和打包说明模板。`ice_jewels.csv` 是 105 颗珠子的构建映射，孔位与稀有度参考 `MHWorldData/source_data/decorations`。

旧 Series Z 5.0 版（2026-12-23）使用武器之证，每张歌券收 2 金或 4 银，金银不可混用。点数珠 0.9.4 使用歌姬票，不收武器之证。不要混装。

### 构建基础复合珠

下文在本目录 `compound-jewels/` 执行。准备 Windows、Python 3.11+ 和 `lz4`。把自己的 GU 1.4.0 数据放在 `local/game/`（下有 `exefs/main` 和 `romfs/`），把原始复合珠包放在 `local/inputs/复合珠子.zip`。也可直接传入这两个目录。输出请选择不存在的文件名。

```powershell
python skill_world_051015/build_compat.py local/game local/inputs dist/compound.zip
```

脚本校验原始输入的 SHA-256，不同版本不能只靠改名替代。`build_mod.py` 是不含复合扩展的基础点数版。独立携带插件需先在 `skill_world_051015/carry99/` 中运行 `cargo forge build --release`，再使用 `build_compat.py --carry-only` 和原版 `道具 99.zip`。

### Series Z 与 Newtype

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

### 验证和其他版本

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
