"""Rebuild the shipping point WASMs, check host ABI and run guest save/rollback regressions."""
import argparse,configparser,csv,hashlib,io,json,re,struct,subprocess,sys,tempfile,zipfile,zlib
from pathlib import Path
from build_wasm_points import ROOT,SRC,GU,SDK,SHA,VERSION,baseline,build
from verify_runtime_levels import apply,phials,bow,game_text


def verify(a):
    if not __debug__: raise RuntimeError('Run without -O')
    with zipfile.ZipFile(a.apk) as z: host=z.read('lib/arm64-v8a/libmain.so')
    assert all(k in host for k in (b'WAMR',b'wasm_runtime_load',b'rmod_init',b'rm_guest_call_fp\0',b'rm_hit_context\0'))
    text=game_text((a.game/'exefs/main').read_bytes())
    ref=baseline('允许')
    patched=apply(ref,a.game,a.relink,a.apk); phials(patched); bow(patched)
    table=(a.relink/'generated/main/main_table.c').read_text(encoding='ascii')
    entries={int(x,16)-0x200000 for x in re.findall(r'void f_([0-9a-f]+)\(',table)}
    code='\n'.join(p.read_text(encoding='utf8') for p in SRC.glob('*') if p.suffix in ('.c','.h'))
    # Hook literals, named call sites, and variable call alternatives in pay().
    targets={int(x,16) for x in re.findall(r'\{(0x[0-9a-f]+),RM_',code)+re.findall(r'(?:\bcall\(|\binvoke\(base\+|rm_hook_add_addr\(base\+)(0x[0-9a-f]+)',code)}
    targets.update((0x1990dc,0x19b7fc))
    assert targets<=entries,[hex(x) for x in targets-entries]
    rolls=[]
    for row in ref[SDK+'sigil_data.lua'].decode().splitlines()[1:-1]:
        r=int(re.search(r'id=(\d+)',row)[1]); extra=int(re.search(r'low=(\d+)',row)[1]); previous=0
        for skill,chance,lo,hi in re.findall(r'\{(\d+),(\d+),(\d+),(\d+)',row.split('roll={')[1]):
            assert previous<int(chance)<=100 and int(lo)<=int(hi)
            previous=int(chance)
            rolls.extend([[r,int(skill),int(v),extra,0] for v in {int(lo),int(hi)}])
        assert previous==100
    assert len({v[0] for v in rolls})==44
    with tempfile.TemporaryDirectory(dir=a.out) as tmp:
        tmp=Path(tmp); (tmp/'rolls.json').write_text(json.dumps(rolls),encoding='ascii')
        bins=[]
        for mode in SHA:
            kit=a.out/f'MHGU-{VERSION}-WASM-点数制-{mode}免素材.zip'
            with zipfile.ZipFile(kit) as z:
                f={n:z.read(n) for n in z.namelist()}
                assert len(z.namelist())==len(f)==36 and f==build(a.relink,mode,a.clang)
            assert f['runtime_mods/enabled.txt']==b'gu-levels\n'
            old=baseline(mode); assets={n:v for n,v in old.items() if '/romfs/' in n or n.endswith('.csv')}
            assert len(assets)==29 and all(f[n]==v for n,v in assets.items())
            for name in ('levels.bin','LICENSE'): assert f[GU+name]==old[SDK+name]
            assert f[GU+'recipes.bin']==old[GU+'recipes.bin'] and len(f[GU+'recipes.bin'])==232*24
            assert set(f)-assets.keys()=={GU+x for x in ('mod.ini','points.wasm','levels.bin','LICENSE','recipes.bin')}|{'runtime_mods/enabled.txt','安装与使用.txt'}
            assert not any(n.lower().endswith(('.lua','.dll','.so','.nro','.ips','.pchtxt','.aot')) or '/plugins/' in n for n in f)
            assert all(not Path(n).is_absolute() and '..' not in Path(n).parts and '\\' not in n and ':' not in n for n in f)
            cfg=configparser.ConfigParser();cfg.read_string(f[GU+'mod.ini'].decode())
            assert [cfg['mod'][x] for x in ('id','kind','wasm','version','game','api')]==['gu-levels','wasm','points.wasm',VERSION,'1.4.0','1']
            assert set(cfg['conflicts'])=={'frontier-sdk','gu-song-tickets'} and 'dependencies' not in cfg
            assert mode+'免素材' in cfg['mod']['name'] and mode+'免素材' in f['安装与使用.txt'].decode('utf-8-sig')
            assert '每种只可装备 1 枚' in f['安装与使用.txt'].decode('utf-8-sig') and '重复装备只发' not in f['安装与使用.txt'].decode('utf-8-sig')
            raw=f[GU+'levels.bin'];assert struct.unpack_from('<4sH',raw)==(b'FRM2',543) and zlib.crc32(raw[:-4])==int.from_bytes(raw[-4:],'little')
            assert len(json.loads(f[GU+'romfs/nativeNX/table/item/gu_levels_rm.json'])['items'])==514
            def rows(name): return list(csv.reader(io.StringIO(f['对照清单/'+name+'.csv'].decode('utf-8-sig'))))[1:]
            assert len(rows('工房与珠子'))==474 and len(rows('纹章配方'))==44 and len(rows('歌姬票兑换表'))==34
            assert len({r[0] for r in rows('珠子解锁任务') if r[4] in ('普通','超特')})==167
            mod=tmp/'gu-levels'
            for name,data in f.items():
                if name.startswith(GU):
                    path=mod/name[len(GU):];path.parent.mkdir(exist_ok=True,parents=True);path.write_bytes(data)
            subprocess.run([sys.executable,'-B',a.relink/'sdk/runtime-mod/rmod_check.py',mod],check=True)
            bins.append(f[GU+'points.wasm']); assert len(bins[-1])<=8388608 and bins[-1].startswith(b'\0asm\1\0\0\0')
            names=json.loads(subprocess.check_output(['node',ROOT/'verify_wasm_points.cjs',mod],input=text))
            missing=[n for n in names if n.encode()+b'\0' not in host];assert not missing,missing
            assert {'rm_hit_context','rm_guest_call_fp','rm_save_tx_commit','rm_patch_add','rm_hook_add_addr'}<=set(names)
            print('PASS',mode,len(names),'WASM imports,',len(targets),'static GU addresses,',len(rolls),'sigil bounds, save and rollback;',hashlib.sha256(kit.read_bytes()).hexdigest())
        assert bins[0]!=bins[1]


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('game','relink','apk','out'): p.add_argument(name,type=Path)
    p.add_argument('--clang',type=Path,default=Path('clang'))
    verify(p.parse_args())
