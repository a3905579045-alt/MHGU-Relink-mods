"""Offline GU 1.4 fixtures. No game install, game launch, or access to a live save."""
import argparse, json, struct, tempfile, zipfile
from functools import partial
from pathlib import Path
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, arm_const
from build_z30 import (DECO,EFFECT,SKILL,PATCH,PLUGINS,PLUGIN,OLD,FIRST,ITEM_DIR,DECO_CREATE,
                       RECIPE_FORMAT,SMITHY,RESIDENT,TABLES,WEAPONS,messages,unpack,archive_members,table_rows)
from verify_compat import replay
from verify_mod import check_pages


def rows(data,magic,fmt):
    return list(table_rows(data,magic,struct.unpack_from('<I',data,4)[0],fmt))


def charms(g,decorations,skills,last,baseline=False,levels=False,inherited=()):
    c=g.cpu
    c.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE,g._low_access,begin=0,end=0xffff)
    owner=g.calloc(1,4096); mgr=g.calloc(1,4096); record=g.calloc(1,128)
    info=g.calloc(1,128); vt=g.calloc(1,256); stub=g.alloc(8)
    c.mem_write(stub,struct.pack('<II',0xe3a00001,0xe12fff1e))
    g.put(info,vt)
    for field in (28,60,188): g.put(vt+field,stub)
    g.put(0x18583a8,mgr); g.put(0x1896c20,mgr)
    for field,count,size in ((44,len(decorations),12),(28,16001,56),(316,len(skills),24)):
        table=g.calloc(1,112);data=g.calloc(count,size);g.put(mgr+field,table);g.put(table+100,count);g.put(table+108,data)
        if field==44:
            c.mem_write(data,b''.join(struct.pack('<IBBBbb3x',0,s,t,u,p,q)for s,t,p,u,q in decorations))
        elif field==316:
            c.mem_write(data,b''.join(struct.pack('<IIBx7H',0,*r)for r in skills))
        else:
            items=table
            for i in (2654,2667,2668,2669,2765,2766,2977,2991,2992,2995,3081,3170,3196,3197,3331,4847,10076,last,16000):g.put(data+i*56+8,i)
    g.stub(0x1488bc,lambda _,i,*a:record if i==0 else 0)
    g.stub(0x13f03c,lambda *_:info)
    for a in (0x1488e8,0x1444b4,0x13c208,0x54533c,0x56e530,0x56e6a8,0x56e6fc,0x56eed0,0x560d3c,
              0x56ea08,0x55bc4c,0x56fe88,0x56e808,0x560e90,0xb84114,0x560c5c,0x560ef0,0xdadf0):
        if a not in g.traps: g.stub(a,lambda *_:0)
    def set_charm(cap,ids,a=18,b=70):
        c.mem_write(record+4,struct.pack('<3H3H4BB',6,1,0,*ids,a,b,10,10,cap))
        g.put(record+40,record+44)
    if baseline:
        for ids,pc in [((65535,0,0),0x72bef0),((0,65535,0),0x72bf0c),((0,0,65535),0x72bf2c)]:
            set_charm(3,ids)
            try: g.run(0x72bdb4,owner,0,0,0)
            except RuntimeError as e:
                assert 'read at 0x4 ' in str(e) and f'PC={pc:#x}' in str(e),e
            else: raise AssertionError('Baseline fixture should reject null reads')
        set_charm(3,(0,0,0),255,255)
        for j in (0,1):
            try: g.run(0x587af0,owner,record,j,1,2,3)
            except RuntimeError as e:
                assert 'read at 0x4 ' in str(e) and 'PC=0x587b68' in str(e),e
            else: raise AssertionError('Old charm detail should fault on an invalid tree')
        print('Previous Z: reproduced null +4 on three stale-ID sockets and both innate charm fields')
        return
    draws=[]
    for addr,reg in [(0x587b7c,arm_const.UC_ARM_REG_R1),(0x587bb4,arm_const.UC_ARM_REG_R3)]:
        c.hook_add(UC_HOOK_CODE,lambda cpu,_,size,r:draws.append(cpu.reg_read(r)),reg,begin=addr,end=addr)
    table=g.get(mgr+316)
    # Re-enabling duplicate jewels does not expand the 224 native charm trees.
    compressed=not decorations[2995-2638][1] or 2995 in inherited
    def detail(a,b,count):
        if compressed:count=min(count,224)
        set_charm(3,(0,0,0),a,b)
        c.mem_write(record+19,b'\xfb')  # The second skill may have a negative score.
        before=bytes(c.mem_read(record,40))
        for j,tree in enumerate((a,b)):
            draws.clear();g.run(0x587af0,owner,record,j,1+j*3,2+j*3,3+j*3)
            assert draws==([2*tree,10 if not j else 0xfffffffb] if 0<tree<count else []),(j,tree,count,draws)
        assert bytes(c.mem_read(record,40))==before
    g.put(mgr+316,0);detail(18,70,0);g.put(mgr+316,table)
    for count in (224,len(skills)):
        g.put(table+100,count)
        for a in range(256): detail(a,255-a,count)
    print('Charms: all 256 innate IDs in both fields, signed scores, missing, old and current tables passed')
    samples=[(3,(0,0,0),0),(3,(2667,2668,0),3),(3,(2669,0,0),3),(3,(0,0,2668),2),
                         (3,(2995,0,3081),3),(3,(0,3331,0),3),(3,(4847,2991,2667),3),
                         (3,(65535,0,2667),1),(3,(0,65535,0),0),(3,(2667,0,65535),1),
                         (3,(16000,0,0),0),(3,(last+1,0,0),0),(3,(last,0,0),decorations[last-2638][0]),
                         (1,(2669,0,0),3),(2,(2669,2668,0),5),(0,(0,0,0),0),(255,(0,0,0),0),
                         (3,(16000,0,2667),1),(3,(2667,last+1,2668),3),(3,(2667,2991,2995),3)]
    if len(skills)>256:samples.extend([(3,(10076,0,0),0),(3,(0,10076,0),0),(3,(0,0,last),0),
            (1,(2654,0,0),1),(3,(2766,0,0),3),(3,(2765,3197,2654),1),(3,(3196,2654,0),3)])
    if compressed:
        samples.extend([(3,(2977,2992,3170),0),(3,(2991,3081,0),3)])
    for cap,ids,used in samples:
        if compressed:
            used=sum(decorations[i-2638][0] for i in ids if 2638<=i<=last)
        set_charm(cap,ids)
        before=bytes(c.mem_read(record,40))
        g.run(0x72bdb4,owner,0,0,0)
        assert c.mem_read(owner+0x4c9,2)==bytes([min(cap,used,3),min(cap,3)]),(cap,ids,used)
        free=g.run(0xdb66c,record)
        assert free==(max(0,cap-used) if cap<=3 else 0),(cap,ids,used,free)
        g.run(0x550570,owner,record,1,3,4,5)
        g.run(0x580a0c,owner,record)
        for pg in (0,1):
            c.mem_write(owner+0x400,b'Q'*64)
            g.run(0x72c7e0,owner,record,pg)
            assert c.mem_read(owner+0x400,64)==b'Q'*64
            assert c.mem_read(owner+0x37a,1)==bytes([min(cap,3)])
            for j in range(min(cap,3)):
                assert g.get(owner+0x3bc+24*j)==(ids[j] if 2638<=ids[j]<=last and decorations[ids[j]-2638][0] else 0),(ids,j)
        assert bytes(c.mem_read(record,40))==before
        g.run(0xddd48,record)
        g.run(0x580520,owner,record,0)
        assert bytes(c.mem_read(record,40))==before
    set_charm(3,(2667,2991,2995)); g.run(0xddd48,record)
    expected=({18:3,70:3,144:1} if compressed else {18:7,70:7,144:2}) if levels else {18:20,70:10,144:10 if compressed and not inherited else 20}
    if inherited and decorations[2991-2638][2]==1:expected[144]=2
    assert dict(struct.iter_unpack('<Hbx',c.mem_read(record+44,12)))==expected
    g.put(g.get(mgr+316)+100,224)
    set_charm(3,(3331,0,0),243,70);g.run(0xddd48,record);g.run(0x580520,owner,record,0)
    g.put(g.get(mgr+316)+100,1); g.run(0x580a0c,owner,record)
    g.put(g.get(mgr+316)+100,len(skills))
    set_charm(3,(3331,0,0));g.put(items+100,2991)
    g.run(0x580a0c,owner,record);g.run(0x560e5c,0,3331,1)
    for tree in (0,18,206,min(255,len(skills)-1),min(len(skills),255),255):
        set_charm(3,(0,0,0),tree,0)
        g.run(0x72bdb4,owner,0,0,0)
        g.run(0xddd48,record)
        assert g.half(record+44)==(tree if tree<(224 if compressed else len(skills)) and tree!=206 else 0),tree
        g.put(record+44,tree | (10<<16));g.run(0x580520,owner,record,0)
    print('Charms:',len(samples),'lists, icons, slot/skill previews, holes, old/invalid IDs, capacity, absent ITM1 and out-of-range trees passed')


