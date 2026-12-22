"""Cold upgrade and failure replay with synthetic GU buffers and in-memory SDK saves."""
import json, struct, zlib
from gu_replay import Game, MANAGER
from verify_item_box import FILE, PUT, TAKE, QUANTITY, SAVE, UPDATE
from build_newtype import GUARD, PLUGINS, RETURNS
from verify_compat import ITEM_DIR, PATCH, replay_image
from verify_returns import Session, TEST_ITEMS

ROLE = 0x3e0db8
SMITHY_HOOKS = {0x6f5064,0x6fdf14}
STARTS = (1625208,2803001,3980797)
BACKUP = 'savedata:/mhgu-jewels-0.bin'
COUNTS = {2677:9,2977:3,2991:3,2995:53,3028:1,3029:1,3030:3,3032:3,3033:1,
          3082:1,3215:222,3256:1,3273:2,10044:6,10076:5,10148:9999,3331:4,6002:2}


class Protected(Session):
    inline_hooks = Session.inline_hooks | {ROLE} | SMITHY_HOOKS
    grid_hooks = Session.grid_hooks | {ROLE} | SMITHY_HOOKS

    def load(self, path, addr):
        # Test in the real low Forge region, with another plugin ahead of the SDK.
        return super().load(path, 0x3220000)

    def attach(self, path):
        def chain(ret, addr, detour, saved):
            if addr in SMITHY_HOOKS:
                assert addr not in self.hooks
                self.hook(ret,addr,detour,saved)
                self.put(addr,0xe51ff004);self.put(addr+4,detour)
                return ret
            if addr == ROLE:
                return self.hook(ret,addr,detour,saved)
            assert addr == UPDATE
            self.put(saved,self.hooks[addr])
            self.hooks[addr] = detour
            self.cpu.mem_write(ret,bytes(24))
            return ret

        # Model Forge's SDK-first jumps, then let gu_replay handle SDK -> GU dispatch.
        c = self.cpu
        original = bytes(c.mem_read(UPDATE,8))
        for addr in (UPDATE,SAVE,QUANTITY):
            self.put(addr,0xe51ff004);self.put(addr+4,self.hooks[addr])
        ex = Game.load(self,path,0x3400000,{'forge_hook_create':chain})
        self.run(ex['forge_onLoad'],self.alloc(72),count=1000000)
        before = dict(self.hooks)
        self.run(ex['forge_onInit'],0,0,0,0,count=1000000)
        assert {k for k,v in self.hooks.items() if before.get(k)!=v} == {UPDATE,ROLE} | SMITHY_HOOKS
        assert any('smithy material checks installed' in msg for _,msg in self.logs)
        c.mem_write(UPDATE,original)
        self.buffer = self.alloc(5159064)
        self.put(MANAGER+40,self.buffer)
        c.mem_write(self.buffer,struct.pack('<I4B5I',198,1,1,1,0,28,145200,*STARTS))
        for i,offset in enumerate(STARTS):
            c.mem_write(self.buffer+offset,bytes([65+i])*44)
        self.defer_creates = True
        self.put(0x188c670,self.alloc(30000))
        # Keep GU's slot confirmation and inventory reader, skip rendering and other save sections.
        for pc in (0x3e071c,0xdaba4,0xdad24,0x65f118,0x65e794,0x3e0b98):
            self.stub(pc,lambda *_:0)
        self.stub(0x65f270,lambda *_:1)
        c.mem_write(0x3e77c8,struct.pack('<I',0xe8bd8830))
        return ex['forge_onUpdate']

    def select(self, stream, slot=0):
        self.incoming = iter(stream)
        self.put(MANAGER+56,1);self.put(MANAGER+60,14);self.put(MANAGER+64,slot)
        self.cpu.mem_write(self.buffer+7,bytes([slot]))
        self.cpu.hook_del(self.traps.pop(UPDATE))
        self.run(self.hooks[UPDATE],MANAGER,count=90000000)
        self.stub(UPDATE,self.save_update)
        assert next(self.incoming,None) is None and self.get(MANAGER+60)==17


