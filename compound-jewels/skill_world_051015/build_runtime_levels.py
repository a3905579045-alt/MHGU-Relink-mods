"""Build three GU 1.4 variants for Relink Runtime Mods P4. No Forge module is built or installed."""
import argparse, bisect, csv, io, hashlib, json, re, struct, zipfile, zlib
from pathlib import Path
import build_song_tickets as song
import build_dual as d
from build_newtype import smithy_lines
from build_frontier import DAT, assemble
from build_mod import PATCH, game_text, ips_records, require, write_package

ROOT = Path(__file__).resolve().parent
SDK, MOD = 'frontier-sdk', 'gu-levels'
PREFIX = 'runtime_mods/'
BASE_SHA = {
    '等级制-允许免素材': 'd6e42379b411179d3cf7e465d6dccc44083c0b6dc0a2249f3cd015a6741b6e70',
    '点数制-允许免素材': '2829cf6954ac5b6082c1ed8e8f8e9c9bc02e4ab493b9ddda9b100f666e15af7c',
    '点数制-限制免素材': 'a5db8f4fe3de11ccf325de482d4f5b6ae2705c8f9c5902210cec1e83ca2f5623',
}
CATALOG = 'levels.bin'
SHARED = 'romfs/nativeNX/table/item/gu_levels_rm.json'


def inputs(game,variant):
    base=song.frontier.OUTPUT / song.frontier.package(variant)
    text = game_text((game/'exefs/main').read_bytes())
    require(hashlib.sha256(base.read_bytes()).hexdigest()==BASE_SHA[variant], 'Unexpected 1439 base')
    with zipfile.ZipFile(base) as z:
        files={n:z.read(n) for n in z.namelist()}
    song.suspend_proofs(files,len(text))
    guide=song.update_items(files)
    # Do not advertise the old Extreme LS gauge or per-hit overflow in this test port.
    for lang in ('chS','chT'):
        for table,id in (('skillTypeData',206),('skillData',592)):
            path,key,head,strings=song.messages(files,lang,table)
            strings[2*id+1]=strings[2*id+1].split('，\r\n')[0]+'。'
            if table=='skillData':
                strings[2*348+1]='会心率+30%。常驻会心率超过100%的部分\r\n转为攻击力，不计临时条件。' if lang=='chS' else '會心率+30%。常駐會心率超過100%的部分\r\n轉為攻擊力，不計臨時條件。'
            song.store_strings(files,path,key,head,strings[:-1])
            assert song.messages(files,lang,table)[-1]==strings
    return files,text,guide


def registry(files,count):
    entries={}
    for name,data in files.items():
        if name.startswith(d.ITEM_DIR) and name.endswith('.json'):
            for r in json.loads(data)['items']:
                assert r['id'] not in entries
                entries[r['id']]=r
    assert set(entries)==set(range(2991,3331))|set(range(10044,10151))|{16000,*song.fz.IDS,16235}
    # An existing SDK scans the RM resource overlay. Publish only our IDs, never its monster materials.
    shared=json.dumps({'items':[entries[i] for i in sorted(entries)]},ensure_ascii=False,separators=(',',':')).encode()
    raw=d.unpack(d.archive_members(files[d.SMITHY]),d.DECO_CREATE)
    ingredients={i for row in d.table_rows(raw,0x3f800000,count,d.RECIPE_FORMAT) for i in row[2::2] if i>=2991}
    missing=sorted(ingredients-entries.keys())
    assert len(missing)==(21 if count==433 else 29) and max(missing)==50105
    # Keep the union across variants, including materials saved in a point-mode snapshot.
    extra=json.loads((ROOT/'runtime_mods/ingredients.json').read_bytes())
    assert len(extra)==len({r['id'] for r in extra})==29 and set(missing)<={r['id'] for r in extra} and min(missing)>16235
    for r in extra:
        i=r['id']
        entries[i]=dict({'sort_id':i,'item_type':0,'se_type':0,'category_value':0,'category_types':[0]*8},**r)
    data=bytearray(struct.pack('<4sH',b'FRM2',len(entries)))
    for i,r in sorted(entries.items()):
        flags=[r.get(k,False) for k in ('account','supply','eatable','show_window','appraise','infinity')]
        data+=struct.pack('<B3xIBBBxH9BxIIBx8H2x',r.get('chougou',0),i,r['item_type'],r['rarity'],r['max_carry'],
             r['sort_id'],*flags,r['icon_type'],r['icon_color'],r['se_type'],r['sell_price'],r['buy_price'],
             r['category_value'],*r['category_types'])
        for lang in ('chS','chT'):
            for field in ('name','description'):
                s=r[field][lang].encode()
                assert 0<len(s)<1024 and b'\0' not in s
                data+=s+b'\0'
    return data+struct.pack('<I',zlib.crc32(data)),shared


