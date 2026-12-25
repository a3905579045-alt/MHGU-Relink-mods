"""Check the single Relink mod and replay Newtype or Series Z + MHXR with the SDK loaded first."""
import argparse, csv, hashlib, json, struct, subprocess, tempfile, zipfile
from pathlib import Path
from gu_replay import Game, REGS, STACK, arm
from verify_equipment_registry import install_fake_heap
from build_mod import game_text, ips_records, pack_ips
from build_newtype import ADAPTED, SERIES, SERIES_SDK, BASE, CHIFU, DOUBA, GUARD, PLUGINS, PROBES, PROOF, PROOFS, check_newtype
from build_dual import (DECO, EFFECT, SKILL, RESIDENT, FIRST, START, RETURNS, SMITHY, TABLES, DECO_CREATE,
                        RECIPE_FORMAT, archive_members, unpack, messages)
from verify_compat import ITEM, ITEM_DIR, ITEM_PATH, runtime_items, PATCH, find_service, replay_image
from verify_returns import verify_returns
from verify_bloodsuck import bloodsuck, WOLF, OLD_SDK_MHXR, OLD_SDK_WOLF
import build_fz_skills as fz
import verify_fz_skills
from verify_jewel_guard import Protected, upgrade
from verify_world_ice import RETIRED, read, rows, skill_checks

MHXR = 'mhxr-monsters-MOD (1)'
SDK = PLUGINS + 'mhgu-sdk.nro'
GL = PLUGINS + 'gunlance_extreme.nro'
MENU = {0x13f03c,0x127070,0xf4724,0xde21c,0x714b20,0x5c2034,0x2a2560,
        0x713cc4,0x672b98,0x672dac,0x66e3ac,0x6e7c3c,0x6f02fc}


def start(g, path, addr):
    ex = Game.load(g, path, addr, {'forge_log': lambda *_: 0})
    g.run(ex['forge_onLoad'], g.alloc(72))
    g.run(ex['forge_onInit'], 0, 0, 0, 0, count=80000000)


def install_douba(g, nro, douba, bad_sites, series):
    # Douba has only three PLT imports and no DT_REL table for gu_replay.load.
    g.cpu.mem_map(douba, 0x10000)
    g.cpu.mem_write(douba, nro)
    g.stub(douba+0x1370, lambda *_: 0)
    def hook(ret,addr,detour,saved):
        g.hook(ret,addr,detour,saved)
        # Forge preserves an existing jump, not the rewritten entry itself.
        if addr==0xe1fe4 and g.get(addr)==0xe51ff004:
            g.put(saved,g.get(addr+4))
        return ret
    g.stub(douba+0x1380, hook)
    g.stub(douba+0x1390, lambda *_: 0)
    before = dict(g.hooks)
    for bad in (*bad_sites, 0x29cec8, 0x2f2ba4, 0xe1fe4, 0x29de54, 0x29de80):
        original = g.get(bad)
        g.put(bad, 0)
        g.run(douba+0x308)
        assert g.hooks == before, hex(bad)
        g.put(bad, original)
    g.run(douba+0x308)
    installed = {0x29cec4,0x29de54,0x29de80}
    if not series:
        installed.add(0xe1fe4)
    assert {k for k,v in g.hooks.items() if before.get(k)!=v} == installed
    for entry in installed:
        g.put(entry, 0xe51ff004)
        g.put(entry+4, g.hooks[entry])
    if not series:
        g.run(douba+0xcf8)


