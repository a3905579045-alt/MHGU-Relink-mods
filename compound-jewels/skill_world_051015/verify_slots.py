"""GU 1.4 / Z30 slots replay. Mocked inventory, renderer, FS, scene, actors and mode transitions."""
import argparse, csv, hashlib, struct, tempfile, zipfile
from pathlib import Path
from functools import partial
from build_slots import BASE, SLOTS, CUFF, CAT, PLUGIN, PLUGINS, PATCH, ITEM_DIR, messages
from verify_mod import check_pages
from verify_native import controller
from verify_z30 import check_files, charms, combat, forge, replay


def inspect(files, base, mod, points, deco):
    assert hashlib.sha256(base.read_bytes()).hexdigest()==BASE
    with zipfile.ZipFile(base) as z:
        assert set(files)-set(z.namelist())=={PLUGINS+PLUGIN}
        for key in z.namelist():
            if key in ('README.txt',PATCH) or key.startswith(ITEM_DIR) or key in [messages(files,l,'itemData')[0]for l in ('chS','chT')]:continue
            assert z.read(key)==files[key],key
    blob=(SLOTS/'catalog.bin').read_bytes(); assert blob in files[PLUGINS+PLUGIN]
    with mod.with_name(mod.stem+'-工房与珠子.csv').open(encoding='utf-8-sig',newline='') as f:
        rows={int(r['GU物品ID']):r for r in csv.DictReader(f)}
    assert len(rows)==7117
    texts=messages(files,'chS','itemData')[3]
    for j,i in enumerate((*CUFF,*CAT)):
        cost,n,data,off=struct.unpack_from('<BB12sI',blob,18*j)
        assert 1<=n<=cost*2 and cost==deco[i-2638][0]==int(rows[i]['孔'])
        pairs=dict(struct.iter_unpack('BB',data[:n*2]));assert len(pairs)==n
        start=18*3774+off; mid=blob.index(b'\0',start); end=blob.index(b'\0',mid+1)
        assert blob[start:mid].decode()==texts[i*2]+f'  #{i}'
        assert blob[mid+1:end].decode()==rows[i]['实际技能']
        if i in CUFF:
            assert pairs==points[i] and '猎人纽扣板' in texts[i*2+1]
        else:
            assert all(0<k<96 for k in pairs) and '随从猫专用' in texts[i*2+1]
            assert rows[i]['实际技能']==texts[i*2+1].split('】',1)[1].replace('\n','  ')
    print('Preserved retail tables & workshop; 3318 cuff and 456 Palico definitions, costs and labels checked')


class Panel:
    def __init__(self,g,files,temp):
        self.g=g;self.target=None;self.drawn=[]
        hooks={0xddc00,0xddc10,0xe1e08,0xe1bbc,0xe5f20}
        g.inline_hooks=g.inline_hooks|hooks;g.grid_hooks=g.grid_hooks|hooks
        def text(p,end,*_):self.drawn.append(bytes(g.cpu.mem_read(p,end-p)).decode())
        def button(p,a,b,_):
            assert a==b==0
            s=g.string(p);self.drawn.append(s)
            if self.target and s.endswith(self.target):self.target=None;return 1
            return 0
        with tempfile.TemporaryDirectory(dir=temp) as tmp:
            path=Path(tmp)/PLUGIN;path.write_bytes(files[PLUGINS+PLUGIN]);
            self.ex=g.load(path,0x9800000,{'igButton':button,'igSameLine':lambda *_:0,'igSeparator':lambda *_:0,
                                       'igTextUnformatted':text,'forge_log':lambda *_:0})
            g.run(self.ex['forge_onLoad'],g.alloc(72));g.run(self.ex['forge_onInit'],0,0,0,0)
        assert hooks<=set(g.hooks)
    def tick(self,n=1):
        for _ in range(n):self.g.run(self.ex['forge_onUpdate'],0)
    def menu(self,item=None):
        self.target=f'#{item}' if isinstance(item,int) else item;self.drawn=[]
        self.g.run(self.ex['forge_onImGuiRender'])
        assert self.target is None,(self.target,self.drawn)
        if item is not None:self.tick()
        return '\n'.join(self.drawn)