def managed(text,edits,entries):
    # Each managed change must be entirely inside one recomp function. Relink owns restore/conflicts.
    lines=['return {']
    end=0
    for pos,new in sorted(edits.items()):
        assert end<=pos and pos%4==len(new)%4==0 and new
        end=pos+len(new)
        while pos<end:
            limit=min(pos+64,end,entries[bisect.bisect_right(entries,pos)])
            part=new[pos-end:limit-end or None]
            assert 0<len(part)==limit-pos<=64
            escaped=''.join(f'\\x{x:02x}' for x in part)
            lines.append(f'{{0x{pos:x},0x{zlib.crc32(text[pos:limit]):08x},"{escaped}"}},')
            pos=limit
    return ('\n'.join(lines)+'\n}\n').encode()


def facility(text):
    # Only the validated shop and smithy slots. Preserve UXTH so ID 0 still fails.
    # The registry provides a vt even for gaps, up to the exact ARM immediate bounds (0x4000 / 0xc400).
    edits={}
    for pos in (0x6f3e04,0x6f9114,0x6fa514,0x6fa800,0x6fba38,0x6fcf18,0x6fd03c,0x6fd0f4,0x6fd1b0,
                0x7054f4,0x709478,0x72f2bc,0x72f8a0,0x72fa38,0x72fbf8):
        off=pos+(8 if pos==0x6fcf18 else 4)
        cmp,=struct.unpack_from('<I',text,off)
        assert cmp in (0xe1500001,0xe1500002,0xe1520005)
        value=0xc40 if pos>=0x720000 else 0xcc4
        edits[off]=struct.pack('<I',0xe3500000|(cmp&0xf0000)|value)
    return edits


