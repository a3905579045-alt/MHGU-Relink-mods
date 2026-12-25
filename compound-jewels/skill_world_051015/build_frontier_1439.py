"""Rebuild only the jewel plugins against Frontier 202612231439. No third-party input needed."""
import argparse, hashlib, io, shutil, struct, zipfile
from pathlib import Path
from build_newtype import ROOT, CHIFU, DOUBA, BLOOD, PROBES, PROOF, PLUGINS, SERIES, build_guard
from build_frontier import assemble
from build_mod import require, write_package
import build_fz_skills as fz

SOURCE = ROOT.parent/'dist/复合珠正式版三选一-20261223'
OUTPUT = ROOT.parent/'dist/复合珠-边境1439兼容版-20261223'
VARIANTS = {
    '点数制-限制免素材': 'a6fe579a94a224b064293c3254a239b8835b808217eedb5a1544be0e3e095a72',
    '点数制-允许免素材': 'd94a4a1ce622e3d0ef54f3c81ca051e3f9f2cd95e8a875b4ac4365378d44055b',
    '等级制-允许免素材': 'cc14d2b8005a4e4f5b90c0f0c236aa892d1acd4c8876dd4dc1e5a168b47c0d2a',
}
WOLF = PLUGINS+'hungry_wolf.nro'
CALLS = {CHIFU:(0x304,0x2500), BLOOD:(0x970,), WOLF:(0x1514,),
         PLUGINS+'point_breakthrough.nro':(0x12b4,), PROOF:(0x218,)}
ORDER = '加载顺序：mhgu边境-202612231439 的 0-mhgu-sdk → 1-frontier-weapons → 其余原模块 → 边境极怪扩展武器测试版 → 复合珠（三选一）。'
NOTES = ORDER + '''
只开一份 SDK。勿叠装 Series Z 5.0 的旧 SDK、同名武器插件、旧复合珠或其他复合珠版本。用支持合并增量 ARC 的 Relink 分开导入，不要手动合并 romfs。
本包不含武器或怪物素材包。原配方不变，气刃珠的烈迅龙素材仍需 MHXR 怪物包。若继续用旧版 SDK，请使用原来的复合珠正式版。
重启后先检查库存、装备和工房。若有异常，请勿保存，恢复原组合和完整备份。
'''


def package(variant):
    return f'MHGU1.4-复合珠-边境1439-{variant}-20261223.zip'


def original(variant):
    raw = (SOURCE/f'MHGU1.4-复合珠-{variant}-20261223.zip').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == VARIANTS[variant], 'Unexpected base: '+variant)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        return {name:z.read(name) for name in z.namelist()}


def plugins(files, prefix, temp):
    def asm(name, **flags):
        return assemble(ROOT/(name+'.s'), prefix, temp, SERIES=1, F1439=1, **flags)
    for name,digest in SERIES.items():
        nro = bytearray(files[name])
        require(hashlib.sha256(nro).hexdigest()==digest, 'Unexpected input: '+name)
        if name in (CHIFU,DOUBA):
            edits = asm('newtype_chifu' if name==CHIFU else 'newtype_douba')
        else:
            edits = asm('series_wolf') if name==WOLF else {}
            for start,end in ([(0x550,0x6a4)] if name==PROOF else PROBES[name]):
                probe = asm('newtype_weapon', SITE=start)[0]
                require(start+len(probe)<=end, 'Weapon probe too large: '+name)
                edits[start] = probe
        if name in CALLS:
            shim = asm('frontier_1439_select', **({'PROOF':1} if name==PROOF else {}))[0]
            pos,ro = struct.unpack_from('<II',nro,0x24)
            end = pos+len(shim)
            require(end<=ro and not any(nro[pos:end]), 'No text padding: '+name)
            struct.pack_into('<I',nro,0x24,end)
            edits[pos] = shim
            for call in CALLS[name]:
                old, = struct.unpack_from('<I',nro,call)
                require(old==(0xe12fff32 if name==PROOF else 0xe12fff31), 'Unexpected selection call: '+name)
                edits[call] = struct.pack('<I',0xeb000000 | ((pos-call-8)//4))
        for offset,data in edits.items():
            nro[offset:offset+len(data)] = data
        files[name] = bytes(nro)
    bits = b''.join(struct.pack('<8H',*flags,*([0]*(8-len(flags)))) for _,flags,_,_ in (*fz.FRUIT,*fz.SONG))
    require(bits in files[fz.NRO], 'Fruit/song table changed')
    fz.build_plugin(files,bits,True)
    return {key:files[key] for key in (*SERIES,fz.NRO)}


def instructions(raw):
    lines = raw.decode('utf-8-sig').replace('\r','').splitlines()
    for i,line in enumerate(lines):
        if line.startswith('与本次两个怪物包同用时'):
            lines[i] = ORDER
        elif line.startswith('• 极长枪、极锤'):
            lines[i] = '• 保留长枪、大锤的赘击和斗霸计算。本次边境包没有附带旧版极长枪、极锤插件。'
        else:
            lines[i] = (line.replace('Series Z 5.0','边境 202612231439').replace('647caaa6c76c','0b070fde20bb')
                        .replace('・极长枪与极锤','').replace('两版只选一个','三版只选一个')
                        .replace('3386e50b1ef2','7b4cb5e1b1aa').replace('22-mh4u-de-sdk','6-mh4u-monsters')
                        .replace('MHXR 旧 SDK 版（ede5fde）和 ','').replace('只停用旧复合珠子整合包','停用旧复合珠和旧 SDK')
                        .replace('兼容水下插件的猫饭查询和 em107 的斩味处理。','')
                        .replace('伤害显示和弓插件在未装珠子包的对照组也有部分功能未启用，本包不修改它们。','')
                        .replace('抽测商店和任务','抽测加载和进任务').replace('适配 边境','适配边境').replace('保留 边境','保留边境')
                        .replace('含化解和樱花气刃斩','按本地猎人身份分槽，不补队友'))
    lines[1:1] = NOTES.splitlines()
    return ('\r\n'.join(lines)+'\r\n').encode('utf-8-sig')


def build(output,prefix):
    output.mkdir(parents=True,exist_ok=True)
    require(not any(output.iterdir()), 'Use an empty output folder')
    shared = None
    for variant in VARIANTS:
        files = original(variant)
        if shared is None:
            shared = plugins(files,prefix,output)
        files.update(shared)
        build_guard(files,433 if '等级' in variant else 474,'允许' in variant)
        files['README.txt'] = instructions(files['README.txt'])
        write_package(output/package(variant),files)
        folder = output/'配套资料'/variant
        folder.mkdir(parents=True)
        (folder/'安装说明.txt').write_bytes(files['README.txt'])
        for sheet in (SOURCE/'配套资料'/variant).glob('*.csv'):
            shutil.copyfile(sheet,folder/sheet.name)
    intro = (SOURCE/'版本选择与安装.txt').read_text(encoding='utf-8-sig').split('保留 Series Z')[0]
    (output/'版本选择与安装.txt').write_text(intro.replace('复合珠正式版','复合珠边境 1439 兼容版')+NOTES,encoding='utf-8-sig')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=OUTPUT)
    parser.add_argument('--prefix',default='arm-none-eabi-')
    a=parser.parse_args()
    build(a.output,a.prefix)
