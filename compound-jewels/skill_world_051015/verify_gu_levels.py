"""Verify the direct-save GU levels build against GU 1.4, the source mod and the finished ZIP."""
import argparse, csv, hashlib, struct, zipfile
from collections import Counter
from functools import partial
from pathlib import Path
from unicorn import arm_const as arm
from build_gu_levels import (BASE, REMOVED, DECO, EFFECT, SKILL, TABLES, ITEM_PATH, RESIDENT,
                             PATCH, PLUGINS, OLD, FIRST, SMITHY, DECO_CREATE, RECIPE_FORMAT,
                             archive_members, unpack, messages)
from verify_compat import check_sdk, source, COMPOUND, ITEM, monster_items
from verify_ice import labels, equipped_jewels
from verify_z30 import rows, charms, replay, check_files, check_pages, setup_actor


DEVIANTS = set(range(2991,3171,5))
RETIRED = set(range(2977,3171))-DEVIANTS


def data(a, files):
    assert hashlib.sha256(a.base.read_bytes()).hexdigest()==BASE
    d,sk,fx,f=check_files(files,levels=True)
    assert not f and (len(d),len(sk),len(fx))==(OLD,224,356)
    for path,key in TABLES.items():
        assert unpack(archive_members(files[RESIDENT]),key)==files[path]
    assert files[ITEM_PATH]==(a.game/ITEM_PATH).read_bytes()
    def recipes(arc):
        return rows(unpack(archive_members(arc),DECO_CREATE),0x3f800000,RECIPE_FORMAT)
    shop=recipes(files[SMITHY])
    with zipfile.ZipFile(a.base) as z:
        assert set(z.namelist())-REMOVED==files.keys() and not REMOVED.intersection(files)
        plugins=[p for p in files if p.startswith(PLUGINS)]
        assert len(plugins)==13 and all(files[p]==z.read(p) for p in plugins)
        assert shop==[r for r in recipes(z.read(SMITHY)) if r[0]<FIRST]
        assert fx==rows(z.read(EFFECT),0x42080000,'<I14B')[:356]
        lang_path=messages(files,'chS','skillData')[0]
        original_labels=messages({lang_path:z.read(lang_path)},'chS','skillData')[3]
        original=rows(z.read(SKILL),0x42080000,'<IB7H')[:224]
        before=rows(z.read(DECO),0x41aa6666,'<BBbBb')[:OLD]
    ranks={}
    for t,row in enumerate(original):
        ids=list(dict.fromkeys(e for e in row[-4:] if e))
        assert sk[t][:2]==row[:2] and labels(sk,t)==tuple(ids+[0]*(7-len(ids)))
        if ids:ranks[t]=ids
    assert Counter(map(len,ranks.values()))=={1:164,2:49,3:8}
    actual={i for i,(_,t,*_) in enumerate(d,2638) if t}
    assert len(actual)==404 and actual=={r[0] for r in shop}
    assert Counter(d[i-2638][0] for i in actual)=={1:203,2:119,3:82}
    assert Counter(d[i-2638][1] for i in DEVIANTS)==Counter(range(144,180))
    assert len({d[i-2638][1] for i in actual if i>=3171})==42
    for i in actual:
        s,t,*_=before[i-2638]
        assert d[i-2638]==(s,t,min(s,len(ranks[t])),0,0)
    assert all(d[i-2638]==(0,0,0,0,0) for i in RETIRED)
    assert all(r[4]==r[0]-90 for r in shop if 3081<=r[0]<=3170)
    assert not RETIRED.intersection(k for r in shop for k in r[2::2])
    for lang in ('chT','chS'):
        trees,texts,names=(messages(files,lang,tag)[3] for tag in ('skillTypeData','skillData','itemData'))
        assert len(names)==2*FIRST+1 and all(names[2*i:2*i+2]==['dummy','dummy'] for i in RETIRED)
        for t,seq in ranks.items():
            for lv,e in enumerate(seq,1):
                assert fx[e][0]==e and texts[2*e].endswith(f' Lv{lv}') and texts[2*e+1].strip(),(lang,t,e)
        for i in actual:
            s,t,lv,*_=d[i-2638]
            assert names[2*i+1].split('<COL')[0].strip()==f'{trees[2*t]} Lv+{lv}'
            if i in DEVIANTS: assert names[2*i]==trees[2*t].replace('･','')+f'珠【{s}】'
    def report(suffix):return a.mod.with_name(a.mod.stem+'-'+suffix)
    with report('工房与珠子.csv').open(encoding='utf-8-sig',newline='') as fp:
        header,*items=csv.reader(fp)
        for j,(r,line) in enumerate(zip(shop,items,strict=True)):
            i=r[0]
            assert line[:5]==[str(1+j//8),str(i),names[2*i],str(d[i-2638][0]),names[2*i+1].split('<COL')[0].strip()]
        assert Counter(r[-1] for r in items)=={'GU':242,'复合包':126,'二名':18,'真二名':18}
    with report('技能对照.csv').open(encoding='utf-8-sig',newline='') as fp:
        header,*skills=csv.reader(fp)
        assert len(skills)==286 and all(r[7]==original_labels[int(r[8])*2] and r[5]==texts[int(r[8])*2] for r in skills)
    assert report('安装说明.txt').read_bytes()==files['README.txt']
    print('Tables: 221 trees / 286 native ranks; 242 GU + 36 condensed + 126 compound; 158 duplicates retired, no Z or extra slots')
    return d,sk,fx,shop


def exercise(g,sk,fx,d,c,run,equip,base,h,p,out,mgr,draws,cursor,menu):
    g.put(0x1853f3c,1);g.put(0x1856b18,mgr);g.put(mgr+0x50,base+0x3800)
    def active():
        return [(e,t,lv) for e,t,*_,lv in struct.iter_unpack('<HH8b',c.mem_read(out+4,77*12)) if t]
    def reg(n,v): c.reg_write(arm.UC_ARM_REG_R0+n,v)
    def get(n): return c.reg_read(arm.UC_ARM_REG_R0+n)
    def stat(actor=p):
        run(0xe23c8,h,actor,0,0);run(0xe3ff8,h,actor)
        return g.half(h+826),g.half(h+828)
    extended=len(sk)>256
    dual=len(sk)==256
    count=0
    for i,t,lv,weapon,ids in equipped_jewels(c,run,equip,base,mgr,d[:OLD],{}):
        count+=1
        effect=labels(sk,t)[lv-1]
        assert struct.unpack('<Hbx',c.mem_read(base+0x2800,4))==(t,lv)
        assert active()==[(effect,t,lv)],(i,t,lv,active())
        assert not ids or ids==(effect,),(i,ids)
        if i>=2991: assert ids==(() if t==205 or not effect else (effect,)),(i,t,ids)
    assert count==(268 if extended else 404)
    inactive={i for i,r in enumerate(d[:OLD],2638) if not any(r)}
    assert RETIRED<=inactive
    for i in inactive | {3331,4847,10043,16000,65535}:
        assert not equip([i]) and not active(),i
        c.mem_write(base+0x4000,struct.pack('<3H',i,i,i));c.mem_write(base+0x402a,bytes(6))
        run(0x3c2d34,0,base+0x4020,base+0x4000,3)
        assert c.mem_read(base+0x402a,6)==bytes(6),i
    print(f'ARM: {count} jewels with 0..3 open slots; retired IDs rejected on all three sockets and inactive')
    work=base+0x66000
    for t in range(len(sk)):
        reg(5,base+0x5000+t*24);g.run(0x632308,until=0x632378)
        g.run(0x632398,work,until=0x6324a8)
        levels=list(struct.iter_unpack('<BxH',c.mem_read(work,4*get(10)))) if get(10) else []
        assert levels==[(k,e)for k,e in reversed(list(enumerate(labels(sk,t),1)))if e],(t,levels)
        if not levels or t>=224:continue
        for value in (-5,0,1,2,3,4,127):
            equip([],0,t|((value&255)<<16))
            lv=min(value,levels[0][0])
            assert active()==([(labels(sk,t)[lv-1],t,lv)] if lv>0 else []),(t,value,active())
    setup_actor(g,c,base,p)
    for n in range(8):
        lv=min(n,3)
        ids=equip([2667]*n)
        assert ids==((32-lv,) if lv else ()) and stat()==stat(0)==(100+(0,10,15,20)[lv],0),(n,ids,stat())
        equip([2762]*n);assert stat()==(100,lv*10),(n,stat())
    for n in (1,2,3):
        equip([2666+n]);assert stat()==(100+(0,10,15,20)[n],0)
        equip([2761+n]);assert stat()==(100,10*n)
    for t,values in [(19,(115,123,131,131)),(20,(120,150,150,150))]:
        for n,v in enumerate(values,1):
            equip([],0,t|(n<<16));c.mem_write(h+346,struct.pack('<H',99))
            run(0xe1bbc,h,0,0);run(0xe2f50,h,0,0,0);run(0xe3750,h,0,0)
            assert g.half(h+(838 if t==19 else 820))==v
    for item in ((2766,3214) if extended else (2765,2766,3215 if dual else 3213)):
        gear=[item]*(3 if dual and item==2765 else 1)
        assert equip(gear)==((316,) if item>=3213 else (146,))
        for flag,stop in ((32,0x17897c),(1,0x178948)):
            for hz in (44,45,70):
                reg(4,work);reg(5,3);reg(6,work+256);reg(8,p);g.put(p+0x2b70,100)
                g.put(work+48,flag);c.mem_write(work+256,bytes([hz,1,hz]));g.run(0x17888c,until=stop)
                assert get(5)==3+50*(hz>=45),(item,flag,hz,get(5))
    for item in ((2774,) if extended else (2773,2774)):
        assert equip([item]*(3 if dual and item==2773 else 1))==(150,)
        reg(4,work);reg(6,work+512);reg(8,p);g.run(0x178a8c,until=0x178af4)
        assert abs(struct.unpack('<f',c.mem_read(work+512,4))[0]-1.4)<1e-5
    assert equip([2667],0,18|(251<<16))==(31,) and stat()==(110,0)
    secret,charm_boost=(3241,3244) if extended else (3242,3245)
    assert equip([secret],0,18)==(326,)
    for gear,atk in (([secret],120),([charm_boost],115),([secret,charm_boost],120)):
        equip(gear,0,18|(1<<16));assert stat()==(atk,0),(gear,stat())
    assert equip([3303,3303])==(344,) and equip([3308])==(344,)
    assert equip([3304,3306] if extended else [3305,3307] if dual else [3301,3302])==(341,342)
    sniper=3329 if extended else 3330
    assert equip([sniper])==() and equip([sniper],4)==(354,)
    assert [equip([i],4) for i in (3325,3326,3327)]==[(351,),(352,),(353,)]
    assert equip([2668,3031])==(274,) and stat()==(120,0)
    assert equip([2669,3031])==(29,274) and stat()==(120,0)
    print('ARM: detail widget, all 221 trees, native attack / affinity / weakness / crit, secret arts, talisman and compounds passed')

    armor_pages(g,sk,fx,d,c,run,equip,h,p,out,mgr,draws,cursor,menu,active,stat)


def armor_pages(g,sk,fx,d,c,run,equip,h,p,out,mgr,draws,cursor,menu,active,stat,world_points=False):
    dual=len(sk)==256;extended=len(sk)>256
    # Five real part slots, mock only their virtual armor skill getters.
    vt=g.calloc(1,0x158);obj=g.alloc(4);g.put(obj,vt);a,b=g.alloc(4),g.alloc(4)
    def armor(_,part,*args):
        nonlocal piece
        piece=pieces.get(part,[])
        return obj if piece else 0
    piece=[];pieces={}
    g.stub(0x13f03c,armor);g.put(vt+0x148,a);g.put(vt+0x14c,b)
    g.stub(a,lambda _,i,*args:piece[i][0] if i<len(piece) else 0)
    g.stub(b,lambda _,i,*args:piece[i][1]&0xffffffff if i<len(piece) else 0)
    for i in range(1,6):
        part=h+20+44*i;g.put(part+4,i);pieces[part]=[(18,1),(70,2),(19,-4)]
        if world_points:
            equip([2667]);assert stat()==(115,10),(i,stat(),active())
            pieces[part]=[(71,5)]
            assert equip([2765])==(146,)
        else:
            equip([2667]);assert stat()==(115,20) and all(t!=19 for _,t,_ in active()),(i,stat(),active())
        if (dual or extended) and not world_points:
            equip([10044]*7);assert stat()==(110,20),(i,active(),stat())
            pieces[part]=[(71,1)]
            assert equip([10061])==((146,) if extended else ())
        pieces[part]=[(203,1)]
        assert equip([0]*6+[2667])==((29,) if world_points else (30,)) and equip([0]*3+[2667])==(31,)
        if world_points:
            equip([0]*6+[10044]);assert stat()==(106,0)
            if d[10044-2638][2]==1:
                assert equip([0]*6+[3249])==(329,)
                for score,expect in ((-4,343),(14,343),(15,344)):
                    pieces[part]=[(216,score),(94,3)]
                    equip([0]*(3*i)+[3303])
                    assert (expect,216,expect-342) in active(),(i,score,active())
                    equip([]);assert (0 if score<0 else 343 if score<15 else 344,216,score) in active()
        pieces.clear();g.put(part+4,7)
    trees=[1,2,3,4,5,6,7,8,9,10,13,14,15,16,17,18,19,20,21,22,23]
    if dual or extended:trees=[4,5,6,9,10,13,14,16,17,18,19,20,21,22,23,24,25,34,35,70,82]
    singles={t:i for i,(s,t,*_) in enumerate(d[:OLD],2638) if s==1 and t}
    gear=[singles[t] for t in trees]
    parts=[[1,2],[3,7],[8],[15],[26]] if dual or extended else [[24,25],[26,34],[35],[36],[37]]
    level=10 if world_points else 3 if dual else 1
    for i,skills in enumerate(parts,1):
        part=h+20+44*i;g.put(part+4,i);pieces[part]=[(t,level) for t in skills]
    g.put(out+0x408,0x12345678)
    for n in (30,31):
        ids=equip(gear,0,38|(39<<8)|(level<<16)|(level<<24))
        assert len(ids)==30 and len(active())==n,(n,ids,active())
        assert not run(0xe0e54,h,30) and run(0xe0e54,h,29)==ids[29]
        assert bool(run(0x2864c4,p,sk[82][5] if dual or extended else 90))==(n==30)
        draws.clear();run(0x5801a8,menu);assert draws[7,23]==30
        assert [draws[7,i+2] for i in range(10)]==[e*2 for e in ids[:10]]
        for direction,order in [(0x40,range(30)),(0x10,range(29,-1,-1))]:
            c.mem_write(cursor+13,bytes([29 if direction==0x40 else 0,30]))
            for selected in order:
                run(0x54ee98,cursor,direction);draws.clear();run(0x6307c4,menu,h-4,1,0)
                assert c.mem_read(cursor+13,2)==bytes([selected,30]) and draws[22,13]==30,(n,direction,selected,c.mem_read(cursor+13,2),draws[22,13])
                start=selected//10*10
                assert [draws[22,i+2]for i in range(10)]==[e*2 for e in ids[start:start+10]]
                assert (draws[20,1],draws[20,2])==(ids[selected]*2,ids[selected]*2+1)
        assert g.get(out+0x408)==0x12345678
        if world_points:
            mixed=gear.copy();mixed[trees.index(18)]=0
            equip(mixed,0,38|(39<<8)|(10<<16)|(10<<24));atk,affinity=stat()
            mixed[trees.index(18)]=10044
            ids=equip(mixed,0,38|(39<<8)|(10<<16)|(10<<24))
            assert len(ids)==30 and stat()==(atk+3*(n==30),affinity),(n,active(),stat())
            if n==30:
                assert active()[29]==(31,224,d[10044-2638][2])
                c.mem_write(cursor+13,bytes([29,30]));draws.clear();run(0x6307c4,menu,h-4,1,0)
                assert draws[22,11]==draws[20,1]==2*sk[224][5]
            assert g.get(out+0x408)==0x12345678
        pieces[part].append((79,11 if world_points else 2))
    g.put(mgr+0x400+100,1);run(0x5801a8,menu);run(0x6307c4,menu,h-4,1,0)
    assert draws[20,1]==draws[22,2]==0;g.put(mgr+0x400+100,len(fx))
    for i in range(1,6):g.put(h+24+44*i,7)
    assert not equip([]) and stat()==(100,0)
    print('ARM: all five armor slots, 30 active vs 31 candidates, page cursors, preview and reset passed')


def verify(a):
    with zipfile.ZipFile(a.mod) as z:
        assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
        files={k:z.read(k) for k in z.namelist()}
    d,sk,fx,shop=data(a,files)
    charms(replay(a.game,files[PATCH]),d,sk,FIRST-1,levels=True)
    expected=unpack(archive_members(source(a.inputs/'复合珠子.zip',COMPOUND)[RESIDENT]),ITEM)
    g=check_sdk(a.game,a.mod.parent,files,expected,[],None,retired=RETIRED)
    check_pages(g.cpu,sk,d,fx,check_levels=partial(exercise,g,sk,fx,d))
    monsters,ids=monster_items(a.inputs,files)
    external={k for r in shop for k in r[2::2] if k>=FIRST}
    assert len(external)==41 and external<=ids and sum(max(r[2::2])>=FIRST for r in shop)==21
    check_sdk(a.game,a.mod.parent,files|monsters,expected,[],None,ids,RETIRED)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('mod',type=Path);ap.add_argument('base',type=Path)
    ap.add_argument('--game',type=Path,default='local/game');ap.add_argument('--inputs',type=Path,default='local/inputs')
    verify(ap.parse_args())
