"""Replay the shipped MHXR trait and Bloodsuck together on Newtype's HDM2 service."""
import hashlib, json, zipfile
from gu_replay import Game, QUEST, arm, UC_HOOK_CODE
from verify_equipment_traits import EQUIPMENT_HOOKS, init_tables, make_quest_actor_and_tables
from verify_equipment_registry import install_fake_heap
from verify_compat import PATCH, PLUGINS, find_service, replay_image

WOLF = 'em098_immortal_zinogre.nro'
OLD_SDK_MHXR = 'mhxr-monsters-MOD-旧SDK版(ede5fde)'
OLD_SDK_WOLF = '3c2001812e4c2e9c6fce61e8ce7de8fb54f2e8a84e0e85af689c81307f2b88e3'


def bloodsuck(game, files, sdk, mhxr, tmp, heal_only=False):
    jewel = tmp / 'bloodsuck.nro'
    jewel.write_bytes(files[PLUGINS+jewel.name])
    wolf = tmp / WOLF
    with zipfile.ZipFile(mhxr) as z:
        plugin = z.read('mhxr-monsters/'+PLUGINS+wolf.name)
        # The media calls around GU's 0x2a451c heal moved between builds.
        digest,media={
            OLD_SDK_MHXR:(OLD_SDK_WOLF,(0x164f0,0x16250,0x165b0,0x11b18,0x16194)),
            'mhxr-monsters-MOD (2)':('7b71dd0d6153256f7912bfd5fd000086a81617034d79285b86d1bb1066fc9907',
                                     (0x164d0,0x16260,0x16590,0x11b28,0x161a4)),
        }.get(mhxr.stem,('f4c24d93a95730c15f31850da1333206f77b50a11978e24531cd41a62ee5620d',
                          (0x163b0,0x16140,0x16470,0x11a08,0x16084)))
        assert hashlib.sha256(plugin).hexdigest()==digest
        wolf.write_bytes(plugin)
        weapons = {'app:/'+n.split('/romfs/')[1]:z.read(n) for n in z.namelist()
                   if n.startswith('mhxr-monsters/romfs/nativeNX/table/equipment/weapon/em098_w')}
    kinds = sorted(json.loads(b)['weapon'] for b in weapons.values())
    assert kinds == [0,1,2,3,4,6,7,8,9,10,11,12]
    image = replay_image(game, files[PATCH])
    em = 0xf0530000
    for order in ((jewel, wolf), (wolf, jewel)):
        g = Game(image)
        c = g.cpu
        g.inline_hooks = (g.inline_hooks | EQUIPMENT_HOOKS) - {0x152960}
        install_fake_heap(g)
        c.reg_write(arm.UC_ARM_REG_C13_C0_3,g.thread)
        g.put(0x188ca48,g.alloc(512))
        g.romfs.update(weapons)
        g.dirs.add('app:/nativeNX/table/equipment')
        for path in (sdk,*order):
            hooks = dict(g.hooks)
            exports = g.load(path, {sdk:0x3200000, jewel:0x3450000, wolf:em}[path],
                             {'forge_log':lambda level,fmt,*_:g.logs.append((level,g.string(fmt)))} if path==jewel else {})
            g.run(exports['forge_onLoad'],g.alloc(72))
            g.run(exports['forge_onInit'],0,0,0,0,count=80000000)
            if path == sdk:
                collision = g.hooks[0x16c0c0]
                for entry in (0x2f2ba0,0x148340,0x16c0c0):
                    g.put(entry,0xe51ff004);g.put(entry+4,g.hooks[entry])
            if path == jewel:
                if heal_only:
                    # First HDM2 registration can install SDK callbacks, but none from this NRO.
                    assert not any(0x3450000<=p<0x3460000 for p in g.hooks.values())
                    assert all(g.hooks.get(k)==hooks.get(k) for k in (0x2ee508,0xe1fe4))
                update = exports['forge_onUpdate']
        env = make_quest_actor_and_tables(g)
        for slot in range(1,len(kinds)):
            for table in (20,34,48):
                g.put(env['s_equip']+4*(table+slot),g.alloc(256))
        init_tables(g,env,run_armor=False)
        actor, equip, buffs = env['actor'], env['equip'], env['buffs']
        g.put(actor+0x13cc,1)
        g.put(QUEST+0x50,2);g.put(QUEST+0xa4,g.alloc(16));g.put(g.get(QUEST+0xa4)+8,1)
        g.stub(0x3a5ed0,lambda *_:0)
        # GU is linked at zero in gu_replay. Give MHXR's non-null cached main a heal alias; stub only media.
        g.put(em+0x2b0bc,0x4000000)
        c.mem_map(0x42a4000,4096)
        g.put(0x42a451c,0xe51ff004);g.put(0x42a4520,0x2a451c)
        for off in media:
            g.stub(em+off,lambda *_:1)
        report = g.get(find_service(g,b'mhgu::HunterDamageV2',b'HDM2')+4)
        event = g.alloc(36)
        g.put(event+12,0x3f800000)
        hp = actor+0x13d6
        calls = []
        c.hook_add(UC_HOOK_CODE,lambda c,*_:calls.append(c.reg_read(arm.UC_ARM_REG_R1)),begin=0x2a451c,end=0x2a451c)
        g.stub(0x27c8f8,lambda *_:roll)

        def hit(amount, heals, local=True):
            before = g.half(hp)
            calls.clear()
            g.put(event+16,amount);g.put(event+24,int(local))
            assert g.run(report,event)==1
            if heal_only: assert g.get(0x3450000+0x20d4)==0
            assert sorted(calls)==sorted(heals) and g.half(hp)==min(150,before+sum(heals)), (order,kind,amount,calls,g.half(hp))

        for kind in kinds:
            g.put(equip+28,7+kind+(230<<16))
            g.put(equip+1236,kind)
            g.put(hp,10+(150<<16))
            g.put(buffs+0x3dc+343//8,0)
            g.run(update)
            roll = 0
            hit(1000,[])
            g.put(equip+28,7+kind+(231<<16))
            hit(1000,[50])
            g.put(hp,10+(150<<16))
            hit(900,[])
            g.put(buffs+0x3dc+343//8,1<<7)
            hit(1000,[],local=False)
            hit(100,[50,10])
            g.put(hp,10+(150<<16))
            g.put(buffs+0x3dc+343//8,1<<8)
            roll = 40
            hit(800,[])
            roll = 39
            hit(200,[50,30])
            g.put(equip+28,7+kind+(230<<16))
            hit(1000,[30])
            g.put(equip+28,7+kind+(231<<16))
            assert g.half(hp)==120
            hit(1000,[30,50] if order[0]==jewel else [50])
            if heal_only:
                g.put(equip+28,7+kind+(230<<16))
                hit(100,[])
                g.put(hp,10+(150<<16))
                g.put(buffs+0x3dc+343//8,1<<7)
                roll=20;hit(200,[])
                roll=19;hit(1,[1]);hit(300,[20])
        assert g.hooks[0x16c0c0]==collision
    print('ARM: MHXR 12 weapon pairs, both HDM2 orders, independent siphon and Bloodsuck +1/+2, local hits and max HP passed')
