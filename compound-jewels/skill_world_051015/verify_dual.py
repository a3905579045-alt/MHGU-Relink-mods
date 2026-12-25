"""Verify the dual-tree release on offline MHGU 1.4 ARM and SDK fixtures."""
import argparse, csv, hashlib, json, struct, zipfile
from collections import Counter
from functools import partial
from pathlib import Path
from unicorn import UC_HOOK_CODE, arm_const as arm
from build_dual import (BASE, SKILLS, TREES, ITEMS, JEWELS, COMPOUNDS, GROUP, EXTRA, CUSTOM, category, START, FIRST, OLD, DECO, EFFECT,
                        SKILL, PATCH, RESIDENT, TABLES, ITEM_DIR, SMITHY, DECO_CREATE,
                        RECIPE_FORMAT, archive_members, unpack, messages)
from verify_compat import check_sdk, source, COMPOUND, ITEM, PLUGINS, monster_items
from verify_gu_levels import exercise, DEVIANTS, RETIRED
from verify_ice import tests as ice_tests, labels, battle_rows
from verify_z30 import rows, charms, replay, check_pages


def data(a,files):
    assert hashlib.sha256(a.base.read_bytes()).hexdigest()==BASE
    def recipes(raw):return rows(unpack(archive_members(raw),DECO_CREATE),0x3f800000,RECIPE_FORMAT)
    d=rows(files[DECO],0x41aa6666,'<BBbBb'); sk=rows(files[SKILL],0x42080000,'<IB7H'); fx=rows(files[EFFECT],0x42080000,'<I14B')
    shop=recipes(files[SMITHY]); assert (len(sk),len(fx),len(shop))==(329,592,373)
    with zipfile.ZipFile(a.base) as z:
        assert set(z.namelist())==files.keys() and len([p for p in files if p.startswith(PLUGINS)])==13
        changed={PATCH,SMITHY,RESIDENT,DECO,SKILL,EFFECT,'README.txt'}
        changed.update(messages(files,lang,t)[0] for lang in ('chS','chT') for t in ('itemData','skillData','skillTypeData'))
        for path,raw in files.items():
            if path.startswith(ITEM_DIR):
                prev=json.loads(z.read(path))['items'];next_items=json.loads(raw)['items']
                for old,new in zip(prev,next_items[:len(prev)],strict=True):
                    assert old|{k:new[k] for k in ('name','description')}==new
            elif path not in changed:assert raw==z.read(path),path
        old_recipes={r[0]:r for r in recipes(z.read(SMITHY))}
        assert fx[:356]==rows(z.read(EFFECT),0x42080000,'<I14B')
        original=rows(z.read(SKILL),0x42080000,'<IB7H');before=rows(z.read(DECO),0x41aa6666,'<BBbBb')
    for k,key in TABLES.items():assert unpack(archive_members(files[RESIDENT]),key)==files[k]
    assert len(d)==max(ITEMS.values())-2637 and not any(any(r) for r in d[OLD:START-2638])
    assert sk[:224]==original
    # Independently group the input by actual effect, not skill cost or item name.
    groups={}
    for i,(cost,t,lv,*_) in enumerate(before,2638):
        if t:groups.setdefault(labels(sk,t)[lv-1],[]).append((cost,i))
    pairs=[dict(g) for g in groups.values() if {2,3}<=dict(g).keys()]
    assert len(pairs)==41
    kept=({max(g)[1] for g in groups.values()}-{p[3] for p in pairs})|{p[2] for p in pairs}
    retired=old_recipes.keys()-kept
    assert (len(kept),len(retired))==(268,136)
    assert {3197,3254,3294,3309}=={i for i in retired if sk[before[i-2638][1]][6]}
    assert all(not any(d[i-2638]) for i in RETIRED|retired)
    assert all(d[i-2638]==before[i-2638] for i in kept)
    assert [r[0] for r in shop]==[i for i in old_recipes if i in kept]+list(ITEMS.values())
    assert {r[0] for r in shop}=={i for i,(_,t,_,u,_) in enumerate(d,2638) if t or u}
    assert len({r[0] for r in shop})==len(shop)
    assert Counter(d[i-2638][1] for i in DEVIANTS)==Counter(range(144,180))
    singles=[t for t in range(224) if sk[t][5] and not sk[t][6]]
    assert len(singles)==164
    for t in singles:
        costs={r[0] for r in before if r[1]==t}
        assert [r for r in d[:OLD] if r[1]==t]==[(2 if 2 in costs else max(costs),t,1,0,0)]
    assert d[2766-2638]==(3,71,1,0,0) and d[2654-2638]==(1,9,1,0,0) and 2765 in retired
    assert Counter(d[i-2638][0] for i,*_ in shop)=={1:166,2:150,3:57}
    done=set()
    for r in shop:
        i=r[0];assert not r[1] and r[2] and all(bool(q)==bool(m) for m,q in zip(r[2::2],r[3::2]))
        assert all(m in done for m in r[2::2] if 2638<=m<FIRST),(i,r)
        if i>=START:assert max(r[2::2])<2638
        else:
            old=old_recipes[i]
            assert (r!=old)==bool(retired.intersection(old[2::2]))
            if i in (3196,3253,3293,3308):assert r[2] in (3195,3252,3292,3303) and d[r[2]-2638][1]==d[i-2638][1]
        done.add(i)
    assert len(set(TREES.values()))==len(ITEMS)==105
    for k,t in TREES.items():
        assert d[ITEMS[k]-2638]==(int(JEWELS[k]['slot']),t&255,1,t>>8,0)
        if k>0:cap=len(SKILLS[k][1])
        else:cap=len(CUSTOM.get(-k) or EXTRA[-k][2] or list(filter(bool,labels(sk,GROUP[k]))))
        assert labels(sk,t)[:cap] and all(labels(sk,t)[:cap]) and not any(labels(sk,t)[cap:])
    assert [e for t in TREES.values() for e in labels(sk,t) if e]==list(range(356,592))
    entries={r['id']:r for k,data in files.items() if k.startswith(ITEM_DIR) for r in json.loads(data)['items']}
    original_pack=source(a.inputs/'复合珠子.zip',COMPOUND)
    for lang in ('chT','chS'):
        trees,texts,names=(messages(files,lang,tag)[3] for tag in ('skillTypeData','skillData','itemData'))
        assert (len(trees),len(texts),len(names))==(len(sk)*2+1,len(fx)*2+1,(max(ITEMS.values())+1)*2+1)
        assert texts[:712]==messages(original_pack,lang,'skillData')[3][:-1]
        assert all(' Lv' not in text and '发动等级' not in text and '發動等級' not in text for text in trees+texts+names)
        assert len({names[2*i] for i in done})==len(shop)
        for t in range(len(sk)):
            for e in filter(bool,labels(sk,t)):
                assert fx[e][0]==e and texts[2*e] and texts[2*e+1],(lang,t,e)
                if t>=224:assert texts[2*e]==trees[2*t]
        for i in done|retired:
            size,lo,lv,hi,_=d[i-2638];t=lo+256*hi
            if i in done:
                assert names[2*i].endswith(f'【{size}】') and names[2*i+1].split('<COL')[0].strip()==texts[2*labels(sk,t)[lv-1]],(lang,i)
                if t in singles:assert not any(s in names[2*i] for s in ('Ⅰ【','Ⅱ【','Ⅲ【'))
            else:assert names[2*i].startswith('已停用·')
            if i in entries:assert names[2*i:2*i+2]==[entries[i][key][lang] for key in ('name','description')],(lang,i)
        for pair in pairs:assert names[2*pair[2]] in names[2*pair[3]+1]
    assert [names[2*i+1] for i in (2654,2766,2667,2668,2669)]==['炎热无效','弱点特效','攻击力UP【小】','攻击力UP【中】','攻击力UP【大】']
    def report(name):return a.mod.with_name(a.mod.stem+'-'+name)
    def read(name):
        with report(name+'.csv').open(encoding='utf-8-sig',newline='') as fp:return list(csv.reader(fp))[1:]
    jewels=read('工房与珠子');skills=read('技能对照');coverage=read('冰原收录')
    assert Counter(r[-1] for r in jewels)=={'GU':184,'复合包':48,'二名':18,'真二名':18,'冰原':105}
    assert Counter(r[2] for r in coverage)=={'独立数值':36,'GU对应':47,'GU替代':22}
    assert {(int(r[3]),int(r[5]),r[2]) for r in coverage}=={(ITEMS[k],t,category(k)) for k,t in TREES.items()}
    assert all('发动等级' not in report(name+'.csv').read_text(encoding='utf-8-sig') for name in ('技能对照','工房与珠子','冰原收录'))
    for j,(r,line) in enumerate(zip(shop,jewels,strict=True)):
        i=r[0];assert line[:5]==[str(1+j//8),str(i),names[2*i],str(d[i-2638][0]),names[2*i+1].split('<COL')[0].strip()]
    assert len(skills)==522 and all(r[3]==texts[int(r[5])*2] for r in skills)
    assert report('安装说明.txt').read_bytes()==files['README.txt']
    print('Data: original names, 164 binary skills, unique costs, 373 recipes, 105 new IDs, both languages and exports passed')
    return d,sk,fx,shop


def priority(g,sk,fx,d,c,run,equip,base,h,p,out,mgr,draws,cursor,menu,world_points=False,inherited=(),series=False):
    args=c,run,equip,base,h,p,out,mgr,draws,cursor,menu
    if not world_points:exercise(g,sk,fx,d,*args)
    ice_tests(g,None,sk,fx,d,{},*args,dual=ITEMS,world_points=world_points)
    jewel_levels=series and d[10044-2638][2]==1
    def active():return battle_rows(c,out,sk,world_points and not jewel_levels)
    def stat():
        run(0xe23c8,h,p,0,0);run(0xe3ff8,h,p);return g.half(h+826),g.half(h+828)
    def show(ids):
        draws.clear();c.mem_write(cursor+13,b'\0');run(0x6307c4,menu,h-4,1,0)
        assert draws[22,13]==len(ids),(ids,active(),draws)
        if ids:
            expected=[2*(e if t<224 else labels(sk,t)[lv-1]) for e,t,lv in active()[:len(ids)]]
            assert [draws[22,2+j] for j in range(len(ids))]==expected
            assert (draws[20,1],draws[20,2])==(expected[0],expected[0]+1)
    # Empty hunt first, then supply real guest fields for SP, ammunition and a companion.
    for k in (-7,-70,-68,-71,-98,-92):assert not equip([ITEMS[k]],4 if k in (-71,-98,-92) else 0)
    ammo=base+0x63900;g.put(h+0x420,ammo)
    for ix,k in enumerate((-71,-98,-92)):
        g.put(ammo+4+36*ix,1)
        assert equip([ITEMS[k]],4)==(112+ix,) and not equip([ITEMS[k]],0)
    g.put(h+572,1);g.put(h+578,1)
    pm,cat,flags=base+0x64000,base+0x68000,base+0x6a000
    g.put(0x1885468,pm);g.put(pm+28,cat);g.put(cat+12,1);g.put(cat+0x13c4,flags)
    g.put(flags+0x300,1);g.put(base+0x4900+28,5)
    requested,part,info=base+0x4000,base+0x4020,base+0x4100
    for k,i in ITEMS.items():
        t,gu=TREES[k],GROUP[k];size=d[i-2638][0]
        weapon={-85:9,-91:4,-95:10}.get(k,10 if 57<=gu<=64 else 4 if 45<=gu<=69 else 0)
        if gu in range(27,32):g.put(h+338,[1,2,3,5,4][gu-27])
        g.put(info+8,i)
        assert run(0x18e898,info)==size and run(0x18e8bc,info,0)==t and not run(0x18e8bc,info,1),(i,t)
        c.mem_write(requested,struct.pack('<3H',i,0,0))
        for free in range(4):
            c.mem_write(part+10,bytes(6));run(0x3c2d34,0,part,requested,free)
            assert g.half(part+10)==(i if free>=size else 0)
        if gu:
            small=min((cost,j) for j,(cost,key,pts,*_) in enumerate(d[:OLD],2638) if gu==key and (not world_points or pts>=10 or jewel_levels and gu>=144))[1]
            original=equip([small],weapon);original_rows=active()
            for gear in ([i,small],[small,i]):
                assert equip(gear,weapon)==original,(k,gear,active())
                assert sorted(active())==sorted(original_rows+[(0,t,1)]),(k,gear,active())
                show(original)
            for points in ((10,11,16) if world_points else range(1,4)):
                charm=gu|(points<<16);original=equip([],weapon,charm);original_rows=active()
                assert equip([i],weapon,charm)==original
                assert sorted(active())==sorted(original_rows+[(0,t,1)]),(k,points,active())
        if t<256:assert not equip([],weapon,t|(3<<16)) and not active(),('stale innate',t)
        cap=sum(bool(e) for e in labels(sk,t))
        for n in range(1,min(7,cap+1)+1):
            ids=equip([i,0,0]*n,weapon);lv=min(n,cap)
            assert len(ids)==1 and active()==[(ids[0],t,lv)],(k,i,n,ids,active())
            if world_points:assert c.mem_read(out+15,1)[0]==(lv if jewel_levels else n*(10 if cap==1 else 5))
            if k<0:
                options=EXTRA[-k][2]
                want=labels(sk,t) if options is None else options or labels(sk,gu)
                assert ids==(want[lv-1],),(k,i,ids,lv,want)
            show(ids)
        if world_points and not jewel_levels:
            # Inject non-multiples in the emulated item table, never in the ZIP.
            score=base+0x10000+12*(i-2638)+7
            try:
                prev=()
                for lv in range(1,cap+1):
                    minimum=10 if cap==1 else 5*lv
                    c.mem_write(score,bytes([minimum-1]))
                    assert equip([i],weapon)==prev and active()==[(prev[0] if prev else 0,t,lv-1)],(k,lv,active())
                    show(prev)
                    c.mem_write(score,bytes([minimum]))
                    prev=equip([i],weapon)
                    assert len(prev)==1 and active()==[(prev[0],t,lv)]
                    show(prev)
            finally:c.mem_write(score,bytes([d[i-2638][2]]))
        g.put(h+338,0)
    print('Ice: 105 real item lookups, sockets, 236 effect rows, native applicability, GU jewel and charm priority passed')
    for gu,group in COMPOUNDS.items():
        k=-96 if gu==66 else next(k for k,v in GROUP.items() if v==gu)
        for t in group:
            weapon=4 if gu==66 or t==188 else 0
            charm=t|((16 if world_points else 3)<<16);normal=equip([],weapon,charm)
            assert equip([ITEMS[k]],weapon,charm)==normal,(gu,t,normal,active())
            assert (0,TREES[k],1) in active(),(gu,k,t,normal,active())
    assert equip([2654])==(16,) and equip([2654,ITEMS[-402]])==(16,)
    assert not equip([2765]) and equip([2766])==(146,) and equip([2766,2766])==(146,)
    if world_points:
        assert equip([2765]*2)==(146,)
        assert equip([2765]*2+[0,ITEMS[71]])==(146,) and active()[0]==(146,71,10)
    else:assert not equip([2765]*3)
    assert equip([2765,ITEMS[71]])==(146,) and active()[0]==(146,TREES[71],1)
    for first,second,third,weapon,low,high in ((3195,3196,3197,4,310,355),(3252,3253,3254,0,331,332),
                                               (3292,3293,3294,0,337,338),(3303,3308,3309,0,343,344)):
        assert equip([first],weapon)==(() if series and not jewel_levels and first==3303 else (low,))
        if jewel_levels:
            assert equip([first,first],weapon)==equip([second],weapon)==equip([third],weapon)==(high,)
        elif world_points:
            assert equip([second],weapon)==(low,) and equip([third],weapon)==(high,)
            assert equip([first,second],weapon)==(high,)
        else:
            assert equip([second],weapon)==(high,)
            assert not equip([third],weapon) and equip([first,third],weapon)==(low,)
    assert equip([3214,ITEMS[71]])==(316,) and (0,TREES[71],1) in active()
    assert equip([3214,0,0,ITEMS[71],0,0,ITEMS[70]])==(316,) and stat()==(100,20)
    assert equip([2766,0,0,3241,0,0,ITEMS[71]])==(146,326)
    assert equip([3244],0,71|((5 if world_points else 1)<<16))==(146,)
    for a,b,bit in ((-9,-16,193),(-3,-89,176)):
        assert equip([ITEMS[a],ITEMS[b]])==(bit,)
    for w in range(15):
        for k,valid in ((-85,(9,14)),(-91,(4,6)),(-95,(10,))):
            assert equip([ITEMS[k]],w)==((137,) if w in valid else ()),(k,w)
        assert equip([ITEMS[-85],0,0,ITEMS[-91],0,0,ITEMS[-95]],w)==((137,) if w in (4,6,9,10,14) else ())
        if w==5:continue
        gu,bit=(66,136) if w in (4,6,10) else (37,87)
        assert equip([ITEMS[-96]],w)==(bit,)
        assert equip([ITEMS[-96]],w,gu|((10 if world_points else 1)<<16))==(bit,) and (0,TREES[-96],1) in active()
    for n in range(1,5):
        equip([ITEMS[-86],0,0]*n)
        for stam,bonus in ((100,10*n),(99,0)):
            c.mem_write(p+5088,struct.pack('<2f',stam,100));assert stat()==(100,bonus),(n,stam,stat())
        for status,k in enumerate((-58,-74,-75,-78),6):
            equip([ITEMS[k]]*n)
            for other in range(6,10):
                val=base+0x67000;g.put(val,other);c.mem_write(val+4,struct.pack('<f',30))
                g.run(0xe690c,h,0,0,val,val+4)
                expected=(32.5,34,37,40)[n-1] if status==other else 30
                assert abs(struct.unpack('<f',c.mem_read(val+4,4))[0]-expected)<1e-4,(k,other,n)
    assert equip([ITEMS[-63]]) and stat()==(105,0)
    g.put(h+338,1);assert stat()==(100,0);g.put(h+338,0)
    assert not equip([ITEMS[-63]],4) and stat()==(100,0)
    print('Ice: four separate status multipliers, weapon types, non-element, full stamina and compound priorities passed')
    for n in range(1,8):
        ice=[ITEMS[18]]*n
        for gu,add in [(2667,10),(2668,15),(2669,20),(3031,20),(3325,10),(3327,20)]:
            expect=equip([gu]);assert equip([gu,0,0]+ice)==expect
            show(expect);assert stat()==(100+add,0),(gu,n,stat())
            assert equip(ice+[0]*(-n%3)+[gu])==expect and stat()==(100+add,0)
        show(equip(ice));assert stat()==(100+3*n,5*(n>=4))
    show(equip([2667,ITEMS[70],ITEMS[18]]));assert stat()==(110,5)
    show(equip([ITEMS[18],2762]));assert stat()==(103,10)
    assert not equip([]) and stat()==(100,0)
    print('Priority: each pair alone, both jewel orders, native charms, compounds, menus, reset and secret arts passed')

    # Exercise GU's actual two-pass stock list with all craftable and retired items marked owned.
    owner=g.calloc(1,0x2400);stock=g.alloc(2*len(d)+4)
    g.put(owner+44,g.get(mgr+44));g.put(owner+0x23c4,stock);g.put(owner+0x23c8,len(d));g.put(stock+2*len(d),0x51525354)
    owned={i for i,(_,t,_,u,_) in enumerate(d,2638) if t or u};seen=[]
    assert len(owned)==(509 if world_points else 373)+len(inherited)+2*series
    assert owned & RETIRED == set(inherited)
    g.stub(0x54fed0,lambda ident,*_:seen.append(ident) or int(ident in owned or ident in RETIRED or not d[ident-2638][0]))
    for free in range(4):
        seen.clear();g.run(0x1951fc,owner,free)
        assert seen==(list(range(2638,FIRST))+list(range(START,2638+len(d))))*2
        actual=struct.unpack(f'<{len(owned)}H',c.mem_read(stock,2*len(owned)))
        assert list(actual)==sorted(owned,key=lambda i:(d[i-2638][0]>free,i))
        assert not g.half(stock+len(owned)*2) and g.get(stock+2*len(d))==0x51525354
    print(f'Inventory: {len(owned)} results sorted at each capacity, no Z IDs or retired placeholders')

    # Capture actual visibility arguments, including a multi-row to single-row switch.
    visible=[]
    for addr in (0x632304,0x6325c0,0x62af84):
        c.hook_add(UC_HOOK_CODE,lambda cpu,*_:visible.append(cpu.reg_read(arm.UC_ARM_REG_R3)),begin=addr,end=addr)
    c.reg_write(arm.UC_ARM_REG_FP,menu)
    for t in (18,71,9,194,224,255,256,328)+((206,207) if series else ()):
        draws.clear();visible.clear();c.reg_write(arm.UC_ARM_REG_R6,t)
        g.run(0x63226c,until=0x632378);g.run(0x632398,base+0x66000,until=0x6325e0)
        ids=[2*e for e in reversed(labels(sk,t)) if e]
        if t>=224:ids=ids[:1]
        assert draws[61,1]==2*t and [draws[61,4+j] for j in range(len(ids))]==ids
        assert visible==[0]*(1+len(ids)),(t,visible)
    if world_points:g.stub(0x56fe88,lambda _,pane,row,val,*args:draws.update({(pane,row):val}) or 0)
    for i in ((2654,2765,2766,3213,3214,3215,3325,10044,10076,10148) if world_points else (2654,2766,10076,10148))+((10149,10150) if series else ()):
        visible.clear();draws.clear();c.reg_write(arm.UC_ARM_REG_R5,base+0x10000+12*(i-2638))
        g.run(0x62aef0,until=0x62affc)
        _,lo,_,hi,_=d[i-2638]
        assert draws[37,8]==2*(lo+256*hi)
        if world_points:assert not visible and draws[37,14]==d[i-2638][2]
        else:assert visible==[0]
    print('Panels: original names, hidden activation column and single-line Ice titles through tree 328 passed')


def verify(a):
    with zipfile.ZipFile(a.mod) as z:
        assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
        files={k:z.read(k) for k in z.namelist()}
    d,sk,fx,shop=data(a,files)
    charms(replay(a.game,files[PATCH]),d,sk,max(ITEMS.values()),levels=True)
    expected=unpack(archive_members(source(a.inputs/'复合珠子.zip',COMPOUND)[RESIDENT]),ITEM)
    g=check_sdk(a.game,a.mod.parent,files,expected,[],None,retired=RETIRED,extra=ITEMS.values(),recipe_count=len(shop))
    check_pages(g.cpu,sk,d,fx,check_levels=partial(priority,g,sk,fx,d))
    monsters,ids=monster_items(a.inputs,files)
    external={k for r in shop for k in r[2::2] if k>=FIRST}
    assert len(external)==20 and external<=ids and sum(max(r[2::2])>=FIRST for r in shop)==10
    check_sdk(a.game,a.mod.parent,files|monsters,expected,[],None,ids,RETIRED,ITEMS.values(),len(shop))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('mod',type=Path);ap.add_argument('base',type=Path)
    ap.add_argument('--game',type=Path,default='local/game');ap.add_argument('--inputs',type=Path,default='local/inputs')
    verify(ap.parse_args())
