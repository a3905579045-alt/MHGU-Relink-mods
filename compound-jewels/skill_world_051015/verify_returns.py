"""Replay the GU decoration controller with both SDK boxes and MHXR JSON, never a live save."""
import json, struct, tempfile, zipfile
from collections import Counter
from pathlib import Path
from verify_item_box import BoxGame, FILE, PUT, QUANTITY
from verify_equipment_box import EquipmentGame
from verify_equipment_registry import EQUIPMENT_HOOKS, ARMOR_SERIES_FNS, cstr, install_fake_heap, make_table_obj
from verify_compat import SMITHY, load_smithy, ITEM_DIR, ITEM_PATH, PATCH, PLUGINS, find_service, replay_image, runtime_items
from verify_z30 import DECO, rows


# Reproduce the 104 IDs from the December 21 conflict log, not the monsters' actual data.
MATERIALS = [dict(id=i, icon_type=9, sell_price=4600, name={'chS':f'测试素材{i}','chT':f'測試素材{i}'},
                  description={'chS':f'测试说明{i}','chT':f'測試說明{i}'})
             for lo,hi in ((6000,6042),(6049,6060),(6120,6135),(6140,6152),(6400,6411),(6420,6427))
             for i in range(lo,hi+1)]
TEST_ITEMS = {ITEM_DIR+'zz_test_materials.json':json.dumps({'items':MATERIALS},ensure_ascii=False).encode()}


class Session(BoxGame):
    inline_hooks=BoxGame.inline_hooks|EQUIPMENT_HOOKS|{0x19355c,0x19222c,0x194408,0x194460,0xdb568,0xdb66c,0xdb7b8,0xdb594}

    def __init__(self,image,sdk,manifests):
        self.sdk,self.manifests=sdk,manifests
        super().__init__(image,custom=False)
        self.put(0x18583a8,self.mgr)

    def load(self,path,*args):
        # Register all JSON before GU builds the item table, as at boot.
        self.mgr=self.get(0x18583a8);self.put(0x18583a8,0)
        self.cpu.mem_map(0xa000000,0x8000000);self.next=0xa000000
        install_fake_heap(self)
        self.files.update(self.manifests)
        return super().load(self.sdk,*args)

    def alloc(self,n,*args):
        if self.next<0xa000000:return super().alloc(n,*args)
        p=self.next;self.next+=(max(n,1)+15)&~15
        assert self.next<0x12000000
        self.allocs[p]=n
        return p

    def run(self,pc,*args,**kw):
        kw.setdefault('count',1250000000)
        return super().run(pc,*args,**kw)

    def grid(self,pc,*args,first=None):
        return EquipmentGame.in_grid(self,pc,*args,first=self.gear if first is None else first)


