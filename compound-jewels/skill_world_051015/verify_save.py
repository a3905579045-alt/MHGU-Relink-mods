"""Rehearse native GU 1.4 system and system_backup I/O with synthetic in-memory files only."""
import argparse,zipfile
from pathlib import Path
from build_slots import PATCH, PLUGINS, PLUGIN, ips_records
from verify_compat import replay
from verify_native import load_board

ROOT = 'savedata:/'
SDK_PATH = 'app:/nativeNX/plugins/mhgu-sdk.nro'
READ, WRITE, EXISTS = 0x8778cc,0x877c20,0x878c24
SIZE = 0x4eb8bc
DATA = 0x8100000
NAMES = ('system','system_backup')
KEYS = (0x36b2ee74,0xd0819b92)


class Machine:
    def __init__(self,game,files,seed,sdk=None):
        g=self.g=replay(game,files[PATCH] if files else b'PATCHEOF')
        c=g.cpu
        self.paths=[]
        g.files=dict(seed)
        self.s=s=g.calloc(1,4096);g.put(0x2120320,s)
        self.arg=g.alloc(100)
        c.mem_map(DATA,0x500000)
        if files:
            g.romfs[SDK_PATH]=sdk
            load_board(g,files)
        # Real GU mount/refcount/cleanup, mocked account, OS, libc and byte streams.
        g.stub(0x889290,lambda *_:s+3500)
        g.stub(0x13f0dfc,lambda *_:0);g.stub(0x13f0de4,lambda *_:1)
        def mount(name,*_):
            assert g.string(name)=='savedata' and g.mount()
            return 0
        g.stub(0x13f0e08,mount);g.stub(0x13f0df0,mount);g.stub(0x13f0da8,g.unmount)
        g.stub(0x13effbc,lambda a,b,n,_:int(c.mem_read(a,n)!=c.mem_read(b,n)))
        g.stub(0x13efd88,lambda a,*_:len(g.string(a)))
        g.stub(0x13efe3c,lambda p,a,n,_:c.mem_write(p,g.string(a).encode().ljust(n,b'\0')) or p)
        c.hook_del(g.traps.pop(0x13eff2c))
        def fmt(p,n,f,name):
            val=g.string(f)%g.string(name);assert len(val)<n
            c.mem_write(p,val.encode()+b'\0');return len(val)
        g.stub(0x13eff2c,fmt)
        def key(p):
            path=g.string(p).replace('\\','/');self.paths.append(path);return path
        def stream(_,p,mode,__):
            self.current=key(p);self.at=0
            if mode==19:g.files[self.current]=b''
            else:assert mode==17
        def take(_,p,n,__):
            b=g.files[self.current][self.at:self.at+n];self.at+=len(b);c.mem_write(p,b);return len(b)
        def send(_,p,n,__):
            g.files[self.current]+=bytes(c.mem_read(p,n));return n
        def remove(p,*_):
            del g.files[key(p)];return 1
        g.stub(0x82b004,lambda p,*_:int(key(p) in g.files))
        g.stub(0x878f64,lambda _,p,*a:int(key(p).startswith(ROOT)))
        g.stub(0x82a440,stream);g.stub(0x82710c,take);g.stub(0x827cd0,send)
        g.stub(0x8282cc,lambda _,p,*a:send(0,p+12,4,0))
        g.stub(0x826fe4,lambda _,n,*a:setattr(self,'at',self.at+n))
        g.stub(0x82a66c,lambda _,p,*a:int(key(p) in g.files));g.stub(0x829a60,remove)
        for a in (0x838008,0x8260d4,0x82772c,0x82806c,0x827fb8,0x838168,0x8277c4,0x838024,0x82a4c8,
                  0x826130,0x828b70,0x828cf8,0x828bc4):g.stub(a,lambda *_:0)

    def op(self,action,name='system',payload=None):
        g=self.g;s=self.s;c=g.cpu;p=self.arg
        self.paths.clear()
        c.mem_write(p,name.encode()+b'\0');g.run(0x878d54,s,p)
        if action in (READ,WRITE):
            g.put(s+3268,0);g.put(s+56,4)
            assert g.run(0x8777f4,s,DATA,SIZE-36,p)==0
            if name in NAMES:assert g.get(s+80)==KEYS[NAMES.index(name)]
            c.mem_write(DATA,payload if payload is not None else b'\0'*16)
        g.put(s+36,0);g.put(p+80,0)
        rc=g.run(action,s,p+80,count=60000000)
        assert not (g.io_mount or g.opened or g.get(s+3868) or g.get(s+32))
        if action==EXISTS:return (rc,g.get(p+80))
        return g.get(s+36)


