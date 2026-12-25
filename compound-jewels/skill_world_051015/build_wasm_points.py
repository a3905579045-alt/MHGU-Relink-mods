"""Repackage the two signed-off point kits; one WASM module, including the Frontier 0.9.2 save ABI."""
import argparse, hashlib, os, re, subprocess, tempfile, zipfile, zlib
from pathlib import Path
from build_mod import write_package

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'wasm_points'
BASE = ROOT.parent / 'dist/边境纹章-强壁珠全面格挡修复-0.9.2'
GU = 'runtime_mods/gu-levels/'
SDK = 'runtime_mods/frontier-sdk/'
VERSION = '0.9.4'
SHA = {'允许': '81c6801480ba32f7d9bdf1b0b6ce14e6028711b05471387f3e63a19e4c5e1aef',
       '限制': '7b610210c6bcf54bfd67a99000ca3f34dc1559f9bc46c089af9f4cd86613d7ef'}


def baseline(mode):
    path = BASE / f'MHGU-0.9.2-点数制-{mode}免素材.zip'
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA[mode]:
        raise ValueError(f'Unexpected point kit: {path}')
    with zipfile.ZipFile(path) as z:
        return {name: z.read(name) for name in z.namelist()}


def tables(files, free):
    # Read only the generated literals, never run the old modules at build time.
    def data(name): return files[(SDK if name=='facility' else GU) + name + '.lua'].decode('ascii')
    crc = zlib.crc32(files[GU+'recipes.bin'])
    assert crc == 0x318c25de and data('rules') == f'return {{orders=474,crc={crc:#x},free={str(free).lower()}}}\n'
    out = [f'enum {{ allow_free={int(free)}, recipe_crc={crc:#x} }};']
    for name, count in [('levels', 322), ('meal_patch', 1), ('facility',15)]:
        rows = data(name).splitlines()[1:-1]
        assert len(rows) == count
        out.append(f'static const Patch {name}[] = {{')
        for row in rows:
            p, expected, raw = re.fullmatch(r'\{(0x[0-9a-f]+),(0x[0-9a-f]{8}),"((?:\\x[0-9a-f]{2}){1,64})"\},', row).groups()
            out.append(f'{{{p},{expected},{len(raw)//4},(const u8*)"{raw}"}},')
        out.append('};')
    flags = re.findall(r'^\[(\d+)\]=\{([0-9,]*)\},$', data('flags'), re.M)
    assert [int(k) for k,_ in flags] == [*range(16101,16132),*range(16201,16235)]
    out.append('static const u16 effects[135][9] = {')
    for item, fx in flags:
        values = [int(n) for n in fx.split(',') if n]
        assert len(values)<=8 and all(0<n<352 for n in values)
        out.append(f'[{int(item)-16100}]={{{fx or 0}}},')
    out.append('};')
    quests, groups = re.fullmatch(r'return \{quests=\{\n((?:\{[0-9,]+\},\n)+)\},orders=\{([0-9,]+)\}\}\n', data('unlocks')).groups()
    lengths = [row.count(',') for row in quests.splitlines()]
    assert lengths[:2]==[167,13] and max(lengths)==167 and len(groups.split(','))==232
    assert set(map(int,groups.split(',')))==set(range(1,len(lengths)+1))
    out.extend(['static const u32 tasks[][168] = {{0},',quests,'};',f'static const u8 gates[] = {{{groups}}};'])
    text=files[SDK+'sigil_data.lua'].decode().splitlines()[1:-1]
    assert len(text)==44
    moves=sorted(set(re.findall(r',"([a-z]+)",', '\n'.join(text))))
    out.append('enum Move { M_none,'+','.join('M_'+move for move in moves)+',M_count };')
    out.append('static const Plan plans[] = {')
    for row in text:
        head,rolls=row[1:-3].split(',roll={')
        fields=re.sub(r'(?:^|,)(\w+)=', lambda m: (',' if m.start() else '')+'.'+m[1]+'=',head)
        rolls=re.sub(r',"([a-z]+)",',r',M_\1,',rolls.replace(',false,',',0,'))
        rolls=re.sub(r'\{(\d+,\d+,\d+,\d+)\}',r'{\1,0,0}',rolls)
        out.append('{'+fields+',.roll={'+rolls+'}},')
    out.append('};')
    return '\n'.join(out)