def douba_dash(g):
    c = g.cpu
    h, party, quest, gear, vt, flags = [g.alloc(n) for n in (0x4000,128,512,4096,1536,2048)]
    g.put(0x188ca48,g.alloc(512)); g.put(0x1885b58,party); g.put(party+28,h)
    g.put(0x188ad90,quest); g.put(quest+80,2)
    g.put(h,vt); g.put(h+5060,gear); g.put(h+5068,1); g.put(h+5078,100)
    g.put(h+28,0x3f800000); g.put(gear+4+392,flags)
    skill = flags+0x3dc+4*(342//32)
    g.put(skill,1<<(342%32))
    assert g.run(0x2864c4,h,342)==1
    drawn, demon = True, False
    for off in (0x178,0x168,0x210,0x3d8,0x3ac,0x4c4):
        fn = g.alloc(4); g.put(vt+off,fn)
        g.stub(fn,lambda *_,o=off: (o==0x178 and drawn) or (o==0x4c4 and demon))
    for addr in (0x26fca4,0xe79a0,0x3a5ed0): g.stub(addr,lambda *_:0)
    # Supply a constant base attack. Run the installed skill, GU's stamina and item code.
    g.stub(0xe1fe4,lambda *_:g.put(gear+830,100))
    def meter():
        return struct.unpack('<f',c.mem_read(h+0x13e0,4))[0]
    def timer():
        return struct.unpack('<f',c.mem_read(h+0x2904,4))[0]
    def tick():
        g.run(g.hooks[0x29cec4],h,until=0x29cec4)
        drained = meter()
        c.reg_write(arm.UC_ARM_REG_R4,h); c.reg_write(arm.UC_ARM_REG_S16,0x40000000)  # +2
        g.run(0x29de54,until=0x29def8)
        return g.half(gear+830),drained,meter(),timer()
    for item,duration in ((15,10800),(16,21600)):
        c.mem_write(h+0x13e0,struct.pack('<ff',500,600))
        assert tick()==(120,499,499,0)
        g.put(h+0x2520,item); c.reg_write(arm.UC_ARM_REG_R4,h+0x2520); c.reg_write(arm.UC_ARM_REG_R7,h)
        g.run(0x2fb0dc,until=0x2fbbf4)
        assert timer()==duration
        c.reg_write(arm.UC_ARM_REG_S0,0xc1200000)  # ordinary -10 action cost
        g.run(0x2a3e50,h,0)
        assert tick()==(120,499,501,duration-2)
        drawn = False
        assert tick()==(100,501,503,duration-4)
        drawn = True
        g.put(gear+1236,11)
        assert tick()==(120,503,505,duration-6)
        demon = True
        assert tick()==(120,505,507,duration-8)  # GU's own extra countdown, not 3x
        demon = False
        g.put(gear+1236,0); g.put(h+0x2904,0x3f800000)
        assert tick()==(120,507,509,0) and tick()==(120,508,508,0)
        drawn = False
        assert tick()==(100,508,510,0)
        drawn = True
    g.put(skill,0); g.put(h+0x2904,0x40000000)
    assert tick()==(100,510,512,1)
    print('ARM: Douba x1.20, both Dash Juices x2 drawn/sheathed, Demon Mode cap, regen, expiry and no skill passed')


def skills(game, files, plugins, tmp, series=False, f1439=False):
    stop, attack, first, second, select, low = (
        (0x194364, 0x191ef0, 0x184474, 0x184570, 0x10ef84, 0x348) if f1439 else
        (0x17dd54, 0x17b934, 0x16e444, 0x16e540, 0x1051b4, 0x4c) if series else
        (0x18a11c, 0x187bf4, 0x17a3b4, 0x17a4e0, 0x10cedc, 0x168))
    image = replay_image(game, files[PATCH])
    if series:
        # Android log (1): Douba was mapped before the SDK, which chains the tick later.
        early = Game(image)
        install_fake_heap(early)
        install_douba(early,files[DOUBA],0x3240000,(0x29cec4,0x2f2ba0,0xe1fe8),series)
        early.inline_hooks = early.inline_hooks | {0x29cec4}
        early.grid_hooks = early.grid_hooks | {0x29cec4}
        start(early,plugins[SDK],0x32f0000)
        assert early.get(early.trampolines[0x29cec4]+4)==0x3240714
        early.run(0x3240cf8)
        assert early.hooks[0xe1fe4]==0x3240b14
        proof_rewards(early,files[PROOF],0x32d0000,0x32f0000,f1439)
        douba_dash(early)
    g = Game(image)
    install_fake_heap(g)
    sdk = 0x3200000
    start(g, plugins[SDK], sdk)
    # Relink writes these jumps to the game image; gu_replay normally traps only at execution.
    for entry in (0x2f2ba0, 0x148340, 0x29cec4):
        g.put(entry, 0xe51ff004)
        g.put(entry+4, g.hooks[entry])
    install_douba(g,files[DOUBA],0x3400000,(sdk+stop,),series)

    chifu = tmp / 'post_chifu.nro'
    chifu.write_bytes(files[CHIFU])
    c = 0x3440000
    if series and not f1439:
        em = plugins[PLUGINS+'em107_disufiroa.nro'].read_bytes()
        assert hashlib.sha256(em).hexdigest() == '317482e7970027d528c5dc168d81b219889f3916c04c4814220279e76cbb794b'
        target = 0x3bb92e8
        g.cpu.mem_map(0x3b90000, 0x60000)
        g.cpu.mem_write(0x3b90000, em)
        g.put(0x178428, 0xe51ff004)
        g.put(0x17842c, target)
    start(g, chifu, c)
    if series:
        assert g.hooks[0xe1fe4]==c+0x2300 and sdk+attack not in g.hooks
        g.put(0xe1fe4,0xe51ff004)
        for bad in (0,c+0x2301,0x3e00000,0xf8100000):
            g.put(0xe1fe8,bad)
            g.run(0x3400cf8)
            assert g.hooks[0xe1fe4]==c+0x2300
        g.put(0xe1fe8,c+0x2300)
        g.run(0x3400cf8)
        assert g.hooks[0xe1fe4]==0x3400b14
        g.put(0xe1fe8,0x3400b14)
        g.run(0x3400cf8)
        assert g.get(0x3403098)==c+0x2300
        if not f1439:
            assert g.get(0x178428)==0xe51ff004 and g.get(0x17842c)==target
            for caller in (target+0x50, 0x178430, target+0x54):
                g.run(c+0x1b4, 0x2000, caller, until=c+(0x240 if caller==target+0x54 else 0x1e0))
    assert {0xe1fe4 if series else sdk+attack, sdk+first, sdk+second, 0x2ad3c4, 0x2ad3a8} <= g.hooks.keys()
    hunter = g.alloc(0x4000)
    g.cpu.reg_write(arm.UC_ARM_REG_R4, hunter)
    g.cpu.reg_write(arm.UC_ARM_REG_R9 if f1439 else arm.UC_ARM_REG_R8, STACK+8)
    for off, adapter in ((first, 0x1d00), (second, 0x1d24)):
        assert files[CHIFU][adapter:adapter+8] == g.cpu.mem_read(sdk+off,8)
        # Both guard hooks must resume immediately after their two displaced instructions.
        g.put(STACK+8, 1)
        g.run(g.hooks[sdk+off], 0, STACK+8, until=sdk+off+8, count=64)
        if off == first:
            assert g.get(STACK+8) == 0
    if series:
        # A late return on the second path wrote a timer over the hunter's vtable.
        g.cpu.reg_write(arm.UC_ARM_REG_R10, STACK+12)
        g.put(STACK+12, 1)
        g.put(STACK, 0x41000000)  # 8.0 seconds
        g.put(hunter, 0x12345678)
        g.run(sdk+second+8, until=sdk+second+0x80)
        assert g.get(hunter) == 0x12345678 and g.get(STACK+8) == g.get(STACK+12) == 0
        assert g.get(hunter+0x2b40) == g.get(hunter+0x14ac) == 0x41000000
    before = set(g.hooks)
    start(g, plugins[GL], 0x3600000)
    assert len(g.hooks.keys()-before) == 13
    # These four stubs are position independent. Stop before rejoining each plugin.
    for i, (name, probes) in enumerate(PROBES.items()):
        base = 0x3800000 + i*0x10000
        if series and name.endswith('hungry_wolf.nro'):
            path = tmp / 'hungry_wolf.nro'
            path.write_bytes(files[name])
            g.put(0x16c0c0,0xe51ff004);g.put(0x16c0c4,g.hooks[0x16c0c0])
            start(g,path,base)
            assert g.get(base+0x41a8)==1 and g.hooks[0x16c0c0]==base+0x1bcc
        else:
            g.cpu.mem_map(base, 0x10000)
            g.cpu.mem_write(base, files[name])
        for site, end in probes:
            g.run(base+site, 0, 0, 0, until=base+end)
            high = 0xea000 if f1439 else 0xec000
            reg, delta, reject = {0x78c:(1,0,0x8d0), 0x814:(3,0,0x990),
                                  0x1578:(0,high+low,0x16f8), 0x1e84:(0,high+low,0x2000)}[site]
            assert g.cpu.reg_read(REGS[reg])+delta == sdk+select
            if not reg:
                # Execute the rotated ARM immediate rather than treating it as a literal.
                assert g.run(base+end, until=base+end+16)+high == sdk+select
                assert g.cpu.reg_read(REGS[1]) == sdk+(0x10cacc if f1439 else 0x100ff8 if series else 0x108c04)
            original = g.get(sdk+select+12)
            g.put(sdk+select+12, 0)
            g.run(base+site, 0, 0, 0, until=base+reject)
            g.put(sdk+select+12, original)
    if series:
        if f1439:
            assert g.get(c+0x40f4)==sdk+select
        frontier(g,c,0x3820000,hunter,f1439)
        proof_rewards(g,files[PROOF],0xf4ce0000,sdk,f1439)
    print('ARM: SDK first, Douba, both Chifu guard returns, gunlance, four selection probes and mismatch rejection passed')


def install_proof(g,nro,base):
    c=g.cpu
    # Like Douba, this old plugin has three imports and no DT_REL table.
    c.mem_map(base,0x10000);c.mem_write(base,nro)
    g.grid_hooks=g.grid_hooks|{0x387998};g.inline_hooks=g.inline_hooks|{0x387998}
    g.stub(base+0x520,lambda *_:0);g.stub(base+0x530,g.hook);g.stub(base+0x540,lambda *_:0)
    g.run(base+0xe4)
    assert g.hooks[0x387998]==base+0x1d0


def proof_rewards(g,nro,base,sdk,f1439=False):
    c=g.cpu
    select=sdk+(0x10ef84 if f1439 else 0x1051b4)
    install_proof(g,nro,base)
    quest,desc,owner,loot,peers,scene,extended=(g.calloc(1,n) for n in (9000,256,256,196,41000,512,96))
    g.put(0x188ad90,quest);g.put(quest+164,desc);g.put(quest+80,3)
    g.put(0x1885b58,peers);g.put(0x188ca48,scene)
    g.put(owner+92,loot);g.put(owner+96,48);g.put(loot+192,0xdeadbeef)
    weapon=peers+124+1236
    c.mem_write(weapon,b'\x07')
    # Even a matching pair of redirects must not make the probe read outside a plugin arena.
    for candidate in (0x31f0000,sdk+4,0x3c50000,0xf00f0000,0xf7f50000,0xffff0000,sdk):
        for entry in (0x2f2ba0,0x148340):
            g.put(entry,0xe51ff004);g.put(entry+4,(g.hooks[entry]-sdk+candidate)&0xffffffff)
        if candidate!=sdk:assert g.run(0x387998,peers+124)==7 and g.get(base+0x2088)==0
    for addr in (0x148344,sdk+0x40,select+12):
        expected=g.get(addr);g.put(addr,0)
        assert g.run(0x387998,peers+124)==7 and g.get(base+0x2088)==0
        g.put(addr,expected)
    def selected(out,*_):
        if f1439:
            c.mem_write(out,b'\xa5'*80)
            g.put(out+76,0 if g.get(extended) else 2)
            g.put(out+4,50000);g.put(out+44,extended);g.put(out+52,0)
        elif g.get(extended):g.put(out+4,50000);g.put(out+8,extended)
    if select in g.traps:c.hook_del(g.traps.pop(select))
    g.stub(select,selected)
    def finish(w,rank=5,level=14,quest_id=10001,kind=0,slots=16,carrier=10):
        g.put(desc+8,quest_id);c.mem_write(desc+13,bytes([kind,level,rank]))
        c.mem_write(weapon,bytes([w if w<16 else carrier]));g.put(extended,w if w>=16 else 0)
        c.mem_write(loot,struct.pack('<HH',339,2)*slots+bytes(4*(48-slots)))
        c.reg_write(arm.UC_ARM_REG_R4,owner);g.run(0x388648,until=0x38864c)
        items=list(struct.iter_unpack('<HH',c.mem_read(loot,192)))
        assert items[:slots]==[(339,2)]*slots and g.get(loot+192)==0xdeadbeef
        return [(i,n) for i,n in items[slots:] if i]
    for j,w in enumerate((0,7,1,11,2,12,3,9,8,14,13,6,4,10,16,17,18)):
        for rank,level,first,low in [(3,7,3255,10),(5,14,3272,5)]:
            got=finish(w,rank,level)
            assert len(got)==1 and got[0][0]==first+j and low<=got[0][1]<=2*low,(w,rank,got)
            if w>=16:
                for carrier in (0,7,9):assert finish(w,rank,level,carrier=carrier)[0][0]==first+j
    assert g.get(base+0x2088)==select
    assert not finish(15) and not finish(5) and not finish(7,rank=1) and not finish(7,slots=48)
    assert finish(7,3,10,1001)[0][0]==3256
    # Force every remainder, including both inclusive bounds and a wraparound.
    g.stub(0x3f8344,lambda *_:roll)
    for roll in (*range(12),65535):
        assert finish(3,3,7)==[(3261,10+roll%11)]
        assert finish(2,5,14)==[(3276,5+roll%6)]
        assert dict(finish(7,5,116,10001,11))=={3256:10+roll%11,3273:5+roll%6}
    c.hook_del(g.traps.pop(0x3f8344))
    g.put(quest+80,2);assert not finish(7)
    print(f'Proof ARM {base:#x}: 17 weapons, silver 10..20, gold 5..10, dual, SDK carriers/invalid build, ineligible quests and full rewards passed')


def frontier(g,c,w,h,f1439=False):
    cpu=g.cpu
    cpu.reg_write(arm.UC_ARM_REG_C13_C0_3,g.thread)
    party,quest,desc,clock,gear,vt=[g.alloc(n) for n in (128,512,32,128,4096,1024)]
    g.put(0x188ca48,g.alloc(512));g.put(0x1885b58,party);g.put(party+28,h)
    g.put(0x188ad90,quest);g.put(quest+80,2);g.put(quest+164,desc);g.put(desc+8,12010099)
    g.put(quest+204,50);g.put(quest+28,170000);g.put(0x2126764,clock);g.put(clock+56,0x42700000)
    g.put(h,vt);g.put(h+5060,gear);g.put(h+5068,1);g.put(h+5078,100+(150<<16))
    active={341}
    g.stub(0x2864c4,lambda actor,id,*_:actor==h and id in active)
    g.stub(0xe0da0,lambda owner,id,*_:owner==gear+4 and id in active)
    assert g.get(c+0x40ac)==g.get(c+0x40d8)==1
    g.run(c+0x1d38)
    assert g.get(c+0x40a0)==h and g.get(c+0x4108)==desc
    g.stub(g.get(c+0x4100),lambda *_:0)
    g.stub(g.get(c+0x40fc),lambda *_:0)
    g.stub(g.get(c+0x40f4),lambda out,*_:g.put(out+76,2) if f1439 else 0)
    # Route simulated GU guard notifications through the installed stack/cooldown handler.
    g.put(h+12768,1);g.put(gear+1236,3);g.put(vt+360,g.alloc(8))
    for address in (g.get(vt+360),0x26fca4,0xe79a0,0xe1fe4):g.stub(address,lambda *_:0)
    g.put(c+0x40b4,c+0x134)
    def block(seq,frames):
        g.put(quest+28,g.get(quest+28)-frames);g.run(c+0x1d38)
        g.put(c+0x4120,vt);g.put(c+0x4124,seq);g.run(c+0x1404,h)
        return g.get(c+0x4104)
    assert block(1,0)==block(2,59)==block(1,1)==1
    for n in range(2,12):assert block(n+1,60)==min(n,10)
    g.put(c+0x40b4,g.alloc(8))
    g.stub(g.get(c+0x40b4),lambda *_:g.put(g.get(c+0x40a4)+8,1<<16))
    assert block(13,60)==0
    def attack(kind,guards,raw=100):
        g.put(gear+1236,kind);g.put(gear+830,raw);g.put(c+0x4104,guards)
        g.run(c+0x2300,gear+4,h,0,0,0)
        return g.half(gear+830)
    for kind,inc in enumerate((30,40,0,40,0,0,0,20,30,40,0,0,0,0,40,0,30,40)):
        for n in (0,1,5,6,10):
            assert attack(kind,n)==100+min(n,5)*inc+max(n-5,0)*inc//2,(kind,n,g.half(gear+830))
    active.add(347)
    assert attack(3,10)==500 and attack(3,10,32690)==32767
    active.remove(341)
    for kind,cost in enumerate((5,1,3,2,0,0,0,2,2,2,0,1,3,2,2,0,3,3,2)):
        assert attack(kind,5)==(200 if cost else 100),kind
        assert g.run(c+0x1b4,h,0x178430)==cost,kind
    active.add(342)
    g.put(vt+0x178,g.alloc(8));g.stub(g.get(vt+0x178),lambda *_:drawn)
    for kind in (2,3):  # Extreme hammer and lance retain their GU weapon IDs.
        g.put(gear+1236,kind)
        for drawn,raw in ((False,165),(True,198),(False,165)):
            g.put(gear+830,65)
            g.run(g.hooks[0xe1fe4],gear+4,h,0,0,0)
            assert g.half(gear+830)==raw,(kind,drawn,g.half(gear+830))
    assert not g.run(c+0x1b4,h+16,0x178430)
    active.clear();assert attack(3,10)==100 and not g.run(c+0x1b4,h,0x178430)
    print('ARM: Chifu 0/1/5/6/10, saturation, melee +100, sharpness and hammer/lance 165 -> 198 -> 165 passed')

    shot,bottle,attrs,out,params=[g.alloc(256) for _ in range(5)]
    g.put(gear+1236,10);g.put(shot,0x17619e8);g.put(shot+4,52);g.put(shot+12,h)
    g.put(vt+440,g.alloc(8));g.stub(g.get(vt+440),lambda *_:0)
    g.put(vt+864,g.alloc(8))
    def debit(actor,item,delta,flag):
        assert (actor,item,delta,flag)==(h,g.half(bottle),0xffffffff,1)
        if not frozen:g.put(bottle,g.get(bottle)-65536)
    g.stub(g.get(vt+864),debit)
    g.stub(0x287fec,lambda *_:bottle);g.stub(0xe1a74,lambda *_:attrs)
    g.stub(0x282870,lambda *_:cpu.reg_write(arm.UC_ARM_REG_S0,0x3f800000))
    g.stub(g.get(c+0x411c),lambda _,s,*a:g.get(s+28))
    frozen=False
    def fire(kind,qty):
        g.put(shot+28,kind);g.put(bottle,(208+kind if kind<11 else 254)+(qty<<16))
        return g.run(c+0x2764,0,shot),g.half(bottle+2)
    assert fire(0,2)==(0,2)
    active.add(347)
    frozen=True;assert fire(1,2)==(1,2)
    frozen=False;assert fire(12,2)==(12,2)
    g.put(shot+12,h+16);assert fire(2,2)==(2,2);g.put(shot+12,h)
    def arrow(mark):
        cpu.mem_write(out,bytes(256));g.put(params+12,0x3f800000)
        for reg,val in [(arm.UC_ARM_REG_R4,out),(arm.UC_ARM_REG_R5,h),(arm.UC_ARM_REG_R7,mark),(arm.UC_ARM_REG_R8,params)]:
            cpu.reg_write(reg,val)
        g.run(c+0x272c,until=0x11b7c24)
        factor=round(struct.unpack('<f',struct.pack('<I',cpu.reg_read(arm.UC_ARM_REG_S22)))[0],3)
        return factor,(cpu.mem_read(out,256),g.get(params+12))
    for kind in range(12):
        assert fire(kind,1)==(kind,1)
        marked,left=fire(kind,2)
        assert (marked,left)==(kind+256,1),(kind,marked,left)
        for flags in ((0,2,6) if kind==4 else (0,)):
            g.put(attrs+4,flags)
            normal,original=arrow(kind);boost,effects=arrow(marked)
            assert effects==original and boost==round(normal+0.2,3),(kind,flags,normal,boost)
    print('ARM: 12 bow coatings, extra debit, single/frozen stock, physical boost and native coating effects passed')

    active.clear();active.add(346)
    event,monster,data=g.alloc(128),g.alloc(5500),g.alloc(1300)
    g.put(event+109,1);g.put(event+12,h);g.put(monster+5160,data);g.put(data+880,50000)
    g.put(w+0x41b4,g.alloc(8))
    g.stub(g.get(w+0x41b4),lambda *_:g.put(data+1160,g.get(data+1160)+1))
    def result():
        return g.run(w+0x490,h),g.run(w+0xaa4,h,0x3fa00000)
    for kind,first,second,seconds in [(0,7,21,15),(10,16,48,12),(11,16,38,11)]:
        g.put(gear+1236,kind);g.run(w+0x14a8)
        assert g.get(w+0x41b0)==w+0x3030+kind*12
        g.put(event+12,h+16);g.run(w+0x1bcc,0,event,monster);g.put(event+12,h)
        assert not g.get(w+0x41a0)
        for n in range(1,second+1):
            g.put(quest+28,g.get(quest+28)-10);g.run(w+0x1bcc,0,event,monster)
            level=int(n>=first)+int(n>=second)
            assert result()==[(0,0x3fa00000),(35,0x3faccccd),(50,0x3fb33333)][level],(kind,n,result())
        g.put(quest+28,g.get(quest+28)-60*seconds+1);assert result()[0]==50
        g.put(quest+28,g.get(quest+28)-1);assert result()==(0,0x3fa00000) and not g.get(w+0x41a0)
    print('ARM: continuous hits, both affinity and critical damage tiers, remote hits ignored, timeout reset passed')


def catalog(stock, files, series):
    def member(path, key, *other):
        before, after = (archive_members(pack[path]) for pack in (stock, files))
        raw = unpack(after, key)
        for k in (key,*other):
            after[k] = before[k]
        assert after == before
        return raw

    extra = (TABLES[SKILL], TABLES[EFFECT]) if series else ()
    assert member(RESIDENT, TABLES[DECO], *extra) == files[DECO]
    expected, actual = (rows(pack[DECO],0x41aa6666,'<BBbBb') for pack in (stock,files))
    manifests = {k:json.loads(v) for k,v in stock.items() if k.startswith(ITEM_DIR)}
    assert (FIRST,START)==(3331,10044)
    manifests[RETURNS]['items'] = [r for r in manifests[RETURNS]['items'] if r['id'] in RETIRED]
    assert len(manifests[RETURNS]['items']) == 144
    compound = manifests[ITEM_DIR+'compound_jewels.json']
    if not series:
        compound['items'] = [r for r in compound['items'] if r['id'] not in PROOFS]
    entries = {r['id']: r for doc in manifests.values() for r in doc['items']}
    assert len(RETIRED) == 158
    for i in RETIRED:
        tree = 147+i-2977 if i<2991 else 144+(i-2991)//5
        expected[i-2638] = (1+int(tree>=162),tree,10,0,0)
    for i in range(FIRST,START):
        expected[i-2638] = (0,0,0,0,0)
    if series:
        assert len(expected)==7511 and expected[3249-2638:3252-2638]==[(1,207,5,0,0)]+[(2,207,10,0,0)]*2
        expected.append((3,207,15,0,0))
        expected.append((2,206,5,0,0))
        assert [i for i,r in enumerate(expected,2638) if r[1]==206]==[10150]
        compound['items'].append(dict(entries[3251],id=10149,sort_id=10150,
            name=dict(chS='要塞珠Ⅲ【3】',chT='要塞珠Ⅲ【3】'),description=dict(chS='要塞 +15',chT='要塞 +15')))
        compound['items'].append(dict(entries[3251],id=10150,sort_id=10151,
            name=dict(chS='气刃珠【2】',chT='氣刃珠【2】'),description=dict(chS='气刃 +5',chT='氣刃 +5')))
        sk = rows(stock[SKILL],0x42080000,'<IB7H')
        fx = rows(stock[EFFECT],0x42080000,'<I14B')
        sk[207] = (207,0,0,0,0,328,329,0,0)
        sk[206] = (206,0,0,0,0,592,0,0,0)
        fx.append((592,0,1)+(0,)*12)
        for i in (328,329):fx[i]=(i,)+(1,)*14
        assert rows(files[SKILL],0x42080000,'<IB7H')==sk and rows(files[EFFECT],0x42080000,'<I14B')==fx
        for path in (SKILL,EFFECT):assert unpack(archive_members(files[RESIDENT]),TABLES[path])==files[path]
        original = rows(unpack(archive_members(stock[SMITHY]),DECO_CREATE),0x3f800000,RECIPE_FORMAT)
        assert rows(member(SMITHY,DECO_CREATE),0x3f800000,RECIPE_FORMAT)==original+[
            (10149,0,3250,1,2798,2,2796,2,0,0),(10150,0,50052,2,50053,1,50054,1,0,0)]
        assert {3250,2796,2798} <= {r[0] for r in original}
    assert actual == expected
    changed = {DECO,RESIDENT,GUARD,PATCH,'README.txt',fz.NRO,fz.MANIFEST} | ADAPTED.keys()
    changed.add(PROOF if series else fz.VILLAGE)
    if series:changed.update((SKILL,EFFECT,SMITHY))
    for lang, eye in [('chS','独眼珠【1】'),('chT','獨眼珠【1】')]:
        path, key, _, text = messages(files,lang,'itemData')
        other = []
        if series:
            for table, ids in [('skillTypeData',{207,214,215,216,218,219}),('skillData',{328,329,341,342,343,344,346,347,586})]:
                arc, tag, _, desc = messages(files,lang,table)
                old = messages(stock,lang,table)[3]
                if table=='skillData':old[-1:-1]=['','']
                assert arc==path and len(desc)==len(old)
                edits={i*2+1 for i in ids}
                spirit=1184 if table=='skillData' else 412
                edits.update((spirit,spirit+1))
                assert desc[spirit]==('气刃' if lang=='chS' else '氣刃') and desc[spirit+1].count('翻倍')==2
                douba = desc[685 if table=='skillData' else 431]
                assert '×1.20' in douba and ('强走' if lang=='chS' else '強走') in douba and '回耐' in douba
                assert '翻倍' in douba and '收刀' in douba
                if table=='skillData':
                    edits.update((656,658))
                    assert desc[656:660:2]==['要塞+1','要塞+2']
                    assert desc[657].startswith('10') and desc[659].startswith('15')
                    assert all('40%' in desc[i] and '拔刀' in desc[i] for i in (657,659))
                    for i, points, chance, scale in [(343,'10','20%','10%'), (344,'15','40%','15%')]:
                        s=desc[i*2+1]
                        assert s.startswith(points) and chance in s and scale in s and '攻' not in s
                else:
                    assert '10' in desc[415] and '15' in desc[415]
                    assert '10' in desc[433] and '15' in desc[433]
                assert {i for i,v in enumerate(desc) if old[i]!=v}==edits
                other.append(tag)
        member(path,key,*other)
        changed.add(path)
        old = messages(stock,lang,'itemData')[3]
        for i in RETIRED:
            current = 2991+5*(actual[i-2638][1]-144)
            old[2*i:2*i+2] = old[2*current:2*current+2]
            if i in entries:
                entries[i]['description'][lang] = old[2*i+1]
        for i in range(FIRST,START):
            old[2*i:2*i+2] = ['dummy','dummy']
        for i in range(3171,FIRST):
            old[2*i] = old[2*i].removeprefix('旧·' if lang=='chS' else '舊·')
        if series:
            for i in PROOFS:
                r = entries[i]
                assert not any(actual[i-2638]) and r['item_type']==0 and r['sort_id']==i+1
                assert r['rarity']==(5 if i<3272 else 8) and r['max_carry']==99
                desc = r['description'][lang].split('\r\n')[0] + '\r\n'
                desc += '2金或4银兑歌券，不混用。' if lang=='chS' else '2金或4銀兌歌券，不混用。'
                old[2*i+1] = r['description'][lang] = desc
        else:
            old[2*3255:2*3289] = ['dummy']*68
        if series:
            name='气刃' if lang=='chS' else '氣刃'
            old[2*10149:-1]=['要塞珠Ⅲ【3】','要塞 +15',name+'珠【2】',name+' +5']
        assert sum('之证･' in s or '之證･' in s for s in text[2*2991:2*FIRST]) == 34*series
        for i in entries.keys() & set(range(2991,FIRST)):
            entries[i]['name'][lang] = old[2*i]
        assert [text[2*i] for i in (3028,3029,3030,3032,3033)] == [eye]*3 + ['黑炎王珠【1】']*2
        assert not any(s.startswith(('旧','舊')) for s in text[2*2977:2*START:2])
        assert old == text
    for path, doc in manifests.items():
        assert json.loads(files[path]) == doc, path
        if doc != json.loads(stock[path]):changed.add(path)
    assert {k for k,v in files.items() if stock.get(k)!=v} == changed
    return actual


def series_files(a, files):
    # Read only the active set: the fixture may also hold disabled versions of the jewel mod.
    order = (a.newtype/'load_order.txt').read_text(encoding='utf-8-sig').splitlines()
    assert len(set(order)) == len(order) == 31 and all(Path(n).name==n and n!='..' for n in order)
    roots = [a.newtype/n for n in order]
    assert (roots.pop(23)/PATCH).read_bytes() == files[PATCH]
    assert all(root.is_dir() for root in roots)
    paths = [(p.relative_to(root).as_posix(),p) for root in roots for p in root.rglob('*') if p.is_file()]
    assert {k.casefold() for k,_ in paths} & {k.casefold() for k in files} == {'readme.txt',RESIDENT.lower()}
    nt = {k:p for k,p in paths if k.startswith((PLUGINS,ITEM_DIR))}
    assert hashlib.sha256(nt[SDK].read_bytes()).hexdigest()==SERIES_SDK
    # The standard MHXR replay uses the standalone archive. Check its inputs against this pack.
    if hashlib.sha256(nt[PLUGINS+WOLF].read_bytes()).hexdigest()==OLD_SDK_WOLF:
        a.mhxr=OLD_SDK_MHXR
    with zipfile.ZipFile(a.inputs/(a.mhxr+'.zip')) as z:
        mats=json.loads(z.read('mhxr-monsters/romfs/nativeNX/table/item/em150_materials.json'))['items']
        assert {m['id']:m['name']['chS'] for m in mats if 50052<=m['id']<=50054}=={
            50052:'烈迅龙的刚水刃翼',50053:'烈迅龙的重裂尾棘',50054:'烈迅龙的重牙'}
        rewards=json.loads(z.read('mhxr-monsters/romfs/nativeNX/table/monster_reward/em150_fiercewater_nargacuga.json'))['rewards']
        assert {50052,50053,50054}<={e['item'] for r in rewards for group in r['groups'] if group['condition']=='capture'
                                   for e in group['entries'] if e['weight']>0 and e['quantity']>0}
        for n in z.namelist():
            if n.startswith(('mhxr-monsters/'+ITEM_DIR,'mhxr-monsters/romfs/nativeNX/table/equipment/weapon/em098_w')) or n.endswith('/'+WOLF):
                assert z.read(n)==(a.newtype/n).read_bytes(), n
    original = archive_members((a.game/RESIDENT).read_bytes())
    def changes(arc):
        return {key for key in arc if arc[key]!=original[key] and unpack(arc,key)!=unpack(original,key)}
    assert changes(archive_members(files[RESIDENT]))==set(TABLES.values())
    weapon, carry = [archive_members(p.read_bytes()) for k,p in paths if k==RESIDENT]
    assert changes(weapon)=={(b'table\\kireajiData',0x6e972f76)} and changes(carry)=={ITEM}
    baseline, legacy = (runtime_items(unpack(arc,ITEM)) for arc in (original,carry))
    edits = [i for i,(x,y) in enumerate(zip(baseline,legacy,strict=True)) if x!=y]
    assert len(edits)==516 and all(i%56==14 and legacy[i]==99 and i<2977*56 for i in edits)
    return nt, legacy


def check_legacy99(g, tick, legacy, jewels):
    addr = g.get(g.get(g.mgr+28)+108)
    damaged = legacy[:-28] + b'\x01' + legacy[-27:]
    combined = legacy[:2977*56] + runtime_items(jewels)[2977*56:]
    for before, expected in ((damaged,damaged),(legacy,combined),(combined,combined)):
        g.cpu.mem_write(addr,before)
        g.run(tick,0)
        assert g.cpu.mem_read(addr,len(expected))==expected
    print('ARM: 516 Carry 99 limits and 14 jewel rows coexist, unexpected rows untouched')


def verify(a, tmp):
    a.mhxr = 'mhxr-monsters-MOD (2)' if a.series else MHXR
    stock, files = read(a.base, BASE), read(a.mod)
    if a.series:
        nt, legacy = series_files(a, files)
    else:
        check_newtype(a.newtype)
        paths = subprocess.check_output(['tar','-tf',a.newtype]).decode('utf-8').splitlines()
        other = {p.split('/',1)[1].casefold() for p in paths if not p.endswith('/')}
        assert other & {p.casefold() for p in stock} == {SDK.casefold(), GL.casefold()}
        assert not other.intersection(k.casefold() for k in files)
        subprocess.run(['tar','-xf',a.newtype,'-C',tmp,'--no-same-owner','--no-same-permissions',
                        '--include','*.nro','--include','*.ntc','--include','*.json'], check=True)
        nt = {p.relative_to(tmp).as_posix().split('/',1)[1]:p for p in tmp.rglob('*') if p.is_file()}
    assert files.keys() == (stock.keys() - {SDK, GL, PROOF}) | {GUARD,fz.NRO,fz.MANIFEST} | ({PROOF} if a.series else set())
    assert len([k for k in files if k.startswith(PLUGINS) and k.endswith('.nro')]) == 12+a.series
    assert {k.split('/',1)[0] for k in files} == {'README.txt', 'romfs', 'exefs'}
    text = game_text((a.game/'exefs/main').read_bytes())
    records = dict(ips_records(stock[PATCH],len(text)))
    reward = {k for k in records if 0x3874e0 <= k < 0x388650}
    assert reward == {0x3878e0,0x387b00,0x387c7c,0x388554,0x388600,0x388648}
    expected = pack_ips((k,v) for k,v in records.items() if k not in reward)
    if a.series:
        assert hashlib.sha256(expected).hexdigest()=='1f3c4c78020a4b472d5b144e61dc6923ccec20730f305d4228b90918493381ad'
        assert hashlib.sha256(files[PATCH]).hexdigest()=='575814fa3c07170e9a05a54ed3623c2706ef0e3ee9a0757bed1092128e6725ec'
        actual = dict(ips_records(files[PATCH],len(text)))
        assert all(actual[k] == records[k] for k in reward-{0x388554})
        a0,b0=actual[0x388554],records[0x388554]
        assert a0[:0x4c]==b0[:0x4c] and a0[0x68:0x98]==b0[0x68:0x98] and len(a0)==len(b0)
        assert hashlib.sha256(pack_ips((k,v) for k,v in actual.items() if k not in reward)).hexdigest()=='45722417bbe731435bf0982a75abcc6eda0c12e874045a89043befb9d265fc9e'
        free = b'JewelGuard: free craft compatible' in files[GUARD]
        notes = files['README.txt'].decode('utf-8-sig')
        assert '暂时停发' not in notes and '原价 500z' not in notes and '2 金或 4 银，金银不可混用' in notes and '3%' in notes
        assert all(tag in notes for tag in ('边境五技','要塞珠Ⅲ','气刃珠【2】','474 条配方，60 页','232 条新增'))
        with a.mod.with_name(a.mod.stem+'-技能对照.csv').open(encoding='utf-8-sig') as f:
            sheet=list(csv.reader(f))[1:]
        assert len(sheet)==524 and [(r[3],r[5]) for r in sheet if r[0]=='207']==[('要塞+1','328'),('要塞+2','329')]
        assert [(r[3],r[5]) for r in sheet if r[0]=='206']==[('气刃','592')]
        assert any(r[5]=='342' and '药效消耗翻倍，收刀也生效' in r[4] for r in sheet)
        assert all(t in notes for t in ('强走药 G','收刀、拔刀','5～10 张','10～20 张','长枪 51003、大锤 51002'))
        assert ('允许免素材' if free else '限制免素材') in notes.splitlines()[0]
        assert ('制作本包珠子前请先关闭' in notes) != free
    else:
        assert files[PATCH] == expected
        assert replay_image(a.game,files[PATCH])[256+0x3874e0:256+0x388650] == text[0x3874e0:0x388650]
    d = catalog(stock, files, a.series)
    assert all(hashlib.sha256(files[k]).hexdigest()==digest for k,digest in (SERIES if a.series else ADAPTED).items())
    assert a.mod.with_name(a.mod.stem+'-安装说明.txt').read_bytes() == files['README.txt']
    items = {k:p.read_bytes() for k,p in nt.items() if k.startswith(ITEM_DIR)}
    def ids(entries):
        return [r['id'] for k,b in entries.items() if k.startswith(ITEM_DIR) for r in json.loads(b)['items']]
    assert sorted(ids(files)) == [*range(2991,3289 if a.series else 3255),*range(3289,3331),*range(10044,10149+2*a.series),16000,*fz.IDS]
    assert len(set(ids(items))) == len(ids(items)) == (408 if a.series else 73)
    assert set(ids(items)).isdisjoint(ids(files))
    assert not any(s in files['README.txt'].decode('utf-8-sig') for s in ('仅供回收','仅可卸下回收','旧·'))
    print('ZIP: shared files and disjoint IDs, 6713 Z IDs released, 158 inherited jewels; weapon proofs:',a.series)
    skills(a.game, files, nt, tmp, series=a.series)
    bloodsuck(a.game, files, nt[SDK], a.inputs/(a.mhxr+'.zip'), tmp, heal_only=a.series)
    guard = upgrade(a.game, stock, files, nt[SDK], tmp)
    sk = rows(files[SKILL],0x42080000,'<IB7H')
    fx = rows(files[EFFECT],0x42080000,'<I14B')
    shop = rows(unpack(archive_members(files[SMITHY]),DECO_CREATE),0x3f800000,RECIPE_FORMAT)
    assert len(shop)==len({r[0] for r in shop})==472+2*a.series and not RETIRED.intersection(r[0] for r in shop)
    assert not any(3255<=i<3289 or FIRST<=i<START for r in shop for i in r[::2])
    if a.series:
        materials = {i for r in shop for i in r[2::2] if i>=FIRST}
        assert len(materials)==29 and materials<=set(ids(items))
        print('Series Z: 408 external IDs, 29/29 materials, no weapon sharpness table conflict')
    g = skill_checks(a, files|{SDK:nt[SDK].read_bytes()}, d, sk, fx, shop, inherited=RETIRED, mhxr=a.mhxr, consumables=fz.IDS)

    ls = 0x3480000 if a.series else None
    if ls:
        weapon = nt[PLUGINS+'long_sword_extreme.nro']
        assert hashlib.sha256(weapon.read_bytes()).hexdigest()=='3386e50b1ef28d51d0d75941b3f017a844a3e5e8dc2f7d5f7f663b1c4b2eaadc'
        start(g, weapon, ls)
    verify_fz_skills.replay(g,stock,files,a.mod,tmp,sk,d,fx,ls=ls)

    if a.series:
        class Series(Protected):
            def __init__(self, image, sdk, manifests):
                super().__init__(image, sdk, manifests)
                check_legacy99(self, self.attach(guard), legacy, files[ITEM_PATH])

        # verify_returns already supplies the MHXR items and 104 synthetic monster materials.
        return verify_returns(a, files|{SDK:nt[SDK].read_bytes()}, session=Series, inherited=RETIRED, mhxr=a.mhxr, consumables=fz.IDS)

    class Newtype(Protected):
        inline_hooks = Protected.inline_hooks | MENU
        grid_hooks = Protected.grid_hooks | MENU

        def __init__(self, image, sdk, manifests):
            manifests.update({'app:/'+k[6:]:p.read_bytes() for k,p in nt.items()
                              if k.startswith('romfs/nativeNX/table/equipment/') or k.endswith('.ntc')})
            super().__init__(image, sdk, manifests)
            card = self.alloc(32000)  # Synthetic guild card for the in-memory character.
            self.put(0x1857668,card); self.put(card+0x8d0,1); self.put(card+0x8d4,2)
            assert find_service(self,b'mhgu::EquipmentMenuV1',b'EQM1')
            assert find_service(self,b'mhgu::EquipmentSessionV2',b'EQS2')
            before = dict(self.hooks)
            start(self, nt[PLUGINS+'equipment_newtype.nro'], 0x3800000)
            assert MENU <= self.hooks.keys() and MENU-{0xf4724} <= self.hooks.keys()-before.keys()
            self.attach(guard)
            print('ARM: EQM1/EQS2, Newtype menu with equipment manifests passed')

    verify_returns(a, files|items|{SDK:nt[SDK].read_bytes()}, session=Newtype, inherited=RETIRED, mhxr=MHXR, consumables=fz.IDS)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run this validator with assertions enabled')
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('base', 'newtype', 'mod'):
        p.add_argument(arg, type=Path)
    p.add_argument('--series', action='store_true', help='Second input is the active Series Z + Carry99 (table version) mods directory')
    p.add_argument('--game', type=Path, default='local/game')
    p.add_argument('--inputs', type=Path, default='local/inputs')
    args = p.parse_args()
    with tempfile.TemporaryDirectory(dir=args.mod.parent) as directory:
        verify(args, Path(directory))