def upgrade(game, stock, files, sdk, tmp):
    old, guard = tmp/'old.nro', tmp/'guard.nro'
    old.write_bytes(stock[PLUGINS+'mhgu-sdk.nro'])
    guard.write_bytes(files[GUARD])
    image = replay_image(game,files[PATCH])

    def boot(pack, plugin):
        # The full catalog is exercised by verify_returns.
        manifest = json.loads(pack[RETURNS])
        manifest['items'] = [r for r in manifest['items'] if r['id'] in COUNTS]
        items = {k:v for k,v in pack.items() if k.startswith(ITEM_DIR)}
        items[RETURNS] = json.dumps(manifest,ensure_ascii=False).encode()
        if plugin!=old:items.update(TEST_ITEMS)
        cls = Session if plugin==old else Protected
        g = cls(image,plugin,{'app:/'+k[6:]:v for k,v in items.items()})
        card = g.alloc(32000)
        g.put(0x1857668,card);g.put(card+0x8d0,1);g.put(card+0x8d4,2)
        if cls is Protected:g.attach(guard)
        return g

    def counts(g):return {i:g.run(QUANTITY,g.box,i) for i in COUNTS}

    g = boot(stock,old)
    g.select([0]*4600)
    for i,n in COUNTS.items():assert not g.run(PUT,g.box,i,n,0)
    stream, side = g.save()
    assert counts(g)==COUNTS and side
    for addr in (UPDATE,SAVE,QUANTITY):
        g.put(addr,0xe51ff004);g.put(addr+4,g.hooks[addr])
    before = dict(g.hooks)
    ex = Game.load(g,guard,0x3900000)
    g.run(ex['forge_onLoad'],g.alloc(72),count=1000000)
    g.run(ex['forge_onInit'],0,0,0,0,count=1000000)
    assert g.hooks.keys()-before.keys()==SMITHY_HOOKS and all(g.hooks[k]==v for k,v in before.items())
    assert 'protection disabled' in g.logs[-1][1]
    g = boot(files,sdk)
    g.files[FILE] = side
    g.select(stream)
    assert counts(g)==COUNTS and g.save()[0]==stream
    backup = g.files[BACKUP]
    assert backup[56:-4]==g.files[FILE] and zlib.crc32(backup[:-4])==int.from_bytes(backup[-4:],'little')
    print('Upgrade: 17:42 SDK -> selected SDK, GU, stored silver/gold proofs, missing Z, redefined 6002 x2, compounds, Ice and overflow passed')

    g = boot(files,sdk)
    g.select(stream)
    assert {i:n for i,n in counts(g).items() if n}=={2677:9,2977:3}
    role = g.buffer+STARTS[0]
    g.files[BACKUP] = backup
    for pos in (role,role+91000):
        byte = bytes(g.cpu.mem_read(pos,1))
        g.cpu.mem_write(pos,b'!');g.select(stream);g.cpu.mem_write(pos,byte)
        assert FILE not in g.files
    g.files[BACKUP] = backup[:-1]+bytes([backup[-1]^1])
    g.select(stream);assert FILE not in g.files
    g.files[BACKUP] = backup
    g.fs_failures['rename'] = 0x888
    g.select(stream);assert FILE not in g.files and g.files[BACKUP]==backup
    g.select(stream);assert counts(g)==COUNTS and g.files[FILE]==backup[56:-4]
    g.select(stream);assert counts(g)==COUNTS
    assert g.run(TAKE,g.box,2995,1)==52
    g.cpu.mem_write(role+200,b'!')
    g.save(False);assert g.files[BACKUP]==backup
    g.fs_failures['set_size'] = 0x888
    g.save();assert not g.fs_failures and g.files[BACKUP]==backup
    g.cpu.mem_write(role+200,b'\0')
    _, fewer = g.save()
    assert g.files[BACKUP][56:-4]==fewer and fewer!=side
    g.files[BACKUP] = backup
    for ext in ('json','tmp','bak'):
        del g.files[FILE]
        g.files[FILE[:-4]+ext] = fewer
        g.select(stream);assert counts(g)[2995]==52 and g.files[FILE]==fewer
    for bad in (b'{',b'{"version":3,"slot":0,"data":{}}',b'{"version":2,"slot":1,"data":{}}'):
        g.files[FILE] = bad
        g.select(stream);assert g.files[FILE]==bad and not counts(g)[2995]
    print('Recovery: missing files, progress, wrong character, checksum, retry, failed saves, no rollback or duplication passed')

    for slot in (1,2):
        main = FILE.replace('-0.',f'-{slot}.')
        paired = BACKUP.replace('-0.',f'-{slot}.')
        g.files[paired] = backup
        g.select([1,1]*2300,slot)
        assert main not in g.files and not counts(g)[2995]
        assert not g.run(PUT,g.box,10044,100+slot,0)
        full, extra = g.save()
        assert json.loads(extra)['data']['item_box_extra']==[[2300,10044,100+slot]]
        del g.files[main]
        g.select(full,slot)
        assert g.files[main]==extra and counts(g)[10044]==100+slot and g.files[BACKUP]==backup
    print('Slots: all three, isolated backups, items beyond the retail 2300 cells passed')
    return guard