def check_exchange(g,files,tmp):
    from gu_replay import arm
    from verify_fz_skills import NRO, HOOKS, REWARDS, attach_fz, expedition
    path=tmp/Path(NRO).name
    path.write_bytes(files[NRO]);attach_fz(g,path,HOOKS|REWARDS)
    g.select([0]*4600,slot=2)
    c,owner=g.cpu,g.alloc(2048)
    money,pouch,button=g.get(0x1897f78)+36,g.get(0x18584b8),g.get(0x188c670)+27644
    render=(0x65e5bc,0x65cbc4,0x65cba0,0x561460,0x560d3c,0x3f8634,0x3f8678)
    guides=[]
    def guide(kind,bank,group,row):
        if (kind,bank,group,row)==(4,0,1,14):
            sp=c.reg_read(arm.UC_ARM_REG_SP)
            assert g.get(sp)==0 and g.get(sp+4)==1
            guides.append(g.string(g.get(sp+8)))
        else:guides.append((bank,group,row))
    g.stub(render[0],guide)
    for addr in render[1:]:g.stub(addr,lambda *_:0)
    sounds=[];g.stub(0x54f260,lambda _,sound,*args:sounds.append(sound))
    g.put(money,0);g.put(owner+4,0x103)
    g.run(0x54ed74,owner+60);g.run(0x54edec,owner+60,8,1,0);g.run(0x54ee34,owner+60,1,3)

    def bag(*items):c.mem_write(pouch+26,b''.join(struct.pack('<HH',*r) for r in items).ljust(128,b'\0'))
    def put(i,n):assert g.run(PUT,g.box,i,n,0)<=1,i
    def held(i):return g.run(0x19c21c,pouch,i),g.run(QUANTITY,g.box,i)
    def press(state,sound,key=0x2000):
        cash=g.get(money);sounds.clear();g.put(button,key);g.run(0x72e294,owner)
        assert c.mem_read(owner+5,1)[0]==state and sounds==[sound] and g.get(money)==cash,(g.get(owner+4),sounds,g.logs[-2:])
    short='请选择要购买的道具。\r\n<COL FF0000FF>（票数不足）</COL>'
    def select(song,mode=0,blocked=0):
        g.put(owner+132,mode);g.put(owner+174,song);guides.clear();g.run(0x72f67c,owner)
        assert g.half(owner+1204)==song and g.get(owner+1208)==0
        assert g.half(owner+1202)==blocked
        normal=20 if mode==2 else 10
        assert guides[-1]==(short if blocked==4 else (1,15,normal+int(blocked==0x20))),guides
        g.run(0x72f13c,owner)
        title,detail=(g.string(g.get(owner+off)) for off in (1684,1688))
        if 3255<=song<=3288:
            assert '之证' in title and ('3张歌姬票' if song<3272 else '6张歌姬票') in detail,(song,title,detail)
        else:assert title.startswith('歌券：') and '2金或4银' in detail
        if blocked:return press(1,3)
        press(3,1);assert g.half(owner+1662)==g.half(owner+1664)==1
        press(4,1)

    # Smithy material patches must never affect the ticket exchange.
    old=g.get(0x54ff70);g.put(0x54ff70,0xe3a00001)
    if b'FZ: ticket shop' in files[NRO]:
        for i in (*range(16201,16235),*range(3255,3289)):
            fee=1 if i>=16201 else 3 if i<3272 else 6
            bag((16235,fee+1));select(i);press(1,10)
            assert held(i)==(1,0) and held(16235)==(1,0),i
            bag();put(16235,fee);select(i,2);press(1,10)
            assert held(i)==(0,1) and held(16235)==(0,0),i
        bag();g.select([0]*4600,slot=2)
        bag((3272,2),(3255,4),(16235,1));select(16201);press(1,10)
        assert held(16235)==(0,0) and held(3272)==(2,0) and held(3255)==(4,0)
        select(3274,blocked=4);select(3257,blocked=4)
        bag((16235,2));put(16235,3);select(3288,2,blocked=4)
        assert held(16235)==(2,3) and held(3288)==(0,0)
        put(16235,1);select(3288,2);blocked=g.hooks[PUT];g.stub(blocked,lambda *_:5)
        press(1,3);c.hook_del(g.traps.pop(blocked))
        assert held(16235)==(2,4) and held(3288)==(0,0)
        select(3288,2);press(1,10);assert held(16235)==(0,0) and held(3288)==(0,1)
        bag();g.select([0]*4600,slot=2)
        print('Ticket shop: 68 x pouch and box, 1/3/6, priority, insufficient, mixed storage, refund passed')
    # Each weapon's proof must pay on its own from the SDK box.
    for proof in range(3255,3289):
        bag();put(proof,4 if proof<3272 else 2);select(16201);press(1,10)
        assert held(proof)==(0,0) and held(16201)==(1,0),proof
    for silver in (2,3):
        bag((3272,1),(3255,silver));select(16201,blocked=4)
        assert held(3272)==(1,0) and held(3255)==(silver,0) and held(16201)==(0,0)
    # Same page: the shortage message follows the cursor, never an ordinary item.
    g.run(0x54ee34,owner+60,2,3);g.put(owner+174,1|(16234<<16))
    c.mem_write(owner+73,b'\x01');g.run(0x72f67c,owner);assert guides[-1]==short
    language=g.get(0x188ca48)+165
    c.mem_write(language,b'\x07');g.run(0x72f67c,owner);assert '（票數不足）' in guides[-1]
    c.mem_write(language,b'\x08')
    c.mem_write(owner+73,b'\x00');g.run(0x72f67c,owner);assert guides[-1]==(1,15,13),guides
    g.run(0x54ee34,owner+60,1,3)
    put(3272,1);select(16201);g.put(owner+136,1);press(3,2);press(1,2,0x4000)
    assert held(3272)==(1,1) and held(16201)==(0,0)
    select(16201);g.put(owner+1662,2);press(1,3)
    assert held(3272)==(1,1) and held(16201)==(0,0)
    # Freeze the box after taking one gold from the pouch. No free ticket, no lost proofs.
    select(16201);blocked=g.hooks[0x1995b4];g.stub(blocked,lambda *_:0)
    press(1,3);c.hook_del(g.traps.pop(blocked))
    assert held(3272)==(1,1) and held(16201)==(0,0)
    select(16201);press(1,10)
    assert held(3272)==(0,0) and held(3255)==(3,0) and held(16201)==(1,0)
    g.put(0x54ff70,old);g.put(money,999999)
    bag((3273,1),(3255,1))
    select(16234,2,blocked=4)
    for i in range(3256,3259):put(i,1)
    select(16234,2);press(1,10)
    assert all(held(i)==(0,0) for i in range(3255,3259)) and held(16234)==(0,1) and held(3273)==(1,0)
    bag((3273,1),(3271,4));put(3288,2)
    select(16234,2);blocked=g.hooks[PUT];g.stub(blocked,lambda *_:5)
    press(1,3);c.hook_del(g.traps.pop(blocked))
    assert held(3273)==(1,0) and held(3271)==(4,0) and held(3288)==(0,2) and held(16234)==(0,1)
    select(16234,2);press(1,10)
    assert held(3273)==(0,0) and held(3271)==(4,0) and held(3288)==(0,1) and held(16234)==(0,2)
    select(16234,2);press(1,10)
    assert held(3271)==(0,0) and held(3288)==(0,1) and held(16234)==(0,3)
    bag((16201,5),(3272,5));select(16201,blocked=0x20)
    put(1,(10000-2)*9999)  # A song stack and the remaining gold proof occupy two cells.
    select(16201,2,blocked=0x20)
    assert held(3272)==(5,0) and held(3288)==(0,1) and held(16201)==(5,0)
    bag();g.select([0]*4600,slot=2)
    for addr in (*render,0x54f260):c.hook_del(g.traps.pop(addr))
    print('Songs: chS/chT shortage, cursor, GU confirmation, cancel, all 34 proofs, 2 gold or 4 silver, no mixing, priority, wrong quantity, capacity, refund and zero zenny passed')

    # Take an actual generated fruit through GU's MonNyan reward controller and SDK box.
    _,result,loot=expedition(g)
    menu=g.alloc(128);fruit=g.half(loot);assert 16101<=fruit<=16131
    g.put(menu+16,4);g.put(menu+20,result+360);g.put(menu+45,0x0301);g.put(menu+90,0x0608)
    for addr in (0x1adaec,0x624664):g.stub(addr,lambda *_:0)
    g.put(button,0x2000);g.run(0x1b607c,menu);g.put(button,0)
    assert held(fruit)==(0,1) and g.get(loot)==0
    for addr in (0x1adaec,0x624664):c.hook_del(g.traps.pop(addr))
    print('MonNyan: generated fruit -> GU result selection -> SDK box passed')