def smithy_sheet(files,count,hunts):
    # The MHXR EX hunts use ordinary G4 flags. Use IDs and titles, not quest rank.
    quests={int(row[0]):row[4] for row in list(csv.reader(io.StringIO(hunts.decode('utf-8-sig'))))[1:]}
    basic=[q for q,tier in quests.items() if tier in ('普通','超特')]
    ex=[q for q,tier in quests.items() if tier=='超特']
    assert len(quests)==172 and len(basic)==167 and len(ex)==13
    # Match ingredient IDs to the monsters in the quest objectives, including multi-hunts.
    specific=[
        ({50052},'迅龙烈水种',[12010150,12010151,12010152,12010171,12010175]),
        ({50068},'海龙陆征种',[12010164,12010165,12010166,12010170,12010171]),
        ({50034},'碎龙爆冰种',[12010132,12010133,12010134,12010172]),
        ({50044},'雷狼龙不死种',[12010098,12010099,12010100,12010171,12010173]),
        ({50090},'超特雷狼龙不死种',[12010100,12010173]),
        ({50093,50095},'黑冠龙',[12010180]),
        ({40677,41372},'蛇王龙／蛇帝龙',[41400047,41400048,41400049,41400088,14000001,14000002,14000007]),
        ({50101,50103},'冥晶龙',[12010120,12010174]),
        ({41510},'狱狼龙',[41400000+i for i in (13,14,37,38,39,40,41,78,79,80,81)]+[14000004,14000005,14000006]),
        ({25423},'霸种冥雷龙',[11000007,11000008,11000009]),
        ({33353},'红莲狮子',[11000010,11000011,11000012])]
    groups=[basic,ex];gates=[]
    data=io.StringIO(); w=csv.writer(data)
    w.writerow(['全表页','物品ID','珠子','占孔','单颗效果或点数','解锁条件','指定任务ID（任选其一）','素材ID×数量'])
    names=song.messages(files,'chS','itemData')[-1]
    deco=list(d.table_rows(files[d.DECO],0x41aa6666,7513,'<BBbBb'))
    raw=d.unpack(d.archive_members(files[d.SMITHY]),d.DECO_CREATE)
    for j,(i,_,*r) in enumerate(d.table_rows(raw,0x3f800000,count,d.RECIPE_FORMAT)):
        slots=deco[i-2638][0]; mats=r[::2];label='GU原条件';ids=''
        if j>=242:
            match=[(name,qs) for materials,name,qs in specific if materials.intersection(mats)]
            if match:
                (label,allowed),=match
                assert set(allowed)<=set(basic)
                ids='、'.join(map(str,allowed))
            else:
                assert max(mats)<20000
                advanced=slots==3 or any(2991<=m<=3330 for m in mats)
                label,allowed=('任一超特MOD狩猎',ex) if advanced else ('任一MOD狩猎（含超特）',basic)
            if allowed not in groups: groups.append(allowed)
            gates.append(groups.index(allowed)+1)
        bill='、'.join(f'{m}×{q}' for m,q in zip(mats,r[1::2]) if m)
        if i==3317: bill+='（新版边境旧料不足时，41372、41371 分别换为 41381、41380，数量不变）'
        w.writerow([1+j//8,i,names[2*i],slots,names[2*i+1],label,ids,bill])
    assert len(gates)==count-242
    lua='return {quests={\n'+''.join('{'+','.join(map(str,x))+'},\n' for x in groups)+'},orders={'+','.join(map(str,gates))+'}}\n'
    return data.getvalue().encode('utf-8-sig'),lua.encode()


def sigils():
    zh=next(Path('local/fz').glob('MHFZ*/MHFZ*/zh/mhfpac.bin')).read_bytes()
    dat=Path('local/mhfdat-current-v059.bin.decoded').read_bytes()
    require(hashlib.sha256(dat).hexdigest()==DAT and hashlib.sha256(zh).hexdigest()==
        '04f2d47d73e870a9ae6c54d25975176b069583dfd83b38c1c15a68077ff9370c','Unexpected FZ sigil tables')
    strings=zh.decode('cp932','replace').split('\0')
    names=strings[5185:5185+382]
    recipes,odds=struct.unpack_from('<II',dat,0x620)
    assert names[365]=='特別紋章１' and names[329]=='弓配方[皇]'
    effects={1:'攻击',2:'属性',3:'异常值',4:'会心',5:'防御'}
    # FZ branch ID, parameter and odds survive upgrades. Motion windows and tuning below are GU-specific.
    moves={
        (55,3):(5056,'chain','无限连斩','X连段剑击动作值+25%，剑盾连击收招再按X可接回首斩'),
        (56,2):(4990,'slash','挥斩','鬼人回旋、左右二连回旋动作值+25%'),
        (56,3):(4991,'polish','刃打术','鬼人化起手按两层刃打计，回旋起手续层，每层动作值+5%，上限4层'),
        (57,2):(4993,'sweep','横扫斩','普通横扫及强横扫动作值+25%'),
        (57,3):(4994,'riposte','防御斩','横扫起手正面格挡，格挡一次计两层反击，每层使下一次横扫动作值+10%'),
        (58,3):(4997,'fade','后退斩','后退袈裟斩动作值+25%，起手10帧回避'),
        (58,4):(5075,'shift','瞬斩','左右袈裟斩向同侧追加位移'),
        (59,2):(4999,'finish','突进终结','人车终结刺动作值+25%'),
        (67,1):(5000,'drill','钻头突进','人车持续突进每段追加一次低威力判定，不改终结刺'),
        (60,1):(5001,'lunge','踏步上捞','踏步上捞斩动作值+25%'),
        (60,2):(5002,'arc','踏步横扫','拔刀上挑改为横扫判定，动作值+25%'),
        (61,2):(5004,'upper','上挥','纵三本垒打动作值+25%'),
        (61,3):(5005,'run','蓄力移动','持R蓄力时沿摇杆方向加速'),
        (62,1):(5006,'play','演奏攻击','演奏及追加演奏动作值+25%'),
        (62,2):(5007,'poke','柄击','笛柄戳击动作值+25%'),
        (97,1):(5071,'stun','爆发眩晕','属性解放爆炸追加30点眩晕值，须打中有效部位'),
        (97,2):(5073,'guard','吸收防御','变形、装填起手正面240度吸收格挡，成功回复10生命'),
        (97,3):(5074,'charge','蓄力移动','装填及属性解放蓄力时可沿摇杆移动'),
        (94,1):(5069,'ex','EX积蓄','有效普通命中按肉质和连击段积蓄独立纹章EX，积蓄量+50%，上限2500；拳舞或双刀乱舞起手消耗500，该舞强化50%，不改旧武器槽'),
        (94,2):(5072,'combo','连击延长','纹章连击倒计时延长50%，每500点一段，最多五段；穿龙棍延长期每多保留一段伤害+3%，双刀每段动作值+3%'),
        (71,1):(5058,'just','精准发射','连续射击J成功区扩大至上次发射后42～78帧，命中时机动作值+30%'),
        (98,1):(5076,'heat','炮热积蓄','每次发射炮热+25，满100后下次射击动作值+50%并清空'),
        (82,1):(5051,'rise','升龙弓','弓近战上挑延伸至上方，动作值+25%'),
        (73,1):(5008,'pierce','贯薙弓','刚射改发同级贯通箭，扩大横向判定，不改曲射或瓶消耗')}
    lengths={1:5009,2:5010,3:5052,4:5053,5:5054,6:5055}
    assert len(moves)==24 and all('長度上升' in strings[i] for i in lengths.values())
    used=set()
    weapons={103:(1,'片手剑'),105:(11,'双刀'),99:(0,'大剑'),106:(7,'太刀'),101:(2,'大锤'),107:(12,'狩猎笛'),
             102:(3,'长枪'),108:(9,'铳枪'),111:(8,'斩斧'),110:(17,'穿龙棍'),112:(16,'磁斩锤'),
             104:(6,'轻弩'),100:(4,'重弩'),109:(10,'弓')}
    labels={365:'特别 1 / 攻击',366:'特别 2 / 属性',367:'特别 3 / 会心',1:'骨头 / 防御',331:'至天 对',332:'至天 黑',
            333:'至天 极',334:'至天 天',360:'稀有度 9',361:'稀有度 10'}
    table=io.StringIO(); w=csv.writer(table)
    w.writerow(['边境配方ID','原配方','GU配方','GU素材','资金z','限定武器','必出效果','随机效果（抽一项）','适配说明'])
    lua=['return {']
    for i,n in [(365,1),(366,1),(367,1),(1,1),(331,2),(332,2),(333,2),(334,3),(360,1),(361,1),
                *((i,2) for i in range(303,331))]:
        item=343 if i in (365,366,367,1,331,332,333,334) else 344
        price=n*(1000 if item==343 else 3000)
        source=struct.unpack_from('<BBBBI16H',dat,recipes+i*40)
        assert source[5]>0
        kind,typ,bonus,mandatory=-1,'通用',(0,0),''
        label=labels.get(i);options=[];parts=[];total=0;adapted=[]
        for skill,chance,always,lo,hi in struct.iter_unpack('<HBBhh',dat[odds+64*i:odds+64*i+64]):
            if not skill: break
            assert 0<lo<=hi<=15
            if always:
                assert not label and not chance and (lo,hi)==(10,15)
                tier='皇' if i%2 else '极'
                assert names[i].endswith('[皇]' if i%2 else '[極]')
                kind,typ=weapons[skill];label=f'{typ} [{tier}]';bonus=(lo,hi);mandatory=f'{typ}强化 +{lo}～{hi}'
                continue
            if i==1:  # GU uses only the guaranteed defensive branch, not FZ's residual pool.
                assert (skill,chance,lo,hi)==(5,30,1,5)
                chance=100
            total+=chance
            if skill in effects:
                options.append('{%d,%d,%d,%d}'%(skill,total,lo,hi))
                parts.append(f'{chance}% {effects[skill]} +{lo}'+(f'～{hi}' if lo!=hi else ''))
            elif skill==63:
                assert (i,kind,lo,hi,chance)==(304,1,1,1,6) and strings[12290]=='[單手]真空迴旋斬'
                options.append('{63,%d,1,1,false,"真空回旋斩"}'%total)
                parts.append(f'{chance}% 真空回旋斩')
            else:
                assert kind>=0 and i%2==0 and lo==hi
                if skill==74:
                    assert lengths[lo] and kind in (1,3,0,7,11,2) and kind==(1,3,0,7,11,2)[lo-1]
                    key,title,info='reach','长度提升','武器近战判定向外延伸20%，专属攻击合计减3，仅生效一次'
                else:
                    desc,key,title,info=moves[skill,lo]
                    assert strings[desc] and '效果' in strings[desc]
                assert (skill,lo) not in used
                used.add((skill,lo))
                options.append('{%d,%d,%d,%d,"%s","%s"}'%(skill,total,lo,hi,key,title))
                parts.append(f'{chance}% {title}')
                adapted.append(f'{title}：{info}')
        assert total==100 and label
        material='金刚原珠' if item==343 else '明王原珠'
        note='防御分支由30%调整为必出，未接入其余随机池' if i==1 else '专属强化按同类武器攻击计' if kind>=0 else '按原表抽取主效果'
        if i==304: note+='；真空回旋斩：普通回旋斩追加独立前进波，回旋斩狩技 I/II/III 首击追加一次扩张风环，同名不叠加'
        if adapted: note+='；GU动作适配：'+'；'.join(adapted)
        if i==322: note+='；只有抽中EX积蓄或连击延长才可另绑GU双刀，须主动装备；不含穿龙棍本体'
        w.writerow([i,names[i],label,f'{material}×{n}',price,typ,mandatory,'；'.join(parts),note])
        lua.append('{id=%d,name="%s",kind=%d,item=%d,n=%d,cost=%d,low=%d,high=%d,roll={%s}},'%
            (i,label.replace('铳','炮'),kind,item,n,price,*bonus,','.join(options)))
    assert used==moves.keys()|{(74,i) for i in lengths}
    # GU-only IDs are persisted in FS04/FM04. Never renumber these rows.
    specials=(
        (1001,14,6,'防御回瓶','成功格挡 +1 瓶'),
        (1002,13,7,'一吸三灯','回收精华直接三灯'),
        (1003,13,8,'三灯强化','三灯时攻击、防御 +10%'),
        (1004,13,9,'三灯延长','三灯持续时间 +50%'),
        (1005,14,10,'超解范围','超解瓶爆半径 +50%'),
        (1006,14,11,'超解增伤','超解瓶爆伤害 +30%'))
    for i,kind,skill,name,effect in specials:
        others=[(j,n) for j,k,_,n,_ in specials if k==kind and j!=i]
        assert len(others)==2 and i==995+skill
        typ='操虫棍' if kind==13 else '盾斧'
        label=f'{typ} [{name}]'
        lua.append('{id=%d,name="%s",kind=%d,skill="%s",effect="%s",others={%d,%d},item=344,n=2,cost=6000,low=0,high=0,roll={{%d,100,1,1}}},'%
                   (i,label,kind,name,effect,others[0][0],others[1][0],skill))
        w.writerow([i,'GU新增',label,'明王原珠×2',6000,typ,'',f'50% {name}；25% {others[0][1]}；25% {others[1][1]}',f'{name}：{effect}；按抽中能力入箱，同名不可重复装备'])
    return ('\n'.join(lua)+'\n}\n').encode(),table.getvalue().encode('utf-8-sig')


def build(game,relink,variant=song.VARIANT):
    require(__debug__, 'Use Python without -O')
    files,text,guide=inputs(game,variant)
    level=variant.startswith('等级制')
    free='允许' in variant
    count,crc=(433,0xbb0b7999) if level else (474,0x318c25de)
    fn=(relink/'generated/main/main_table.c').read_text(encoding='ascii')
    entries=sorted({int(v,16)-0x200000 for v in re.findall(r'void f_([0-9a-f]+)\(',fn)})
    assert len(entries)>72000 and 0xdf824 in entries
    levels=dict(ips_records(files[PATCH],len(text)))
    assert all(not (0x3874e0<=pos<0x388650) for pos in levels)
    # Route all candidates through GU admission. Pass its validity vector in unused r0 after pass 1.
    # 4d0788 is called only from e0410; it overwrites r0 before its first use.
    mask=bytearray(levels[0xdfe84])
    assert struct.unpack_from('<I',mask,0x1c)==(0xe35c000e,)  # cmp ip, #14 (335..349)
    # cmp fp,#1; movhi r0,r8; mov r1,sl; b e040c
    struct.pack_into('<4I',mask,0x14,0xe35b0001,0x81a00008,0xe1a0100a,0xea000000|((0xe040c-0xdfeac)//4))
    levels[0xdfe84]=bytes(mask)
    # Only native orders may set GU's persistent smithy discovery bits.
    discovery=bytearray(levels[0x6f2f08])
    assert struct.unpack_from('<I',discovery,16)==(0xe3550e12,)
    struct.pack_into('<I',discovery,16,0xe35500f2)  # cmp r5,#242
    levels[0x6f2f08]=bytes(discovery)
    bow=assemble(ROOT/'runtime_bow.s','arm-none-eabi-',relink.parent)
    assert set(bow)=={0x11b76c4,0x11b7b40,0x11b8398} and not set(bow)&levels.keys()
    assert len(bow[0x11b76c4])<=0x84 and len(bow[0x11b7b40])==24 and len(bow[0x11b8398])<=96
    levels.update(bow)
    # Signed meal HP preview,the other meal adjustments are Lua hooks.
    assert struct.unpack_from('<I',text,0x736394)[0]==0xe5d0200d
    meal={0x736394:struct.pack('<I',0xe1d020dd)}  # ldrsb r2,[r0,#13]
    # Heroics uses signed current HP <= 40 in both GU branches, including negative values.
    for addr,reg in ((0xe2ad8,1),(0xe3258,0)):
        assert struct.unpack_from('<II',text,addr)==(0xeeb40ac1,0xeef1fa10)
        levels[addr]=struct.pack('<II',0xe3500028|(reg<<16),0x41500000|(reg<<16)|reg)
    out={}
    for name in (SDK,MOD):
        folder=ROOT/'runtime_mods'/name
        for path in sorted(folder.iterdir()):
            if path.suffix in ('.lua','.ini') or path.name=='LICENSE': out[PREFIX+name+'/'+path.name]=path.read_bytes()
        for common in ('gu.lua','trade.lua'):
            out[PREFIX+name+'/'+common]=(ROOT/'runtime_mods'/common).read_bytes()
    out[PREFIX+SDK+'/facility.lua']=managed(text,facility(text),entries)
    prefix=PREFIX+MOD+'/'
    out[prefix+'levels.lua']=managed(text,levels,entries)
    out[prefix+'meal_patch.lua']=managed(text,meal,entries)
    out[PREFIX+SDK+'/'+CATALOG],out[prefix+SHARED]=registry(files,count)
    out[prefix+'recipes.bin']=smithy_lines(files,count)
    assert zlib.crc32(out[prefix+'recipes.bin'])==crc
    out[prefix+'mod.ini']=out[prefix+'mod.ini'].replace(song.VARIANT.encode(),variant.encode())
    for module in (SDK,MOD):
        out[PREFIX+module+'/rules.lua']=(f'return {{orders={count},crc={crc:#x},free={str(free).lower()}}}\n').encode()
    out[prefix+'tickets.lua']=(ROOT/'runtime_mods/gu-song-tickets/main.lua').read_bytes()
    flags={i:r[1] for i,r in zip(song.fz.IDS,(*song.fz.FRUIT,*song.fz.SONG))}
    out[prefix+'flags.lua']=('return {\n'+''.join(f'[{i}]={{'+','.join(map(str,fx))+'},\n' for i,fx in flags.items())+'}\n').encode()
    for path,raw in files.items():
        if path.startswith('romfs/') and path.endswith(('.arc','.itm','.deco','.itp','.skt','.skd')):
            out[prefix+path]=raw
    assert all(n.startswith(PREFIX) and not n.endswith(('.ips','.nro')) and '/plugins/' not in n for n in out)
    out[PREFIX+SDK+'/sigil_data.lua'],out['对照清单/纹章配方.csv']=sigils()
    out[PREFIX+'enabled.txt']=f'{SDK}\n{MOD}\n'.encode('ascii')
    notes=(ROOT/'runtime_mods/说明.txt').read_text(encoding='utf-8-sig').replace('{版本}',variant)
    notes=notes.replace('{规则}', '复合珠与冰原珠按等级结算，气刃一颗满级。吸血珠Ⅰ一颗 1 级，两颗 2 级。' if level else
        '复合珠与冰原珠按点数结算，气刃一颗 +5，两颗发动。吸血 10 点发动 +1、15 点发动 +2。冰原多档每颗 +5，单档 +10。')
    notes=notes.replace('{免素材}', '允许版：识别到外部免素材时，新增珠子与纹章免材料，歌券免票，零票也能兑。不自带免素材。' if free else
        '限制版：歌券必须实扣歌姬票。发现免素材补丁时拒绝本包珠子与纹章制作。')
    out['安装与使用.txt']=notes.encode('utf-8-sig')
    hunts=out['对照清单/珠子解锁任务.csv']=(ROOT/'runtime_mods/hunts.csv').read_bytes()
    out['对照清单/工房与珠子.csv'],out[prefix+'unlocks.lua']=smithy_sheet(files,count,hunts)
    out['对照清单/歌姬票兑换表.csv']=guide
    for name in ('技能对照.csv','技能果实与歌姬.csv'):
        data=(song.SHEETS.parent/variant/name).read_bytes()
        data=data.replace('杂货店：2金或4银武器之证换1张，不可混用，优先扣金，不收钱'.encode(), '杂货店：1歌姬票，不接受武器之证'.encode())
        if name=='技能对照.csv':
            data=data.replace('，极之型的斩量表积蓄量也翻倍'.encode(),b'')
            data=data.replace('超过100%的会心率转为攻击力。弱点、拔刀等条件加成仅对当次攻击生效。'.encode(),'常驻会心率超过100%的部分转为攻击力，不计临时条件。'.encode())
        out['对照清单/'+name]=data
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('game','relink','output'):p.add_argument(key,type=Path)
    p.add_argument('--variant',choices=BASE_SHA,default=song.VARIANT)
    a=p.parse_args()
    write_package(a.output,build(a.game,a.relink,a.variant))
