"""Replay the delivered level kit with the original 1439 SDK and synthetic inventories."""
import argparse, csv, io, json, struct, subprocess, tempfile, zipfile
from pathlib import Path
import build_song_tickets as kit
import verify_frontier_1439 as v
from build_mod import game_text
from build_newtype import suspend_proofs
from verify_compat import game_image


def rewards(game,lua,mod=None):
    lines=[]
    for p in (game/'romfs/nativeNX/loc/arc/quest').glob('q[0-9]*.arc'):
        arc=v.archive_members(p.read_bytes())
        for key in arc:
            if key[1]!=0x1bbfd18e or not key[0].startswith(b'loc\\quest\\questData\\'):continue
            d=v.unpack(arc,key)
            qid,=struct.unpack_from('<I',d,12)
            assert qid==int(p.stem[1:]) and struct.unpack_from('<fI',d)==(203.,1)
            lines.append(f'{qid} {d[16]} {d[17]} {d[18]} {d[19]} {d[31]}')
    subprocess.run([lua,'verify_song_rewards.lua']+([mod] if mod else []),cwd=kit.ROOT,input='\n'.join(lines),text=True,check=True)


def verify(a,tmp):
    assert __debug__
    pkg = v.read(a.mod)
    prefix = 'mods/'+kit.MOD+'/'
    files = {k[len(prefix):]:raw for k,raw in pkg.items() if k.startswith(prefix)}
    base = v.read(kit.BASE,'d6e42379b411179d3cf7e465d6dccc44083c0b6dc0a2249f3cd015a6741b6e70')
    text = game_text((a.game/'exefs/main').read_bytes())
    suspend_proofs(base,len(text))
    assert files.keys()==base.keys() and len([k for k in files if k.endswith('.nro')])==12
    arcs = {kit.messages(files,lang,'itemData')[0] for lang in ('chS','chT')}
    assert {k for k in files if base[k]!=files[k]}==arcs|{kit.ITEM,v.fz.MANIFEST,v.fz.NRO,'README.txt'}
    assert game_image(a.game,files[v.PATCH])[0x3874e0:0x388650]==text[0x3874e0:0x388650]
    for name in ('mod.ini','main.lua'):
        path=f'runtime_mods/{kit.LUA}/{name}'
        assert pkg[path]==(kit.ROOT/path).read_bytes()
    assert pkg['安装与使用.txt']==files['README.txt'] and len(pkg)==len(files)+7
    rewards(a.game,a.lua)
    guide = tmp/'技能果实与歌姬.csv'
    guide.write_bytes(pkg['对照清单/'+guide.name])
    _,*entries=csv.reader(io.StringIO(pkg['对照清单/歌姬票兑换表.csv'].decode('utf-8-sig')))
    assert [(int(r[0]),int(r[2]),int(r[3])) for r in entries]==[(i,1 if i>=16201 else 3 if i<3272 else 6,1) for i in (*v.fz.SONGS,*kit.PROOFS)]
    shop = v.rows(v.unpack(v.archive_members(files[v.SMITHY]),v.DECO_CREATE),0x3f800000,v.RECIPE_FORMAT)
    assert len(shop)==433 and v.smithy_lines(files,433) in files[v.GUARD]
    stock = v.read(a.base,v.BASE)
    expected = v.unpack(v.archive_members(v.source(a.inputs/'复合珠子.zip',v.COMPOUND)[v.RESIDENT]),v.ITEM)
    nt,monsters = v.external(a.mods,files)
    with zipfile.ZipFile(a.inputs/(v.MHXR+'.zip')) as z:
        for path in z.namelist():
            if path.startswith('mhxr-monsters/'+v.ITEM_DIR) and path.endswith('.json'):
                name=path.split('/',1)[1]
                assert name not in monsters and name not in files
                monsters[name]=z.read(path)
    ids={r['id'] for raw in monsters.values() for r in json.loads(raw)['items']}
    assert len(ids)==158 and {i for r in shop for i in r[2::2] if i>=3331}<=ids
    sdk={v.SDK:nt[v.SDK].read_bytes()}
    regular={k:raw for k,raw in files.items() if k!=v.RETURNS}
    g=v.check_sdk(a.game,tmp,regular|sdk|monsters,expected,[],None,ids,v.RETIRED,(*range(v.START,10151),kit.TICKET),433,v.fz.IDS)
    g.grid_hooks=g.grid_hooks|{0x2864c4};g.inline_hooks=g.inline_hooks|{0x2864c4}
    v.start(g,nt[v.PLUGINS+'cyan_sharpness.nro'],0x3600000)
    assert g.hooks[0x2864c4]==0x36031cc
    ls=0xf0200000
    v.start(g,nt[v.LS],ls)
    sk=v.rows(files[v.SKILL],0x42080000,'<IB7H');d=v.rows(files[v.DECO],0x41aa6666,'<BBbBb')
    fx=v.rows(files[v.EFFECT],0x42080000,'<I14B')
    assert d[10044-2638][2]==1 and d[10150-2638][2]==1
    v.verify_fz_skills.replay(g,stock,files,guide,tmp,sk,d,fx,ls=ls,spirit_check=v.party_spirit)
    guard=v.upgrade(a.game,stock,files,nt[v.SDK],tmp)
    class Guarded(v.Protected):
        def __init__(self,*args):
            super().__init__(*args);self.attach(guard)
    a.series=a.jewel_levels=True
    v.verify_returns(a,files|sdk,session=Guarded,inherited=v.RETIRED,mhxr=v.MHXR,consumables=v.fz.IDS)
    print('PASS: level kit',a.mod)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('game','mods','base','mod','lua'):parser.add_argument(key,type=Path)
    parser.add_argument('--inputs',type=Path,default=Path('local/inputs'))
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.mod.parent) as folder:
        verify(args,Path(folder))
