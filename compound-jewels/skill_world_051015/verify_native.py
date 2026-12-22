"""Local GU 1.4 controller + renderer replay. Memory-only box, savedata, scene and GUI sinks."""
import argparse, struct, tempfile, zipfile
from pathlib import Path
from functools import partial
from unicorn import UC_HOOK_CODE,arm_const
from verify_z30 import check_files,forge
from verify_mod import check_pages
from build_slots import PLUGIN,PLUGINS

A,B,X,Y,UP,DOWN,LEFT,RIGHT=0x2000,0x4000,0x1000,0x8000,0x10,0x40,0x80,0x20


def test(g,ex,ui,colors,helpwin,c,run,equip,base,h,hunter,out,manager,*_):
    scene=g.get(0x188ca48); owner=g.calloc(1,11000); save=g.calloc(1,256); players=g.calloc(1,41000)
    g.put(0x1858438,owner);g.put(0x1885b58,players);g.put(players+28,hunter);g.put(scene+28,2)
    source=players+124
    def tick(n=1):
        for _ in range(n):g.run(ex['forge_onUpdate'],0)
    c.hook_del(g.traps.pop(0x3e6434));g.stub(0x3e6440,g.save_update)
    def select(slot,mode=1):
        g.put(save+56,mode);g.put(save+60,14 if mode else 6);g.put(save+64,slot)
        g.run(0x3e6434,save);tick()
    def byte(x):return c.mem_read(x,1)[0]
    stock={9383:2,9588:1,9589:1,9596:1,9603:1,9683:1,9872:1,10043:1}
    c.mem_write(owner+26,b''.join(struct.pack('<HH',k,v) for k,v in stock.items()))
    initial=bytes(c.mem_read(owner,11000))
    g.stub(0x199048,lambda box,id,*_:stock.get(id,0) if box==owner else 0)
    otomo=g.calloc(1,200000);g.put(0x1885468,otomo)
    c.mem_write(otomo+79945,b'\x05\x08');c.mem_write(otomo+79955,b'\x03');c.mem_write(otomo+79958,b'\x01')
    cats=[otomo+80184+i*1376 for i in (3,1)]
    actors=[g.calloc(1,6000)for _ in cats]
    for e,p in zip(cats,actors):
        g.put(e+332,15);g.put(e+396,g.calloc(1,1032));c.mem_write(e+629,b'\1');g.put(p+5060,e)
    def passive(i,k):return g.run(0x2864e0,actors[i],k)
    def alloc(n):return g.calloc(1,n)
    c.hook_del(g.traps.pop(0x65cb3c))
    a=alloc(520);menu=alloc(44);root=alloc(200);panel=alloc(3200);pad=alloc(28000);other=alloc(160)
    g.put(0x188c670,pad);g.put(a+52,menu);g.put(menu+32,root);g.put(menu+36,other)
    for off in range(104,128,4):g.put(root+off,alloc(128))
    g.put(root+128,panel);g.put(panel+36,alloc(8));g.put(panel+96,255);c.mem_write(panel+89,b'\1')
    preview=alloc(1040);g.put(preview,0x12345000);g.put(preview+1032,0x44444444)
    cur=a+396;row=a+324
    # Provide the scratch buffers GU would allocate; let 26e600 copy the actual equipment fields.
    g.stub(0x13efdd0,lambda to,src,n,_:c.mem_write(to,bytes(c.mem_read(src,n))) or to)
    for j in range(7):g.put(panel+120+24+j*44+40,alloc(44))
    g.put(panel+120+396,preview);g.put(panel+120+400,alloc(1024));g.put(panel+120+1060,alloc(900))
    for address in [0x62e258,0x62e910,0x62fa28,0x630268,0x630dc4,0x545bcc,0x56e528,0x56eab8,0x560d3c,0x545ac0,0x545af8,0x65e794,0x54f260,0x65ea14,0x191688]:
        g.stub(address,lambda *_:0)
    # Replace only the full stat refresh by GU's skill operations, including the actual Z30 resolver.
    off=0x26fc24
    c.mem_write(off,struct.pack('<11I',0xe92d4010,0xe1a04000,0xe590118c,0xe3510000,0x08bd8010,0xe1a00001,
        0xeb000000|(((0xdea60-off-32)//4)&0xffffff),0xe2840004,0xe8bd4010,0xe51ff004,0xdf824))
    totals={}
    def total(p,group,n,v):
        if n==8:totals[group]=v
    g.stub(0x56fe88,total)
    def show():
        ui.clear();totals.clear();g.run(0x631320,panel);return '|'.join(x for x in ui.values() if isinstance(x,str))
    def send(key):
        g.put(pad+27644,key);rc=g.run(0x673adc,a);g.put(pad+27644,0);tick();return rc
    def rows(table):
        return {g.half(table+6+i*12):(g.half(table+4+i*12),byte(table+15+i*12)) for i in range(77) if g.half(table+6+i*12)}
    def open_status():
        result=g.run(0x632ee8,root)
        assert result==byte(root+81) and result>=4
        for ptr,width,kind in ((cur,1,3),(row,10,1)):
            g.run(0x54ed74,ptr);g.run(0x54edec,ptr,width,kind,0)
        g.run(0x54ee34,cur,result,3);g.put(root+76,cur);g.put(root+92,panel)
        g.put(panel+80,row);g.put(panel+84,cur);c.mem_write(cur+16,b'\x03\0')
        return show()
    # Real Item Box dispatcher, equipment controller, cursor movement and left-menu draw.
    box=alloc(0x1190);left=alloc(200);child=alloc(160);vtable=alloc(144);hud=alloc(80)
    layer=alloc(600);g.put(0x1899458,layer);g.put(layer+328,hud);g.put(hud+52,alloc(48));g.put(g.get(hud+52)+16,helpwin)
    g.put(helpwin+36,alloc(32));g.put(box+52,alloc(112));g.put(g.get(box+52),left);g.put(left+36,alloc(32))
    g.put(left+180,child);g.put(left+84,box+300);g.put(left+92,9);c.mem_write(left+164,b'\1'*9)
    g.put(child,vtable);g.put(child+84,box+336);g.put(vtable+100,g.alloc(4));g.stub(g.get(vtable+100),lambda x,*_:g.get(x+84))
    g.run(0x54ed74,box+300);g.run(0x54ed74,box+336);g.run(0x54edec,box+300,9,1,0)
    # Stand in for calls requiring scene nodes, localized text or rendering assets.
    for addr in (0x1b844,0x276278,0x2772c4,0x259058,0x259124,0x65e5bc,0x65e874,0x65ea84,0x5c5500,
                 0x56de60,0x56dfac,0x55c4d4):
        if addr not in g.traps:g.stub(addr,lambda *_:0)
    gates=[1,2]
    g.stub(0x148880,lambda *_:gates[0]);g.stub(0x142b5c,lambda *_:gates[1])
    labels=['选择装备','选择护石','穿脱装饰品','猎虫交换','替换','出售装备']
    msg=dict(zip((17,18,19,222,20,21),labels));ptrs={}
    for k,v in msg.items():
        ptrs[k]=alloc(32);c.mem_write(ptrs[k],v.encode()+b'\0')
    def message(p,group,n,_):
        sp=c.reg_read(arm_const.UC_ARM_REG_SP);key=g.get(sp+4)
        ui[group,n]=msg.get(key,key)
    g.stub(0x56fc58,message);g.stub(0x55bac0,lambda _,a,b,index:ptrs[index])
    entered=[]
    sub=[0x12,0x13,0x14,0x15,0x1d,0x1e]
    for i,addr in enumerate([0x71f108,0x71f4b8,0x71f82c,0x71fa60,0x71fcec,0x71ff44]):
        g.stub(addr,lambda *_,i=i:entered.append(i))
    def box_show():
        ui.clear();colors.clear();g.run(0x5c2034,left)
        assert 0<=byte(box+349)<6 and byte(box+350)==6
        return '|'.join(x for x in ui.values() if isinstance(x,str))
    def press(*keys,draw=True):
        for key in keys:
            g.put(pad+27644,key);g.run(0x713db8,box);g.put(pad+27644,0);tick();text=box_show() if draw and g.get(box+64)==3 and g.get(box+88)==1 else ''
        return text
    def gear(active=True):
        g.put(box+64,1);g.put(box+112,5);c.mem_write(box+313,b'\5');g.put(box+88,0)
        text=press(A)
        assert g.get(box+116)==5 and g.get(box+88)==1 and g.get(left+156)==3,(g.get(box+116),g.get(box+88),g.get(left+156),g.get(box+64))
        assert ('扩展装饰槽' in text)==active,text
        return text
    def category():
        gear();text=press(DOWN,DOWN,DOWN,A)
        assert '猎人纽扣' in text and '随从猫' in text and not entered and ui[0x1f,1]=='',text
        return text
    def cuffs():
        category();text=press(A);assert '猎人纽扣' in text,text
    def sockets(used):
        left=[ui[i,1] for i in (4,5,6)]
        assert ui[3,1].endswith(f'{used}/3') and sum('空位' in v for v in left)==3-used,(ui[3,1],left)
    def leave():
        assert '随从猫' in press(B);assert '扩展装饰槽' in press(B)
        press(B);assert g.get(box+64)==1 and g.get(box+88)==0
        return open_status()
    untouched={f'savedata:/{k}':k.encode() for k in ('system','system_backup','mhgu-sdk-0.json',
               '.z30-slots-0-1.bin','.z31-slots-0-0.bin','.z30-ready','.z31-ready')}
    g.files.update(untouched)
    select(0);equip([]);c.mem_write(source,bytes(c.mem_read(h-4,1376)))
    assert 'A装饰' not in open_status(),ui
    assert send(A)==0 and '扩展装饰槽' not in show()
    gear();press(DOWN,DOWN,DOWN)
    assert '装卸猎人纽扣' in ui['help',1] and not entered
    assert '装卸猎人纽扣' in press(0,0) and '装卸猎人纽扣' not in press(DOWN)
    g.put(helpwin,0x1777b48)  # Different window class; never borrow its child indices.
    assert '装卸猎人纽扣' not in press(UP) and ui[sub[byte(box+349)],1]=='扩展装饰槽'
    g.put(helpwin,0x1777bc0)
    assert '装卸猎人纽扣' in press(0) and not entered and g.files==untouched
    press(B)
    print('Item Box: hover, idle, reverse hover, non-Kaiwa window and exit without selecting passed')
    for i in range(6):
        gear();press(*([DOWN]*(i+(i>=3)) or [0]));assert ui[sub[byte(box+349)],1]==labels[i],ui
        press(A);assert entered==[i] and g.get(box+88)==2,entered
        entered.clear()
    gates[:]=[0,0];gear();assert colors[0x13,1]==colors[0x1d,1]==11
    assert colors[0x15,1]!=11;press(UP);assert ui[0x1e,1]=='出售装备' and byte(box+349)==5
    press(UP,UP,A);assert not entered and g.get(box+88)==1
    press(UP);assert ui[sub[byte(box+349)],1]=='扩展装饰槽'
    press(UP);assert ui[sub[byte(box+349)],1]=='穿脱装饰品'
    gates[:]=[1,2];press(B)
    gear();assert '扩展装饰槽' in press(DOWN,DOWN,DOWN,A|B) and not entered
    assert '右侧选珠' in press(A,A) and ui[0x1f,1]==''
    g.put(players+40028,1);assert '扩展装饰槽' not in press(A) and not entered
    assert ui[sub[byte(box+349)],1]=='穿脱装饰品' and ui[0x1f,1]!=''
    g.put(players+40028,0);press(B)
    print('GU item box equipment branch: all 6 stock handlers + new scrolling row, disabled flags and reverse navigation passed')
    cuffs();text=press(DOWN,A)
    assert '#9383' in text and ui[5,1]=='>空位 2' and 'B 取消' in text and g.files==untouched,text
    assert '#9383' in press(UP) and '#9383' in press(DOWN)
    assert 'A 选珠' in press(B) and ui[5,1]=='>空位 2' and g.files==untouched
    assert '已保存' in press(A,A) and ui[4,1]=='空位 1' and '#9383' in box_show()
    sockets(1)
    assert struct.unpack_from('<3H',g.files['savedata:/mhgu-slots-0-1.bin'],9)==(0,9383,0)
    leave();select(0);cuffs();assert '#9383' in press(DOWN) and '已保存' in press(A)
    leave();assert not rows(preview)
    print('Cuffs: empty slot 2 -> box, wrap, B cancel, equip to slot 2, reload and remove passed')
    stock[6099]=1  # Two sockets, discovered in the first extended-box scan.
    cuffs();assert '#6099' in press(A,A);sockets(2)
    assert ui[6,1]=='' and '孔位不足' in press(DOWN,A,A);sockets(2)
    assert '#9383' in press(DOWN,A);sockets(3)
    assert '已保存' in press(UP,A);sockets(1)
    assert '已保存' in press(DOWN,A);sockets(0)
    del stock[6099];leave();assert not rows(preview)
    print('Cuffs: 2 sockets, failed overfill, 2+1 full and both removals passed')
    cuffs();text=press(DOWN,DOWN,DOWN);assert '#9383' in text and '猛进+5' in text and '磁斩锤技+5' in text,text
    assert '已保存' in press(A,A) and '2/3' in box_show(),ui
    assert '箱中数量不足' in press(A),ui
    saved=g.files.copy();assert '>空位 3' in press(UP,A)
    press(Y,A,draw=False)  # A before the refreshed list is drawn must not remove slot 1.
    text=box_show();assert '>空位 3' in text and '#9383' in text and g.files==saved,text
    press(B);leave()
    assert colors[41,9]==0 and colors[45,9]==11,colors
    assert rows(preview)==rows(out) and rows(out)[224]==(356,10) and rows(out)[244][1]==10
    assert sorted(totals.values())==[10,10]
    assert g.run(0x2864c4,hunter,356)==1 and not g.run(0x2864c4,hunter,380)
    assert g.get(preview)==0x12345000 and g.get(preview+1032)==0x44444444
    assert {v for (group,_),v in ui.items() if group==0x2a}=={448,488}
    assert 'A装饰' not in open_status() and rows(preview)==rows(out)
    g.put(a+72,0xffffffff)
    assert send(Y)==0 and g.get(panel+92)==1
    assert send(A)==0 and g.get(panel+92)==1
    assert send(Y)==0 and g.get(panel+92)==0
    cuffs();assert '已保存' in press(A) and '1/3' in box_show()
    leave();assert {v[1] for v in rows(preview).values()}=={5}
    cuffs();press(DOWN,A);leave();assert not rows(preview) and not totals
    print('Two #9383: GU rows & totals, conditional weapon, rebuild, unequip and empty-list entry passed')
    category();text=press(DOWN,A);assert '随从猫1' in text and '随从猫2' in text
    assert '#9588' in press(A,DOWN,DOWN,A) and ui[6,1]=='>空位 3'
    assert '#9872' in press(UP) and byte(box+349)==5
    text=press(DOWN,A);assert '随从猫1' in text and '已保存' in text and passive(0,4) and not passive(1,4),text
    sockets(1)
    assert ui[4,1]=='空位 1' and ui[6,1].startswith('>改猫之腕力珠')
    text=press(B,DOWN,A,DOWN,A,A);assert '随从猫2' in text and '箱中数量不足' in text and not passive(1,4),text
    text=press(RIGHT,A);assert '#10043' in text and passive(1,11) and passive(1,13),text
    sockets(3)
    assert ui[4,1]==ui[6,1]=='' and ui[5,1].startswith('>改猫攻睡爆')
    saved=g.files.copy();press(Y,A,draw=False)
    assert '#10043' in box_show() and 'A 卸下' in ui[10,1]
    assert '#9588' in press(DOWN) and '孔位已满' in press(A)
    assert '#10043' in press(UP) and g.files==saved
    assert not rows(out) and not rows(preview) and bytes(c.mem_read(owner,11000))==initial
    assert '猎人纽扣' in press(B,B) and '猎人纽扣' in press(UP,A,Y)
    assert set(g.files)==set(untouched)|{f'savedata:/mhgu-slots-0-{i}.bin' for i in range(2)},g.files.keys()
    print('Native categories, both cats, shared counts, paging, inventory and original board paths passed')
    leave()
    # Same pre-existing skills as the screenshot, plus two cuffs. Keep all equipment columns intact.
    def change(items):
        equip(items);c.mem_write(source,bytes(c.mem_read(h-4,1376)));return open_status()
    change([2773,2773,2650]);assert rows(preview)=={75:(150,10),7:(0,5)},rows(preview)
    cuffs();press(DOWN,DOWN,DOWN,A,A);leave()
    assert {k:v[1] for k,v in rows(preview).items()}=={75:10,7:5,224:10,244:10}
    assert sorted(totals.values())==[5,10,10,10] and g.half(out+928)==150,totals
    for i in range(4):
        if g.half(preview+6+12*i) in (224,244):assert c.mem_read(preview+8+12*i,7)==bytes(7)
    # Only the local hunter gets the board. GU previews do not see the extras, even in the same frame.
    g.run(0x631430,panel,source);assert set(rows(preview))=={7,75},rows(preview)
    open_status();assert set(rows(preview))=={7,75,224,244}
    # WPN9 configured vs mismatched equip. Only stub the registry's currently equipped reply.
    name=alloc(24);c.mem_write(name,b'mhgu::WeaponRegistryV9\0')
    registry=g.run(0x7aef68,g.run(0x7cbdb4,name,0xffffffff)&0x7fffffff)
    if not registry:
        registry=alloc(40);g.run(0x7aedcc,registry,name,0,0,0,0,0)
        c.mem_write(registry+32,b'WPN9');g.put(registry+36,alloc(40))
    fn=g.get(registry+36)+4;fake=alloc(4);g.stub(fake,lambda *_:raw);g.put(fn,fake)
    for raw in (0x10010,0x10011,0):
        open_status();assert bool(g.run(0x2864c4,hunter,380))==(raw==0x10010)
        assert len([x for x in range(30) if g.half(preview+928+2*x)])==2+(raw==0x10010)
    # Controller cursor must gain a 2nd page on 10 -> 12, then clamp when it becomes empty.
    full=[2644,2646,2648,2654,2655,2660,2661,2664,2666,2667]
    change(full);assert len(rows(preview))==12 and byte(root+81)==g.half(cur+18)==g.half(cur+20)==5
    c.mem_write(cur+16,b'\x04\0');show();assert len(totals)==2,totals
    cuffs();press(A,DOWN,A);leave();assert len(rows(preview))==10 and len(totals)==10 and g.half(cur+16)==3 and g.half(cur+20)==4
    cuffs();press(DOWN,DOWN,DOWN,A);leave();assert len(rows(preview))==12 and g.half(cur+20)==5
    print('Screenshot: existing Critical Boost & Tremor Res, conditional WPN9, preview exclusion and cursor 10/12/10 passed')
    # No inventory duplication, and a different save slot must not inherit gear.
    saved=dict(g.files);select(1);change([]);assert not rows(preview) and not passive(0,4)
    select(0);open_status();assert set(rows(preview))=={224,244} and passive(0,4)
    c.mem_write(panel+76,b'\x01');assert 'A装饰' not in show();c.mem_write(panel+76,b'\0')
    g.put(scene+28,5);tick();assert '扩展装饰槽' not in gear(False) and saved==g.files
    g.put(scene+28,2);tick();assert 'A装饰' not in open_status()
    cuffs();g.fs_failures['write']=0x402;assert '写入失败' in press(A)
    leave();assert set(rows(preview))=={224,244}
    select(0);open_status();assert set(rows(preview))=={224,244}
    select(0,0);open_status();assert not rows(preview) and not passive(0,4)
    assert category()==press(X);press(B,B)
    # Only the extended box has a cuff. A queued selection should wait, not equip a blank row.
    stock[9383]=0;c.mem_write(owner+26,bytes(4));saved=g.files.copy()
    cuffs();assert '正在读取道具箱' in press(DOWN,DOWN,A)
    tick(332);assert '箱内没有可装珠子' in press(A) and ui[6,1]=='>空位 3' and g.files==saved
    stock[6250]=1;press(Y,DOWN,A);tick(16)
    assert '#6250' in box_show() and ui[5,1]=='>空位 2' and g.files==saved
    press(Y);tick(16);assert '#6250' in box_show() and ui[5,1]=='>空位 2'
    press(B);leave();assert g.files==saved
    stock[9383]=2;c.mem_write(owner+26,initial[26:30])
    print('Empty inventory, delayed box jump, refresh and cancellation without saving passed')
    # A lower ID arrives later from the extended box. Keep selection tied to the displayed ID.
    cuffs();assert '#9383' in press(DOWN,A)
    tick(16);assert '#9383' in box_show() and '#6250' in press(UP)
    assert '#9383' in press(DOWN,A);leave();assert set(rows(preview))=={224,244}
    assert send(B)==2
    print('Native skill explanation, late SDK box selection and normal B exit passed')
    print('Character reload, quest lock, remote input exclusion, failed write and new character slot reset passed')
    # Existing Forge-panel SLT1 records remain readable without a manual re-equip.
    rec=struct.pack('<4sBI9H',b'SLT1',2,1,9383,9383,*([0]*7))
    g.files['savedata:/mhgu-slots-2-1.bin']=rec+bytes(b^255 for b in rec)
    before=dict(g.files);select(2,4);open_status()
    assert rows(preview)=={224:(356,10),244:(380,10)}
    for n in (1,0,2):
        stock[9383]=n;tick(15);open_status()
        assert {k:v[1] for k,v in rows(preview).items()}==({224:5*n,244:5*n} if n else {})
    assert g.files==before
    assert all(g.files[k]==v for k,v in untouched.items())
    print('Pre-equipped legacy #9383 x2, loss and recovery of box stock passed')
    for window in (g.get(helpwin+36),0):
        g.put(helpwin+36,window)
        text=category();assert ui[13,1]==''
        assert text==press(X)==press(Y)==press(X|Y) and g.files==before
        press(B,B)
    print('Category: X/Y leave menu, original files and slot records unchanged with or without help passed')


def load_board(g,files):
    hooks={0xddc00,0xddc10,0xddcc0,0xe1e08,0xe1bbc,0xe5f20,0x632ee8,0x714b20,0x5c2034}
    sdk_handler=g.hooks.get(0x718084)
    g.inline_hooks=g.inline_hooks|hooks;g.grid_hooks=g.grid_hooks|hooks
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/PLUGIN;p.write_bytes(files[PLUGINS+PLUGIN]);ex=g.load(p,0x9800000)
        assert 'forge_onImGuiRender' not in ex
        g.run(ex['forge_onLoad'],g.alloc(72));g.run(ex['forge_onInit'],0)
    assert hooks<=g.hooks.keys(),(hooks-g.hooks.keys(),g.logs)
    assert g.hooks.get(0x718084)==sdk_handler
    assert not {0x673adc,0x63136c}.intersection(g.hooks)
    assert not any(0x8778cc<=a<0x879310 for a in g.hooks)
    return ex


def controller(g,files):
    ex=load_board(g,files)
    ui={};colors={}
    helpwin=g.calloc(1,192);g.put(helpwin,0x1777bc0)
    assert g.get(g.get(helpwin)+100)==0x6431bc  # GU 1.4 cUIOKaiwaExpWindow::setText
    def capture(c,*_):
        p,group,n,v=[c.reg_read(arm_const.UC_ARM_REG_R0+i) for i in range(4)]
        if p==helpwin:
            assert (group,n)==(9,1),f'window_kaiwa: invalid text target {group}/{n}, expected mainmap/Mes_exp (9/1)'
            group='help'  # The left menu has its own unrelated (9,1) cell.
        ui[group,n]=g.string(v) if v>0x10000 else v
    def color(c,*_):
        _,group,n,v=[c.reg_read(arm_const.UC_ARM_REG_R0+i) for i in range(4)]
        colors[group,n]=v
    g.cpu.hook_add(UC_HOOK_CODE,color,begin=0x56e6fc,end=0x56e6fc)
    for addr in (0x56ea08,0x56e808):g.cpu.hook_add(UC_HOOK_CODE,capture,begin=addr,end=addr)
    return partial(test,g,ex,ui,colors,helpwin)


def verify(mod,game):
    with zipfile.ZipFile(mod) as z:files={k:z.read(k) for k in z.namelist()}
    d,sk,fx,f=check_files(files)
    g,_=forge(game,files,mod.parent)
    check_pages(g.cpu,sk,d,fx,f,check_levels=controller(g,files))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mod',type=Path,nargs='+');p.add_argument('--game',type=Path,default='local/game')
    args=p.parse_args()
    for mod in args.mod:verify(mod,args.game)