def check_files(files,levels=False):
    for path in (DECO,SKILL,EFFECT):assert unpack(archive_members(files[RESIDENT]),TABLES[path])==files[path]
    recipes=rows(unpack(archive_members(files[SMITHY]),DECO_CREATE),0x3f800000,RECIPE_FORMAT)
    deco=rows(files[DECO],0x41aa6666,'<BBbBb');sk=rows(files[SKILL],0x42080000,'<IB7H');fx=rows(files[EFFECT],0x42080000,'<I14B')
    n,rem=divmod(len(deco)-OLD,3);assert rem==0 and len(recipes)==n+404<=7552
    f={FIRST+i:{t:p for j in range(3)for r in [deco[OLD+j*n+i]]for t,p in zip(r[1::2],r[2::2])if t}for i in range(n)}
    reg={item['id']:item for name,s in files.items()if name.startswith(ITEM_DIR) and name.endswith('.json')for item in json.loads(s)['items']}
    missing=set(range(2991,3171))-set(range(2991,3171,5)) if not n else set()
    assert set(reg)==(set(range(2991,FIRST+n))-missing)|{16000}
    assert len({r[0] for r in recipes})==len(recipes)
    assert {r[0]for r in recipes if 2977<=r[0]<=3170}==set(range(2991,3171,5))
    for lang in ('chS','chT'):
        texts=messages(files,lang,'itemData')[3]
        for i in set(range(2991,FIRST+n))-missing:
            assert texts[i*2:i*2+2]==[reg[i][field][lang]for field in ('name','description')],(i,lang)
        for r in recipes:
            ident=r[0];s,t,p,*_=deco[ident-2638]
            assert 1<=s<=3 and p>0 and not(s==1 and p==4) and texts[2*ident].endswith(f'【{s}】'),ident
            if 144<=t<=179: assert (s,p)==(1+int(t>=162),1 if levels else 10)
        assert len(messages(files,lang,'skillTypeData')[3])==2*len(sk)+1
        assert len(messages(files,lang,'skillData')[3])==2*len(fx)+1
    print('Data:',len(recipes),'recipes, both languages, 18+18 deviants, no 1-slot +4')
    return deco,sk,fx,f


