"""Windows offline smoke test; copy the test profile, never open its save in-place."""
import argparse, csv, hashlib, json, os, re, shutil, struct, subprocess, time, zipfile, zlib
from collections import Counter
from pathlib import Path
from build_song_tickets import MOD, LUA


OWNED=set(range(2991,3331))|set(range(10044,10151))|{16000,*range(16101,16132),*range(16201,16236)}


def totals(rows):
    counts=Counter()
    for _,item,n in rows: counts[item]+=n
    return counts


def legacy(folder):
    path=folder/'mhgu-sdk-0.json'
    data=json.loads(path.read_bytes())['data'] if path.exists() else {}
    rows=[(r['slot'],r['item_id'],r['count']) for k in ('custom_items','custom_pouch') for r in data.get(k,())]
    rows.extend(r for r in data.get('item_box_extra',()) if r[1]>=2991)
    return totals(rows),data


def snapshots(folder):
    records={}
    for path in folder.glob('frontier-rm-0-*.bin'):
        data=path.read_bytes()
        assert zlib.crc32(data[:-4])==int.from_bytes(data[-4:],'little')
        magic,slot,seq,stamp=struct.unpack_from('<4sBII',data)
        assert magic in (b'FS02',b'FM03',b'FS04',b'FM04') and slot==0 and seq not in records
        pos=13;inventory=[]
        for size in (10000 if magic.startswith(b'FM') else 2300,32):
            n,=struct.unpack_from('<H',data,pos);pos+=2
            rows=list(struct.iter_unpack('<HHH',data[pos:pos+n*6]));pos+=n*6
            cap=9999 if size==10000 else 99
            if magic.startswith(b'FM'): assert all(id in OWNED for _,id,_ in rows)
            assert len({i for i,_,_ in rows})==n and all(i<size and 2991<=id<65535 and 1<=q<=cap for i,id,q in rows)
            inventory.append(rows)
        sigils=[]
        if magic.endswith(b'04'):
            count=data[pos];pos+=1
            sigils=list(struct.iter_unpack('<HBBBI',data[pos:-4]));pos+=9*count
            assert count==len(sigils)<=96 and all(0<val<=15 and extra<=15 for _,_,val,extra,_ in sigils)
        assert pos==len(data)-4
        records[seq]=(stamp,inventory,sigils)
    assert len(records)<=2
    return records