def run(game,mod):
    with zipfile.ZipFile(mod) as z:
        assert z.testzip() is None
        files={p:z.read(p) for p in (PATCH, PLUGINS+PLUGIN, PLUGINS+'mhgu-sdk.nro')}
        assert mod.with_name(mod.stem+'-安装说明.txt').read_bytes()==z.read('README.txt')
    assert not any(k in blob for k in (b'Z30 save active',b'Z30 save blocked',b'wrong SDK build') for blob in files.values())
    assert not any(k in blob for k in (b'.z30-',b'.z31-',b'mhgu-original-') for blob in files.values())
    assert not any(k in files[PLUGINS+PLUGIN] for k in (b'forge_fs_openFile',b'savedata:/system',b'cleanup stopped'))
    assert all(a+len(b)<=0x8778cc or a>=0x879310 for a,b in ips_records(files[PATCH],0x1000000))
    sdk=files[PLUGINS+'mhgu-sdk.nro']
    assert b':/mhgu-sdk-' in sdk
    # The wrong-sized SDK overlay used to abort before GU even tried to open system.
    leftovers={ROOT+k:k.encode() for k in ('.z30-system','.z31-system','.z30-ready','.z31-ready',
                 '.z30-orig-system','mhgu-sdk-0.json','mhgu-slots-0-1.bin')}
    vanilla=Machine(game,None,leftovers)
    for j,n in enumerate(NAMES):
        assert vanilla.op(WRITE,n,bytes([10+j])*(SIZE-36))==0
        raw=vanilla.g.files[ROOT+n]
        assert len(raw)==SIZE and int.from_bytes(raw[20:24],'little')==KEYS[j]
    for overlay in (sdk,b'other SDK (wrong build size)',None):
        m=Machine(game,files,vanilla.g.files,overlay)
        for j,n in enumerate(NAMES):
            assert m.op(EXISTS,n)==(0,1) and set(m.paths)=={ROOT+n}
            assert m.op(READ,n)==0 and m.g.cpu.mem_read(DATA,SIZE-36)==bytes([10+j])*(SIZE-36)
            assert set(m.paths)=={ROOT+n} and m.g.files==vanilla.g.files
        for j,n in enumerate(NAMES):
            assert m.op(WRITE,n,bytes([40+j])*(SIZE-36))==0 and set(m.paths)=={ROOT+n}
        assert {k:v for k,v in m.g.files.items() if k not in (ROOT+'system',ROOT+'system_backup')}==leftovers
        for package in (files,None):
            check=Machine(game,package,m.g.files,overlay)
            for j,n in enumerate(NAMES):
                assert check.op(READ,n)==0 and check.g.cpu.mem_read(DATA,SIZE-36)==bytes([40+j])*(SIZE-36)
            assert check.g.files==m.g.files
    empty=Machine(game,files,leftovers,sdk)
    assert empty.op(EXISTS)==(0,0) and empty.g.files==leftovers
    assert empty.op(WRITE,payload=b'Z'*(SIZE-36))==0 and set(empty.paths)=={ROOT+'system'}
    assert set(empty.g.files)==set(leftovers)|{ROOT+'system'}
    print('GU main/backup read, write and restart with retail, changed-size and absent SDK overlays; no implicit cleanup; clean save creation passed')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mod',type=Path)
    p.add_argument('--game',type=Path,default='local/game');a=p.parse_args()
    run(a.game,a.mod)