def setup_actor(g, c, base, p):
    # Empty pouch and a neutral actor: no buffs, no food, damage multiplier 1.0.
    peers=base+0x62000;g.put(0x18584b8,base+0x61000)
    g.put(0x1885b58,peers);g.put(peers+28,p);g.put(p+5068,1);g.put(p+5078,100);g.put(p+0x2749,1)
    vt=base+0x63000;g.put(p,vt);stub=vt+0x500
    c.mem_write(stub,struct.pack('<7I',0xe3a00000,0xe12fff1e,0xeeb70a00,0xe12fff1e,0xe3a00000,0xee000a10,0xe12fff1e))
    c.mem_write(vt,struct.pack('<I',stub)*320);g.put(vt+0x200,stub+8);g.put(vt+0x49c,stub+16)
    g.stub(0x500818,lambda *_:0)
    return peers,vt


def combat(g, update, c, run, equip, base, h, p, out, mgr, levels=False):
    peers,vt=setup_actor(g,c,base,p)
    def stats(atk,crit=0,actor=p):
        run(0xe23c8,h,actor,0,0);run(0xe3ff8,h,actor)
        actual=g.half(h+826),g.half(h+828)
        assert actual==(atk,crit),(actual,atk,crit)
    def hit(): run(0x172a90,0,p)
    def evade(): assert run(0xde524,p,95)==0
    def guard():
        g.run(0x2f4b28,p,2,3,4,until=0x2f4b2c)
        assert [c.reg_read(arm_const.UC_ARM_REG_R0+i) for i in range(5)]==[p,2,3,4,p]
    def tick(n=1,fps=30):
        dt,=struct.unpack('<I',struct.pack('<f',60/fps))
        for _ in range(n):run(update,dt)
    low,mid,high=(1,2,3) if levels else (10,15,20)
    def skill(t,score=low,weapon=0,items=()):
        return equip(list(items),weapon,t | (score<<16))
    stats(100);stats(100,actor=0)
    for j,w in enumerate(WEAPONS.values()):
        assert skill(232+j,weapon=w)==(368+j,);stats(130)
        assert not skill(232+j,weapon=0 if w else 1);stats(100)
    for pts,atk,crit in [(low,120,5),(mid,135,10),(high,150,20)]:
        for items in ([],[2667],[2668],[2669]):
            skill(230,pts,items=items);stats(atk)
        skill(231,pts);stats(100,crit);assert run(0x2864c4,p,150)
    assert equip([2828])==(192,)
    assert skill(227,items=[2828])==(359,);stats(150,100)
    assert all(run(0x2864c4,p,e) for e in (84,150,186)) and not run(0x2864c4,p,192)
    skill(227,items=[2701]);assert run(0x2864c4,p,83) and not run(0x2864c4,p,84)
    assert skill(243)==(379,);stats(200);stats(100,actor=0)
    other=base+0x65000;g.put(peers+32,other);stats(100)
    g.put(other+4180,2);stats(200);g.put(p+4180,2);stats(100);g.put(peers+32,0)
    assert skill(224)==(356,)
    for i,v in enumerate((110,110,120,120,120,130,130)):
        (hit if i%2 else guard)();stats(v)
    g.put(p+0x2749,0);stats(100);g.put(p+0x2749,1)
    hit();stats(110);g.put(p+5078,0);stats(100);g.put(p+5078,100)
    hit();stats(110);g.put(peers+28,0);tick();g.put(peers+28,p);stats(100)
    hit();stats(110);equip([]);stats(100);skill(224);stats(100)
    for fps,w,sec in ((30,1,14),(60,4,24),(60,0,19),(30,11,14)):
        assert skill(225,weapon=w)==(357,);stats(100);evade();stats(200)
        tick(sec*fps-1,fps);stats(200);tick(1,fps);stats(100)
    assert skill(226)==(358,);evade();evade();hit();stats(100);hit();stats(130)
    tick(1199,60);stats(130);tick(1,60);stats(100)
    assert skill(228)==(360,)
    for i in range(1,4):
        hit();hit();guard();stats(100+10*i,5*i)
    tick(179);stats(130,15);tick();stats(100)
    assert skill(229)==(361,);guard();stats(124);tick(179,60);stats(124);tick(1,60);stats(100)
    g.put(p+5068,0);guard();g.put(p+5068,1);stats(100)
    # Drive GU's two physical paths at the call sites, with cut/blunt/shot = 20/75/10.
    zone=base+0x69000;c.mem_write(zone,bytes([20,75,10]))
    def physical(expected,bullet):
        for weights,old,ratio in ((100,0.20,expected),(100,0.10,expected/2),(100<<8,0.75,0.75)):
            for reg,val in [(5,p),(6,zone),(10,weights)]:c.reg_write(arm_const.UC_ARM_REG_R0+reg,val)
            c.reg_write(arm_const.UC_ARM_REG_S0,struct.unpack('<I',struct.pack('<f',old))[0])
            g.run(0x1781f8,until=0x178200)
            actual=struct.unpack('<f',struct.pack('<I',c.reg_read(arm_const.UC_ARM_REG_S16)))[0]
            assert abs(actual-ratio)<1e-5 and c.reg_read(arm_const.UC_ARM_REG_R0)==vt,(actual,ratio)
        c.reg_write(arm_const.UC_ARM_REG_R4,zone+128)
        g.run(0x17868c,zone,1,*([0]*12),p,until=0x1786ac)
        assert c.reg_read(arm_const.UC_ARM_REG_S0)==bullet
        assert c.reg_read(arm_const.UC_ARM_REG_R9)==p and c.mem_read(zone,3)==bytes([20,75,10])
    physical(.20,10)
    assert skill(246)==(382,);physical(.54,48)
    assert skill(246,mid)==(383,);physical(.6075,54)
    g.put(p+5078,99);physical(.20,10);g.put(p+5078,100)
    assert not skill(244) and not skill(245)
    # The fixture has no custom weapon inventory. Simulate the WPN9 equipped() result only.
    name=g.alloc(24);c.mem_write(name,b'mhgu::WeaponRegistryV9\0')
    entry=g.run(0x7aef68,g.run(0x7cbdb4,name,0xffffffff)&0x7fffffff)
    if not entry:
        entry=g.calloc(1,40);g.run(0x7aedcc,entry,name,0,0,0,0,0)
        c.mem_write(entry+32,b'WPN9');g.put(entry+36,g.calloc(1,40))
        # The synthetic registry outlives combat(); Status still calls equipped().
        unarmed=g.alloc(4);g.stub(unarmed,lambda *_:0);g.put(g.get(entry+36)+4,unarmed)
    assert c.mem_read(entry+32,4)==b'WPN9'
    fn=g.get(entry+36)+4; saved=g.get(fn); fake=g.alloc(4)
    g.stub(fake,lambda *_:raw);g.put(fn,fake)
    for raw in (0x10010,0x10011,0x10012,0,0xffffffff):
        for t in (244,245):
            ok=raw==0x10010+t-244
            assert skill(t)==((t+136,) if ok else ()),(raw,t)
            stats(130 if ok else 100)
        assert skill(234)==(() if raw in (0x10010,0x10011,0x10012) else (370,))
    raw=0x10010;g.put(p+5060,0);assert not skill(244);g.put(p+5060,h-4)
    g.put(fn,saved)
    print('Combat: 28 effects, physical zones at HP 99/100, 11 GU and 2 WPN9 filters, 30/60 fps, area, death, roster and loadout resets passed')