def run(a):
    quest, root = a.quest, a.run.resolve()
    spin=a.spin is not None
    tonfa=a.frontier==17 and quest==1009
    if a.sockets:
        assert a.workshop and a.probe and quest==0 and a.legacy and a.gates is None and not a.reject
        axe=a.legacy/'mhxr-monsters/romfs/nativeNX/table/equipment/weapon/w18/em152_w18.json'
    test_weapon=1 if spin else a.trio or (14 if a.phials else None)
    if a.guard is not None:
        assert quest==101 and a.probe and test_weapon is None and str(a.mods)=='-'
        if a.guard in (16,17): a.frontier=a.guard
        else: test_weapon=a.guard
    if a.moves is not None:
        assert quest in (101,11401) and a.probe and test_weapon is None and str(a.mods)=='-'
        test_weapon=a.moves
    if quest==11401: assert a.moves is not None
    song,flag=(16218,150) if quest==11401 else (16234,84)
    if a.unique: assert a.workshop and quest==0 and (a.pad or a.finger) and test_weapon is None and not (a.frontier or a.extreme)
    if a.elemental: assert a.trio==14
    if a.extreme: assert not test_weapon and quest==0 and a.workshop
    model=31 if a.elemental else 1
    if a.trio:
        assert not a.phials and (quest==0 and a.workshop and a.pad or quest==101 and a.probe)
        trio=(1002,1003,1004) if a.trio==13 else (1001,1005,1006)
    scratch = Path(__file__).resolve().parent.parent / 'local/fixtures'
    if not __debug__ or scratch not in root.parents or root.exists():
        raise ValueError('Run without -O and use a new directory under compound-jewels/local/fixtures')
    root.mkdir(parents=True)
    shutil.copytree(a.seed/'save',root/'save')
    # Serial runs on a disposable Windows fixture can reuse its shader cache and immutable mod subtrees.
    cache=os.environ.get('GU_FIXTURE_CACHE')
    if cache:
        import _winapi
        cache=Path(cache).resolve(strict=True)
        assert root.is_relative_to(scratch) and cache.is_relative_to(scratch) and cache.name=='cache'
        _winapi.CreateJunction(str(cache),str(root/'cache'))
    else: shutil.copytree(a.seed/'cache',root/'cache')
    runtime = str(a.mods)=='-'
    hunt=quest in (12010152,41400107)
    if hunt: assert runtime and a.probe and a.legacy and not a.phials
    folder=root/'save/save_0'
    if a.sockets and axe.exists():
        item=json.loads(axe.read_bytes())['equipments'][0]
        assert item['id']==4623 and item['name']=='忌讳者之狂奔' and item['levels'][1]['slots']==3
        path=folder/'mhgu-sdk-0.json'
        seed=json.loads(path.read_bytes())
        seed['data']['equipment_box']={'next_id':2,'instances':{'1':{'equipment':4623,'upgrade':1}},'positions':{'1':1}}
        path.write_text(json.dumps(seed,separators=(',',':')),encoding='utf8')
    if a.moves is not None or a.guard in (0,8):
        # Seed only the disposable copy. Keep the game's own stamp and inventories.
        recipe,branches={0:(308,[(74,3),(57,2)]),1:(304,[(74,1),(55,3)]),
            11:(306,[(74,5),(56,2),(56,3)]),7:(310,[(74,4),(58,3),(58,4)]),
            2:(312,[(74,6),(61,2),(61,3)]),12:(314,[(62,1),(62,2)]),
            3:(316,[(74,2),(59,2),(67,1)]),9:(318,[(60,1),(60,2)]),
            8:(320,[(97,1),(97,3)]),6:(326,[(71,1)]),4:(328,[(98,1)]),
            10:(330,[(82,1),(73,1)])}[test_weapon]
        if a.guard in (0,8):
            loadout=[(recipe,57,3,10) if a.guard==0 else (recipe,97,2,10)]
        else:
            # Only one Extreme per model. Keep all three slots occupied with Emperor and a generic plan.
            assert 1<=a.branch<=len(branches)
            loadout=[(recipe,*branches[a.branch-1],10),(recipe-1,1,3,10),(365,1,3,0)]
        saved=snapshots(folder)
        seq=max(saved)
        path=next(p for p in folder.glob('frontier-rm-0-*.bin') if struct.unpack_from('<I',p.read_bytes(),5)[0]==seq)
        data=path.read_bytes();assert data[:2]==(b'FM' if a.legacy else b'FS')
        data=data[:2]+b'04'+data[4:13]
        for rows in saved[seq][1]:
            data+=struct.pack('<H',len(rows))+b''.join(struct.pack('<HHH',slot,song if item==16234 else item,n) for slot,item,n in rows)
        if quest==11401: model={0:200,7:227}.get(a.moves,1)
        data+=bytes([len(loadout)])+b''.join(struct.pack('<HBBBI',*row,((test_weapon+1)<<16)|model) for row in loadout)
        path.write_bytes(data+struct.pack('<I',zlib.crc32(data)))
    if runtime: prior=snapshots(folder)
    if spin:
        assert runtime and not (a.legacy or a.trio or a.phials or a.finger)
        if quest:
            assert (quest==1009 or quest==101 and a.spin>0) and a.probe
            assert any((i,k,v,key)==(304,63,1,0x20001) for i,k,v,_,key in prior[max(prior)][2]),'Use a --workshop --pad --spin save'
        else:
            assert a.workshop and a.pad and not a.probe and not prior[max(prior)][2]
            a.extreme=True
    if a.frontier:
        assert runtime and a.legacy and not test_weapon and (quest==0 and a.workshop or quest==101 and prior or tonfa and a.probe)
        model={16:4097,17:4353}[a.frontier]
    if a.frontier and (quest==0 or a.guard is not None):
        path=folder/'mhgu-sdk-0.json'
        seed=json.loads(path.read_bytes())
        equipment={'next_id':2,'instances':{'1':{'equipment':model}},'equipped':1}
        seed['data']['equipment_box']=equipment
        path.write_text(json.dumps(seed,separators=(',',':')),encoding='utf8')
    if a.gates is not None:
        assert runtime and (a.workshop and quest==0 or a.probe and quest==101) and not a.phials
        if a.legacy:
            path=folder/'mhgu-sdk-0.json'
            seed=json.loads(path.read_bytes())
            seed['data']['quest_flags']={str(a.gates):1} if a.gates else {'12010152':2,'41400011':1}
            path.write_text(json.dumps(seed,separators=(',',':')),encoding='utf8')
    if a.corrupt:
        assert quest==0 and runtime and prior
        path=next(folder.glob('frontier-rm-0-*.bin'))
        data=bytearray(path.read_bytes());data[-1]^=1;path.write_bytes(data)
        a.reject='corrupt RM snapshot'
    if a.reject:
        assert quest==0 and runtime and prior
        before={p.name:p.read_bytes() for p in folder.iterdir() if p.is_file()}
    if a.drink or a.stock:
        assert runtime and not a.probe and not any((root/'save/save_0').glob('frontier-rm-*.bin'))
        path=root/'save/save_0/mhgu-sdk-0.json'
        seed=json.loads(path.read_bytes())
        if a.drink:
            assert quest==101
            stack=next(row for row in seed['data']['custom_pouch'] if row['item_id']==16129)
            stack['item_id']=16000
        else:
            assert quest==0 and not seed['data'].get('custom_items')
            seed['data']['custom_items']=[dict(slot=i,item_id=id,count=n) for i,(id,n) in enumerate(((10044,4),(3303,2),(16235,42),(50105,1)))]
        path.write_text(json.dumps(seed,separators=(',',':')),encoding='utf8')
    if runtime:
        if a.legacy:
            if cache:
                (root/'mods').mkdir()
                for mod in a.legacy.iterdir():
                    if mod.is_dir():
                        src=mod.resolve(strict=True)
                        assert src.is_relative_to(scratch)
                        _winapi.CreateJunction(str(src),str(root/'mods'/mod.name))
            else: shutil.copytree(a.legacy,root/'mods')
            order=sorted(p.name for p in (root/'mods').iterdir() if p.is_dir())
            assert order[0]=='0-mhgu-sdk' and 'jewel' not in order
        else:
            (root/'mods').mkdir()
            order=[]
        enabled='frontier-sdk\ngu-levels'
        prefixes=('runtime_mods/frontier-sdk/','runtime_mods/gu-levels/','runtime_mods/enabled.txt')
    else:
        enabled=LUA
        prefixes=(f'mods/{MOD}/',f'runtime_mods/{LUA}/')
        shutil.copytree(a.mods,root/'mods')
        order = (a.seed/'mods/load_order.txt').read_text(encoding='utf-8-sig').splitlines()
        assert order[-1]=='jewel' and set(order[:-1])=={p.name for p in (root/'mods').iterdir() if p.is_dir()}
        order[-1] = MOD
    print(root, quest, hashlib.sha256(a.kit.read_bytes()).hexdigest(),flush=True)
    wasm=False
    with zipfile.ZipFile(a.kit) as z:
        if runtime and b'kind = wasm' in z.read('runtime_mods/gu-levels/mod.ini'):
            wasm=True
            enabled='gu-levels'
            assert [n for n in z.namelist() if n.endswith(('.lua','.wasm'))]==['runtime_mods/gu-levels/points.wasm']
            assert not any(n.startswith('runtime_mods/frontier-sdk/') for n in z.namelist())
        assert all('..' not in Path(n).parts and '\\' not in n and ':' not in n and n.startswith((*prefixes,'对照清单/','安装与使用.txt')) for n in z.namelist())
        if runtime: assert not any(n.endswith(('.nro','.ips','.pchtxt')) or '/plugins/' in n for n in z.namelist())
        if runtime: assert z.read('runtime_mods/enabled.txt')==(enabled+'\n').encode('ascii')
        z.extractall(root)
    if a.probe:
        assert runtime and (quest in (101,11401) or hunt or spin or tonfa or a.sockets)
        probe_dir=root/'runtime_mods/gu-probe';probe_dir.mkdir()
        (probe_dir/'mod.ini').write_text('[mod]\nid = gu-probe\nname = Local fixture\nversion = 1.0.0\nkind = lua\nengine = lua54\napi = 1\ngame = 1.4.0\nlua = main.lua\n',encoding='ascii')
        script='angles' if a.guard is not None else 'sockets' if a.sockets else 'moves' if a.moves is not None else 'spin' if spin else 'tonfa' if tonfa else 'clear' if hunt else 'weapons' if a.trio else 'guard' if a.phials else 'levels'
        shutil.copyfile(Path(__file__).with_name(f'probe_runtime_{script}.lua'),probe_dir/'main.lua')
        if a.moves is not None: (probe_dir/'fixture.lua').write_text(f'return {a.branch}\n',encoding='ascii')
        if spin: (probe_dir/'tier.lua').write_text(f'return {a.spin}\n',encoding='ascii')
        if wasm:
            from build_wasm_points import baseline,GU
            name=(root/'runtime_mods/gu-levels/mod.ini').read_text(encoding='utf8')
            base=baseline('允许' if '允许免素材' in name else '限制')
            for file in ('gu.lua','rules.lua'): (probe_dir/file).write_bytes(base[GU+file])
        else:
            shutil.copyfile(root/'runtime_mods/gu-levels/gu.lua',probe_dir/'gu.lua')
            shutil.copyfile(root/'runtime_mods/gu-levels/rules.lua',probe_dir/'rules.lua')
        if script in ('levels','angles'): (probe_dir/'fixture.lua').write_text(f'return {a.frontier or 0}\n',encoding='ascii')
        if a.sockets: (probe_dir/'fixture.lua').write_text('return '+str(axe.exists()).lower()+'\n',encoding='ascii')
        enabled+='\ngu-probe'
    (root/'mods/load_order.txt').write_text('\n'.join(order)+'\n',encoding='mbcs')
    if a.probe or not runtime: (root/'runtime_mods/enabled.txt').write_text(enabled+'\n',encoding='ascii')
    ini = (a.seed/'test.ini').read_text(encoding='utf-8-sig')
    for k,v in [('SaveLocation',(root/'save').as_posix()),('Volume','0'),('Server','Off'),('Backups','Off'),('RichPresence','Off')]:
        ini,n = re.subn(rf'(?m)^{k} = .*$',f'{k} = {v}',ini)
        assert n==1
    if a.finger: a.pad=True
    if a.pad:
        assert a.workshop and quest==0
        ini,n=re.subn(r'(?m)^Enable = (?:Off|On)$', 'Enable = On',ini)
        assert n==1 and '[Touch]' in ini
    (root/'test.ini').write_text(ini,encoding='utf8')
    ctl, log = root/'test.ctl', root/'test.log'
    ctl.touch()
    env = {k:v for k,v in os.environ.items() if not k.startswith('MHGU_')}
    env.update(MHGU_HOME=str(root),MHGU_GAME_DIR=a.game.resolve().as_posix(),MHGU_CONFIG=(root/'test.ini').as_posix(),
               MHGU_MODS_DIR=(root/'mods').as_posix(),MHGU_RUNTIME_MODS_DIR=(root/'runtime_mods').as_posix(),
               MHGU_SAVE_DIR=(root/'save').as_posix(),MHGU_CONTROL=str(ctl),MHGU_HIDDEN='1',SDL_AUDIO_DRIVER='dummy',
               MHGU_QUICKHUNT='town' if quest>=10000 or quest==0 or test_weapon is not None else str(quest), MHGU_START_AREA='0',SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT='0xffff/0xffff')
    if spin and quest: env.update(MHGU_START_AREA='6' if quest==1009 else '1',MHGU_EMTRACE='1',MHGU_ART_FULL='1',MHGU_LOG_MOVES='1')
    if tonfa: env.update(MHGU_START_AREA='6',MHGU_EMTRACE='1')
    if a.workshop: env['MHGU_MENUPTR_PROBE']='1'
    if hunt: env['MHGU_KILL_AFTER']='10'  # Relink test host: last hit via GU's damage handler.
    if a.pad: env['MHGU_TOUCH_ICON_DIR']=(a.exe.resolve().parents[1]/'extras/touch-icons').as_posix()
    def send(*cmd):
        with ctl.open('ab') as f: f.write(('\n'.join(cmd)+'\n').encode('ascii'))
    def tap(x,y):
        # 960x540 fixture host only: drive the mobile SDL finger event path, not a mouse click.
        if a.finger:
            send(f'fdown {x} {y}');time.sleep(.15);send(f'fup {x} {y}');time.sleep(.3)
        else: send(f'mouse {x} {y} click')
    def wait(pattern, timeout=50):
        end = time.monotonic()+timeout
        while time.monotonic()<end:
            text = log.read_text(encoding='utf8',errors='replace')
            if re.search(pattern,text): return text
            if proc.poll() is not None: raise RuntimeError(f'Relink exited {proc.returncode:#x} while waiting for {pattern}')
            time.sleep(.2)
        raise TimeoutError(pattern)
    def read(addr,size=4):
        assert 0x200000 <= addr < 0xff000000
        path = root/f'r{addr:x}_{len(list(root.glob("r*.bin")))}.bin'
        send(f'memsave {addr:x} {size:x} {path.name}')
        wait(r'\[memsave\].*'+re.escape(path.name),5)
        raw = path.read_bytes()
        assert len(raw)==size
        return int.from_bytes(raw,'little') if size==4 else raw
    with log.open('wb') as out:
        proc = subprocess.Popen([str(a.exe.resolve())],cwd=root,env=env,stdout=out,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            text = wait(r'\[quickhunt\] in town',95)
            # Windows host paths use the system code page even when Runtime Mods messages are UTF-8.
            mounted=(root/'save/save_0').as_posix().lower()
            assert mounted in text.replace('\\','/').lower() or mounted in log.read_text(encoding='mbcs',errors='replace').replace('\\','/').lower()
            if runtime:
                assert re.search(r'MHGUXX-Relink (?:master-)?(?:7189d433|bda3906c|87ab783d|43991c75)$',text.splitlines()[0])
                assert f'[mods] {len(order)} mod(s) loading' in text
                if wasm: assert 'kind=wasm backend=wasm' in text and 'GU skills ready (WASM)' in text
                assert f'{2-int(wasm)+int(a.probe)} loaded, 0 failed' in text
                if a.legacy:
                    assert '[forge] plugin mhgu-sdk.nro' in text and 'Frontier registry: split, 514 RM items' in text
                    assert 'imported v2' not in text and 'facility: ' not in text
                else:
                    assert '[forge] plugin ' not in text and 'Frontier registry: 543 items, 7513 decoration rows' in text
                assert text.index('Frontier registry:')<text.index('GU skills ready')
            for name in ('FZ: ticket shop 16235','FZ: fruit and song ready','G/EX ticket rewards ready'):
                assert name in text,name
            if runtime and prior and not a.reject and quest==0:
                for owner,rows in zip((0x1a58438,0x1a584b8),prior[max(prior)][1]):
                    if rows:
                        slots=list(struct.iter_unpack('<HH',read(read(owner)+26,9200 if owner==0x1a58438 else 128)))
                        present=[(i,id,n) for i,(id,n) in enumerate(slots) if id in OWNED or not a.legacy and id>=2991]
                        if a.legacy:
                            # The fixture has spare physical slots, so virtual stacks can come back in a different order.
                            assert totals(present)==totals(r for r in rows if r[1] in OWNED),(present,rows)
                        else: assert present==rows
            if a.reject:
                assert a.reject in text and 'imported v2' not in text
            elif quest==0:
                assert runtime
                time.sleep(3)
                if a.workshop:
                    def shot(name):
                        time.sleep(.4);send('shot '+name);wait('saved shots/'+name+'.png',5)
                    send('X 6','RIGHT 6 65','A 6 93','DOWN 6 147','DOWN 6 175','A 6 207')
                    wait(r'\[discord\] town 7',25);time.sleep(4)
                    send('STICK_UPLEFT 40','STICK_UPLEFT 55 72','STICK_UP 36 165','A 6 245','A 6 335','A 6 420')
                    wait('from 008f1c7c .*of 5,',18)
                    send('UP 6');shot('smithy')
                    if a.sockets:
                        send('B 6','B 6 60','B 6 120','STICK_DOWN 60 180','STICK_RIGHT 165 262','STICK_UPRIGHT 118 450','STICK_RIGHT 91 595','A 6 720')
                        wait('from 00914024 .*of 9,',22)
                        send('DOWN 6','DOWN 6 16','DOWN 6 32','DOWN 6 48','DOWN 6 64','A 6 86')
                        wait('from 009180dc .*of 6,',8);shot('gear')
                        send('DOWN 6','DOWN 6 24','A 6 48');time.sleep(1.7);shot('grid')
                        send('RIGHT 6','A 6 35');time.sleep(1);shot('choose')
                        send('A 6');wait('from 009239cc .*of 7,',5)
                        send(*[f'RIGHT 5 {16*i}' for i in range(5)],'UP 5 80','UP 5 96')
                        time.sleep(1.9);shot('picked');send('A 6')
                        wait('jewel inserted 2841',12);shot('inserted')
                        send('sdlquit');proc.wait(timeout=10)
                        text=log.read_text(encoding='utf8',errors='replace')
                        assert '[exit] code 0 (closed normally)' in text and 'Frontier: saved' not in text
                        assert not re.search(r'\[rm[^\]]*\].*(?:error|disabled|stack traceback)',text,re.I)
                        print('PASS: jewel menu without saving');return
                    if a.gates is not None:
                        if a.legacy:
                            group=read(read(0x1a8ad90)+180)
                            size=read(group+100);assert 1000<=size<=4096
                            active={id for id, in struct.iter_unpack('<4xI4x',read(read(group+108),12*size))}
                            with (root/'对照清单/珠子解锁任务.csv').open(encoding='utf-8-sig') as sheet:
                                rows=csv.reader(sheet);next(rows);hunts={int(r[0]) for r in rows if r[4]!='不计'}
                            print('Quest group',size,'eligible IDs present',len(hunts&active),'absent',sorted(hunts-active),flush=True)
                            hc=(root/'mods/mhxr-monsters/romfs/nativeNX/loc/arc/quest/q11000076.arc').is_file()
                            # The two MH4U packs replace each other’s quest JSON at the same two paths.
                            mh4=(root/'mods/6-mh4u-monsters/romfs/nativeNX/table/quest')
                            optional=set() if hc else {11000076}
                            for key,old,new in [('dalamadur',{41400047,41400048,41400049,41400088},{14000001,14000002,14000007}),
                                                ('stygian_zinogre',{41400000+i for i in (13,14,37,38,39,40,41,78,79,80,81)},{14000004,14000005,14000006})]:
                                optional.update(old if (mh4/(key+'.json')).is_file() else new)
                            assert hunts-active<=optional
                            if a.gates: assert a.gates in hunts&active
                        send('UP 6','A 6 25','A 6 78');time.sleep(2);shot('jewels');send('LEFT 6');shot('last')
                        text=wait('GU jewels: native=',6)
                        native,seen,count=map(int,re.findall(r'GU jewels: native=(\d+) unlocked=(\d+)/(\d+)',text)[-1])
                        print('Quest flag',a.gates,'native',native,'new',seen,'of',count,flush=True)
                        assert native>0 and seen==a.expected and '[rm] disabled hooks' not in text
                        if a.gates==12010150 and count==191 and native==242:
                            # This profile has the materials for row one of the filtered last page.
                            cash,box=read(0x1a97f78)+36,read(0x1a58438)+26
                            def bill():
                                slots=list(struct.iter_unpack('<HH',read(box,9200)))
                                return [read(cash),*(sum(n for k,n in slots if k==i) for i in (341,1376,10136))]
                            before=bill();send('A 6');time.sleep(.5);shot('order')
                            send('A 6');time.sleep(.8);shot('paid')
                            after=bill();print('Filtered order: z, 341, 1376, 10136:',before,after,flush=True)
                            assert [a-b for a,b in zip(after,before)]==[-400,-1,-2,1]
                        send('sdlquit');proc.wait(timeout=10)
                        text=log.read_text(encoding='utf8',errors='replace')
                        assert proc.returncode==0 and '[exit] code 0 (closed normally)' in text and 'Frontier: saved' not in text
                        assert not re.search(r'\[rm[^\]]*\].*(?:error|disabled|stack traceback)',text,re.I)
                        print('PASS: smithy without saving')
                        return
                    if a.finger: send('DOWN 6');time.sleep(.5)
                    if a.pad and not a.finger: send('A 6')
                    else: tap(791,198)
                    wait('Sigil: smithy',5);shot('groups')
                    if a.frontier: assert 'Sigil: WPN9 ready' in text
                    kind=test_weapon or a.frontier or (10 if a.extreme else None)
                    if kind==1:
                        send('RIGHT 6');shot('groups2')
                    elif kind==10:
                        send('LEFT 6');shot('groups3')
                    elif not kind:
                        send('RIGHT 6');shot('groups2')
                        send('DOWN 6','DOWN 6 18');time.sleep(.4);shot('dual')
                        send('A 6','DOWN 6 18');time.sleep(.4);shot('dual-extreme')
                        send('B 6','UP 6 18','UP 6 36');time.sleep(1)
                        for page in (3,1):
                            send('RIGHT 6');shot(f'groups{page}')
                    at={None:0,1:1,13:1,14:2,17:3,16:4,10:4}[kind]
                    for _ in range(at): send('DOWN 6');time.sleep(.4)
                    if a.finger: tap(790,54+36*at)
                    else: send('A 6')
                    shot('recipes')
                    if a.extreme: send('DOWN 6');shot('extreme')
                    if not kind: send('RIGHT 6');shot('page2');send('LEFT 6');time.sleep(.5)
                    box=read(0x1a58438);cash=read(0x1a97f78)+36
                    def stock(): return sum(q for i,q in struct.iter_unpack('<HH',read(box+26,9200)) if i==(344 if kind else 343))
                    actor=read(read(0x1a85b58)+28+4*read(read(0x1a8ca48)+48));gear=read(actor+5060)
                    def attack(): return read(gear+830)&65535
                    money,mats,base=read(cash),stock(),attack()
                    print('Before crafting:',money,mats,base,flush=True)
                    if a.finger: tap(790,90 if a.extreme else 54)
                    else: send('A 6')
                    shot('confirm');assert read(cash)==money and stock()==mats
                    if a.finger: tap(836,418);tap(887,367);tap(887,367)
                    else: send('B 6','A 6 28','A 6 60')
                    t=wait('Sigil: 制作成功',5);shot('crafted')
                    if spin:
                        # Normal 6% roll; spend only the copied profile's materials, never patch the RNG or save.
                        for count in range(1,min(mats//2,money//6000,96)+1):
                            if count>1:
                                send('A 5','A 5 16');time.sleep(.55)
                                t=log.read_text(encoding='utf8',errors='replace')
                            assert t.count('Sigil: 制作成功')==count
                            match=re.search(r'制作成功：真空回旋斩 / 片手剑强化 [+](\d+)',t)
                            if match: break
                        else: raise AssertionError('No vacuum roll before the fixture ran out of materials')
                        n=int(match[1]);shot('vacuum')
                        assert read(cash)==money-6000*count and stock()==mats-2*count and attack()==base
                        print('SnS: natural roll',count,'bonus',n,flush=True);send('weapon 1 1')
                    elif a.frontier or a.extreme:
                        name={17:'穿龙棍',16:'磁斩锤',10:'弓'}[kind]
                        roll,extra=re.search(r'制作成功：(.+) / '+name+r'强化 [+](\d+)',t).groups()
                        n=int(extra)+(int(roll.split('+')[1]) if roll.startswith('攻击 +') else 0)
                        print('rolled:',name,roll,extra,flush=True)
                        assert read(cash)==money-6000 and stock()==mats-2 and attack()==base
                    elif test_weapon:
                        prizes={'防御回瓶 +1':1001,'一吸三灯':1002,'三灯强化':1003,'三灯延长':1004,'超解范围':1005,'超解增伤':1006}
                        assert read(cash)==money-6000 and stock()==mats-2 and attack()==base
                        if a.trio:
                            for j in (2,3):
                                send('DOWN 6');time.sleep(.4)
                                send('A 6','A 6 30');time.sleep(.8);shot('crafted'+str(j))
                                assert read(cash)==money-j*6000 and stock()==mats-2*j
                        rolled=[prizes[x] for x in re.findall(r'Sigil: 制作成功：([^\r\n]+)',log.read_text(encoding='utf8',errors='replace'))]
                        assert len(rolled)==(3 if a.trio else 1) and set(rolled)<=set(trio if a.trio else (1001,1005,1006))
                        n=0;send(f'weapon {test_weapon} {model}')
                    else:
                        n=int(re.search(r'制作成功：攻击 [+](\d+)',t)[1])
                        assert read(cash)==money-1000 and stock()==mats-1 and attack()==base
                    if a.unique:
                        # Craft two copies of Attack, then Element, Affinity and Defense. Stay on one box page.
                        start=len(prior[max(prior)][2]);assert start<=1 and (not a.finger or start==0)
                        for i in range(4):
                            if i: send('DOWN 6');time.sleep(.4)
                            send('A 6','A 6 24');time.sleep(.85)
                        rolls=re.findall(r'Sigil: 制作成功：(\S+) [+](\d+)',log.read_text(encoding='utf8',errors='replace'))
                        assert [v for v,_ in rolls]==['攻击','攻击','属性','会心','防御'],rolls
                        assert read(cash)==money-5000 and stock()==mats-5 and attack()==base
                        print('Five crafted:',rolls,flush=True)
                    send('B 6');shot('back')
                    send('B 6','B 6 42','B 6 98','B 6 159','B 6 218',
                         'STICK_DOWN 60 248','STICK_RIGHT 165 330','STICK_UPRIGHT 118 518','STICK_RIGHT 91 663','A 6 788')
                    wait('from 00914024 .*of 9,',23);time.sleep(.7)
                    send('DOWN 6','DOWN 6 16','DOWN 6 32','DOWN 6 48','DOWN 6 64','A 6 86')
                    wait('from 009180dc .*of 6,',6);shot('gear')
                    send('UP 6');shot('sale');send('DOWN 6');time.sleep(.45)
                    if a.pad and not a.finger:
                        send('DOWN 6','DOWN 6 21','DOWN 6 42');time.sleep(.8);shot('entry');send('A 6')
                    else: tap(304,304)
                    wait('Sigil: equipment',5);shot('board')
                    if a.unique:
                        send('DOWN 6');time.sleep(.4)
                        if start: send('DOWN 6');time.sleep(.4)
                    if a.trio: send('DOWN 6','A 6 24');time.sleep(.6)
                    elif a.pad and not a.finger: send('A 6')
                    else: tap(305,223)
                    shot('equipped');wait('Sigil: 装备成功',4)
                    equipped=attack()
                    if a.finger: tap(305,223)
                    else: send('A 6')
                    shot('recovered');wait('Sigil: 已回收',4)
                    if test_weapon: base=attack()  # Read the switched weapon after GU's first unbound rebuild.
                    print('Attack:',base,'+',n,'=',equipped,flush=True);assert equipped==base+n and attack()==base
                    send('Y 6');shot('discard');send('B 6');time.sleep(.45)
                    send('A 6');shot('reequipped');assert attack()==base+n
                    if a.trio:
                        send('DOWN 6','A 6 23','DOWN 6 49','A 6 73');time.sleep(1.6);shot('trio')
                        assert log.read_text(encoding='utf8',errors='replace').count('Sigil: 装备成功')==1+len(set(rolled))
                    if a.unique:
                        for i,name in enumerate(('duplicate','element','three','full','returned','swapped')):
                            send('DOWN 6');time.sleep(.35)
                            if i==4 and start: send('DOWN 6');time.sleep(.35)
                            if a.finger: tap(305,223+27*((i+1)%5))
                            else: send('A 6')
                            shot(name)
                            if i==0: wait('Sigil: 同种纹章不可重复装备',4)
                            if i==3: wait('Sigil: 当前武器已满',4)
                            assert attack()==base+(n if i<4 else 0 if i==4 else int(rolls[1][1])),name
                        t=log.read_text(encoding='utf8',errors='replace')
                        assert t.count('Sigil: 装备成功')==5 and t.count('Sigil: 已回收')==2
                    print('GU smithy: equipment, recovery, re-equipped:',base,n,flush=True)
                    send('B 6','B 6 35','B 6 75');time.sleep(2);shot('close')
                send('PLUS 6','RIGHT 6 55','UP 6 84','A 6 108','LEFT 6 165','A 6 192','LEFT 6 255','A 6 280')
                if a.workshop:
                    for k in range(6): time.sleep(1);send('shot saving'+str(k))
                wait('Frontier: saved',25)
                time.sleep(2)
            elif test_weapon is not None:
                time.sleep(3)
                if quest==11401:
                    send('X 6','RIGHT 6 65','A 6 93','DOWN 6 132','A 6 166')
                    wait(r'\[discord\] town 7',35);time.sleep(4)
                send(f'weapon {test_weapon} {model}');time.sleep(.6);send(f'depart {quest}')
            elif quest>=10000:
                time.sleep(4)
                if hunt: send('X 6','RIGHT 6 65','A 6 93','DOWN 6 147','DOWN 6 175','A 6 207')
                else: send('X 6','RIGHT 6 65','A 6 93','DOWN 6 132','A 6 166')
                time.sleep(6)
                send('shot travel')
                wait(r'\[discord\] town 7',35)
                time.sleep(4)
                send(f'depart {quest}')
            if quest:
                # The host only prints prompt contexts in keyboard/mouse mode.
                text = wait(f'FZ: song {song} stock 1 -> 0' if runtime else r'\[prompts\] context: hunt')
                assert f'FZ: quest={quest} gear=' in text and f'FZ: song {song}' in text
                print('in quest',quest,flush=True)
                time.sleep(3)
                if hunt:
                    wait(f'MOD clear flag=0 quest={quest}',5)
                    wait(r'\[quickhunt\] killed monster ',28)
                    time.sleep(4);send('shot target')
                    text=wait(f'MOD clear flag=1 quest={quest}',140)
                    send('shot cleared');wait('saved shots/cleared.png',5)
                    tickets=re.findall(rf'quest={quest} slot=\d+ ticket=16235 x(\d+)',text)
                    if quest==41400107:  # High Rank counts as a MOD hunt, not a G ticket quest.
                        assert f'MOD quest={quest} level=7 rank=3' in text
                        assert not tickets and f'excluded quest={quest}' in text
                    else:
                        assert len(tickets)==1 and 15<=int(tickets[0])<=30,tickets
                    print('PASS: native damage, MOD clear flag 0 -> 1, tickets',sum(map(int,tickets)),flush=True)
                elif tonfa:
                    send('STICK_UP 25','X 6 10',*[f'X 5 {n}' for n in range(45,380,13)])
                    text=wait('tonfa probe passed',17)
                    print('\n'.join(l for l in text.splitlines() if '[rm:gu-probe]' in l),flush=True)
                    assert 'Sigil: scene=5 weapon=1184001 equipped=' in text
                    gain,ex=map(int,re.search(r'Sigil: stance=17 tier=0 zone=\d+ gain=(\d+) EX=(\d+) clock=600 form=long',text).groups())
                    assert ex==gain*3//2 and ex>0
                elif a.moves is not None:
                    if a.moves in (2,8): send('STICK_UP 380','R 200 120')
                    text=wait('moves probe passed',40);time.sleep(.55)
                    print('\n'.join(l for l in text.splitlines() if '[rm:gu-probe]' in l),flush=True)
                    assert f'scene=5 weapon={((a.moves+1)<<16)|model} equipped=3' in text and 'Sigil: recovered duplicates=' not in text
                elif spin:
                    if a.spin==0:
                        send('X 6',*[f'A 5 {n}' for n in range(36,158,11)])
                        wait('new projectile',8)
                        for j in range(6):
                            send('shot wave'+str(j));time.sleep(.08)
                    else:
                        send('X 6');time.sleep(1);send('art 0')
                        time.sleep((.54,.62,.69)[a.spin-1]);send(f'shot level{a.spin}')
                    text=wait('spin probe passed',8)
                    assert text.count('new projectile sn=')==1
                    print('\n'.join(l for l in text.splitlines() if '[rm:gu-probe]' in l),flush=True)
                elif a.trio:
                    text=wait('weapon probe passed',18)
                    print('\n'.join(l for l in text.splitlines() if '[rm:gu-probe]' in l),flush=True)
                elif a.guard is not None:
                    if a.guard==16: send('R 8','X 8','A 8','ZR 6 190','ZR 6 290')
                    elif a.guard not in (0,8): send('X 6','R 450 100')
                    text=wait('guard angles passed',14)
                    print('\n'.join(l for l in text.splitlines() if '[rm:gu-probe]' in l),flush=True)
                elif a.phials:
                    assert quest==101 and a.probe
                    send('X 6','R 660 78')
                    text=wait('CB guard cap passed',18)
                    send('shot phials');wait('saved shots/phials.png',5)
                    assert 'guard=0 phials=0->0/' in text
                    print('\n'.join(l for l in text.splitlines() if 'CB ' in l),flush=True)
                elif quest==101:
                    if not runtime: assert '(215, 1, 342)' in text and '(216, 1, 343)' in text
                    send('L 100','Y 10 35','Y 10 125')
                    item=16000 if a.drink else 16129
                    text=wait('FZ: used 16000 stock 2 -> 1' if a.drink else 'FZ: fruit 16129',25)
                    name='drink' if a.drink else 'fruit'
                    send('shot '+name)
                    wait(f'saved shots/{name}.png',5)
                    if runtime:
                        if a.probe: text=wait('probe fruit frames=120',10)
                        if prior and prior[max(prior)][2]:
                            # The control channel reads on a different thread. Pause at a completed frame first.
                            send('sdlkey Pause');wait(r'\[pause\] paused',5)
                            actor=read(read(0x1a85b58)+28+4*read(read(0x1a8ca48)+48))
                            atk=read(read(actor+5060)+830)&65535
                            binding=((a.frontier+1)<<16)|model if a.frontier else (11<<16)|14
                            bonus=sum((n if skill==1 else 0)+extra for _,skill,n,extra,key in prior[max(prior)][2] if key==binding)
                            if a.frontier:
                                assert bonus>0 and 'Sigil: WPN9 ready' in text and f'Sigil: scene=5 weapon={binding} equipped=' in text
                                if a.probe: assert f'probe SDK {a.frontier} rebuild passed' in text
                            print('sigil attack after song & fruit:',atk,bonus,flush=True)
                            assert atk==(115 if a.frontier else 365)+50+(0 if a.drink else 15)+bonus
                            if a.probe: assert f'probe fruit frames=120 attack={atk}..{atk}' in text
                        assert f'FZ: used {item} stock 2 -> 1' in text
                        assert text.count('FZ: fruit 16129')==int(not a.drink)
                        if a.drink:
                            actor=read(read(0x1a85b58)+28+4*read(read(0x1a8ca48)+48))
                            timers=struct.unpack('<ff',read(actor+0x287c,8))
                            assert all(35000<v<=36000 for v in timers),timers
                            print('drink timers:',timers,flush=True)
                        if a.probe:
                            assert 'probe restored' in text
                            assert 'probe sockets passed' in text
                            if 'plugin custom_meals.nro' in text:
                                assert 'GU meals: legacy owner' in text and 'probe meals passed' not in text
                            else:
                                assert 'probe meals passed' in text
                            if a.gates is not None or not a.legacy:
                                assert 'probe jewel gate: '+str(bool(a.legacy and a.gates==12010152)).lower() in text
                        slots=list(struct.iter_unpack('<HH',read(read(0x1a584b8)+26,128)))
                        assert sum(n for i,n in slots if i==item)==1 and not any(i==16234 and n for i,n in slots),slots
                else:
                    manager = read(0x1a8ad90)
                    assert read(read(manager+164)+8)==quest
                    state = read(manager+80)
                    assert state & 0xff00ff == 2, hex(state)
                    # Trigger the success countdown only, not the reward generator or its inputs.
                    send('fntrace 5874e0 5874e4 12',f'poke {manager+80:x} {state|0x20000:08x}')
                    pattern = r'\[fntrace\].* 005874e0 from .* r0=([0-9a-f]+)'
                    wait(pattern,135)
                    time.sleep(4)
                    send('shot rewards')
                    text = wait('saved shots/rewards.png',10)
                    for obj in dict.fromkeys(int(p,16) for p in re.findall(pattern,text)):
                        if read(obj+56)==0 and read(obj+96)==48:
                            grid = list(struct.iter_unpack('<HH',read(read(obj+92),192)))
                            if any(q for _,q in grid): break
                    else: raise AssertionError('No active reward grid')
                    print(grid,flush=True)
                    assert not any(3255<=i<=3288 for i,n in grid)
                    tickets = [q for i,q in grid if i==16235]
                    if quest in (11461,40116):
                        lo,hi = (5,10) if quest==11461 else (15,30)
                        assert len(tickets)==1 and lo<=tickets[0]<=hi
                        assert f'ticket=16235 x{tickets[0]}' in text
                        if a.pickup:
                            pouch = read(0x1a584b8)
                            y,x = divmod(grid.index((16235,tickets[0])),8)
                            moves = ['DOWN']*y+['RIGHT']*x
                            send('A 6',*[f'{key} 5 {50+15*i}' for i,key in enumerate(moves)])
                            time.sleep(1.5+len(moves)*.3)
                            send('shot ticket')
                            wait('saved shots/ticket.png',5)
                            send('A 6')
                            time.sleep(1)
                            send('shot received')
                            wait('saved shots/received.png',5)
                            bag=list(struct.iter_unpack('<HH',read(pouch+26,128)))
                            assert (16235,tickets[0]) in bag,bag
                    else:
                        assert not tickets and f'excluded quest={quest}' in text
        finally:
            if proc.poll() is None:
                send('sdlquit')
                try: proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.terminate();proc.wait(timeout=10)
    text=log.read_text(encoding='utf8',errors='replace')
    assert 'FATAL:' not in text and '[exit] code 0 (closed normally)' in text,text[-512:]
    if a.reject:
        assert proc.returncode==0 and text.count(a.reject)==1 and 'Frontier: saved' not in text
        assert before=={p.name:p.read_bytes() for p in folder.iterdir() if p.is_file()}
        print('PASS: refused without saving:',a.reject);return
    if runtime:
        allowed={'gu-levels':{0x72fa18,0x72fb04,0x72e294,0x6f5064,0x6fdf14,0x2ad4f4,0x3016f0,0x2f80f8},
                 'frontier-sdk':{0xb84114,0x1943d4,0x194408,0x19443c,0x199ae4,0x6f1ae8,0x713db8}}
        if a.probe: allowed['gu-probe']={0x65cbc4,0x54ecc0,0x72f67c,0x72f13c,0x54f260,0x1990dc,0x55bc7c}
        if a.guard in (0,8): allowed['frontier-sdk'].add(0x2f0670)  # Sigil owns one successful block.
        if wasm: allowed['gu-levels'].update(allowed.pop('frontier-sdk'))
        def expected(line):
            hit=re.search(r'conflict: AROUND short-circuit at ([0-9a-f]+) by ([^:]+):',line)
            return hit and int(hit[1],16)-0x200000 in allowed.get(hit[2],())
        bad=[s for s in text.splitlines() if '[rm' in s and (re.search(r'error|disabled|failed(?! \(Lua)|stack traceback|Frontier save:|missing or conflicting|not consumed',s,re.I) or 'conflict:' in s and not expected(s))]
        assert not bad,bad[:6]
        if quest:
            assert text.count(f'FZ: song {song} stock 1 -> 0')==1 and f'FZ: flag {flag}=1' in text
            buffs=re.findall(r'FZ: attack (\d+) -> (\d+) \(\+(\d+)\)',text)
            assert [int(n) for _,_,n in buffs]==([] if song==16218 else [50,65] if quest==101 and not a.drink and test_weapon is None and a.guard is None else [50]),buffs
            assert all(int(b)-int(a)==int(n) for a,b,n in buffs)
        if not a.drink and not a.stock and not a.legacy:
            for file in (a.seed/'save/save_0').glob('mhgu-sdk-*.json'):
                assert (folder/file.name).read_bytes()==file.read_bytes()
        if prior:
            stamp,inventory,sigils=prior[max(prior)]
            assert 'imported v2' not in text and f'Frontier: slot=0 snapshot={stamp}' in text
        if quest==0:
            seq=max(prior,default=0)+1
            saved=snapshots(folder)
            assert sorted(saved)==list(range(max(1,seq-1),seq+1))
            stamp,(chest,bag),after=saved[seq]
            if spin:
                assert len(after)==count and all(r[0]==304 and not r[4] for r in after[:-1]) and after[-1]==(304,63,1,n,0x20001),after
            elif a.frontier or a.extreme:
                (plan,skill,value,bonus,key),=after
                assert plan=={16:323,17:321,10:329}[kind]+int(a.extreme) and key==((kind+1)<<16)|(model if a.frontier else 14),after
                assert bonus+(value if skill==1 else 0)==n and (a.extreme or skill==1)
            elif a.trio or a.phials:
                key=((test_weapon+1)<<16)|model
                assert after==[(i,i-995,1,0,key if i not in rolled[:j] else 0) for j,i in enumerate(rolled)],after
            elif a.unique:
                assert after==sigils+[(pid,skill,int(value),0,(11<<16)|14 if 1<=i<=3 else 0)
                        for i,(pid,skill,(_,value)) in enumerate(zip((365,365,366,367,1),(1,1,2,4,5),rolls))],after
            elif a.workshop: assert after==[(365,1,n,0,(11<<16)|14)]
            elif prior:
                seen=set(); normalized=[]
                for plan,skill,value,extra,key in sigils:
                    if key and (key,plan) in seen: key=0
                    seen.add((key,plan))
                    normalized.append((plan,skill,value,extra,key))
                recovered=sum(x!=y for x,y in zip(sigils,normalized))
                assert after==normalized and saved[seq-1]==prior[seq-1],after
                assert re.findall(r'Sigil: recovered duplicates=(\d+)',text)==([str(recovered)] if recovered else [])
            print('sigils:',after)
            assert f'Frontier: saved slot=0 seq={seq} stamp={stamp}' in text
            assert sorted((i,n) for _,i,n in bag)==[(16129,2),(16234,1)],bag
            if a.stock: assert {(3303,2),(10044,4),(16235,42),(50105,1)}<={(i,n) for _,i,n in chest},chest
            if a.legacy:
                old,meta=legacy(a.seed/'save/save_0');kept,current=legacy(folder)
                if a.frontier:
                    meta['equipment_box']=equipment
                    meta['weapon_styles'][str(a.frontier)]={'arts':{str(a.frontier):[0,2]}}
                    card=current['guild_card']['equipment']
                    assert card['weapon']=={'equipment':model,'upgrade':0} and card['fingerprint']
                    meta['guild_card']['equipment']=card
                assert kept=={i:n for i,n in old.items() if i not in OWNED},(old,kept)
                for key in ('equipment_box','weapon_styles','guild_card'):
                    if key not in meta: continue
                    expected=meta[key]
                    if key=='weapon_styles' and test_weapon and str(test_weapon) not in expected:
                        expected={**expected,str(test_weapon):expected['10']}
                    assert expected==current[key],key
                actual=totals(chest+bag)
                assert set(actual)<=OWNED
                if prior:
                    assert totals(chest)==totals(r for r in inventory[0] if r[1] in OWNED) and bag==inventory[1]
                else:
                    assert all(actual[i]==n for i,n in old.items() if i in OWNED),(old,actual)
                print('legacy retained:',dict(kept),'RM:',dict(actual))
            elif prior: assert inventory==[chest,bag]
            print('snapshots:',sorted(saved),'stamp',stamp,'stacks',len(chest),len(bag))
    assert proc.returncode==0
    print('PASS',quest,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('exe','game','seed','mods','kit','run'): p.add_argument(key,type=Path)
    p.add_argument('quest',type=int,choices=(0,101,1009,10701,11401,11461,40116,12010152,41400107))
    p.add_argument('--workshop',action='store_true')
    p.add_argument('--unique',action='store_true',help='craft, refuse duplicates, fill three different slots, swap and save')
    p.add_argument('--sockets',action='store_true',help='exercise the decoration box in an isolated town, never save')
    p.add_argument('--gates',type=int,help='seed the copied quest flag and open the real decoration list; no save')
    p.add_argument('--expected',type=int,default=0)
    p.add_argument('--spin',nargs='?',type=int,choices=(0,1,2,3),const=0,help='SnS Extreme: town crafts, 0 for a normal spin, 1..3 equip and use Round Force')
    p.add_argument('--moves',type=int,choices=(0,1,2,3,4,6,7,8,9,10,11,12),help='exercise equipped Extreme branches in a disposable profile')
    p.add_argument('--branch',type=int,choices=(1,2,3),default=1,help='which Extreme roll to exercise with --moves; guards use --guard')
    p.add_argument('--phials',action='store_true')
    p.add_argument('--guard',type=int,choices=(0,1,3,4,8,9,14,16,17),help='exercise GU guard angles on a disposable quest hunter')
    p.add_argument('--trio',type=int,choices=(13,14),help='craft/equip the three weapon sigils, or probe their native effects')
    p.add_argument('--frontier',type=int,choices=(16,17),help='equip an SDK weapon in the disposable fixture and check its sigil')
    p.add_argument('--extreme',action='store_true',help='craft the Extreme recipe of the bow or selected SDK weapon')
    p.add_argument('--elemental',action='store_true',help='use w14/31 instead of w14/1 for elemental phials')
    p.add_argument('--pad',action='store_true',help='use pad keys and show the touch HUD on the desktop test host')
    p.add_argument('--finger',action='store_true',help='test mobile tap events on the local fdown/fup fixture host')
    p.add_argument('--probe',action='store_true')
    p.add_argument('--pickup',action='store_true')
    p.add_argument('--legacy',type=Path,help='copy an isolated legacy SDK fixture alongside the RM kit')
    group=p.add_mutually_exclusive_group()
    for flag in ('--drink','--corrupt','--stock'): group.add_argument(flag,action='store_true')
    group.add_argument('--reject',help='expect this snapshot rejection and leave all save files intact')
    run(p.parse_args())