def build(relink, mode, clang):
    if not __debug__: raise RuntimeError('Run without -O')
    files = baseline(mode)
    sdk = relink/'sdk/runtime-mod/wasm'
    with tempfile.TemporaryDirectory(dir=BASE.parent) as td:
        env = dict(os.environ, TMP=td, TEMP=td, TMPDIR=td)
        (Path(td)/'tables.h').write_text(tables(files,mode=='允许'),encoding='utf-8')
        module = Path(td)/'points.wasm'
        subprocess.run([clang,'--target=wasm32','-std=c11','-O2','-mbulk-memory','-nostdlib','-ffreestanding',
                        '-Wall','-Wextra','-Werror','-Wl,-z,stack-size=262144','-Wl,--no-entry','-Wl,--strip-all','-I',sdk,
                        '-I',td,SRC/'points.c','-o',module],env=env,check=True)
        files[GU+'points.wasm'] = module.read_bytes()
    for path in list(files):
        if path.endswith('.lua') or path==SDK+'mod.ini': del files[path]
    for asset in ('levels.bin','LICENSE'):
        files[GU+asset]=files.pop(SDK+asset)
    files['runtime_mods/enabled.txt']=b'gu-levels\n'
    files[GU+'mod.ini']=f"""[mod]
id = gu-levels
name = 点数珠·边境 SDK｜{mode}免素材
version = {VERSION}
game = 1.4.0
kind = wasm
wasm = points.wasm
api = 1

[conflicts]
frontier-sdk = *
gu-song-tickets = *
""".encode()
    old = files['安装与使用.txt'].decode('utf-8-sig')
    notes = f"""MHGU 1.4.0｜PC / Android｜点数制-{mode}免素材｜WASM {VERSION}

一、安装与检查
1. 点数珠、边境 SDK、纹章、歌姬票与技能果实合为一个 WASM 模组，不依赖 Lua、普通模组或旧插件。不含游戏、宿主、怪物包或免素材补丁。两版只选其一。
2. 需要带 WAMR、P5 命中结算、rm_guest_call_fp 和资源覆盖的 MHGUXX-Relink（按 master 43991c75 构建，Android 需 0.5.38 或具备同等接口的新版）。WASM backend not built 表示宿主没有编入 WASM，不能加载。
3. 完全退出游戏，备份模组目录、配置与整套存档（含 system、system_backup、mhgu-sdk-*.json、frontier-rm-*.bin）。Windows 默认检查 %APPDATA%\\MHGUXX-Relink\\save。先在离线副本核对物品、装备和技能，再保存。使用旧怪物包的存档请保留原包，先看第五节。
4. 将旧 runtime_mods 下的 frontier-sdk、gu-levels、gu-song-tickets 移到目录外备份；不要覆盖混用。首次可直接复制 runtime_mods，已有 enabled.txt 时只复制 gu-levels 目录，保留其它模组，移除以上旧条目，仅加一行 gu-levels。不要放入 mods。目录位置：
"""
    notes += old[old.index('   Windows：'):old.index('5. 完整重启')].replace('0.5.37 / 0.5.38','0.5.38')
    notes += f"""5. 重启，PC 按 F1 或手机点齿轮，在「运行时模组」启用「点数珠·边境 SDK｜{mode}免素材」。本包只占一个入口。只装本包时应看到 1 loaded, 0 failed。
6. 日志应有 gu-levels、kind=wasm backend=wasm、GU skills ready (WASM)。缺少初始化成功日志或提示错误时请退出，不要保存。
"""
    notes += old[old.index('   5.3 混装：'):]
    notes=notes.replace('frontier-sdk/LICENSE','gu-levels/LICENSE').replace('frontier-sdk 提供','gu-levels 内的 WASM 服务提供')
    notes=notes.replace('同武器类别和型号共享，上限 3 枚。',
        '同类别同型号武器共享 3 孔，每种只可装备 1 枚。按入箱配方判定，同一配方即使随机效果或数值不同也不能重复装；[皇] 和 [极] 是两种。不同型号互不限制。'
        '旧档按纹章箱顺序保留第一枚，其余重复项自动回收到箱内，数值和效果不变，正常保存后写入存档。')
    notes=notes.replace('重复装备只发一道波，片手剑强化仍按每枚计算。','片手剑 [极] 同样只可装备一枚。')
    files['安装与使用.txt']=notes.encode('utf-8-sig')
    return files


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('relink',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--clang',type=Path,default=Path('clang'))
    a=p.parse_args()
    for mode in SHA:
        write_package(a.out/f'MHGU-{VERSION}-WASM-点数制-{mode}免素材.zip',build(a.relink,mode,a.clang))