def forge(game,files,temp):
    g=replay(game,files[PATCH]); hooks={0xdfe98,0xe0900,0x172a90,0xde524,0xde5ac,0xde5c0,0xe23c8,0xe3ff8,0x6f2ea4,0x1786a0}
    g.inline_hooks=g.inline_hooks|hooks;g.grid_hooks=g.grid_hooks|hooks
    with tempfile.TemporaryDirectory(dir=temp) as folder:
        for name,addr in [('deathmatch.nro',0x9400000),(PLUGIN,0x9600000)]:
            p=Path(folder)/name; p.write_bytes(files[PLUGINS+name])
            ex=g.load(p,addr,{'forge_log':lambda *_:0});g.run(ex['forge_onLoad'],g.alloc(72));g.run(ex['forge_onInit'],0,0,0,0,count=100000000)
    assert hooks<=set(g.hooks)
    g.cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE,g._low_access,begin=0,end=0xffff)
    return g,ex['forge_onUpdate']


def verify(args):
    with zipfile.ZipFile(args.mod) as z:files={p:z.read(p) for p in z.namelist()}
    d,sk,fx,f=check_files(files)
    with zipfile.ZipFile(args.previous) as z:
        charms(replay(args.game,z.read(PATCH)),rows(z.read(DECO),0x41aa6666,'<BBbBb'),sk[:224],4847,True)
    charms(replay(args.game,files[PATCH]),d,sk,max(f))
    g,update=forge(args.game,files,args.mod.parent)
    check_pages(g.cpu,sk,d,fx,f,partial(combat,g,update))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mod',type=Path);parser.add_argument('previous',type=Path)
    parser.add_argument('--game',type=Path,default='local/game')
    verify(parser.parse_args())
