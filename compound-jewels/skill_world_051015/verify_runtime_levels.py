"""Check the shipping RM archive against GU, the current SDK and P4/P5 fixtures."""
import argparse, bisect, configparser, csv, hashlib, io, json, math, re, struct, subprocess, sys, tempfile, zipfile, zlib
from pathlib import Path
import unicorn as u
import unicorn.arm_const as r
from build_runtime_levels import build, game_text, MOD, SDK, ROOT, PREFIX, SHARED, BASE_SHA
from verify_song_tickets import rewards
from build_mod import RESIDENT, archive_members
from build_compat import unpack


def check_android(apk,files,entries):
    # Compare the exact GU dispatch table, not just the version in the APK's filename.
    with zipfile.ZipFile(apk) as z:
        host,game=(z.read('lib/arm64-v8a/'+lib+'.so') for lib in ('libmain','libmhgugame'))
        for lib in (host,game): assert lib.startswith(b'\x7fELF\x02\x01') and struct.unpack_from('<H',lib,18)[0]==183
        assert b'io/github/morerokk/mhguxxrelink/' in z.read('classes.dex')
    names={key for path,src in files.items() if path.endswith('.lua') for key in re.findall(rb'\brm\.(\w+)',src)}
    missing=[key for key in names if key+b'\0' not in host]
    if missing==[b'hit_context']:
        moves=files[PREFIX+SDK+'/moves.lua']
        assert b'if rm.hit_context then' in moves and b'g.hook(0x16c0c0,rm.AROUND' in moves and b'g.hook(0x9d6f8,rm.BEFORE' in moves
        assert b'game.hit\0' in host
        print('P4 compatibility: contact delta instead of hit_context')
        names.remove(missing.pop())
    else:
        assert all(k+b'\0' in host for k in (b'game.hit',b'game.hit.damage',b'game.hit.settle'))
    assert not missing,missing
    for token in (b'Runtime Mods',b'lua54',b'runtime_mods',b'enabled.txt',b'host.frame',b'menuptr:cursor_update',
                  b'008f1c7c ',b'009180dc '): assert token in host,token
    assert struct.pack(f'<{len(entries)}I',*(addr+0x200000 for addr in entries)) in game
    print('PASS: Android arm64 APK static check,',len(names),'RM names, menu mappings,',len(entries),'GU entries, SHA256:',hashlib.sha256(apk.read_bytes()).hexdigest())


def apply(files,game,relink,apk=None):
    text=game_text((game/'exefs/main').read_bytes())
    result=bytearray(text)
    table=(relink/'generated/main/main_table.c').read_text(encoding='ascii')
    entries=sorted({int(i,16)-0x200000 for i in re.findall(r'void f_([0-9a-f]+)\(',table)})
    src=files[PREFIX+SDK+'/sigils.lua']
    assert b'rm.ui_' not in src and b'rm.setting_action' not in src
    for module in (src,files[PREFIX+SDK+'/vacuum.lua'],files[PREFIX+SDK+'/moves.lua'],files[PREFIX+MOD+'/shop.lua']):
        assert all(int(addr,16) in entries for addr in re.findall(rb'\b(?:hook|call|around)\((?:g.base\+)?0x([a-f0-9]+)',module))
    resident=archive_members((game/RESIDENT).read_bytes())
    icons=unpack(resident,(rb'GUI\02_common\font\fontIcon',133654703))
    assert b'<ICON OT_FIGHT>' in src and all(k+b'\0' in icons for k in re.findall(rb'<ICON (\w+)>',src))
    if apk: check_android(apk,files,entries)
    occupied=set()
    for mod,src in ((SDK,'facility'),(MOD,'levels'),(MOD,'meal_patch')):
        rows=files[PREFIX+mod+'/'+src+'.lua'].decode().splitlines()
        assert rows[0]=='return {' and rows[-1]=='}'
        for row in rows[1:-1]:
            pos,crc,data=re.fullmatch(r'\{0x([0-9a-f]+),0x([0-9a-f]{8}),"((?:\\x[0-9a-f]{2})+)"\},',row).groups()
            p=int(pos,16); raw=bytes.fromhex(data.replace('\\x',''));end=p+len(raw)
            assert (p<=0x736394<end)==(src=='meal_patch')
            assert p%4==len(raw)%4==0 and 0<len(raw)<=64 and end<=entries[bisect.bisect_right(entries,p)]
            assert zlib.crc32(text[p:end])==int(crc,16) and not occupied.intersection(range(p,end))
            result[p:end]=raw;occupied.update(range(p,end))
        print(src,len(rows)-2,'checked RM changes')
    assert result[0x3874e0:0x388650]==text[0x3874e0:0x388650]
    assert struct.unpack_from('<I',result,0x736394)==(0xe1d020dd,)
    assert struct.unpack_from('<I',result,0x6f2f18)==(0xe35500f2,)  # cmp r5,#242
    return bytes(result)


