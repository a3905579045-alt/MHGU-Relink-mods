"""Run the C build against the original GU executable and the bundled Forge hooks, offline."""
import argparse, csv, hashlib, json, struct, zipfile
from functools import partial
from pathlib import Path
from unicorn import arm_const as arm
from build_ice import (BASE, ICE, ITEM_DIR, N, OLD, FIRST, DECO, EFFECT, SKILL, RESIDENT, PATCH, messages)
from verify_mod import equipped_jewels
from verify_z30 import rows, charms, combat, forge, replay, check_files, check_pages


def labels(sk,t):
    row=sk[t]
    return row[5:]+row[2:5]


def files_check(path,base,files):
    assert hashlib.sha256(base.read_bytes()).hexdigest()==BASE
    deco,sk,fx,frontier=check_files(files,levels=True)
    with zipfile.ZipFile(base) as z:
        assert list(files)==z.namelist()
        changed={PATCH,DECO,SKILL,EFFECT,RESIDENT,'README.txt'}
        changed.update(messages(files,l,'itemData')[0] for l in ('chS','chT'))
        for k,v in files.items():
            if k.startswith(ITEM_DIR) and k.endswith('.json'):
                old,new=json.loads(z.read(k)),json.loads(v)
                for a,b in zip(old['items'],new['items'],strict=True):
                    if not 3255<=a['id']<=3288 and a['id']!=16000:
                        a['description']=b['description']
                assert old==new,k
            elif k not in changed: assert v==z.read(k),k
        before=rows(z.read(DECO),0x41aa6666,'<BBbBb')
        assert rows(z.read(EFFECT),0x42080000,'<I14B')==fx[:384]
        original=rows(z.read(SKILL),0x42080000,'<IB7H')
    assert len(deco)==len(before)==OLD+3*N
    ranks={}; ids=set()
    for i,(a,b) in enumerate(zip(sk,original,strict=True)):
        assert a[:2]==b[:2]
        seq=labels(sk,i); actual=[k for k in seq if k]
        assert seq==tuple(actual+[0]*(7-len(actual)))
        assert [k for k in actual if k<384]==list(dict.fromkeys(k for k in b[-4:] if k))
        if not actual: continue
        assert not ids.intersection(actual) and len(actual)==len(set(actual)); ids.update(actual)
        if i in ICE: assert len(actual)==len(ICE[i][1])
        ranks[i]=len(actual)
    assert len(ranks)==244 and {k for k in ids if k>=384}==set(range(384,len(fx)))
    items={}
    for i,(a,b) in enumerate(zip(before,deco)):
        assert a[:2]==b[:2] and a[3]==b[3]
        ident=2638+i if i<OLD else FIRST+(i-OLD)%N
        for t,s,v in zip(b[1::2],a[2::2],b[2::2]):
            if not t:assert v==0;continue
            req=a[0] if i<OLD and t in ICE else {3:1,5:1,6:1,10:1,15:2,20:3}[s]
            assert v==min(ranks[t],req) and v>0
            items.setdefault(ident,[]).append((t,v))
    assert len(items)==7275 and max(map(len,items.values()))==6
    for lang in ('chT','chS'):
        trees,texts,names=(messages(files,lang,tag)[3] for tag in ('skillTypeData','skillData','itemData'))
        for t,cap in ranks.items():
            if t in ICE: assert trees[t*2]==texts[2*labels(sk,t)[0]].split(' Lv')[0]
            for lv,e in enumerate(labels(sk,t)[:cap],1):
                assert fx[e][0]==e and texts[e*2].endswith(f' Lv{lv}') and texts[e*2+1].strip(),(lang,t,e)
        for i,terms in items.items():
            assert all(f'{trees[2*t]} Lv+{lv}' in names[2*i+1] for t,lv in terms),(lang,i)
    for suffix,count in [('技能对照',len(ids)),('工房与珠子',7117)]:
        with path.with_name(path.stem+'-'+suffix+'.csv').open(encoding='utf-8-sig',newline='') as f:
            table=list(csv.reader(f));assert len(table)==count+1
            if count==7117:
                for r in table[1:]:
                    i=int(r[1]);assert r[2]==names[i*2] and r[4]==names[i*2+1].split('<COL')[0].strip().replace('\n','  ')
    assert path.with_name(path.stem+'-安装说明.txt').read_bytes()==files['README.txt']
    print('Tables:',len(ranks),'trees,',len(ids),'ranks,',len(items),'IDs; unchanged recipes, plugins, gear IDs & costs')
    return deco,sk,fx,frontier


