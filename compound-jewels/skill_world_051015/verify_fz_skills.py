"""Replay both store lists, Custom Meals and temporary Frontier skills with the packaged ARM code."""
import csv, hashlib, json, struct
from pathlib import Path
from build_compat import PLUGINS, unpack
from build_fz_skills import CSV, SERIES_CSV, FRUIT, FRUITS, IDS, MANIFEST, NRO, SHOPS, SONG, SONGS, VILLAGE
from build_mod import archive_members, table_rows
from verify_z30 import check_pages, setup_actor

HOOKS={0x2f80f8,0x2fafc4,0xdf824,0xe0da0,0xe3ff8,0x2a59e0,0x2864d4,0x2f4ee0}
REWARDS={0x1ab030,0x72e294,0x72ef60,0x72f67c,0x72fa18,0x72fb04}


def shops(g,stock,files,mod,series,meal,jewel_levels=False):
    items=json.loads(files[MANIFEST])['items']
    tickets=b'FZ: ticket shop' in files[NRO]
    if tickets:
        currency=items.pop()
        assert currency['id']==16235 and currency['max_carry']==99 and not currency['eatable']
    assert [x['id'] for x in items]==list(IDS)
    guide='技能果实与歌姬.csv' if jewel_levels else mod.stem+'-技能果实与歌姬.csv'
    with (mod if mod.suffix=='.csv' else mod.with_name(guide)).open(encoding='utf-8-sig') as f:
        header,*lines=csv.reader(f)
    assert header==list(SERIES_CSV if series else CSV) and len(lines)==65
    for lang in ['chS','chT']:
        assert len({i['name'][lang] for i in items})==65
    for item,row in zip(items,lines):
        i=item['id']
        assert item['max_carry']==5 and item['show_window']==item['eatable']==(i in FRUITS)
        assert row[:2]==[str(i),item['name']['chS']]
        if tickets and i in SONGS:
            assert '1歌姬票' in row[2] and item['description']['chS'].startswith('歌姬票1张，无票用2金或4银')
        elif series:
            assert item['buy_price']==0 and ('3%' if i in FRUITS else '2金或4银') in row[2]
            assert ('猫猫探险' if i in FRUITS else '2金或4银换1张，不可混用') in item['description']['chS']
        else:assert row[2]==str(item['buy_price'])
        assert row[3]==item['description']['chS'].split('\r\n',1)[1].replace('\r\n','')
    before,after=[archive_members(p[VILLAGE]) for p in (stock,files)]
    assert before.keys()==after.keys() and {k for k in after if after[k]!=before[k]}==(set() if series else set(SHOPS))
    c=g.cpu
    if 0x152960 in g.traps:c.hook_del(g.traps.pop(0x152960))
    g.stub(0x152960,lambda _,key,*a:table if key==58158+branch else 0)
    for fn in (0x13efdac,0x13efd7c):g.stub(fn,lambda p,n,*_:c.mem_write(p,bytes(n)))
    g.stub(0x65e5bc,lambda *_:0) # bottom panel text
    g.stub(0x5614c0,lambda flag,*_:int(flag==0)) # new player
    vt=g.alloc(80); select=g.alloc(4);g.put(vt+76,select)
    g.stub(select,lambda *_:branch)
    g.put(0x1885b58,g.alloc(41000));g.put(0x1897f78,g.alloc(24000));g.put(g.get(0x1897f78)+36,999999)
    offered=[r for r in items if not series or r['id'] in SONGS and (meal or r['id']!=16212)]
    if series:
        pouch=g.get(0x18584b8)
        g.put(pouch+26,3273|(2<<16))
    if tickets:
        offered += [dict(id=i,buy_price=0) for i in range(3255,3289)]
    for branch,key in enumerate(SHOPS):
        shop=list(table_rows(unpack(after,key),0x3f800000,73 if series else 138,'<4I'))
        assert shop[:73]==list(table_rows(unpack(before,key),0x3f800000,73,'<4I'))
        assert shop[73:]==([] if series else [(j,i,0,0) for j,i in enumerate(IDS,73)])
        if tickets:g.put(pouch+30,16235|(6<<16))
        obj=g.alloc(2048);table=g.alloc(128);data=g.alloc(20*len(shop))
        g.put(obj,vt);g.put(table+100,len(shop));g.put(table+108,data)
        c.mem_write(data,b''.join(struct.pack('<5I',0,*r) for r in shop))
        assert g.run(0x72ef60,obj)==1
        size=g.half(obj+80)
        ids=[g.half(obj+174+2*j) for j in range(size)]
        assert [i for i in ids if i in IDS or tickets and 3255<=i<=3288]==[r['id'] for r in offered],ids
        assert 16235 not in ids
        first=size-len(offered)
        for j,item in enumerate(offered,first):
            if j==first or j%8==0:
                c.mem_write(obj+76,struct.pack('<H',j//8));g.run(0x72f67c,obj)
            row=obj+1200+12*(j%8)
            assert (g.half(row+4),g.get(row+8),g.half(row+2))==(item['id'],item['buy_price'],0), (j,c.mem_read(row,12).hex())
        if series:
            assert g.run(0x72fb04,obj,16201,2)==0x20
            if tickets:g.put(pouch+30,0)
            g.put(pouch+26,3273|(1<<16))
            assert g.run(0x72fb04,obj,16201,1)==4
            g.put(pouch+26,3273|(2<<16))
    if series:g.put(pouch+26,0)
    print(f'FZ: both shop tables, {len(offered)} entries on native GU pages, prices and buy gates passed')


def expedition(g):
    mgr,obj,loot=(g.calloc(1,n) for n in (600,368,196))
    g.put(0x185a270,mgr);g.put(obj+360,loot);g.put(obj+364,48)
    g.put(mgr+188,1257);g.put(mgr+192,2);g.run(0x1c8ae0,mgr)
    for i in range(4):g.put(mgr+184+36+24*i,255)
    g.put(loot+192,0xdeadbeef)
    # Enter through the native result builder, including reset, allocation and seeded RNG.
    g.run(0x1ab510,obj)
    return mgr,obj,loot


def monnyan(g,meal):
    from verify_equipment_registry import install_fake_heap
    c=g.cpu
    install_fake_heap(g)
    mgr,obj,loot=expedition(g)
    def rows():return list(struct.iter_unpack('<HH',c.mem_read(loot,192)))
    assert 1<=sum(i in FRUITS and qty==1 for i,qty in rows())<=2,rows()
    before=rows();g.run(0x1ab030,obj);assert rows()==before
    valid=set(FRUITS)-(set() if meal else {16103,16104})
    g.stub(0x1c8b00,lambda *_:next(draws))
    seen=set();doubles=0
    for roll in range(100):
        draws=iter([roll,roll%len(valid),0 if roll==0 else len(valid)-1])
        c.mem_write(loot,struct.pack('<HH',339,2)*42+bytes(24))
        g.run(0x1ab030,obj)
        result=rows()
        assert result[:42]==[(339,2)]*42 and g.get(loot+192)==0xdeadbeef
        fruit=[i for i,n in result[42:] if i and n==1]
        assert len(fruit)==1+(roll<3) and set(fruit)<=valid,(roll,fruit)
        assert fruit[0]==sorted(valid)[roll%len(valid)]
        if roll==0:assert fruit==[16101,16101]
        if roll in (1,2):assert fruit[1]==16131
        doubles+=len(fruit)-1;seen.add(fruit[0])
    assert doubles==3 and seen==valid
    for phase in (0,1):
        g.put(mgr+192,phase);c.mem_write(loot,bytes(192));g.run(0x1ab030,obj)
        assert rows()==[(0,0)]*48
    g.put(mgr+192,2);draws=iter([0]);c.mem_write(loot,struct.pack('<HH',339,2)*48)
    g.run(0x1ab030,obj);assert rows()==[(339,2)]*48
    draws=iter([0xffffffff,0,0xffffffff,0]);g.put(loot+188,0);g.run(0x1ab030,obj)
    assert rows()==[(339,2)]*47+[(16101,1)] and g.get(loot+192)==0xdeadbeef
    c.hook_del(g.traps.pop(0x1c8b00))
    print(f'MonNyan ARM: seeded result, {len(seen)} fruits, all 100 rolls (3 doubles), repeat, incomplete, full and original loot passed')


def meal_records(g,files):
    # Like Douba, this NRO has three PLT imports but no DT_REL for gu_replay.load.
    plugin=files[PLUGINS+'custom_meals.nro']
    assert hashlib.sha256(plugin).hexdigest()=='b66a6072cb56d8b0982bd23aae72f70166bc8a228f48ed4264777a6a889fbbdc'
    hooks={0x736394,0x1a6168,0x1a5df8,0x1a737c}
    before=dict(g.hooks);assert hooks.isdisjoint(before)
    g.inline_hooks=g.inline_hooks|hooks;g.grid_hooks=g.grid_hooks|hooks
    c=g.cpu;base=0x3a00000
    c.mem_map(base,0x10000);c.mem_write(base,plugin)
    g.stub(base+0x5e0,lambda *_:0);g.stub(base+0x5f0,g.hook);g.stub(base+0x600,lambda *_:0)
    g.run(base+0xe0)
    assert g.hooks.keys()-before.keys()==hooks and before.items()<=g.hooks.items()

    raw=unpack(archive_members(files[VILLAGE]),(b'table\\kitchenListMenu',0x0c7468ea))
    rows=table_rows(raw,0x3f800000,99,'<27s8s')
    kitchen,table,data,menu,ids,preview=(g.calloc(1,n) for n in (512,112,99*40,320,4,8))
    c.mem_write(data,b''.join(bytes(4)+a+b'\0'+b for a,b in rows))
    g.put(table+100,99);g.put(table+108,data);g.put(kitchen+484,table)
    g.put(menu+296,ids);g.put(ids,0x020100);g.put(menu+312,3)
    old=g.get(0x1858978),g.get(0x1896c20)
    g.put(0x1858978,kitchen);g.put(kitchen+244,7) # All three dishes are fresh.
    g.stub(0x55bc7c,lambda _,group,slot,*a:group<<16|slot)
    records=[]
    for i,(hp,stamina) in enumerate(((-60,50),(50,-75),(-60,-75))):
        assert g.run(0x736354,menu,i)==(hp&0xffffffff)
        c.mem_write(preview,bytes(8))
        g.run(0x1a737c,kitchen,preview,preview+4,i)
        assert (g.get(preview),g.get(preview+4))==(0x1300e4,0x1300e7)
        owner=g.calloc(1,64);g.put(0x1896c20,owner)
        for ticket in (0,1):
            c.mem_write(kitchen+29,bytes([ticket]))
            assert g.run(0x1a6168,kitchen,i)==(stamina&0xffffffff)
            g.run(0x1a5d5c,kitchen,i,0,0,until=0x1a5e34)
            assert struct.unpack('<4b',c.mem_read(owner+32,4))==(hp,stamina,7,15)
        records.append(owner+28)
    c.hook_del(g.traps.pop(0x55bc7c))
    g.put(0x1858978,old[0]);g.put(0x1896c20,old[1])
    return records


def attach_fz(g,path,hooks,meal=True):
    from gu_replay import Game
    g.grid_hooks=g.grid_hooks|hooks
    g.inline_hooks=g.inline_hooks|hooks
    def chain(ret,addr,detour,saved):
        assert addr in hooks and addr not in g.hooks
        g.hook(ret,addr,detour,saved)
        g.put(addr,0xe51ff004);g.put(addr+4,detour)
        return ret
    ex=Game.load(g,path,0xf06f0000,{'forge_hook_create':chain})
    g.run(ex['forge_onLoad'],g.alloc(72))
    g.run(ex['forge_onInit'],0,0,0,0)
    assert hooks & g.hooks.keys()==(hooks if meal else hooks-{0x2864d4}),g.logs[-4:]
    if hooks!=HOOKS:
        assert all(any(msg in ln for _,ln in g.logs) for msg in ('FZ: MonNyan ready','FZ: proof exchange ready'))
    assert 'FZ: fruit and song ready' in g.logs[-1][1]
    return ex['forge_onUpdate']


def install(g,files,tmp,meal=True):
    from unicorn import UC_HOOK_CODE
    path=tmp/Path(NRO).name
    path.write_bytes(files[NRO])
    hooks=HOOKS|REWARDS if PLUGINS+'proof_weapon.nro' in files or b'FZ: ticket shop' in files[NRO] else HOOKS
    # A pre-existing jump does not mean our own hook succeeded.
    def partial(ret,addr,detour,saved):
        if addr!=skip:
            g.put(addr,0xe51ff004);g.put(addr+4,detour)
        return ret
    def probe(base):
        ex=g.load(path,base,{'forge_hook_create':partial})
        g.run(ex['forge_onLoad'],g.alloc(72))
        g.run(ex['forge_onInit'],0,0,0,0)
        return g.logs[-1][1]
    saved={off:bytes(g.cpu.mem_read(off,12)) for off in hooks}
    skip=0xe3ff8
    bad=[(0xdf824,0xf0559408),(0xe3ff8,0x200000),(0xe3ff8,0xf0559409),(0x2f4ee0,0xf065b4f4)]
    for i,(off,target) in enumerate(bad):
        g.put(off,0xe51ff004);g.put(off+4,target)
        if off==0x2f4ee0:g.put(off+8,0)
        assert 'FZ: incompatible main+' in probe(0xf1200000+i*0x100000),g.logs[-1]
        g.cpu.mem_write(off,saved[off])
    g.put(0xe3ff8,0xe51ff004);g.put(0xe3ffc,0xf0559408)
    assert 'FZ: incomplete hooks' in probe(0x3800000),g.logs[-1]
    for off,raw in saved.items():g.cpu.mem_write(off,raw)
    if hooks!=HOOKS:
        for i,skip in enumerate((0x72e294,0x72f67c)):
            assert 'FZ: fruit and song ready' in probe(0xf1600000+i*0x100000)
            assert 'FZ: proof exchange disabled' in g.logs[-2][1]
            assert g.get(0x72ef60)!=0xe51ff004 and g.get(0x1ab030)==0xe51ff004
            for off,raw in saved.items():g.cpu.mem_write(off,raw)
    # Replay both MHXR and the water plugin from the phone log.
    hits=[]
    for off,handler in [(0xe3ff8,0xf0559408),(0x2f4ee0,0xf065b4f4),(0x2864d4,0xf01aba6c)]:
        g.cpu.mem_map(handler&~4095,4096)
        g.cpu.mem_write(handler,bytes(g.cpu.mem_read(off,8))+struct.pack('<II',0xe51ff004,off+8))
        g.cpu.hook_add(UC_HOOK_CODE,lambda _,pc,*a:hits.append(pc),begin=handler,end=handler)
        g.put(off,0xe51ff004);g.put(off+4,handler)
    if not meal:g.put(0x2864dc,0)
    tick=attach_fz(g,path,hooks,meal)
    if not meal:
        assert any('16103, 16104, 16212 disabled' in ln for _,ln in g.logs[-4:])
        g.cpu.mem_write(0x2864dc,saved[0x2864d4][8:])
    return tick,hits


def spirit(g,ls,p,desc,equip,update,single):
    from unicorn import arm_const as arm
    c=g.cpu
    # Replay the shipped NRO; only the resolved GU collision itself is a fixture.
    for addr in (0x119f574,0x119ed98,0x119ee7c):
        g.put(addr,0xe51ff004);g.put(addr+4,g.hooks[addr])
    g.stub(0x119f574,lambda *_:3)
    bss=ls+0x35000
    cut,flash,owner=bss+12,bss+16,bss+24
    g.put(owner,p)
    def reset(n=0):
        g.put(cut,n);g.put(flash,0);g.put(p+10112,0);update()
    def hit(strike,target=p):
        g.put(bss+32,strike)
        assert g.run(g.hooks[0x119f574],p,p+12320,target,1)==3
    for count in (0,1,2):
        enabled=count>=(1 if single else 2)
        assert equip([10150]*count,7)==((592,) if enabled else ())
        k=2 if enabled else 1
        reset(10);hit(57,0);update();assert g.get(cut)==10 and not g.get(p+10112)
        for strike,sp,amount in ((57,28,32),(58,23,26),(78,23,20)):
            reset();hit(strike);update();update(6)
            assert (g.get(p+10112),g.get(cut))==(sp*k,amount*k),(count,strike,g.get(p+10112),g.get(cut),g.logs[-3:])
        reset();hit(57);hit(58);update();assert g.get(cut)==58*k
        reset();g.run(ls+0x59b8,p,30);update();assert g.get(cut)==24*k
        reset();c.reg_write(arm.UC_ARM_REG_R7,p);c.reg_write(arm.UC_ARM_REG_R9,bss)
        g.run(ls+0x2324,until=ls+0x2f48);update();assert g.get(cut)==120*k
        reset();g.run(ls+0xb88c,until=ls+0xb90c);update();assert g.get(cut)==425*k
        assert g.get(flash)==(0x42700000 if k==2 else 0)
        update(2)
    assert any(f'(206, {1 if single else 10}, 592)' in msg for _,msg in g.logs)
    assert sum('FZ: Extreme LS cut x2' in msg for _,msg in g.logs)==1
    reset(810);hit(57);update();assert g.get(cut)==850 and g.get(flash)==0x42700000
    g.put(flash,0);update();assert not g.get(flash)
    reset();hit(57);update();assert g.get(cut)==64
    equip([10150,0,0,10150,0,0,2778,2778],7);reset();hit(57);update()
    assert (g.get(p+10112),g.get(cut))==(66,76)
    reset();c.reg_write(arm.UC_ARM_REG_R7,p);c.reg_write(arm.UC_ARM_REG_R9,bss)
    g.run(ls+0x2324,until=ls+0x2f48);update();assert g.get(cut)==288
    equip([10150,10150],7);reset();g.put(desc+8,1002);g.put(cut,42);update();assert g.get(cut)==42
    update(0);g.put(cut,64);update();assert g.get(cut)==64
    for addr,bad in ((owner,p+4),(p+5078,0),(0x119ee80,0),(ls+0x40,0)):
        reset();old=g.get(addr);g.put(addr,bad);g.put(cut,30);update()
        assert g.get(cut)==30
        g.put(addr,old);update();assert g.get(cut)==30
    for gear,w in (([],7),([10150,10150],14)):
        equip(gear,w);g.put(cut,60);update();assert g.get(cut)==60
        equip([10150,10150],7);update();assert g.get(cut)==60
        reset()
    update(2);g.put(owner,0);equip([])
    print('Extreme LS ARM: 57/58/78, miss, multiple hits, instant, parry, Sakura, cap, owner, HP, plugin identity and unequip passed')


def replay(g,stock,files,mod,tmp,sk,d,fx,meal=True,ls=None,spirit_check=spirit):
    import unicorn as uc
    from unicorn import arm_const as arm
    table=g.get(g.get(0x18583a8)+28)
    tick,hits=install(g,files,tmp,meal)
    series=len(d)==7513
    jewel_levels=series and d[10044-2638][2]==1
    low_blood=3303 if jewel_levels else 3308
    shops(g,stock,files,mod,series,meal,jewel_levels)
    if series:monnyan(g,meal)
    meals=meal_records(g,files)
    def exercise(c,run,equip,base,h,p,out,mgr,draws,cursor,menu):
        g.put(mgr+28,table);g.put(0x1853f3c,1);g.put(0x1856b18,mgr);g.put(mgr+0x50,base+0x3800)
        peers,vt=setup_actor(g,c,base,p)
        # Reserve the entire local roster, rather than alias the short setup_actor fixture.
        peers=g.alloc(41000);g.put(0x1885b58,peers);g.put(peers+28,p)
        scene=g.get(0x188ca48);pouch=g.get(0x18584b8);quest=g.alloc(9000);desc=g.alloc(256)
        g.put(0x188ad90,quest);g.put(quest+164,desc);g.put(desc+8,1001);g.put(desc+18,50)
        clock=g.alloc(256);g.put(0x2126764,clock);g.put(clock+56,0x42700000)
        g.put(quest+28,50*3600);g.put(quest+80,2);g.put(p+28,0x3f800000)
        g.put(vt+1468,0x2f9238);g.put(vt+864,0x3015e0)
        g.put(h-4+1292,p)
        # The synthetic hunter has no weapon object. Give the GU stat pass a 100 raw baseline.
        c.hook_add(uc.UC_HOOK_CODE,lambda *_:g.put(h+332,100),begin=0xe1bbc,end=0xe1bbc)
        equip([]);g.run(0x26fc24,h-4)
        def update(mode=5):g.put(scene+28,mode);g.run(tick,0x3f800000)
        def stash(*ids):
            c.mem_write(pouch+26,bytes(50*4))
            for n,i in enumerate(ids):g.put(pouch+26+n*4,i|(3<<16))
        def count(i):return g.run(0x19c21c,pouch,i)
        def has(i):return g.run(0x2864c4,p,i)
        a=g.alloc(32)
        def use(i,actor=p):return g.run(0x2f80f8,actor,a,a+2,a+4,a+8,i,a+12,a+16)
        def eat(i):
            # GU action 85 enters 87 at completion, which dispatches the inventory debit.
            g.put(p+9504,i|(99<<16));g.put(p+4,0);g.run(0x2d5f40,p,0)
        def flags():return {i for i in range(1,352) if c.mem_read(out+988+i//8,1)[0] & (1<<(i%8))}
        recipe=g.alloc(64);g.put(recipe+20,10)
        def combine():
            g.run(0x194754,0,recipe,0)
            return struct.unpack('<f',struct.pack('<I',c.reg_read(arm.UC_ARM_REG_S0)))[0]
        def recovery():
            c.reg_write(arm.UC_ARM_REG_S0,0x41200000) # 10 frames
            g.run(0x2a6710,p)
            return g.get(p+11072)
        def motion(group,slot,rate=0x3f800000):
            g.put(p+9478,group);g.put(p+9482,slot);g.put(p+5296,rate)
        update(2);stash();update()
        assert not flags() and not use(16129) and combine()==10 and recovery()==0x41200000
        if ls:
            update(2);spirit_check(g,ls,p,desc,equip,update,d[10150-2638][2]==1)
        if len(d)==7513:
            update(2);equip([3249 if jewel_levels else 3250]);stash(16225);update()
            assert has(168) and not has(169) and not has(334)
            update(2);assert not has(168) and has(169)
            equip([])
        if b'FZ: ticket shop' in files[NRO]:
            update(2);stash(16235);update();assert not flags() and count(16235)==3
            update(2);stash(16235,16234);update();update(6)
            assert flags()=={84} and count(16234)==2 and count(16235)==3
        update(2);stash(16129,16234)
        for addr,val in [(table+100,2991),(table+108,0)]:
            saved=g.get(addr);g.put(addr,val);update()
            assert not use(16129) and count(16234)==3 and not flags()
            update(2);g.put(addr,saved)
        g.put(desc+8,12010099);equip([3296,0,0,10044,10044,0,low_blood]);update();update(6)
        logged=[msg for _,msg in g.logs if msg.startswith('FZ: quest=12010099 gear=')]
        expected=((224,2,31),(211,1,336),(216,1,343)) if jewel_levels else ((224,10,31),(211,10,336),(216,10,343))
        assert len(logged)==1 and all(str(row) in logged[0] for row in expected),logged
        assert count(16234)==2 and flags()=={31,84,336,343} and g.half(h+826)==156
        assert use(16129);eat(16129);update()
        assert count(16129)==2 and count(16234)==2 and g.half(h+826)==171 and has(336)
        update(2);assert flags()=={31,336,343} and g.half(h+826)==106
        if not meal:
            stash(16212,16103,16104,16129);update()
            assert count(16212)==3 and not use(16103) and not use(16104) and use(16129)
            update(2);print('FZ: meal conflict isolated, no unsupported items spent');return
        equip([]);g.run(0x26fc24,h-4);stash();update()
        stash(303,16210);update()
        assert use(303) and g.get(a)==1+(85<<16) and count(16210)==3 and not flags()
        update(3);stash(16210,16209);update();update(6)
        assert not flags() and count(16210)==count(16209)==3 and g.half(h+826)==100
        update(2);stash(16210,16129)
        for field,value in [(quest+80,1),(peers+40028,1),(h+328,15),(p+5068,0),(scene+48,4)]:
            old=g.get(field);g.put(field,value);update()
            assert count(16210)==3 and not flags() and not use(16129)
            g.put(field,old)
        g.put(scene+48,2);g.put(peers+28,0);g.put(peers+36,p);update()
        assert count(16210)==2 and has(344) and not has(343), (count(16210),flags(),g.logs[-4:])
        assert not use(16129,base+0x65000) and not use(16130)
        g.put(p+9488,0x4000);assert use(16129)==1 and g.get(a)==1+(109<<16);g.put(p+9488,0)
        assert use(16129)==1 and g.get(a)==1+(85<<16)
        update();assert count(16129)==3 and g.half(h+826)==100 # selected but interrupted
        eat(16129);assert count(16129)==2 and g.half(h+826)==115 and has(344),(count(16129),g.half(h+826),flags())
        g.put(peers+36,0);update();g.put(peers+28,p);g.put(scene+48,0);update(6)
        assert count(16210)==2 and has(344) and g.half(h+826)==115
        update(2);assert not flags() and g.half(h+826)==100
        def stats():return (g.half(h+826),g.half(h+828),*struct.unpack('<6h',c.mem_read(h+838,12)))
        baseline=stats()
        for record,(hp,stamina) in zip(meals,((40,150),(150,25),(40,25)),strict=True):
            g.put(h-4+1296,record);stash(16212,16104);update();eat(16104)
            assert (g.half(h+820),g.half(h+822))==(hp,6*stamina)
            assert (g.half(h+826),g.half(h+838))==(107,baseline[2]+15), (baseline,stats())
            assert combine()==40 and recovery()==0x41f00000
            g.put(h-4+1296,0);update(2);assert stats()==baseline
        print('Meals: all three signed previews, Attack L + Defense L, voucher, hunt stats with song + fruit passed')
        for i,(_,expected,*_) in zip(SONGS,SONG,strict=True):
            stash(i);update(); update(6);update(8)
            assert count(i)==2 and flags()==set(expected),(i,count(i),flags(),expected)
            if i in (16201,16208):
                collect=(77,78,81,82,83,84,209,210,211,212,213,214)
                use_item=(85,86,87,90,109,110,312)
                for group,slot in [(1,n) for n in (*collect,*use_item,15)]+[(16,77)]:
                    motion(group,slot);update();update()
                    gather=group==1 and slot in collect
                    assert g.get(p+5296)==(0x3fc00000 if gather and i==16201 else 0x3f800000)
                    assert g.run(0x2f4ee0,p)==(i==16208 and (gather or slot in use_item)), (i,group,slot)
                motion(1,77,0);update();assert not g.get(p+5296)
                motion(1,0)
            if i==16209:
                assert g.half(h+826)==200
                other=g.alloc(16000);g.put(peers+32,other);update();assert g.half(h+826)==100
                g.put(other+4180,4);update();assert g.half(h+826)==200
                g.put(peers+32,0)
            if i==16212:
                assert combine()==40
                stash(i,16103);eat(16103);assert combine()==40 and has(239)
            if i==16218:assert g.half(h+828)==100
            if i==16234:assert g.half(h+826)==150
            if i in (16214,16215):
                assert g.run(0xe0da0,peers+128,expected[0])==1
                assert g.run(0x3822bc)==(25 if i==16214 else 31)
            update(3);assert not flags() and baseline==stats(),(i,flags(),stats())
        stash(16210);update()
        for i,(_,expected,*_) in zip(FRUITS,FRUIT,strict=True):
            stash(i,16210)
            assert use(i)==1 and g.get(a)==1+(85<<16) and count(i)==3
            eat(i);update()
            assert flags()=={344,*expected} and count(i)==2 and count(16210)==3,(i,count(i),flags(),expected)
            atk,crit,defense,*res=stats()
            assert atk==100+15*(i==16129) and crit==0, (i,stats())
            assert defense==baseline[2]+{16102:120,16128:90,16130:50}.get(i,0),(i,baseline,stats())
            assert res==[base+(20 if i==16106 else 30*(i==key)) for base,key in zip(baseline[3:],(16111,16112,16116,16117,16113))],(i,stats())
            if i in (16103,16104,16105):
                assert combine()==(40 if i==16103 else 10)
                assert recovery()==(0x41f00000 if i==16104 else 0x41200000)
            if i==16110:assert g.run(0xe0da0,peers+128,258)==1
            if i==16107:
                g.put(p+5096,0x42c80000);g.run(0x2a59e0,p)
                assert g.get(p+5096)==0x42c40000,struct.unpack('<f',c.mem_read(p+5096,4)) # 100 -> 98
            if i==16131:
                for minute,bonus in zip((14,15,20,25,30,35),(0,25,50,100,150,200)):
                    g.put(quest+28,(50-minute)*3600);update();update()
                    assert g.half(h+826)==100+bonus,(minute,stats())
        update(4);assert baseline==stats() and not flags()
        assert not g.run(0xe0da0,peers+128,258)
        for gear,expected in [([low_blood,2861],{228,343}),([3309],{344}),([3303,3308],{344}),([2868,2868],{235})]:
            equip(gear);old=flags();assert old==expected,(gear,old)
            rows=bytes(c.mem_read(out+928,60))
            stash(16210,16105,16103);update();eat(16105)
            assert has(227) and not has(228) and has(344) and not has(343)
            eat(16103);assert not has(227) and bool(has(228))==(228 in old)
            assert combine()==(55 if 235 in old else 40)
            assert c.mem_read(out+928,60)==rows
            update(2);assert flags()==old and c.mem_read(out+928,60)==rows,(gear,old,flags())
        from verify_gu_levels import armor_pages
        def active():return [(e,t,n) for e,t,*_,n in struct.iter_unpack('<HH8b',c.mem_read(out+4,77*12)) if t]
        def stat():
            run(0xe23c8,h,p,0,0);run(0xe3ff8,h,p);return g.half(h+826),g.half(h+828)
        # Use Guts here: the Bloodsuck song overrides the armor test's +1, as checked above.
        equip([]);stash(16231,16104);update();eat(16104)
        def equipment(*args):
            ids=equip(*args)
            if len(ids)==30:
                assert has(192) and recovery()==0x41f00000 and 192 not in ids
            return ids
        armor_pages(g,sk,fx,d,c,run,equipment,h,p,out,mgr,draws,cursor,menu,active,stat,world_points=True)
        update(2);assert not flags() and recovery()==0x41200000
        assert set(hits)=={0xf0559408,0xf065b4f4,0xf01aba6c}
        print('FZ: MHXR + water hook chaining, missing items, 34 songs, 31 fruits, wheel, inventory, solo/multiple tickets, local hunter, gear priority, gathering, recovery, combining, stats, hunger, rewards and reset passed')
    check_pages(g.cpu,sk,d,fx,check_levels=exercise)


if __name__=='__main__':
    import argparse, tempfile
    from verify_compat import check_sdk,COMPOUND,source,ITEM,RESIDENT
    from verify_newtype import read, SDK, RETIRED, RETURNS, rows, SKILL, DECO, EFFECT
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('base', 'sdk', 'mod'):
        p.add_argument(name, type=Path)
    p.add_argument('--game', type=Path, default='local/game')
    p.add_argument('--inputs', type=Path, default='local/inputs')
    args = p.parse_args()
    base, sdk, mod = args.base, args.sdk, args.mod
    files=read(mod);files[SDK]=sdk.read_bytes();files.pop(RETURNS)
    d=rows(files[DECO],0x41aa6666,'<BBbBb')
    assert len(d) in (7511,7513)
    expected=unpack(archive_members(source(args.inputs / '复合珠子.zip',COMPOUND)[RESIDENT]),ITEM)
    with tempfile.TemporaryDirectory(dir=mod.parent) as tmp:
        for meal in (True,False):
            absent=RETIRED if len(d)==7513 else RETIRED|set(range(3255,3289))
            count=433 if d[10044-2638][2]==1 else 474 if len(d)==7513 else 472
            g=check_sdk(args.game,mod.parent,files,expected,[],None,retired=absent,extra=range(10044,2638+len(d)),recipe_count=count,consumables=IDS)
            replay(g,read(base),files,mod,Path(tmp),rows(files[SKILL],0x42080000,'<IB7H'),d,rows(files[EFFECT],0x42080000,'<I14B'),meal=meal)