def functional(panel,c,run,equip,base,h,hunter,out,manager,*_):
    g=panel.g;menu=panel.menu;tick=panel.tick
    scene=g.get(0x188ca48); owner=g.calloc(1,11000); save=g.calloc(1,256); players=g.calloc(1,41000)
    g.put(0x1858438,owner);g.put(0x1885b58,players);g.put(players+28,hunter);g.put(scene+28,2)
    # Run the new save dispatcher wrapper. Stub the mode handler, not the wrapper.
    c.hook_del(g.traps.pop(0x3e6434));g.stub(0x3e6440,g.save_update)
    def select(slot,mode=1):
        g.put(save+56,mode);g.put(save+60,14 if mode else 6);g.put(save+64,slot)
        g.run(0x3e6434,save);assert g.get(save+60)==(17 if mode else 9);tick()
    stock={6230:1,7923:1,8061:2,9588:1,9589:1,9596:1,9603:1,9683:1,9872:1,10043:1}
    def fill():
        c.mem_write(owner+26,b''.join(struct.pack('<HH',k,v) for k,v in stock.items()))
    fill();initial=bytes(c.mem_read(owner,11000))
    extra={6098:2}
    g.stub(0x199048,lambda box,id,*_:stock.get(id,extra.get(id,0)) if box==owner else 0)
    refreshed=[];g.stub(0x26fc24,lambda p,*_:refreshed.append(p))
    otomo=g.calloc(1,200000);g.put(0x1885468,otomo)
    c.mem_write(otomo+79945,b'\x05\x08');c.mem_write(otomo+79955,b'\x03');c.mem_write(otomo+79958,b'\x01')
    cats=[otomo+80184+i*1376 for i in (3,1,2)]
    actors=[g.calloc(1,6000)for _ in cats]
    for e,p in zip(cats,actors):
        g.put(e+332,15);g.put(e+396,g.calloc(1,1032));c.mem_write(e+629,b'\1');g.put(p+5060,e)
    assert [g.run(0x25957c,otomo,j) for j in [0,1]]==cats[:2]
    for offset,field,value in [(0x2b30,8,80),(0x2b3c,18,100)]:
        source=g.calloc(1,120); row=g.calloc(1,40)
        g.put(otomo+offset,source);g.put(source+100,1);g.put(source+108,row);g.put(row+field,value)
    def passive(i,k):return g.run(0x2864e0,actors[i],k)
    def support(i):return g.run(0x264610,otomo,0,actors[i])
    def stats(i):
        a=cats[i]+4
        for off,v in ((826,100),(828,0),(838,130),(850,90),(852,0)):
            c.mem_write(a+off,struct.pack('<H',v))
        g.run(0xe5f20,a);hp=g.run(0xe1bbc,a,0,0)
        assert g.half(a+820)==hp
        return tuple(g.half(a+off) for off in (826,828,838,850,852))+(hp,)
    assert 'Load a character' in menu()
    select(0);assert '角色 1' in menu();menu('Cuff'); assert '#6098' in menu()
    assert not equip([9588,7923]) and not g.half(out+6)
    menu(7923);assert 'Saved' in menu() and h-4 in refreshed
    assert equip([])==(31,) and g.half(out+6)==18
    assert c.mem_read(out+8,8)==bytes(7)+b'\x0a'
    assert equip([9588,7923])==(31,) and c.mem_read(out+8,8)==bytes(7)+b'\x0a'
    assert equip([2667])==(29,)
    assert equip([],0,18|(5<<16))==(30,)
    menu(7923);assert 'Not enough copies' in menu()
    menu(8061);assert '3/3' in menu() and equip([])==(29,)
    menu(6230);assert 'Not enough sockets' in menu()
    g.put(players+28,0);assert not equip([]);g.put(players+28,hunter)
    g.put(players+40028,1);assert not equip([]);g.put(players+40028,0)
    menu('卸下 1');menu('卸下 2');assert not equip([])
    menu(6230);assert len(equip([]))==6
    menu('卸下 1');menu(7923)
    assert bytes(c.mem_read(owner,11000))==initial
    print('Cuff merge, occupied sockets, old jewel suppression, additional box, local user only and multi-pair totals passed')
    assert stats(0)==(100,0,130,90,0,80) and support(0)==100
    kept=bytes([14,15,17,18,19,22,24,25]);c.mem_write(cats[0]+592,kept)
    menu('Cat 1');menu(9588);menu(9589);menu(9872)
    assert '3/3' in menu() and cats[0] in refreshed
    assert stats(0)==(120,20,130,110,20,80) and stats(1)==(100,0,130,90,0,80)
    assert all(passive(0,k) for k in (*kept,4,9,20)) and not passive(1,4) and not passive(2,4)
    assert support(0)==80 and support(1)==100 and support(2)==100
    assert g.run(0x26fe3c,cats[0],4)==1 and bytes(c.mem_read(cats[0]+592,8))==kept
    menu('Cat 2');menu(9588);assert 'Not enough copies' in menu() and not passive(1,4)
    menu(9603);menu(9683);assert passive(1,46) and not passive(0,46) and stats(1)[-1]==120
    menu('卸下 2');menu(9596);assert passive(1,25) and stats(1)[-1]==80
    c.mem_write(cats[1]+592,b'\x19');menu('卸下 2');assert passive(1,25)
    c.mem_write(cats[1]+592,b'\x00');assert not passive(1,25)
    menu('卸下 1');menu('下页 >');menu(10043);assert passive(1,11) and passive(1,13) and stats(1)[0]==110
    assert equip([])==(31,) and not g.run(0x2864e0,hunter,4)
    assert bytes(c.mem_read(owner,11000))==initial
    print('Two local cats, untouched native 8 skills, 1+1+1 vs 2+1 vs 3, ATK/affinity, HP and support interval 100 -> 80 passed')
    # GU Palicos can lack a hunter skill table. Run the full refresh chain with a bare cat weapon.
    c.hook_del(g.traps.pop(0x26fc24))
    g.stub(0x13efdac,lambda p,n,*_:c.mem_write(p,bytes(n)))
    g.stub(0x13f03c,lambda *_:0)
    for e in cats:
        g.put(e+28,22);g.put(e+396,0);g.run(0x26fcac,e)
    def live():return [g.half(e+4+826) for e in cats]
    assert live()==[20,10,0],live()
    menu('Cat 1');menu('卸下 1');assert live()==[0,10,0],live()
    menu(9588);assert live()==[20,10,0],live()
    c.mem_write(otomo+79959,b'\x02');c.mem_write(otomo+79945,b'\x09');tick()
    assert live()==[0,10,20] and support(0)==100 and support(2)==80,live()
    c.mem_write(otomo+79945,b'\x05');tick();assert live()==[20,10,0],live()
    c.mem_write(otomo+79945,b'\x08\x05');tick();assert support(0)==100 and support(1)==80
    assert live()==[10,20,0] and bytes(c.mem_read(cats[0]+592,8))==kept
    c.mem_write(otomo+79945,b'\x05\x08');tick();assert support(0)==80 and support(1)==100
    assert live()==[20,10,0]
    g.stub(0x26fc24,lambda p,*_:refreshed.append(p))
    print('Full GU Palico stat refresh without hunter tables: unequip, replace, retire and swap passed')
    g.put(scene+28,5);tick();assert 'Read only' in menu() and '卸下' not in menu() and equip([])==(31,)
    g.put(scene+28,3);tick();assert support(0)==80
    stock[9872]=stock[7923]=0;fill();tick(15);assert support(0)==100 and not equip([])
    stock[9872]=stock[7923]=1;fill();tick(15);assert support(0)==80 and equip([])==(31,)
    select(1,4);assert support(0)==100 and not equip([])
    select(0,5);assert support(0)==80 and equip([])==(31,) and passive(1,13)
    menu('Cat 1');g.fs_failures['write']=0x402;menu('卸下 3');assert 'Save failed' in menu() and support(0)==80
    select(0);assert support(0)==80
    assert set(g.files)=={'savedata:/mhgu-slots-0-0.bin','savedata:/mhgu-slots-0-1.bin'}
    select(0,0);assert not equip([]) and support(0)==100
    select(0);assert not equip([]) and support(0)==100
    for v in (0,1):g.files[f'savedata:/mhgu-slots-0-{v}.bin']=bytes(54)
    select(0);assert 'Bad save' in menu() and not equip([]) and not g.io_mount
    print('Cat swap, quest lock, stock changes, reload, slot 0/1 separation, write failure, new game and corrupt sidecars passed')


def verify(a):
    with zipfile.ZipFile(a.mod) as z:files={p:z.read(p) for p in z.namelist()}
    d,sk,fx,f=check_files(files)
    inspect(files,a.base,a.mod,f,d)
    g,update=forge(a.game,files,a.mod.parent)
    if b'forge_onImGuiRender' in files[PLUGINS+PLUGIN]:  # Historical packages only.
        exercise=partial(functional,Panel(g,files,a.mod.parent))
    else:
        exercise=controller(g,files)
    for i in (*CUFF,*CAT):f[i]={}
    if a.panel_only:
        check_pages(g.cpu,sk,d,fx,f,check_levels=exercise)
    else:
        charms(replay(a.game,files[PATCH]),d,sk,max(f))
        def test(*args):
            combat(g,update,*args)
            exercise(*args)
        check_pages(g.cpu,sk,d,fx,f,check_extra=test)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path);p.add_argument('mod',type=Path)
    p.add_argument('--game',type=Path,default='local/game')
    p.add_argument('--panel-only',action='store_true')
    verify(p.parse_args())
