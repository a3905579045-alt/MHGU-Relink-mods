"""Compare the two published catalogs, then replay the points build without a live save."""
import argparse, csv, hashlib, json, struct, zipfile
from collections import Counter
from functools import partial
from pathlib import Path
from build_dual import (DECO, EFFECT, SKILL, PATCH, RESIDENT, SMITHY, TABLES, ITEM_DIR, ITEM_PATH, RETURNS, START, FIRST,
                        OLD, ITEMS, TREES, DECO_CREATE, RECIPE_FORMAT, archive_members, unpack, messages)
from build_gu_levels import BASE as WORLD, REMOVED
from verify_compat import check_sdk, source, COMPOUND, ITEM, monster_items
from verify_dual import priority
from verify_gu_levels import RETIRED, armor_pages
from verify_ice import labels, equipped_jewels
from verify_returns import verify_returns
from verify_z30 import setup_actor, rows, charms, replay, check_pages

DUAL='eb5cf18027d9182722361cd7d6e6d8188f47f0f360b09147a3d06212b98fd9da'
RETURN_ONLY=RETIRED|set(range(FIRST,START))


def read(path,digest=None):
    if digest:assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None and len(set(z.namelist()))==len(z.namelist())
        return {p:z.read(p) for p in z.namelist()}


def thresholds(sk):
    levels={}
    for t in range(len(sk)):
        count=sum(map(bool,labels(sk,t)))
        if count:levels[t]=[10] if count==1 else [1,11,16][:count] if t<224 else list(range(5,5*count+1,5))
    if 206 in levels:
        assert len(levels)==327 and sum(map(len,levels.values()))==524
        levels[207]=levels[216]=[10,15]
    else:assert len(levels)==326 and sum(map(len,levels.values()))==522
    return levels