def check_purchases(g,arc,guard,added,jewel_levels=False):
    # Exercise GU's actual page builder, A -> confirmation -> refresh, SDK inventory and zenny.
    g.select([0]*4600,slot=2)
    c,owner=g.cpu,g.alloc(13200)
    if jewel_levels:added=(10150,)  # 10149 is inventory-only in the level test.
    recipes=load_smithy(g,owner,arc,433 if jewel_levels else 472+len(added))
    money,pouch=g.get(0x1897f78)+36,g.get(0x18584b8)
    sounds=[]
    render=(0x6fa3d8,0x6f8a08,0x6fde60,0x65e5bc,0x3f8634,0x3f8678)
    for addr in render:g.stub(addr,lambda *_:0)
    g.stub(0x54f260,lambda _,sound,*args:sounds.append(sound))
    g.put(money,50000);g.put(owner+108,0x2000)

    def show(item):
        index=next(i for i,r in enumerate(recipes) if r[0]==item)
        page,slot=divmod(index,8)
        g.run(0x6f2db0,owner)
        g.put(owner+104,page*8);g.put(owner+8052,page)
        c.mem_write(owner+8049,bytes([slot]));c.mem_write(owner+68,bytes([slot]))
        g.run(0x6fad14,owner);g.run(0x6fdb84,owner,page,0)
        line=owner+10452+slot*48
        assert g.half(line+2)==item and g.half(line+4)==index
        return line

    def put(item,n=1):assert g.run(PUT,g.box,item,n,0)<=1,item
    def count(item):return g.run(QUANTITY,g.box,item)
    def state():return (g.get(money),g.run(0x19c21c,pouch,339),*[count(i) for i in (339,586,303,10044)])
    def press(sound):
        sounds.clear();g.run(0x6f5064,owner)
        assert sounds==[sound],(sounds,sound,g.get(owner+4),state(),g.logs[-2:])
    def reject():
        before=state();sounds.clear();g.run(0x6fdf14,owner)
        assert sounds==[3] and state()==before,(sounds,state(),before)
    free=b'JewelGuard: free craft compatible' in guard
    def patched(confirm=False):
        before=state()
        if free:
            if not confirm:press(1)
            press(10)
            assert state()==(before[0]-400,*before[1:-1],before[-1]+1),(state(),before)
        else:
            press(3);reject()
            assert state()==before

    packed=bytearray()
    g.run(0x6f2db0,owner)
    for page in range((len(recipes)+7)//8):
        g.run(0x6fdb84,owner,page,0)
        for j in range(min(8,len(recipes)-8*page)):
            index=page*8+j;line=owner+10452+48*j
            assert (g.half(line+2),g.half(line+4))==(recipes[index][0],index)
            if index>=242:
                packed+=c.mem_read(line+2,4)+c.mem_read(line+16,20)
    assert len(packed)==24*(len(recipes)-242) and packed in guard
    for item in added:
        assert g.half(show(item))==8 and count(item)==0
    # No materials in either inventory. Simulate the GU display and sufficiency changes.
    old={a:g.get(a) for a in (0x54fec0,0x54ff70)}
    g.put(0x54fec0,0xe3a000ff);g.put(0x54ff70,0xe3a00001)
    c.ctl_remove_cache(0x54fe80,0x54ff80)
    line=show(10044);assert not g.half(line),g.half(line)
    g.put(money,399);reject();g.put(money,50000)
    patched()
    for item in added:
        assert not g.half(show(item))
        cash=g.get(money)
        if free:press(1);press(10)
        else:press(3);reject()
        assert count(item)==int(free) and g.get(money)==cash-400*free
    for a,v in old.items():g.put(a,v)
    c.ctl_remove_cache(0x54fe80,0x54ff80)
    # One short, despite a forged 'craftable' status at the last possible call.
    put(586);put(303);c.mem_write(pouch+26,struct.pack('<HH',339,1))
    line=show(10044);assert g.half(line)==8,(g.half(line),state())
    c.mem_write(line,bytes(2));reject()
    put(586);line=show(10044);assert not g.half(line)
    g.put(money,399);reject();g.put(money,50000)
    for off in (4,16,20,26):
        old=g.get(line+off);g.put(line+off,0);reject();g.put(line+off,old)
    # One modified site at a time; also switch after selecting the recipe.
    for addr in (0x54fec0,0x54ff70,0x54ffd0,0x55001c,0x6fdf3c):
        show(10044);old=g.get(addr);g.put(addr,0xe320f000);patched();g.put(addr,old)
    show(10044);press(1);old=g.get(0x54ff70);g.put(0x54ff70,0xe3a00001);patched(True);g.put(0x54ff70,old)
    assert (g.get(owner+4)&0xff00)==0
    # Simulate a frozen box after GU has taken the first ingredient from the pouch.
    show(10044)
    blocked=g.hooks[0x1995b4];g.stub(blocked,lambda *_:0)
    if free:patched()
    else:reject()
    c.hook_del(g.traps.pop(blocked))
    show(10044);cash,owned=g.get(money),count(10044)
    # Unrelated map, marker and HP display changes must not block crafting.
    display={addr:g.get(addr) for addr in (0x61bad0,0x61cc94,0x30065c,0x30118c,0x60f65c)}
    for addr in display:g.put(addr,0)
    press(1);press(10)
    assert state()==(cash-400,0,0,0,0,owned+1),state()
    for addr,word in display.items():g.put(addr,word)
    # A single stack split across both sources; depositing a second copy merges it.
    c.mem_write(pouch+26,struct.pack('<HH',586,1))
    for item in (339,586,303):put(item)
    line=show(10044);press(1);press(10)
    assert state()==(cash-800,0,0,0,0,owned+2) and not g.run(0x19c21c,pouch,586)
    for item in (2991,3081,3172 if jewel_levels else 3171,3308,10148,2638,*added):
        r=next(row for row in recipes if row[0]==item)
        for mid,n in zip(r[2::2],r[3::2]):
            if mid:put(mid,n)
        line=show(item);assert not g.half(line),(item,g.half(line))
        cost=g.get(line+16);cash=g.get(money);n=count(item)
        held={mid:count(mid) for mid in r[2::2] if mid}
        if item in added:
            assert cost==400
            press(1);old=g.get(0x54ff70);g.put(0x54ff70,0xe3a00001)
            if free:press(10)
            else:press(3)
            g.put(0x54ff70,old)
            assert count(item)==n+free and g.get(money)==cash-cost*free
            assert all(count(mid)==q for mid,q in held.items())
            show(item);cash=g.get(money);n=count(item)
        if item==2638:
            old=g.get(0x54ff70);g.put(0x54ff70,0)
        press(1);press(10)
        if item==2638:g.put(0x54ff70,old)
        assert count(item)==n+1 and g.get(money)==cash-cost
        assert all(count(mid)==held[mid]-q for mid,q in zip(r[2::2],r[3::2]) if mid)
    g.select([0]*4600,slot=2)
    put(339);put(586,2);put(303)
    line=show(10044);assert not g.half(line)
    for r in recipes[len(recipes)-len(added):]:
        for mid,n in zip(r[2::2],r[3::2]):
            if mid:put(mid,n)
    put(1,(9997-3*len(added))*9999);assert not g.run(0x199830,g.box,10044)
    reject()
    for item in added:
        show(item);reject();assert not count(item)
    for addr in (*render,0x54f260):c.hook_del(g.traps.pop(addr))
    print(f'Smithy guard: {len(recipes)-242} recipes, no-cost patches, mid-dialog switch, refund, split, full box, HUD, GU, MHXR and mod crafts passed')


def verify_returns(a,files,session=Session,inherited=(),mhxr='mhxr-monsters-MOD',consumables=()):
    roots=(ITEM_DIR,'romfs/nativeNX/table/equipment/')
    manifests={k:b for k,b in files.items() if k.startswith(ITEM_DIR)}
    if inherited:manifests.update(TEST_ITEMS)
    with zipfile.ZipFile(a.inputs/(mhxr+'.zip')) as z:
        for path in z.namelist():
            root,_,k=path.partition('/')
            if root=='mhxr-monsters' and k.startswith(roots) and k.endswith('.json'):
                assert k not in manifests
                manifests[k]=z.read(path)
    with tempfile.TemporaryDirectory(dir=a.mod.parent) as tmp:
        sdk=Path(tmp)/'mhgu-sdk.nro';sdk.write_bytes(files[PLUGINS+'mhgu-sdk.nro'])
        g=session(replay_image(a.game,files[PATCH]),sdk,{'app:/'+k[6:]:b for k,b in manifests.items()})
    c,mgr=g.cpu,g.mgr
    table=g.get(mgr+28);empty,gmd,scene=g.alloc(128),g.alloc(32),g.alloc(256)
    g.put(0x188ca48,scene);c.mem_write(scene+165,b'\x08')
    c.mem_write(g.get(table+108),runtime_items(files[ITEM_PATH]))
    resources={56790:table,56791:empty,56838:empty}
    g.stub(0x152960,lambda _,key,*args:resources.get(key,gmd))
    for pc in (0x1937c4,0x1938c4,0xddd48,0x525878,0x276278,0x277454):g.stub(pc,lambda *_:0)
    g.run(0x19355c,mgr)
    registered=g.get(find_service(g,b'mhgu::ItemRegistry',b'ITM1')+8)
    def table_size(prefix, key):
        return 1+max(row['id'] for k,b in manifests.items() if k.startswith(prefix) for row in json.loads(b)[key])
    assert g.get(table+100)==table_size(ITEM_DIR,'items')
    assert all(g.run(registered,i) for i in (2991,2995,3215,10044,10148,50030))
    assert all(g.run(registered,i)==(not inherited) for i in (3331,4848,10043))
    d=rows(files[DECO],0x41aa6666,'<BBbBb');data=g.alloc(len(d)*12)
    g.put(mgr+44,empty);g.put(empty+100,len(d));g.put(empty+108,data)
    c.mem_write(data,b''.join(struct.pack('<IBBBbb3x',0,s,t,u,p,q) for s,t,p,u,q in d))
    g.put(mgr+0x23c4,g.alloc(2*len(d)));g.put(mgr+0x23c8,len(d));g.put(0x18583ac,gmd)

    if inherited:
        for i in range(3255,3289):
            assert bool(g.run(registered,i)) == getattr(a,'series',False)
            assert not any(d[i-2638])
        assert len(MATERIALS)==104 and not any('Failed to register custom item' in msg for _,msg in g.logs)
        for item in MATERIALS:
            i=item['id'];row=g.run(0x194228,mgr,i)
            assert g.run(registered,i) and g.get(row+8)==i and not c.mem_read(row+12,1)[0],i
            assert c.mem_read(row+24,1)[0]==item['icon_type'] and g.get(row+28)==item['sell_price'],i
            for code,lang in ((7,'chT'),(8,'chS')):
                c.mem_write(scene+165,bytes([code]))
                for offset,field in enumerate(('name','description')):
                    assert g.string(g.run(0xb84114,gmd,2*i+offset))==item[field][lang],(i,lang,field)
        print('SDK: 104 simulated monster materials, chS/chT names, descriptions, icons and prices passed')

    # Materialize the two-slot 50000 head armor using GU's own series reader.
    g.gear,g.owner,eqm=g.alloc(0x40000),g.alloc(5000),g.alloc(600)
    owner=g.owner;g.put(0x1856fe8,g.gear);g.put(owner+88,2);g.put(owner+132,2);g.put(0x1856b18,eqm)
    armor=resources[56834]=make_table_obj(g,ARMOR_SERIES_FNS,1287);g.put(eqm+60,armor)
    g.stub(g.trampolines[0x129958],lambda *_:1);g.run(0x129958,armor,0)
    assert g.get(armor+100)==table_size(roots[1]+'armor/','equipments')
    head=g.alloc(50001*8);g.put(eqm+32,head);g.run(0xcf8b4,head+50000*8)
    g.run(0xcf0b0,head+50000*8,g.get(armor+108)+50000*140)
    added=(10149,10150) if getattr(a,'series',False) else ()
    if added:
        with tempfile.TemporaryDirectory(dir=a.mod.parent) as tmp:check_exchange(g,files,Path(tmp))
    if inherited:check_purchases(g,files[SMITHY],files[PLUGINS+'mhgu_jewel_guard.nro'],added,getattr(a,'jewel_levels',False))
    rec=g.gear+28;g.put(rec+4,1|(50000<<16));g.select([0]*4600)
    assert g.grid(0x143894,0,0)==rec and g.grid(0xdb66c,first=rec)==2
    samples=(2977,2995,3082,3215,10044,10076)+added
    if not inherited:
        samples+=(3331,4848,10043)
    else:
        assert not g.run(PUT,g.box,6002,2,0)
        for i in samples:assert not g.run(PUT,g.box,i,1,0)
        for i in consumables:
            assert g.run(0x199830,g.box,i)>0 and not g.run(PUT,g.box,i,4,0)
            assert not g.grid(0x144f94,0,i)
        if added:assert not any(g.grid(0x144f94,0,i) for i in range(3255,3289))
        g.run(0x1951fc,mgr,3)
        stock=struct.unpack('<10H',c.mem_read(g.get(mgr+0x23c4),20))
        assert stock[:len(samples)+1]==samples+(0,),stock
        print('GU: real two-pass inventory includes inherited jewels and excludes inactive Z items')
    keys=g.alloc(30000);g.put(0x188c670,keys);g.put(keys+27644,0x2000)
    # Rendering, audio and the independent stock scan are not part of the transfer.
    for pc in (0x54fed0,0x718a0c,0x65e5bc,0x65cc0c,0x65cbe8,0x227ba8,0x54f260,0x560e5c,0x560c5c,0x560ef0,0xdadf0,0x19c21c,0xb84114):
        g.stub(g.trampolines.get(pc,pc),lambda *_:0)
    row=g.run(0x13f03c,eqm,rec);g.stub(g.get(g.get(row)+188),lambda *_:0)

    def sockets():return struct.unpack('<3H',c.mem_read(rec+10,6))
    def load(ids):c.mem_write(rec+10,struct.pack('<3H',*ids))
    def count(i):return g.run(QUANTITY,g.box,i)
    def single(ids,index=0,blocked=False):
        load(ids);i=ids[index];before=count(i)
        c.mem_write(owner+516,bytes(72));g.put(owner+136,1);g.put(owner+565,index);g.put(owner+824,0)
        for state in (2,3,1):
            g.grid(0x721a30,first=owner)
            if blocked:
                assert g.get(owner+136)!=3 and sockets()==ids and count(i)==before
            else:
                assert g.get(owner+136)==state,(ids,state)
                if state!=1:
                    assert g.get(owner+0x3fc)==0 and g.get(owner+956+24*index)==i
                    assert sockets()==ids and count(i)==before
        if not blocked:assert sockets()==ids[:index]+ids[index+1:]+(0,) and count(i)==before+1

    def batch(ids,success=True):
        load(ids);delta=Counter(i for i in ids if i);before={i:count(i) for i in delta}
        assert g.grid(0x19a8d8,first=g.box)==success,ids
        if success:g.grid(0x1456bc)
        assert sockets()==((0,0,0) if success else ids)
        for i,n in delta.items():assert count(i)==before[i]+(n if success else 0),(ids,i)

    if inherited:
        assert not g.grid(0x144f94,0,6002)
        load((2995,0,0));assert not g.grid(0x1450f0,0,0,6002)
        assert sockets()==(2995,0,0) and count(6002)==2
    for i in samples:
        live=i in inherited or i in (3215,10044,10076,10150)
        load((0,0,0));assert g.grid(0x144f94,0,i)==live
        load((2995,0,0));assert g.grid(0x1450f0,0,0,i)==live
        if i!=10149:single((i,0,0))
    single((2995,10044,0),1)
    g.put(owner+392,1);single((2995,0,0));g.put(owner+392,0)
    for i in (50030,65535):single((i,0,0),blocked=True)
    extra=3029 if inherited else 3331
    for ids in ((0,3215,0),(0,0,10044),(2995,2995,0),(10044,2995,0),(extra,0,0)):batch(ids)
    if added:batch((10150,0,0))
    batch((3215,65535,0),False)
    load((0,0,0));before={i:count(i) for i in samples}
    if consumables:
        bag=g.get(0x18584b8)
        stacks=struct.pack('<4H',consumables[0],5,consumables[-1],2)+bytes(120)
        c.mem_write(bag+26,stacks);g.stream=[]
        g.run(g.hooks[0x19e180],bag,0)
        assert g.stream==[0]*64 and c.mem_read(bag+26,128)==stacks
    stream,side=g.save();assert side;g.select(stream)
    if consumables:
        g.incoming=iter([0]*64);g.run(g.hooks[0x19e0ac],bag,0)
        assert c.mem_read(bag+26,128)==stacks and all(count(i)==4 for i in consumables)
        print('FZ: SDK box and pouch save/reload, shop capacity and non-jewel classification passed')
    assert all(count(i)==n for i,n in before.items())
    if inherited:assert count(6002)==2

    # Bind a test controller to type 18 so the SDK can materialize MHXR's
    # three-slot weapon from JSON without loading any third-party plugin.
    api=find_service(g,b'mhgu::WeaponRegistryV9',b'WPN9')
    weapon,style,stub=g.alloc(8),g.alloc(68),g.alloc(4);g.stub(stub,lambda *_:0)
    c.mem_write(weapon,struct.pack('<HBB',18,0,140));c.mem_write(style,struct.pack('<5I',18,0x10012,stub,stub,0x301))
    g.bind_controller(style,stub);g.put(style+28,g.alloc(64));text=cstr(g,'Test')
    assert not g.run(g.get(api),weapon,style,text,text,text) and g.run(g.get(api+24),4773)
    g.put(eqm+80,g.alloc(128))
    save=json.loads(side);save['data']['equipment_box']={'next_id':3,'instances':{'2':{'equipment':4773,'decorations':[2995,3215]}},'positions':{'2':1}}
    g.files[FILE]=json.dumps(save).encode();g.select(stream)
    load((10044,0,0));g.put(owner+392,1);g.put(owner+824,1);c.mem_write(owner+516,bytes(72));g.put(owner+136,1)
    for state in (2,3,1):
        g.grid(0x721a30,first=owner)
        assert g.get(owner+136)==state and g.get(owner+956)==(3215 if state==1 else 2995)
    assert count(2995)==before[2995]+1 and sockets()==(10044,0,0)
    stream,side=g.save()
    assert json.loads(side)['data']['equipment_box']['instances']['2']['decorations']==[3215]
    if inherited:
        del g.files[FILE]
        g.select(stream)
        assert g.files[FILE]==side and count(2995)==before[2995]+1 and count(3215)==before[3215]
    batch((10044,0,0));assert count(3215)==before[3215]+1
    stream,side=g.save();assert 'decorations' not in json.loads(side)['data']['equipment_box']['instances']['2']
    g.select(stream);assert count(3215)==before[3215]+1 and count(10044)==before[10044]+1
    if added:
        save=json.loads(side);save['data']['equipment_box']['instances']['2']['decorations']=[10149]
        g.files[FILE]=json.dumps(save).encode();g.select(stream)
        batch((0,0,0));stream,side=g.save();g.select(stream)
        assert count(10149)==before[10149]+1 and count(10150)==before[10150]
    g.put(owner+392,0)
    g.select([0]*4600,slot=1)
    assert g.run(PUT,g.box,1,10000*9999,0)==0 and not g.run(0x199390,g.box,2995)
    for i in (2995,extra):
        single((i,0,0),blocked=True);batch((0,i,0),False)
    print('MHXR + full SDK: sockets, single/bulk return, holes, duplicates, rejection, full box and save/reload passed')