def battle_rows(c,out,sk,world_points):
    result=[]
    for effect,t,*_,total in struct.iter_unpack('<HH8b',c.mem_read(out+4,77*12)):
        if not t:continue
        if world_points and t>=224:
            cap=sum(bool(e) for e in labels(sk,t))
            total=min(cap,total//(10 if cap==1 else 5))
        result.append((effect,t,total))
    return result


def tests(g,update,sk,fx,d,f,c,run,equip,base,h,p,out,mgr,draws,cursor,menu,dual=None,world_points=False):
    g.put(0x1853f3c,1);g.put(0x1856b18,mgr);g.put(mgr+0x50,base+0x3800)
    def active():
        return battle_rows(c,out,sk,world_points and d[10044-2638][2]!=1)
    def show(ids,selected=0):
        draws.clear();run(0x5801a8,menu);assert draws[7,23]==len(ids)
        expected=[labels(sk,t)[lv-1]*2 for e,t,lv in active()[:len(ids)]]
        assert [draws[7,i+2] for i in range(min(10,len(ids)))]==expected[:10],(draws,expected)
        draws.clear(); c.mem_write(cursor+13,bytes([selected]));run(0x6307c4,menu,h-4,1,0)
        start=selected//10*10
        assert draws[22,13]==len(ids) and [draws[22,i+2]for i in range(min(10,len(ids)-start))]==expected[start:start+10],(selected,draws,expected)
        if ids:assert (draws[20,1],draws[20,2])==(expected[selected],expected[selected]+1)
    def stat(actor=p):
        run(0xe23c8,h,actor,0,0);run(0xe3ff8,h,actor)
        return g.half(h+826),g.half(h+828)
    def defense(base_def=100):
        c.mem_write(h+346,struct.pack('<H',base_def-1))
        run(0xe1bbc,h,0,0);run(0xe2f50,h,0,0,0);run(0xe3750,h,0,0)
        return (g.half(h+820),*struct.unpack('<6h',c.mem_read(h+838,12)))
    def skill(t,n):
        cap=len(ICE[t][1])
        if dual:
            jewel=dual[t];size,t,*_=d[jewel-2638]
            ids=equip([jewel]*n if size==1 else [jewel,0,0]*min(n,7))
        else:ids=equip([],0,t|(n<<16))
        assert len(ids)==1 and active()==[(ids[0],t,min(n,cap))],(t,n,ids,active())
        show(ids)
    def reg(n,v):c.reg_write(arm.UC_ARM_REG_R0+n,v)
    def get(n):return c.reg_read(arm.UC_ARM_REG_R0+n)
    def vf(n,v):c.reg_write(arm.UC_ARM_REG_S0+n,struct.unpack('<I',struct.pack('<f',v))[0])
    def floating(n,v):
        result=struct.unpack('<f',struct.pack('<I',c.reg_read(arm.UC_ARM_REG_S0+n)))[0]
        assert abs(v-result)<1e-4,(active(),n,v,result)
    def step(a,z):g.run(a,until=z,count=10000)
    work=base+0x66000; zone=work+256; value=work+512
    if not dual:
        count=0
        for item,t,points,weapon,ids in equipped_jewels(c,run,equip,base,mgr,d,f):
            count+=1
            expected=f.get(item,{t:points})
            gear=dict(struct.iter_unpack('<Hbx',c.mem_read(base+0x2800,len(expected)*4)))
            details=active()
            assert expected==gear=={tree:lv for _,tree,lv in details},(item,gear,expected,details)
            for effect,tree,lv in details:
                native=next(e for e in reversed(labels(sk,tree)[:lv]) if e<384)
                assert effect==native,(item,tree,lv,effect,native)
            assert tuple(e for e,_,_ in details[:len(ids)])==ids,(item,ids,details)
        assert count==7275
        print('ARM:',count,'single jewels at 0..3 slots, shadow IDs, per-piece levels and filtered effect IDs passed')
        equip([])
        combat(g,update,c,run,equip,base,h,p,out,mgr,levels=True)
    # GU's level-detail panel constructs a descending 7-row table and removes empty tiers.
    for t in range(len(sk)):
        reg(5,base+0x5000+t*24);step(0x632308,0x632378)
        g.run(0x632398,work,until=0x6324a8)
        levels=list(struct.iter_unpack('<BxH',c.mem_read(work,4*get(10)))) if get(10) else []
        assert levels==[(k,e)for k,e in reversed(list(enumerate(labels(sk,t),1)))if e],(t,levels)
    for n in range(10):
        item=dual[18] if dual else 2667
        ids=equip([item]*n); show(ids);rank=min(n,7)
        assert stat()==stat(0)==(100+3*rank,5*(rank>=4))
        if n:
            reg(9,out);actual=g.run(0x631efc,mgr+0x400,ids[0],until=0x631f04)
            assert actual==labels(sk,d[item-2638][1])[rank-1]
    for n in range(1,9):
        skill(70,n);assert stat()==(100,(5,10,15,20,25,30,40,40)[n-1])
        skill(19,n);assert defense()==(100,(105,110,115,125,128,143,145,145)[n-1])+((0 if n<4 else 3 if n<6 else 5),)*5
        for base_def in (220,375,500,780,915):
            multiplier=(100,100,105,105,108,108,110,110)[n-1]
            flat=(5,10,10,20,20,35,35,35)[n-1]
            assert defense(base_def)[1]==base_def*multiplier//100+flat,(base_def,n,defense(base_def))
    for n in range(1,5):
        skill(20,n);assert defense()[:2]==((115,130,150,150)[n-1],100)
        for t in range(21,26):
            skill(t,n);v=[0]*5;v[t-21]=(6,12,20,20)[n-1]
            assert defense()==(100,100+10*(n>=3),*v)
    if not dual:
        equip([2673]*3+[2675]*3+[2677]*3+[2679]*3+[2681]*3,0,19|(7<<16));assert defense()==(100,195,25,25,25,25,25)
    for t,elem in enumerate([1,2,3,5,4],27):
        assert not equip([],0,t|1<<16)
        g.put(h+338,elem);g.put(work,elem)
        for n,expect in enumerate([33,36,40,41.5,43,46,46],1):
            skill(t,n);c.mem_write(value,struct.pack('<f',30));g.run(0xe690c,h,0,0,work,value)
            assert abs(struct.unpack('<f',c.mem_read(value,4))[0]-expect)<1e-4
        g.put(h+338,0)
    print('ARM: detail thresholds, menu and preview, all attack, affinity, defense, HP, resistance & weapon-element levels passed')
    def weak(bonus):
        for shot,flag,stop in [(0,32,0x17897c),(1,1,0x178948)]:
            for hz in [44,45,70]:
                reg(4,work);reg(5,3);reg(6,zone);reg(8,p);g.put(p+0x2b70,100)
                g.put(work+48,flag);c.mem_write(zone,bytes([hz,1,hz]));step(0x17888c,stop)
                assert get(5)==3+bonus*(hz>=45),(active(),shot,hz,get(5))
    def critical(ratio):
        reg(4,work);reg(6,value);reg(8,p);step(0x178a8c,0x178af4)
        assert abs(struct.unpack('<f',c.mem_read(value,4))[0]-ratio)<1e-5 and c.mem_read(work+84,1)==b'\x02'
    for n in range(1,5):
        skill(71,n);weak((10,15,30,30)[n-1]);skill(75,n);critical((1.30,1.35,1.4,1.4)[n-1])
        skill(40,n)
        for drawing in (0,1):
            reg(7,p);reg(5,3);reg(9,drawing);step(0x2b7bf0,0x2b7c0c)
            assert get(5)==3+drawing*(30,60,100,100)[n-1]
        skill(80,n);reg(4,p);vf(18,10);step(0x29de00,0x29de54);floating(16,min(10+n,13))
        skill(118,n);reg(4,p);step(0x2a3ab4,0x2a3b28);floating(16,120/min(4,n+1))
        skill(78,n);reg(4,p);vf(20,-100);step(0x2a5dac,0x2a5e18);floating(0,(-85,-70,-50,-50)[n-1])
        reg(4,p);vf(16,-100);step(0x2a6140,0x2a61ac);floating(16,(-85,-70,-50,-50)[n-1])
    for n in range(1,7):
        skill(79,n);reg(4,p);reg(5,0);vf(16,-100);step(0x2a5edc,0x2a6080);floating(0,-100+10*min(n,5))
        skill(87,n);reg(9,p);reg(7,100);step(0x177ca0,0x177d0c);assert get(7)==110+10*min(n,5)
        for a,z,r in [(0x2b75a8,0x2b7610,4),(0x2b7650,0x2b76b8,6)]:
            reg(5,p);reg(r,50);step(a,z);assert get(0)==55+5*min(n,5)
        skill(88,n);reg(9,p);reg(4,100);step(0x177d2c,0x177d8c);assert get(4)==110+10*min(n,5)
    skill(107,1);reg(5,p);reg(6,work);reg(8,34);vf(16,100);g.run(0x177444,p,199,until=0x177478);floating(16,130)
    def healing(bonus):
        for a,z,regnum in [(0x17934c,0x179380,9),(0x29d018,0x29d048,4),(0x2e5680,0x2e56b0,4)]:
            reg(regnum,p);vf(16,100);step(a,z);floating(16,100+bonus)
        reg(4,p);vf(16,100);g.run(0x2a3ca0,p,211,until=0x2a3cc8);floating(16,10000/(100+bonus))
        for hp in (1,5,27,100):
            reg(4,p);reg(5,hp);step(0x2a4850,0x2a4888);assert get(5)==hp+hp*bonus//100
    def hunger(drain):
        reg(4,p);vf(16,0);step(0x2a5a9c,0x2a5b70);floating(16,drain)
    for n in range(5):
        if n:skill(117,n)
        else:equip([])
        healing(10*min(3,n))
        if not dual:
            equip([],0,117|(185<<8)|(n<<16)|(1<<24));healing(25 if n<3 else 30)
        if n:skill(121,n)
        else:equip([])
        hunger((1,2/3,0.5,0,0)[n])
        if not dual:
            equip([2883],0,121|(n<<16));hunger(0.5 if n<3 else 0)
    # Exercise both ends of every 25% band in GU's item-consumption roll.
    slot=g.get(p)+0x3ac;before=g.get(slot);saved=[];notice=g.alloc(4)
    g.stub(notice,lambda *args:saved.append(args[:3]));g.put(slot,notice)
    for n in range(6 if dual else 5):
        if n==5:equip([dual[124]]*3,0,124|((10 if world_points else 1)<<16))
        elif n:skill(124,n)
        else:equip([])
        chance=25 if n==5 else 25*min(n,3)
        for roll in range(100):
            saved.clear();c.mem_write(p+0x2522,struct.pack('<H',roll+100))
            reg(4,p+0x2520);reg(7,p);reg(8,65535);step(0x2fb018,0x2fb098)
            assert saved==([(p,1,92)] if roll<chance else []),(n,roll,saved)
    g.put(slot,before)
    print('ARM: five recovery paths, compound healing, hunger intervals and all 100 consumption rolls passed')
    # Simulate GU's status-bit virtual method only, not the stat routines.
    state=0;virtual=g.get(p)+0x1b0;old=g.get(virtual);stub=g.alloc(4)
    g.stub(stub,lambda actor,unused,flag,hi:int(flag==state and not hi and state!=0));g.put(virtual,stub)
    for n in range(1,9):
        skill(94,n);state=0;assert stat()==(100,0);state=0x04000000
        assert stat()==(100+4*min(n,7),(5,5,7,7,10,15,20,20)[n-1]),(n,stat())
        skill(95,n);state=0;assert stat()==(100,0);state=0x08000000;assert stat()==(100+(5,10,20)[min(n,3)-1],0)
        skill(100,n);state=0;assert stat()==(100,0);g.put(p+5082,120);assert stat()==(100+5*min(n,5),0)
        g.put(p+5082,0)
    g.put(virtual,old)
    print('ARM: melee/shot weak zones, positive crit, draw, stamina, red recovery, KO, drain, jump, rage, peak & red HP passed')
    if dual:
        # Mixed loadouts must return to GU math even at a higher Iceborne tier.
        def mix(t,points=3):
            if world_points:points=5*(points+1)
            assert equip([dual[t],0,0]*3,0,t|(points<<16))
        mix(71);weak(50);mix(75);critical(1.40)
        mix(117);healing(25);mix(121,1);hunger(0.5)
        mix(78);reg(4,p);vf(20,-100);step(0x2a5dac,0x2a5e18);floating(0,-50)
        mix(79,1);reg(4,p);reg(5,0);vf(16,-100);step(0x2a5edc,0x2a6080);floating(0,-75)
        mix(80);reg(4,p);vf(18,10);step(0x29de00,0x29de54);floating(16,20)
        mix(87);reg(9,p);reg(7,100);step(0x177ca0,0x177d0c);assert get(7)==110
        mix(88);reg(9,p);reg(4,100);step(0x177d2c,0x177d8c);assert get(4)==120
        mix(107);reg(5,p);reg(6,work);reg(8,34);vf(16,100);g.run(0x177444,p,199,until=0x177478);floating(16,110)
        for n in (1,2):
            mix(118,n);reg(4,p);step(0x2a3ab4,0x2a3b28);floating(16,120/(2**n))
            for t in range(21,26):
                mix(t,n);v=[0]*5;v[t-21]=(15,20)[n-1];assert defense()==(100,100,*v)
            for t,elem in enumerate([1,2,3,5,4],27):
                g.put(h+338,elem);g.put(work,elem);mix(t,n)
                c.mem_write(value,struct.pack('<f',30));g.run(0xe690c,h,0,0,work,value)
                assert struct.unpack('<f',c.mem_read(value,4))[0]==(35.5,39)[n-1]
                g.put(h+338,0)
        print('ARM: mixed GU combat values, elements, healing and stamina passed')
        return
    for spread in range(1,4):
        for n in range(8):
            for w in (0,4):
                equip([],w,222|(18<<8)|(spread<<16)|(n<<24))
                bonus=max(n*3,5*(spread+1))
                assert stat()==(100+bonus,5*int(n>=4 and bonus==3*n)),(w,n,spread,active(),stat())
    assert equip([3031,2667])==(274,) and stat()==(120,0)
    equip([3031]+[2667]*7);assert stat()==(121,5)
    equip([3021,2762]);assert stat()==(100,30)
    equip([3021]+[2762]*7);assert stat()==(100,40)
    assert equip([3066,2773])==(281,);critical(1.4)
    assert equip([3213,2765])==(316,);weak(50)
    for t in (227,231):
        equip([2773],0,t|1<<16);critical(1.4)
    for n in range(1,8):
        equip([2667]*n,0,230|1<<16);assert stat()==(120,0)
    assert equip([3303])==(343,) and equip([3303,3303])==(344,)
    assert equip([3301,3302])==(341,342)
    assert equip([2667],0,18|(251<<16))==(31,) and stat()==(103,0)
    assert equip([3242],0,18)==(326,)
    for n in range(1,8):
        for gear,level in [([3242],n+2),([3245],n*2),([3242,3245],n*2+2)]:
            equip(gear,0,18|n<<16);assert stat()[0]==100+min(level,7)*3,(gear,n,active())
    assert len(equip([3331]))==6
    gear=[4565,4572,4574,4593,4602,4606,4608,4663,4619,4622,4623,4646,4763,4784,2666]
    g.put(out+0x408,0x12345678)
    for n in (30,31):
        ids=equip(gear,0,18|(6<<16)|(0x01000900 if n==31 else 0))
        assert len(ids)==30 and (361 in ids)==(n==30) and bool(run(0x2864c4,p,361))==(n==30)
        assert not run(0xe0e54,h,30) and run(0xe0e54,h,29)==ids[29]
        show(ids,29)
        for direction,order in [(0x40,range(30)),(0x10,range(29,-1,-1))]:
            c.mem_write(cursor+13,bytes([29 if direction==0x40 else 0]))
            for selected in order:
                run(0x54ee98,cursor,direction)
                assert c.mem_read(cursor+13,2)==bytes([selected,30]),(direction,selected,c.mem_read(cursor+13,2))
                show(ids,selected)
        assert g.get(out+0x408)==0x12345678
    g.put(mgr+0x400+100,1);run(0x5801a8,menu);run(0x6307c4,menu,h-4,1,0)
    assert draws[20,1]==draws[22,2]==0;g.put(mgr+0x400+100,len(fx))
    show(equip([]));assert stat()==(100,0)
    # Simulate the two virtual armor getters, not the skill aggregation or filters.
    vt=g.calloc(1,0x158);obj=g.alloc(4);g.put(obj,vt);a,b=g.alloc(4),g.alloc(4)
    g.stub(0x13f03c,lambda _,part,*rest:obj if part==loc-4 else 0)
    g.put(vt+0x148,a);g.put(vt+0x14c,b)
    g.stub(a,lambda _,i,*args:piece[i][0] if i<len(piece) else 0)
    g.stub(b,lambda _,i,*args:piece[i][1]&0xffffffff if i<len(piece) else 0)
    for i in range(1,6):
        loc=h+24+44*i;g.put(loc,i)
        for piece,want in [([(18,2),(70,4),(19,-1)],(112,25)), ([(18,12),(70,-5)],(121,5)), ([(18,1),(18,2)],(115,5))]:
            ids=equip([2667],0,18|(1<<16));show(ids);assert stat()==want and all(t!=19 for _,t,_ in active())
        g.put(loc,7)
    assert not equip([]) and stat()==(100,0)
    print('ARM: armor slots, compounds, charm multipliers, negatives, all 30 cursor rows, 31st excluded, missing labels and reset passed')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('mod',type=Path);ap.add_argument('base',type=Path)
    ap.add_argument('--game',type=Path,default='local/game');a=ap.parse_args()
    with zipfile.ZipFile(a.mod) as z:
        files={k:z.read(k) for k in z.namelist()}
        assert len(files)==len(z.namelist())
    d,sk,fx,f=files_check(a.mod,a.base,files)
    charms(replay(a.game,files[PATCH]),d,sk,max(f),levels=True)
    g,update=forge(a.game,files,a.mod.parent)
    check_pages(g.cpu,sk,d,fx,check_levels=partial(tests,g,update,sk,fx,d,f))