def phials(text):
    arm=u.Uc(u.UC_ARCH_ARM,u.UC_MODE_ARM)
    arm.mem_map(0x2ad000,4096);arm.mem_write(0x2ad4f4,text[0x2ad4f4:0x2ad534])
    actor,stop=0x30000,0x34000
    arm.mem_map(actor,0x5000)
    for cap in (5,7,9,10):
        for n in range(cap+1):
            arm.mem_write(actor+11136,bytes([9,3,n,0,cap,0]))
            for reg,val in ((r.UC_ARM_REG_R0,actor),(r.UC_ARM_REG_R1,1),(r.UC_ARM_REG_LR,stop)):
                arm.reg_write(reg,val)
            arm.emu_start(0x2ad4f4,stop,count=18)
            assert arm.reg_read(r.UC_ARM_REG_PC)==stop
            v=min(cap,n+1)
            assert arm.mem_read(actor+11136,6)==bytes([9,3,v,v,cap,0])  # GU updates both count bytes.
    print('PASS: GU ARM charge blade +1 with 5/7/9/10 phial caps')


def bow(text):
    arm=u.Uc(u.UC_ARCH_ARM,u.UC_MODE_ARM);arm.ctl_set_cpu_model(r.UC_CPU_ARM_MAX)
    rd,wr=arm.reg_read,arm.reg_write
    wr(r.UC_ARM_REG_FPEXC,1<<30)
    sp,actor,vt,flag,stop=0x30000,0x31000,0x32000,0x33000,0x34000
    arm.mem_map(0x20000,0x20000);arm.mem_map(0x11b7000,0x2000);arm.mem_map(0x286000,0x1000)
    arm.mem_write(0x11b7000,text[0x11b7000:0x11b9000])
    def write(p,x): arm.mem_write(p,struct.pack('<I',x))
    def f32(n): return struct.unpack('<f',struct.pack('<f',n))[0]
    def asfloat(reg):return struct.unpack('<f',struct.pack('<I',rd(reg)))[0]
    def query(cpu,pc,size,ctx):
        assert rd(r.UC_ARM_REG_R0)==actor
        wr(r.UC_ARM_REG_R0, int(rd(r.UC_ARM_REG_R1)==skill) if pc==0x2864c4 else state)
    write(actor,vt);write(vt+440,flag)
    for pc in (0x2864c4,flag):
        write(pc,0xe12fff1e);arm.hook_add(u.UC_HOOK_CODE,query,begin=pc,end=pc)
    for skill in (0,152,266,284,293,153):
        for marked in (0,1):
            for state in (0,1):
                for n in (1,2,3,4):
                    wr(r.UC_ARM_REG_SP,sp);wr(r.UC_ARM_REG_LR,stop)
                    wr(r.UC_ARM_REG_R0,actor);wr(r.UC_ARM_REG_R1,n|(marked<<31))
                    arm.emu_start(0x11b7674,stop,count=140)
                    assert rd(r.UC_ARM_REG_PC)==stop and rd(r.UC_ARM_REG_SP)==sp
                    expected=math.ceil(n*60*(.8 if state else 1))
                    expected=math.ceil(f32(expected*f32(1.2 if skill==153 else .8 if skill else 1)))*(.85 if marked else 1)
                    assert abs(asfloat(r.UC_ARM_REG_S0)-expected)<.001,(skill,marked,state,n,asfloat(r.UC_ARM_REG_S0),expected)
    for k in (*range(13),0xffffffff,*range(256,268)):
        wr(r.UC_ARM_REG_SP,sp);wr(r.UC_ARM_REG_R5,actor);wr(r.UC_ARM_REG_R7,k)
        write(sp+12,0xabcd0000);arm.mem_write(sp+0x70,struct.pack('<4I',7,8,9,10))
        arm.emu_start(0x11b7b40,0x11b7b58,count=10)
        assert rd(r.UC_ARM_REG_R0)==actor and rd(r.UC_ARM_REG_R7)==(k&~256)
        assert struct.unpack('<4I',arm.mem_read(sp,16))==(8,9,10,0xabcd0000|(k&65535))
        for attr in (0,1,2,3,4,5,0x2000,0x800000,0x20000,0x100000001):
            arm.mem_write(vt,struct.pack('<Q',attr));wr(r.UC_ARM_REG_R7,vt)
            wr(r.UC_ARM_REG_S22,0x3f800000);wr(r.UC_ARM_REG_S16,0x40000000)
            end=0x11b83f8 if attr in (1,2,4,0x2000,0x800000) else 0x11b8808 if attr==0x20000 else 0x11b8440
            arm.emu_start(0x11b8398,end,count=22)
            assert rd(r.UC_ARM_REG_PC)==end and rd(r.UC_ARM_REG_R6)==7
            expected=2.4 if 256<=k<=267 else 2.0
            assert abs(asfloat(r.UC_ARM_REG_S16)-expected)<.001
    print('PASS: ARM bow thresholds, native skills, outgoing stack, paid and unpaid coatings, attribute branches')