def data(a,files):
    world=read(a.world,WORLD);dual=read(a.dual,DUAL)
    assert files.keys()==dual.keys()|{RETURNS} and dual.keys()==world.keys()-REMOVED
    assert files[ITEM_PATH]==world[ITEM_PATH] and files[ITEM_PATH][:8+2977*44]==dual[ITEM_PATH][:8+2977*44]
    changed={PATCH,SMITHY,RESIDENT,DECO,ITEM_PATH,'README.txt'}|{messages(files,lang,'itemData')[0] for lang in ('chT','chS')}
    for k,v in files.items():
        if k not in changed and not k.startswith(ITEM_DIR):assert v==dual[k],k
    for k,key in TABLES.items():assert unpack(archive_members(files[RESIDENT]),key)==files[k]
    def recipes(f):return rows(unpack(archive_members(f[SMITHY]),DECO_CREATE),0x3f800000,RECIPE_FORMAT)
    shop=recipes(files)
    def decos(f):return rows(f[DECO],0x41aa6666,'<BBbBb')
    d=decos(files);before=decos(world);old=decos(dual)
    legacy={i for i,(s,t,p,*_) in enumerate(before[:OLD],2638) if i>=3171 and (s,p)==(3,10)}
    assert len(legacy)==37 and len(shop)==472
    assert shop==[r for r in recipes(world) if r[0]<FIRST and r[0] not in legacy]+[r for r in recipes(dual) if r[0]>=START]
    assert not legacy.intersection(i for r in shop for i in r[2::2])
    sk=rows(files[SKILL],0x42080000,'<IB7H');fx=rows(files[EFFECT],0x42080000,'<I14B')
    assert (len(d),len(sk),len(fx))==(7511,329,592)
    actual={i for i,(_,lo,_,hi,_) in enumerate(d,2638) if lo or hi}
    assert len(actual)==509 and actual-legacy=={r[0] for r in shop}
    assert Counter(d[i-2638][0] for i in actual-legacy)=={1:261,2:150,3:61}
    assert len(RETURN_ONLY)==6871 and not RETURN_ONLY.intersection(i for r in shop for i in r[::2])
    assert all(d[i-2638]==(before[i-2638][0],0,0,0,0) for i in RETURN_ONLY)
    assert d[:2977-2638]==before[:2977-2638]
    assert all(not any(r) for i,r in enumerate(d,2638) if i>=2977 and i not in actual|RETURN_ONLY)
    assert all(d[i-2638]==before[i-2638] for i in actual if i<3171)
    compound={i:d[i-2638] for i in actual if 3171<=i<FIRST}
    assert len({(t,s) for i,(s,t,*_) in compound.items() if i not in legacy})==89
    for i,row in compound.items():
        s,t,p,*_=before[i-2638]
        if s==1:p=5
        elif i in legacy or p==6:s,p=2,10
        assert row==(s,t,p,0,0),(i,row)
    assert Counter((s,p) for i,(s,t,p,*_) in compound.items() if i not in legacy)=={(1,5):42,(2,10):41,(2,15):1,(3,15):4,(3,20):1}
    assert Counter(r[2] for r in d[START-2638:])=={10:53,5:52}
    levels=thresholds(sk)
    for k,t in TREES.items():
        i=ITEMS[k]-2638
        assert d[i]==(old[i][0],t%256,levels[t][0],t//256,0)
    records=[r for path,b in files.items() if path.startswith(ITEM_DIR) for r in json.loads(b)['items']]
    entries={r['id']:r for r in records}
    assert len(entries)==len(records) and entries.keys()==set(range(2991,10149))|{16000}
    assert [r['id'] for r in json.loads(files[RETURNS])['items']]==sorted(i for i in RETURN_ONLY if i>=2991)
    for lang in ('chT','chS'):
        trees,texts,names=(messages(files,lang,key)[3] for key in ('skillTypeData','skillData','itemData'))
        assert texts==messages(dual,lang,'skillData')[3]
        gu,ice=[messages(f,lang,'itemData')[3] for f in (world,dual)]
        assert len({names[2*i] for i in actual})==509
        marker='发动点数' if lang=='chS' else '發動點數'
        assert not any(marker in s for s in trees+texts+names)
        for i in RETURN_ONLY:
            prefix=('旧·' if lang=='chS' else '舊·') if i>=FIRST else ''
            desc='旧珠，仅可卸下回收。无技能效果。' if lang=='chS' else '舊珠，僅可卸下回收。無技能效果。'
            assert names[2*i:2*i+2]==[prefix+gu[2*i],desc],(lang,i)
            if i>=2991:assert names[2*i:2*i+2]==[entries[i][k][lang] for k in ('name','description')]
        for i in actual:
            s,lo,pts,hi,_=d[i-2638];t=lo+256*hi
            name=(ice if i>=START else gu)[2*i]
            if i in legacy:name=('旧·' if lang=='chS' else '舊·')+name.replace('Ⅲ【3】','Ⅱ【2】')
            assert names[2*i]==name and name.endswith(f'【{s}】'),(i,name)
            detail=f'{trees[2*t]} +{pts}'
            assert names[2*i+1].split('<COL')[0].strip()==detail,(i,lang)
            if i in entries:assert names[2*i:2*i+2]==[entries[i][k][lang] for k in ('name','description')]
    def report(s):return a.mod.with_name(a.mod.stem+'-'+s)
    def read_csv(name):
        with report(name+'.csv').open(encoding='utf-8-sig',newline='') as fp:return list(csv.reader(fp))[1:]
    assert report('安装说明.txt').read_bytes()==files['README.txt']
    jewels=read_csv('工房与珠子');skills=read_csv('技能对照');ice=read_csv('冰原收录')
    assert Counter(r[-1] for r in jewels)=={'GU':242,'复合包':89,'二名':18,'真二名':18,'冰原':105}
    for j,(r,line) in enumerate(zip(shop,jewels,strict=True)):
        i=r[0];assert line[:5]==[str(1+j//8),str(i),names[2*i],str(d[i-2638][0]),names[2*i+1].split('<COL')[0].strip()]
    assert all(len(r)==7 for r in skills) and all(len(r)==9 for r in ice)
    assert [(int(r[0]),int(r[5])) for r in skills]==[(t,e) for t in levels for e in labels(sk,t) if e]
    assert Counter(r[2] for r in ice)=={'独立数值':36,'GU对应':47,'GU替代':22}
    assert {int(r[3]) for r in ice}==set(ITEMS.values())
    for r in ice:assert int(r[-1])==d[int(r[3])-2638][2]
    print('Data: 472 recipes + 37 legacy 2-slot IDs, 42 compound sets, 105 Ice, 522 effects and both languages passed')
    return d,sk,fx,shop,levels


def fortress(g,vt,h,p,out,equip,low=3250,high=10149):
    from unicorn import arm_const as arm
    c=g.cpu
    for n in (0,1,2,76,77):
        c.mem_write(out+4,(b'\0\0\x01'+bytes(9))*n+bytes(12*(77-n)))
        assert g.run(0xe0ddc,h)==n
    for k in (-35,78,79,-76,-67):
        ice=ITEMS[k];alone=equip([ice],9)
        assert alone and equip([high,ice],9)==(329,)
        assert set(equip([ice,low],9))==({328,*alone} if k in (79,-67) else {328})
    for off in (1432,1836,2168):g.put(vt+off,vt+0x500)
    clips=[]
    for addr in (0x283238,0x2ffd54,0x282fd8):g.stub(addr,lambda *_:0)
    g.stub(0x27c7ec,lambda *_:1)
    g.stub(0x281998,lambda _,clip,*a:clips.append(clip))
    for gear,guard,drain,fixed in (([],50,100,100),([low],40,50,100),([high],30,50,50),
                                   ([low,2796],30,50,100),([high,0,0,2795,2782],30,50,50)):
        equip(gear,9);c.mem_write(p+12823,b'\x32')
        assert g.run(0x2f4a2c,p)==guard and not g.run(0x2864c4,p,334)
        assert bool(g.run(0x2864c4,p,171))==(fixed==50)
        for start,end,src,dst,want in ((0x2a5dac,0x2a5e18,20,0,drain),(0x2a6140,0x2a61ac,16,16,drain),
                                        (0x2a5edc,0x2a6080,16,0,fixed)):
            c.reg_write(arm.UC_ARM_REG_R4,p);c.reg_write(arm.UC_ARM_REG_R5,0)
            c.reg_write(arm.UC_ARM_REG_S0+src,0xc2c80000) # -100
            g.run(start,until=end)
            result=struct.unpack('<f',struct.pack('<I',c.reg_read(arm.UC_ARM_REG_S0+dst)))[0]
            assert result==-want,(gear,hex(start),result)
        rate=0x3fb33333 if gear else 0x3f800000
        c.reg_write(arm.UC_ARM_REG_R4,p);g.put(p+5296,0x3f800000)
        g.run(0x2cde38,until=0x2cde98);assert g.get(p+5296)==rate
        for w,mode,clip in ((7,0,5002),(7,2,5002),(6,0,5035),(6,2,5040)):
            equip(gear,w)
            for speed in (0,0x3f800000,0x3fc00000):
                clips.clear();g.put(p+4,0);g.put(p+5296,speed);g.run(0x2cd978,p,mode)
                assert clips==[clip] and g.get(p+5296)==(rate if speed==0x3f800000 else speed)
    for addr in (0x283238,0x2ffd54,0x282fd8,0x27c7ec,0x281998):c.hook_del(g.traps.pop(addr))
    g.put(p+4,0);g.put(p+5296,0x3f800000)
    print('Fortress: both guard ranks, continuous/fixed stamina, draw clips, sheathe, GU/Ice priority and row count passed')


def exercise(g,sk,fx,d,levels,c,run,equip,base,h,p,out,mgr,draws,cursor,menu,inherited=()):
    jewel_levels=d[10044-2638][2]==1
    g.put(0x1853f3c,1);g.put(0x1856b18,mgr);g.put(mgr+0x50,base+0x3800)
    _,vt=setup_actor(g,c,base,p)
    def active():return [(e,t,n) for e,t,*_,n in struct.iter_unpack('<HH8b',c.mem_read(out+4,77*12)) if t]
    def stat():
        run(0xe23c8,h,p,0,0);run(0xe3ff8,h,p);return g.half(h+826),g.half(h+828)
    def check(t,n):
        rank=sum(n>=threshold for threshold in levels[t]);e=labels(sk,t)[rank-1] if rank else 0
        if t==204 and rank:n+=2
        assert active()==[(e,t,n)],(t,n,e,active())
    count=0
    for i,t,n,w,ids in equipped_jewels(c,run,equip,base,mgr,d[:OLD],{}):
        count+=1
        if jewel_levels and t>=144:
            assert active()==[(labels(sk,t)[n-1],t,n)],(i,t,n,active())
        else:check(t,n)
        assert not ids or ids==(active()[0][0],)
        if i>=3171 and len(levels[t])==1 and n==5:
            assert not ids
            equip([i,i],w);check(t,10)
    assert count==404+len(inherited)
    for t in levels:
        if t>=224:continue
        for n in (-5,1,9,10,11,14,15,16,25):
            equip([],0,t|((n&255)<<16))
            if t==206:
                assert not active()
                continue
            check(t,n*2 if t==205 and n>=10 else n)
    for n,bonus in ((-11,0),(-10,0),(-9,10),(0,10),(1,15),(5,15),(6,20)):
        equip([2667],0,18|((n&255)<<16));assert stat()==(100+bonus,0)
    for gear,n in (([3242],8),([3245],5),([3242,3245],4)):
        assert 146 not in equip(gear,0,71|((n-1)<<16)) and 146 in equip(gear,0,71|(n<<16))
    if jewel_levels:
        assert equip([3213,ITEMS[71]])==(316,) and (0,241,1) in active()
        for t,item,weapon in ((207,3249,0),(216,3303,0),(188,3195,4),(209,3252,0),(212,3292,0),(222,3325,4)):
            for n in (-12,-1,1,9,10,11,14,15,16,20):
                rank=max(1,sum(n>=minimum for minimum in levels[t]))
                assert equip([item],weapon,t|((n&255)<<16))==(sk[t][4+rank],),(t,n,active())
                assert active()[0][2]==rank
        assert equip([3303]+[0]*17+[3303])==(344,)
        assert equip([3244]+[0]*17+[3303])==(344,)
        for points,expected in ((-128,343),(-1,343),(14,343),(15,344),(127,344)):
            assert equip([0]*18+[3303],0,216|((points&255)<<16))==(expected,)
        for item,charm in ((3241,205|8<<16),(3244,204|5<<16)):
            equip([item]+[0]*17+[10044],0,charm)
            assert (31,224,4) in active() and stat()==(112,5)
        assert equip([3303],0,216|14<<16)==(343,) and not equip([],0,216|9<<16)
        assert equip([3306],0,215|0xf6<<16)==(342,) and not equip([],0,215|0xf6<<16)
        print('Mixed: innate scores vs ranks, legacy singles, negative charms, doubling and removal passed')
    else:assert 146 in equip([3213,ITEMS[71]]) and (0,194,5) in active()
    assert equip([3213,3213])==equip([3214])==equip([3215])==(316,)
    assert [equip(gear,4) for gear in ([3325],[3326],[3327],[3325,3326])]==[(351,),(352,),(353,),(353,)]
    assert not equip([3329]) and equip([3328],4)==((354,) if jewel_levels else ())
    assert equip([3328,3328],4)==equip([3329],4)==(354,)
    if jewel_levels:
        assert equip([3303])==(343,) and equip([3308])==equip([3303]*2)==equip([3309])==(344,)
    elif levels[216]==[10,15]:
        assert not equip([3303]) and equip([3308])==equip([3303,3303])==(343,)
        assert equip([3309])==equip([3303,3308])==(344,)
        print('Bloodsuck: 5/9 off, 10..14 +1, 15+ +2, both 15-point combinations passed')
    if 206 in levels:
        single=d[10150-2638][2]==1
        for i,slots in [(10149,3),(10150,2)]:
            c.mem_write(base+0x4000,struct.pack('<3H',i,0,0))
            for free in range(4):
                c.mem_write(base+0x402a,bytes(6));run(0x3c2d34,0,base+0x4020,base+0x4000,free)
                assert g.half(base+0x402a)==(i if free>=slots else 0)
        low,high=(3249,3250) if jewel_levels else (3250,10149)
        for w in range(15):
            if w==5:continue
            assert equip([low],w)==(328,) and equip([high],w)==equip([10149],w)==(329,)
            assert not equip([],w,206|10<<16)
            assert equip([10150],w)==equip([10150],w,206|10<<16)==((592,) if single and w==7 else ())
            assert equip([10150,10150],w)==((592,) if w==7 else ())
            if single and w==7:assert active()==[(592,206,1)]
        assert equip([3251])==equip([3249,3249])==((329,) if jewel_levels else (328,)) and equip([3250,3249])==(329,)
        fortress(g,vt,h,p,out,equip,low,high)
        g.put(vt+1852,vt+0x500);g.put(vt+1880,vt+0x510)
        for gear,w,amt,start,want in [([],7,28,0,28),([10150],7,23,10,56 if single else 33),([10150]*2,7,28,0,56),
                ([10150]*2,7,23,10,56),([10150]*2,7,28,56,100),([10150]*2,7,-25,80,55),
                ([10150]*2,7,0,40,40),([10150]*2,14,28,0,28),([10150,0,0,10150,0,0,2778,2778],7,23,0,54)]:
            equip(gear,w);g.put(p+10112,start);run(0x2a309c,p,amt&0xffffffff,0)
            assert g.get(p+10112)==want,(gear,amt,active(),g.get(p+10112))
        print('Spirit: sockets, LS-only filtering, legacy charm rejection, Focus, spending and cap passed')
    equip([10044,0,0,3242]);assert (31,224,3 if jewel_levels else 7) in active() and stat()==((109,0) if jewel_levels else (103,0))
    equip([3245]+[0]*17+[10044]);assert (31,224,2 if jewel_levels else 10) in active() and stat()==(106,0)
    for i in RETURN_ONLY.difference(inherited):assert not run(0xde5a0,mgr,i),i
    for i in (2977,2995,3082,3331,4847,4848,10043):
        if i in inherited:continue
        assert not equip([i]) and not active(),i
        c.mem_write(base+0x4000,struct.pack('<3H',i,i,i));c.mem_write(base+0x402a,bytes(6))
        run(0x3c2d34,0,base+0x4020,base+0x4000,3)
        assert c.mem_read(base+0x402a,6)==bytes(6),i
    print(f'GU: signed point totals, {count} legacy jewels, {sum(t<224 for t in levels)} trees, incomplete compounds, charm and Secret Arts passed')
    armor_pages(g,sk,fx,d,c,run,equip,h,p,out,mgr,draws,cursor,menu,active,stat,world_points=True)
    priority(g,sk,fx,d,c,run,equip,base,h,p,out,mgr,draws,cursor,menu,world_points=True,inherited=inherited,series=levels[216]==[10,15])


def skill_checks(a,files,d,sk,fx,shop,inherited=(),mhxr='mhxr-monsters-MOD',consumables=()):
    extra=range(START,2638+len(d))
    charms(replay(a.game,files[PATCH]),d,sk,extra.stop-1,inherited=inherited)
    expected=unpack(archive_members(source(a.inputs/'复合珠子.zip',COMPOUND)[RESIDENT]),ITEM)
    # The full catalog needs a larger guest heap; verify_returns runs it with both box hooks.
    regular={k:v for k,v in files.items() if k!=RETURNS}
    absent=RETIRED|set(range(3255,3289)) if inherited and not getattr(a,'series',False) else RETIRED
    g=check_sdk(a.game,a.mod.parent,regular,expected,[],None,retired=absent,extra=extra,recipe_count=len(shop),consumables=consumables)
    levels=thresholds(sk)
    assert (206 in levels)==getattr(a,'series',False)
    check_pages(g.cpu,sk,d,fx,check_levels=partial(exercise,g,sk,fx,d,levels,inherited=inherited))
    monsters,ids=monster_items(a.inputs,files,mhxr)
    external={k for r in shop for k in r[2::2] if k>=FIRST}
    counts=(21,11) if getattr(a,'jewel_levels',False) else (28+(206 in levels),14+(206 in levels))
    assert external<=ids and (len(external),sum(max(r[2::2])>=FIRST for r in shop))==counts
    assert ids.isdisjoint(RETURN_ONLY)
    assert not ids.intersection(consumables)
    return check_sdk(a.game,a.mod.parent,regular|monsters,expected,[],None,ids,absent,extra,len(shop),consumables)


def verify(a):
    files=read(a.mod);d,sk,fx,shop,_=data(a,files)
    skill_checks(a,files,d,sk,fx,shop)
    verify_returns(a,files)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('mod','world','dual'):ap.add_argument(name,type=Path)
    ap.add_argument('--game',type=Path,default='local/game');ap.add_argument('--inputs',type=Path,default='local/inputs')
    verify(ap.parse_args())
