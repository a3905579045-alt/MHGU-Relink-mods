"""Verify the three jewel ZIPs with both external romfs trees, using only synthetic save data."""
import argparse, hashlib, json, tempfile, zipfile
from pathlib import Path
from build_frontier_1439 import OUTPUT, VARIANTS, package, original, SERIES, fz
from build_newtype import smithy_lines
from verify_newtype import (SDK, PLUGINS, BASE, GUARD, RETIRED, ITEM_DIR, ITEM, RESIDENT, DECO, SKILL, EFFECT,
    CHIFU, DOUBA, PROOF, PATCH, Game, replay_image, install_fake_heap, install_proof, install_douba,
    SMITHY, DECO_CREATE, RECIPE_FORMAT, START, RETURNS, arm, read, rows, unpack, archive_members, start,
    verify_fz_skills, skills, bloodsuck, Protected, upgrade, verify_returns)
from verify_compat import check_sdk, source, COMPOUND

LS = PLUGINS+'long_sword_extreme.nro'
MHXR = 'mhxr-monsters-MOD (2)'


def weapon_selection(game,files,paths,tmp,sdk):
    from gu_replay import MANAGER
    from verify_equipment_traits import EQUIPMENT_HOOKS, init_tables, make_quest_actor_and_tables
    g=Game(replay_image(game,files[PATCH]));install_fake_heap(g)
    g.inline_hooks=(g.inline_hooks|EQUIPMENT_HOOKS)-{0x152960}
    g.cpu.reg_write(arm.UC_ARM_REG_C13_C0_3,g.thread)
    ca,douba,c=sdk+0x200000,sdk+0x500000,sdk+0x700000
    g.put(0x188ca48,g.alloc(512));g.put(0x1856fe8,g.alloc(0x40000));g.put(MANAGER+40,g.alloc(32))
    weapons=[]
    for k,p in paths.items():
        if '/equipment/weapon/' not in k or not k.endswith('.json'):continue
        raw=p.read_bytes();data=json.loads(raw)
        if data['weapon'] in (16,17):
            g.romfs['app:/'+k[6:]]=raw
            weapons.extend((r['id'],data['weapon']) for r in data['equipments'])
    assert len(weapons)==10
    g.dirs.add('app:/nativeNX/table/equipment')
    for i,name in enumerate((SDK,PLUGINS+'magnet_spike.nro',PLUGINS+'tonfa.nro')):
        start(g,paths[name],sdk if not i else ca+i*0x100000)
    env=make_quest_actor_and_tables(g);init_tables(g,env,run_armor=False)
    for pc in (0xddd48,0x525878,0x276278):g.stub(pc,lambda *_:0)
    # Replay Forge's shared attack chain, with only the GU base attack fixed at 65.
    addr=0xe1fe4
    g.grid_hooks=g.grid_hooks|{addr};g.inline_hooks=g.inline_hooks|{addr}
    start(g,paths[PLUGINS+'canghui.nro'],ca)
    original_attack=g.trampolines[addr]
    for entry in (0x2f2ba0,0x148340,0x29cec4,addr):
        g.put(entry,0xe51ff004);g.put(entry+4,g.hooks[entry])
    install_douba(g,files[DOUBA],douba,(sdk+0x194364,),True)
    chifu=tmp/'post_chifu.nro';chifu.write_bytes(files[CHIFU])
    # Relink resolves this GLOB_DAT locally; gu_replay gives it a low heap import thunk.
    ex=Game.load(g,chifu,c,{'forge_log':lambda *_:0})
    assert ex['forge_onLoad']==c+0x350
    g.put(c+0x4000,ex['forge_onLoad'])
    g.run(ex['forge_onLoad'],g.alloc(72));g.run(ex['forge_onInit'],0,0,0,0)
    assert g.get(g.get(c+0x4100)+4)==ca+0x4cc and g.hooks[addr]==c+0x2300
    g.put(addr+4,g.hooks[addr]);g.run(douba+0xcf8);g.put(addr+4,g.hooks[addr])
    assert g.hooks[addr]==douba+0xb14 and g.get(douba+0x3098)==c+0x2300
    h,gear=env['actor'],env['equip']
    quest,desc,clock=g.alloc(9000),g.alloc(256),g.alloc(256)
    g.put(0x188ad90,quest);g.put(quest+80,2);g.put(quest+164,desc);g.put(desc+8,12010099)
    g.put(quest+204,50);g.put(quest+28,170000);g.put(0x2126764,clock);g.put(clock+56,0x42700000)
    g.put(h+5068,1);g.put(h+5078,100+(150<<16));g.put(gear+1236,10)
    g.put(env['buffs']+0x3dc+4*(342//32),(1<<(342%32))|(1<<(347%32)))
    g.stub(original_attack,lambda *_:g.put(gear+830,65))
    for pc in (0x26fca4,0xe79a0):g.stub(pc,lambda *_:0)
    g.run(c+0x1d38)
    install_proof(g,files[PROOF],sdk+0x600000)
    equip=env['manager']+124;g.put(equip+1236,10)
    assert g.run(0x387998,equip)==10
    scratch=g.alloc(80)
    for ident,kind in weapons:
        box={'next_id':2,'instances':{'1':{'equipment':ident}},'equipped':1}
        g.files['savedata:/mhgu-sdk-0.json']=json.dumps({'version':2,'slot':0,'data':{'equipment_box':box}}).encode()
        g.put(MANAGER+56,1);g.put(MANAGER+60,14);g.put(MANAGER+64,0)
        g.run(g.hooks[0x3e6434],MANAGER,count=20000000)
        g.run(sdk+0x10ef84,scratch)
        assert g.get(scratch+76)&255!=2 and g.half(scratch+4)==ident,ident
        assert g.get(g.get(scratch+44))&255==kind,ident
        assert g.run(0x387998,equip)==kind,ident
        assert g.run(c+0x1b4,h,0x178430)==3,ident
        for drawn,raw in ((0,165),(1,198),(0,165)):
            env['drawn'][0]=drawn
            g.put(gear+830,0);g.run(g.hooks[addr],gear+4,h,0,0,0)
            assert g.half(gear+830)==raw,(ident,drawn,g.half(gear+830))
    print(f'Real SDK {sdk:#x}: all 10 magnet spikes/tonfas, proof hook, Canghui + Chifu + Douba, sharpness cost passed')


def party_spirit(g,ls,p,desc,equip,update,single):
    c = g.cpu
    c.reg_write(arm.UC_ARM_REG_C13_C0_3,g.thread)
    for site in (0x119f574,0x119ed98,0x119ee7c):
        g.put(site,0xe51ff004);g.put(site+4,g.hooks[site])
    g.stub(0x119f574,lambda *_:3)
    # Supply GU's hunter RTTI and collision result, not the party resolver or gauge routine.
    method = g.get(p)+20
    old = g.get(method)
    g.put(method,g.alloc(4));g.stub(g.get(method),lambda *_:0x1886bb8)
    peers,scene = g.get(0x1885b58),g.get(0x188ca48)
    def hit(strike,target=p):
        g.put(owner+36,strike)
        assert g.run(g.hooks[0x119f574],p,p+12320,target,1)==3
    def reset(n=0):
        g.put(cut,n);g.put(flash,0);g.put(p+10112,0);update()
    for slot in (0,1,2,3):
        g.put(peers+28+4*slot,p);g.put(scene+48,slot)
        owner = ls+0x39ea8+44*slot
        cut,flash = owner+20,owner+28
        g.run(ls+0xa568,p,0)
        assert g.get(owner)==p and g.half(owner+8)==256+slot and g.get(owner+16)==1
        c.mem_write(ls+0x390c4+888*slot,bytes(c.mem_read(owner,12)))
        for count in (0,1,2):
            k = 2 if count>=(1 if single else 2) else 1
            assert equip([10150]*count,7)==((592,) if k==2 else ())
            reset(10);hit(57,0);update();assert g.get(cut)==10 and not g.get(p+10112)
            for strike,sp,amount in ((57,28,32),(58,23,26),(78,23,20)):
                reset();hit(strike);update();update(6)
                got = g.get(p+10112),g.get(cut)
                assert got==(sp*k,amount*k),(slot,count,strike,got,g.logs[-3:])
            reset();hit(57);hit(58);update();assert g.get(cut)==58*k
            reset();g.run(ls+0xa568,p,30);update();assert g.get(cut)==24*k
            update(2)
        reset(810);hit(57);update();assert g.get(cut)==850 and g.get(flash)==0x42700000
        peer=ls+0x39ea8+44*((slot+1)%4)+20
        reset();g.put(peer,90);hit(57);update();assert (g.get(cut),g.get(peer))==(64,90)
        for addr,bad in ((owner,p+4),(owner+4,123),(owner+8,slot),(owner+12,1),(owner+16,0),
                         (owner+40,1),(p+5078,0),(0x119ee80,0),(ls+0x40,0)):
            reset();prev=g.get(addr);g.put(addr,bad);g.put(cut,30);update()
            assert g.get(cut)==30 and g.get(addr)==bad,hex(addr)
            g.put(addr,prev);update();assert g.get(cut)==30
        reset();g.put(desc+8,g.get(desc+8)+1);g.put(cut,42);update();assert g.get(cut)==42
        equip([]);g.put(cut,64);update();assert g.get(cut)==64
        update(2);g.put(peers+28+4*slot,0)
    assert sum('FZ: Extreme LS cut x2' in msg for _,msg in g.logs)==1
    g.put(peers+28,p);g.put(scene+48,0);g.put(method,old);g.put(desc+8,1001)
    print('1439 LS: real HPT1 and hit callbacks, all four slots, gain/cap, mismatch, busy, party isolation passed')


def external(mods,files):
    paths={}
    weapons=[]
    for path in mods.glob('*/romfs/**/*'):
        if not path.is_file():continue
        name=path.relative_to(mods).as_posix().split('/',1)[1]
        assert name not in paths,name
        paths[name]=path
        if '/equipment/weapon/' in name and name.endswith('.json'):
            data=json.loads(path.read_bytes())
            weapons.extend((data['weapon'],r['id']) for r in data['equipments'])
    assert len(weapons)==len(set(weapons))==32
    assert paths.keys()&files.keys()=={RESIDENT}
    other=archive_members(paths[RESIDENT].read_bytes())
    assert [k[0] for k in other]==[b'table\\kireajiData'] and not other.keys()&archive_members(files[RESIDENT]).keys()
    for name,digest in ((SDK,'0b070fde20bb8395764909390a5f7cb16f3925bfebaa0eb6a2927eb342c3140b'),
                        (LS,'7b4cb5e1b1aa566ffe9a81080e88579204fd0bea791f70f1eb5690e15052e51a')):
        assert hashlib.sha256(paths[name].read_bytes()).hexdigest()==digest
    items={k:p.read_bytes() for k,p in paths.items() if k.startswith(ITEM_DIR)}
    ids=[r['id'] for data in items.values() for r in json.loads(data)['items']]
    assert len(ids)==len(set(ids))==87
    assert set(ids).isdisjoint(r['id'] for k,v in files.items() if k.startswith(ITEM_DIR) for r in json.loads(v)['items'])
    print('Both packs: 32 weapon keys, 87 external items, unique paths except disjoint resident.arc members')
    return paths,items


def verify(a):
    stock=read(a.base,BASE)
    expected=unpack(archive_members(source(a.inputs/'复合珠子.zip',COMPOUND)[RESIDENT]),ITEM)
    for idx,variant in enumerate(VARIANTS):
        a.mod=a.output/package(variant);a.series=True;a.jewel_levels='等级' in variant
        files=read(a.mod);before=original(variant)
        assert files.keys()==before.keys()
        assert {k for k in files if files[k]!=before[k]}=={*SERIES,GUARD,fz.NRO,'README.txt'}
        assert (b'JewelGuard: free craft compatible' in files[GUARD])==('允许' in variant)
        shop=rows(unpack(archive_members(files[SMITHY]),DECO_CREATE),0x3f800000,RECIPE_FORMAT)
        assert len(shop)==(433 if a.jewel_levels else 474) and smithy_lines(files,len(shop)) in files[GUARD]
        with tempfile.TemporaryDirectory(dir=a.output.parent) as directory:
            tmp=Path(directory)
            if not idx:
                nt,monsters=external(a.mods,files)
                shared={k:files[k] for k in (*SERIES,fz.NRO)}
                for base in (0x3200000,0xf0100000):weapon_selection(a.game,files,nt,tmp,base)
                skills(a.game,files,nt,tmp,series=True,f1439=True)
                bloodsuck(a.game,files,nt[SDK],a.inputs/(MHXR+'.zip'),tmp,heal_only=True)
                with zipfile.ZipFile(a.inputs/(MHXR+'.zip')) as z:
                    for path in z.namelist():
                        if path.startswith('mhxr-monsters/'+ITEM_DIR) and path.endswith('.json'):
                            name=path.split('/',1)[1]
                            assert name not in monsters and name not in files
                            monsters[name]=z.read(path)
                ids={r['id'] for v in monsters.values() for r in json.loads(v)['items']}
                assert len(ids)==158
            assert all(files[k]==v for k,v in shared.items())
            assert {i for r in shop for i in r[2::2] if i>=3331}<=ids
            sdk={SDK:nt[SDK].read_bytes()}
            if idx!=1:
                regular={k:v for k,v in files.items() if k!=RETURNS}
                g=check_sdk(a.game,tmp,regular|sdk|monsters,expected,[],None,ids,RETIRED,range(START,10151),len(shop),fz.IDS)
                g.grid_hooks=g.grid_hooks|{0x2864c4};g.inline_hooks=g.inline_hooks|{0x2864c4}
                start(g,nt[PLUGINS+'cyan_sharpness.nro'],0x3600000)
                assert g.hooks[0x2864c4]==0x36031cc
                ls=0xf0200000 if a.jewel_levels else 0x3480000
                start(g,nt[LS],ls)
                sk=rows(files[SKILL],0x42080000,'<IB7H');d=rows(files[DECO],0x41aa6666,'<BBbBb')
                fx=rows(files[EFFECT],0x42080000,'<I14B')
                guide=a.output/'配套资料'/variant/'技能果实与歌姬.csv'
                verify_fz_skills.replay(g,stock,files,guide,tmp,sk,d,fx,ls=ls,spirit_check=party_spirit)
            if a.inventory:
                guard=upgrade(a.game,stock,files,nt[SDK],tmp)
                class Guarded(Protected):
                    def __init__(self,*args):
                        super().__init__(*args);self.attach(guard)
                verify_returns(a,files|sdk,session=Guarded,inherited=RETIRED,mhxr=MHXR,consumables=fz.IDS)
            print(variant,'passed')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('game','mods','base'):parser.add_argument(arg,type=Path)
    parser.add_argument('--output',type=Path,default=OUTPUT)
    parser.add_argument('--inputs',type=Path,default='local/inputs')
    parser.add_argument('--inventory',action='store_true')
    verify(parser.parse_args())