def verify(a):
    assert __debug__ and a.relink.resolve().drive == ROOT.drive
    with zipfile.ZipFile(a.kit) as z:
        f={n:z.read(n) for n in z.namelist()}
        variant,=[v for v in BASE_SHA if v.encode() in f[PREFIX+MOD+'/mod.ini']]
        level=variant.startswith('等级制')
        count,crc=(191,0xbb0b7999) if level else (232,0x318c25de)
        assert len(f)==len(z.namelist()) and f==build(a.game,a.relink,variant)
        rules=f'return {{orders={count+242},crc={crc:#x},free={str("允许" in variant).lower()}}}\n'.encode()
        for mod in (SDK,MOD): assert f[PREFIX+mod+'/rules.lua']==rules
        assert variant in f['安装与使用.txt'].decode('utf-8-sig')
        assert sum('/romfs/' in p for p in f)==23 and sum(p.endswith('.csv') for p in f)==6
        assert f[PREFIX+'enabled.txt']==b'frontier-sdk\ngu-levels\n'
        manifest=PREFIX+MOD+'/'+SHARED
        items=json.loads(f[manifest])['items']
        assert [r['id'] for r in items]==[*range(2991,3331),*range(10044,10151),16000,*range(16101,16132),*range(16201,16236)]
        for p in f:
            assert not set(Path(p).parts).intersection({'..','mods','exefs','plugins','gu-probe'}) and ':' not in p and '\\' not in p
            assert p.startswith(('runtime_mods/gu-levels/','runtime_mods/frontier-sdk/','对照清单/')) or p in ('安装与使用.txt',PREFIX+'enabled.txt')
            assert Path(p).suffix in ('.csv','.txt','.lua','.ini','.bin','.arc','.itm','.deco','.itp','.skt','.skd') or p in (manifest,'runtime_mods/frontier-sdk/LICENSE')
        for mod in (SDK,MOD):
            cfg=configparser.ConfigParser();cfg.read_string(f[PREFIX+mod+'/mod.ini'].decode('utf-8-sig'))
            assert [cfg['mod'][k] for k in ('id','kind','engine','version','game','api')]==[mod,'lua','lua54','0.9.2','1.4.0','1']
        assert cfg['dependencies'][SDK]=='=0.9.2'
        assert f[PREFIX+MOD+'/tickets.lua']==(ROOT/'runtime_mods/gu-song-tickets/main.lua').read_bytes()
        catalog=f[PREFIX+SDK+'/levels.bin']
        assert struct.unpack_from('<4sH',catalog)==(b'FRM2',543) and zlib.crc32(catalog[:-4])==int.from_bytes(catalog[-4:],'little')
        orders=f[PREFIX+MOD+'/recipes.bin']
        assert len(orders)==count*24 and zlib.crc32(orders)==crc
        assert all(r[0] not in r[3::2] and not set(r[3::2]).intersection(range(3255,3289)) for r in struct.iter_unpack('<HHI8H',orders))
        _,*smithy=csv.reader(io.StringIO(f['对照清单/工房与珠子.csv'].decode('utf-8-sig')))
        assert len(smithy)==count+242 and all(not 3255<=int(row[1])<=3288 and
            not any(3255<=int(i)<=3288 for i in re.findall(r'(\d+)×',row[-1])) for row in smithy)
        _,*hunts=csv.reader(io.StringIO(f['对照清单/珠子解锁任务.csv'].decode('utf-8-sig')))
        valid={row[0] for row in hunts if row[4] in ('普通','超特')}
        assert len(hunts)==len({r[0] for r in hunts})==172 and len(valid)==167
        assert not {r[0] for r in hunts}.intersection(map(str,range(41400097,41400107)))
        assert {row[0] for row in hunts if row[4]=='普通'}>=set('41400107 41400108 41400071 41400109 12010174 41400089 41400092 12010171'.split())
        assert {r[0] for r in hunts if r[4]=='超特'}==set('10011400 12010094 12010100 12010111 12010134 12010147 12010152 12010161 12010166 12010167 12010172 12010173 12010175'.split())
        assert all((row[5]=='GU原条件')==(i<242) for i,row in enumerate(smithy))
        assert [sum(r[5]==name for r in smithy) for name in ('任一MOD狩猎（含超特）','任一超特MOD狩猎')]==([140,40] if level else [145,72])
        targets={r[1]:set(r[6].split('、')) for r in smithy[242:] if r[6]}
        assert len(targets)==(11 if level else 15) and all(q<=valid for q in targets.values())
        assert targets['3296']==targets['10150']=={'12010150','12010151','12010152','12010171','12010175'}
        assert targets['3317']==set('41400047 41400048 41400049 41400088 14000001 14000002 14000007'.split())
        assert level or targets['3316']==targets['3317']
        assert targets['3323']==set('41400013 41400014 41400037 41400038 41400039 41400040 41400041 41400078 41400079 41400080 41400081 14000004 14000005 14000006'.split())
        assert level or targets['3309']=={'12010100','12010173'}
        _,*lines=csv.reader(io.StringIO(f['对照清单/歌姬票兑换表.csv'].decode('utf-8-sig')))
        assert [(int(row[0]),int(row[2]),int(row[3])) for row in lines]==[(i,1,1) for i in range(16201,16235)]
        assert all(len(line)==4 for line in lines)
        assert all('暂不开放兑换' in row['description']['chS'] for row in items if 3255<=row['id']<=3288)
        assert all('歌姬票1张' in row['description']['chS'] and '金' not in row['description']['chS'].splitlines()[0] for row in items if 16201<=row['id']<=16234)
        for path in ('对照清单/技能果实与歌姬.csv','安装与使用.txt'):
            assert not any(v.encode() in f[path] for v in ('2金或4银','银证（每枚','金证（每枚','{免素材}','{版本}','{规则}'))
        _,*rows=csv.reader(io.StringIO(f['对照清单/纹章配方.csv'].decode('utf-8-sig')))
        byid={int(r[0]):r for r in rows}
        assert len(rows)==len(byid)==44 and sum(bool(row[6]) for row in rows)==28
        assert '6% 真空回旋斩' in byid[304][7] and '连击的心得' not in byid[304][7]
        assert 'I/II/III' in byid[304][8] and '风环' in byid[304][8]
        for module in ('vacuum','moves'):
            assert all(token not in f[PREFIX+SDK+'/'+module+'.lua'] for token in (b'.nro',b'forge',b'WPN9',b'guest_exec'))
        assert b'0xdf824' not in f[PREFIX+SDK+'/sigils.lua']
        assert sum('长度提升' in r[7] for r in rows)==6
        moves=re.findall(r'"[a-z]+","([^"]+)"',f[PREFIX+SDK+'/sigil_data.lua'].decode())
        assert len(moves)==30 and all(sum(name+'：' in r[8] and name in r[7] for r in rows)==moves.count(name) for name in moves)
        for i in range(303,331,2):
            a1,a2=byid[i],byid[i+1]
            assert a1[1].endswith('[皇]') and a2[1]==a1[1].replace('[皇]','[極]')
            assert a1[2].endswith('[皇]') and a2[2]==a1[2].replace('[皇]','[极]')
            assert a1[3:7]==a2[3:7] and a1[7]!=a2[7] and '会心' in a2[7]
        for i,weapon in ((321,'穿龙棍'),(323,'磁斩锤')):
            assert byid[i][2:7]==[weapon+' [皇]','明王原珠×2','6000',weapon,weapon+'强化 +10～15']
            assert byid[i][7]=='75% 攻击 +3～7；22% 攻击 +8～12；3% 攻击 +13～15'
        assert byid[1001][:7]==['1001','GU新增','盾斧 [防御回瓶]','明王原珠×2','6000','盾斧','']
        for i,name in enumerate(('一吸三灯','三灯强化','三灯延长','超解范围','超解增伤'),1002):
            row=byid[i]
            weapon='操虫棍' if i<=1004 else '盾斧'
            assert row[:6]==[str(i),'GU新增',f'{weapon} [{name}]','明王原珠×2','6000',weapon]
        for group in ((1001,1005,1006),(1002,1003,1004)):
            names=[byid[i][2].split('[')[1][:-1] for i in group]
            for i,name in zip(group,names):
                row=byid[i];assert not row[6] and row[7].split('；')==['50% '+name]+['25% '+n for n in names if n!=name]
        assert all(sum(map(int,re.findall(r'(\d+)%',row[7])))==100 for row in rows)
        with tempfile.TemporaryDirectory(dir=a.relink.parent) as d:
            z.extractall(d);root=Path(d)/PREFIX
            subprocess.run([sys.executable,'-B',a.relink/'sdk/runtime-mod/rmod_check.py',root/SDK,root/MOD],check=True)
            subprocess.run([a.lua,ROOT/'verify_runtime_combat.lua',root/MOD],check=True)
            subprocess.run([a.lua,ROOT/'verify_runtime_sigils.lua',root/SDK],check=True)
            subprocess.run([a.lua,ROOT/'verify_runtime_moves.lua',root/SDK],check=True)
            rewards(a.game,a.lua,root/MOD)
    text=apply(f,a.game,a.relink,a.apk)
    phials(text);bow(text)
    print(f'PASS: {variant}, RM only, 514 shared IDs + 29 standalone materials, {count} orders, 167 eligible hunts, 34 offers, 44 sigil recipes. SHA256:',hashlib.sha256(a.kit.read_bytes()).hexdigest())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('game','relink','lua','kit'):parser.add_argument(key,type=Path)
    parser.add_argument('--apk',type=Path,help='also check the arm64 Relink host and game entry table')
    verify(parser.parse_args())
