"""Build the Z expansion against the exact Relink point/slot release and local 0x59 tables."""
from collections import Counter, defaultdict
import argparse
import csv
import ctypes
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import zipfile
import zlib

from build_compat import DECO_CREATE, ITEM_DIR, RECIPE_FORMAT, SMITHY, TABLES, unpack
from build_mod import (DECO, PATCH, RESIDENT, SKILL, archive_members, game_text, ips_records,
                       pack_decorations, pack_ips, partial_arc, require, table_rows, write_package)

BASE = 'c960592b258404b61a061af5c13d3d24bfe5f29d594d4968f3361aaa79eb4d72'
DAT = 'cdbb4e3d7028ee658060c1e2ac7d7a554e225d015e02a1e7822a163aa41e5597'
FIRST = 3331
OLD = FIRST - 2638
MANIFEST = ITEM_DIR + 'frontier_z.json'
PACKS = ('2-frontier-monsters', '6-mh4u-monsters', 'mhxr-monsters')
TITLE = '世界珠子＋复合珠子＋边境Z扩展版'

# FZ tree id, Chinese label, GU tree(s). Blank means no matching mechanic, not zero points.
# Map by effect: e.g. FZ 剛撃 raises attack, GU 刚击 gives affinity & weak point, so use 18.
TREES = '''
2运气:135 3搬运:114 4自动防御 5格挡性能:85 6回复量:117 7回复速度:118 8扩散弹追加:56 9审判:115
10雷耐性:23 11贯通弹强化:49 12贯通弹追加:53 13气绝:4 14反复无常:134 15锋利度:36 16贪吃:122 17气息:103 18达人:70
21攻击:18 22采集:131 23散弹强化:50 24散弹追加:54 25睡眠:3 26全耐性提升 27千里眼:111 28装填:45 29耐寒:10
30耐暑:9 31体力:20 32匠:35 34弹调和:129 35地图:113 36听觉保护:5 37调和成功率:128 38通常弹强化:48 39通常弹追加:52
40钓鱼:113 44投掷 45研磨师:34 46毒:1 47特殊攻击:33 49偷窃无效:13 50爆弹强化:92 51饥饿:121 52反动:46
53火耐性:21 54风压:6 56防御:19 57麻痹:2 58水耐性:22 59龙耐性:25 60榴弹追加:55 61炼金术 62连射:221 63高速收集
64回避性能:82 65底力:98 66效果持续:119 67耐力:78 68装填数:67 69精密射击:47 70怪物 71用餐:123 72剥取:136 73地形
74除臭 75耐雪:8 76冰耐性:24 77耐震:7 78广域:120 79声带 80烤肉:113 81炮术师:90 85笛吹名人:89 90遁逃 91体术 92强肩
94灵感 95受身 100羁绊 102毅力:102 104压力 105捕获高手:137 108毒瓶追加:57 109麻痹瓶追加:58 110睡眠瓶追加:59
111火属性攻击:27 112水属性攻击:28 113雷属性攻击:29 114冰属性攻击:30 115龙属性攻击:31 116断食:212 118爆击剑
120猛毒剑 121麻痹剑 122睡眠剑 123火炎剑 124水激剑 125雷神剑 126冰结剑 127龙王剑 128蓄力缩短:77
129单手剑技 130双剑技 131大剑技 132太刀技 133锤技 134狩猎笛技 135枪技 136铳枪技:208 137重弩技 138轻弩技 139弓技
140高速设置:130 141武器捌:42 142属性攻击:32 143气力回复:80 144飞刀手 145慰劳:210 146对防御DOWN:14 147剑术:37
148耐状态异常:189 149耐醉 150结晶耐性 151磁力耐性 152警戒 153救援 154厚积薄发 155一匹狼 156三界守护:209 157反射
158代偿:187,70,82 159刀匠:187 160速射:65 161刚击:18 162鼓舞:82,4,89 163恩宠 164生命力:19,118 165怒:190
166铁腕 167育成 169一闪:75 170逆境:99 171射手:188 172装着:67,45 173痛击:71 174调合师:128,129 175猎人:113,111
176扇射:222 178回避距离:83 179蓄力威力 180弹丸节约术:69 181移动速度 182喝 183吸血:216 184适应击 185黑之命脉
186药草学 187穿龙棍技 188煽动 189炎宠 190剧物心得 191绝对防御 192平常心 194巧流:44 195支援 196稳射:67,46
197属击 198斗霸:215 199血气活性:95 200剑神:181,35 201缠雷 202变击 203拔纳术 204爆破耐性:16 205闪转:220
206不退 207巧击 208冻结耐性 209冰界创生 210赘击:219 211剑斧技 212要塞:207 213狙击:223 214雌伏:214 215超回避:82
216猛进 217熟练:42,102 218幕无:218 219一点突破:211 220怪奇 221空隙 222手练:77,210 223狮子奋迅 224磁斩锤技
'''
FZ, GU = {}, {}
for token in TREES.split():
    label, _, ids = token.partition(':')
    tree, label = re.fullmatch(r'(\d+)(.+)', label).groups()
    FZ[int(tree)] = label
    if ids:
        GU[int(tree)] = tuple(map(int, ids.split(',')))


def read_fz(dat, zh, reference):
    raw, loc = dat.read_bytes(), zh.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == DAT, 'Expected local FZ 0x59 numeric table')
    def u32(p): return struct.unpack_from('<I', raw, p)[0]
    def u16(p): return struct.unpack_from('<H', raw, p)[0]
    count, n = struct.unpack_from('<HH', raw, u32(16) + 8)
    require((count, n) == (16701, 6538), 'FZ table shape changed')
    items, names, jewels, other = u32(0xfc), [], {}, {}
    types = {u16(u32(0xec) + j*34) for j in range(213)}
    require(len(types) == 213 and types >= FZ.keys() and u16(u32(0xec)+213*34) == 65535, 'FZ skill table')
    for i in range(count):
        p = u32(u32(0x100) + 4*i)
        text = raw[p:p+90].split(b'\0')[0]
        require(text == loc[p-3040:p-3040+90].split(b'\0')[0], f'FZ localization mismatch {i}')
        name = text.decode('cp932')
        names.append(name)
        icon, idx = raw[items+i*36+5], u16(items+i*36+22)
        if not i or not idx:
            if '珠' in name:
                other[i] = '无装饰品索引（素材等）'
            continue
        require(idx < n, f'FZ index {idx}')
        r = struct.unpack_from('<BBHI'+'Bb'*4+'BBH', raw, u32(0xf8)+idx*20)
        if icon != 43:
            other[i] = {85:'猫珠',86:'印／动作',87:'技能石',91:'特殊印',0:'其他占位'}[icon]
        elif re.search('[鈕紐扭釦]扣|[鈕紐扭]釦|カフ', name):
            other[i] = '钮扣'
        elif '珠' not in name:
            other[i] = '硬币／占位'
        else:
            pairs = tuple((s,p) for s,p in zip(r[4:12:2],r[5:12:2]) if p)
            require(r[0] in (1,2,3) and all(s in FZ for s,p in pairs), f'Bad FZ jewel {i}')
            jewels[i] = (idx, r[0], pairs)
    require(len(jewels) == 2772 and {s for _,_,ps in jewels.values() for s,p in ps} == FZ.keys(), 'Incomplete FZ audit')
    # The reference omits SP and local additions; use it only for cross-checking the numeric ids.
    seen, conflicts, jp = set(), [], defaultdict(set)
    for line in reference.read_text(encoding='utf8').splitlines():
        m = re.search(r'id=l([0-9A-F]{4})\b', line)
        if not m: continue
        i = int(m[1],16)
        seen.add(i)
        skills = jewels[i][2]
        ref = [(k,int(v)) for k,v in re.findall(r'<em>([^<]*)</em>(-?\d+)',line)]
        if [p for s,p in skills] != [p for k,p in ref]:
            conflicts.append(i)
        else:
            for (s,p),(k,v) in zip(skills,ref): jp[s].add(k)
    require(len(seen)==2355 and conflicts==[14133] and jp.keys()==FZ.keys() and all(len(v)==1 for v in jp.values()), 'FZ reference mismatch')
    recipes = defaultdict(list)
    for j in range(556):
        i, _, *m = struct.unpack_from('<HH'+'HBB'*4,raw,u32(0x44)+20*j)
        if i:
            recipes[i].append([(x,y) for x,y in zip(m[::3],m[1::3]) if x and y])
    require(not i and len(recipes)==554, 'FZ recipe table')
    return names, jewels, other, seen, recipes


def select(jewels, tree_names):
    groups, unavailable, partial = defaultdict(list), {}, {}
    for i,(_,_,ps) in jewels.items():
        pos = [s for s,p in ps if p>0]
        missing = [FZ[s] for s in pos if s not in GU]
        translated = [GU[s] for s in pos if s in GU]
        # Give every mapped source skill one place before allocating its secondary effects.
        priority = list(dict.fromkeys(t for j in range(3) for ts in translated for t in ts[j:j+1]))
        if len(priority)>6: missing.append('超出单件容量的附加项：'+'、'.join(tree_names[t] for t in priority[6:]))
        key = tuple(sorted(priority[:6]))
        if not pos:
            unavailable[i] = '纯负面／无点数'
        elif not missing and len(key)==1:
            unavailable[i] = '底包已有同树'
        elif len(key)<2 or (missing and len(translated)<2):
            unavailable[i] = '未加入：可用独立技能不足'
        else:
            groups[key].append(i)
        partial[i] = '、'.join(missing)
    variants, lookup = [], {}
    for key, members in groups.items():
        usable = [i for i in members if not partial[i]]
        by_score = defaultdict(list)
        for i in usable or members:
            score = sum(p for s,p in jewels[i][2] if p>0 and s in GU)
            by_score[score].append(i)
        # Keep complete equivalents ahead of modified ones. Extra aliases share the nearest grade.
        minimum = (len(key)+1)//2
        scores = sorted(by_score)
        grades = min(len(scores),4-minimum) if usable else 1
        selected = [scores[-1]] if grades==1 else [scores[round(j*(len(scores)-1)/(grades-1))] for j in range(grades)]
        for j,score in enumerate(selected):
            i = min(by_score[score],key=lambda k:(len(partial[k]),k))
            variants.append((key,minimum+j,i,j,grades))
        for i in members:
            score = sum(p for s,p in jewels[i][2] if p>0 and s in GU)
            lookup[i] = (key,min(range(grades), key=lambda j:abs(score-selected[j])))
    variants.sort(key=lambda v:(-len(v[0]),v[0],v[3]))
    require(len(lookup)+len(unavailable)==len(jewels) and len(variants)+548<=2496 and FIRST+len(variants)<=5501, 'Capacity')
    return variants, lookup, unavailable, partial


def assemble(asm, prefix, temp, **symbols):
    sites = re.findall(r'^site (0x\w+)',asm.read_text(encoding='ascii'),re.M)
    with tempfile.TemporaryDirectory(dir=temp) as directory:
        obj, elf = Path(directory)/'z.o', Path(directory)/'z.elf'
        flags = [x for k, v in symbols.items() for x in ('--defsym', f'{k}={v}')]
        subprocess.run([prefix+'as.exe',*flags,'-o',obj,asm],check=True)
        subprocess.run([prefix+'ld.exe',*(f'--section-start=.p{x}={x}' for x in sites),'-e',sites[0],'-o',elf,obj],check=True)
        binary=elf.read_bytes()
    # Read only the linked code sections; IPS may not overlap existing records.
    require(binary[:6]==b'\x7fELF\x01\x01','Expected ARM ELF32')
    pos,=struct.unpack_from('<I',binary,32)
    size,num=struct.unpack_from('<HH',binary,46)
    patches={}
    for j in range(num):
        _,kind,flags,addr,off,n=struct.unpack_from('<6I',binary,pos+j*size)
        if kind==1 and flags&4 and n:
            patches[addr]=binary[off:off+n]
    require(set(patches)==set(int(s,16) for s in sites), 'Unexpected ARM layout')
    return patches


def patch_arm(text, ips, count, extra, third, prefix, temp):
    asm = Path(__file__).with_name('frontier_arm.s')
    patches = assemble(asm, prefix, temp, COUNT=count, EXTRA=extra, THIRD=third)
    require(len(patches[0xddf98])==216, 'Unexpected ARM layout')
    records=dict(ips_records(ips,len(text)))
    require(records[0x194238][:4].hex()=='b52200e3' and records[0x195258].hex()=='015ba013', 'Wrong IPS limits')
    for addr,payload in patches.items():
        for base,block in records.items():
            if base<=addr and addr+len(payload)<=base+len(block):
                records[base]=block[:addr-base]+payload+block[addr-base+len(payload):]
                break
        else:
            records[addr]=payload
    return pack_ips(records.items())



def local_name(name,lang):
    s = name.translate(str.maketrans('ＧＦＰＳ２剣撃絶鋭渇氷転覇焔呑','GFPS2劍擊絕銳渴冰轉霸焰吞')).replace('・','·')
    if lang=='chT': return s
    buf=ctypes.create_unicode_buffer(len(s)+1)
    require(ctypes.windll.kernel32.LCMapStringW(0x804,0x2000000,s,len(s),buf,len(buf))==len(s),'Chinese conversion')
    return buf.value


def points(tiers,rank,total):
    if total==1: return 10
    if total==2: return ((5,10) if tiers==1 else (10,15))[rank]
    return ((3,6,10),(5,10,15),(10,15,20))[tiers-1][rank]


def update_member(files,path,key,data):
    entries=archive_members(files[path])
    require(key in entries, f'Missing {key}')
    entries[key]=(0x40000000|len(data),zlib.compress(data))
    files[path]=partial_arc(files[path],entries)


def messages(files,lang,table):
    path=f'romfs/nativeNX/{lang}/arc/resident_{lang}.arc'
    key=(f'{lang}\\table\\{table}_{lang}'.encode(),0x242BB29A)
    raw=unpack(archive_members(files[path]),key)
    start=41+len(table)
    return path,key,raw[:start],raw[start:].decode().split('\0')


def materials(directory):
    result={}
    for pack in PACKS:
        with zipfile.ZipFile(directory/(pack+'.zip')) as z:
            for path in z.namelist():
                if '/table/item/' in path and path.endswith('.json'):
                    for r in json.loads(z.read(path))['items']:
                        require(r['id']>5500 and r['id'] not in result,'Monster ID collision')
                        result[r['id']]=r['name']['chS']
    require(len(result)==138,'Monster pack version changed')
    return result


def recipe(k, slots, i, grade, ident, src, names, native, components):
    # Preserve the FZ raw jewel and identical native inputs where possible. Never copy FZ IDs.
    original = src.get(i,[[]])[0]
    pearl = next((x-794+339 for x,q in original if 794<=x<=797), (0,340,342,344)[slots])
    mats = ([(ident-1,1)] if grade else [])+[(pearl,1 if slots==1 else 2)]
    used={x for x,q in mats}
    for x,q in original:
        value=native.get(local_name(names[x],'chS'))
        if value and value not in used and len(mats)<3 and 0<q<=99:
            mats.append((value,q)); used.add(value)
    # Use confirmed monster rewards, never the missing material IDs of the original pack.
    if slots==3:
        if set(k)&{209,212,216,220,222}: special=25423 if 216 in k or 222 in k else 33353
        elif set(k)&{45,46,67,69,188,221,223}: special=41510
        elif set(k)&{35,181,187,219}: special=40677
        elif set(k)&{83,44,82}: special=50052
        else: special=50043
        mats.append((special,1))
    # For refined GX jewels with no normal FZ recipe, borrow one ingredient per GU tree.
    for t in k:
        for x, q in components.get(t, ()):
            if x not in used and len(mats) < 3 + int(slots == 3):
                mats.append((x, q))
                used.add(x)
                break
    for mid, q in (((0,409,415,417)[slots],2), ((0,320,325,333)[slots],1)):
        if len(mats)<3 and mid not in used: mats.append((mid,q))
    require(len(mats)<=4 and len(set(x for x,q in mats))==len(mats),'Duplicate material')
    return (ident,0,*(v for pair in mats+[(0,0)]*(4-len(mats)) for v in pair))


def csv_out(path,header,rows):
    with path.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f); w.writerow(header);w.writerows(rows)


def build(args):
    require(hashlib.sha256(args.base.read_bytes()).hexdigest()==BASE,'Wrong point-slot base ZIP')
    with zipfile.ZipFile(args.base) as z: files={p:z.read(p) for p in z.namelist()}
    names,jewels,other,seen,src=read_fz(args.dat,args.zh,args.reference)
    variants,lookup,unavailable,partial=select(jewels,messages(files,'chS','skillTypeData')[3][::2])
    n=len(variants); extra=sum(len(k)>2 for k,*_ in variants); third=sum(len(k)>4 for k,*_ in variants)
    text=game_text((args.game/'exefs/main').read_bytes())
    files[PATCH]=patch_arm(text,files[PATCH],n,extra,third,args.prefix,args.output.parent)
    patches=list(ips_records(files[PATCH],len(text)))
    skill=list(table_rows(files[SKILL],0x42080000,224,'<IB7H'))
    deco=list(table_rows(files[DECO],0x41aa6666,2863,'<BBbBb'))
    require(not any(any(r) for r in deco[OLD:]),'Decoration IDs already occupied')
    deco=deco[:OLD]
    raw=unpack(archive_members(files[SMITHY]),DECO_CREATE)
    old=list(table_rows(raw,0x3f800000,548,RECIPE_FORMAT))
    previous=defaultdict(list)
    for row in old:previous[deco[row[0]-2638][1]].append(row[0])
    require(all(t in previous for ts in GU.values() for t in ts),'Unverified GU skill')
    gu_items=messages(files,'chS','itemData')[3][::2]
    inputs={x for row in old for x in row[2::2] if 0<x<2638 and not 339<=x<=344}
    native={gu_items[x]:x for x in inputs if gu_items[x] not in ('dummy','')}
    components = {}
    craftable = {r[0] for r in old}
    for row in old:
        t=deco[row[0]-2638][1]
        if t not in components:
            components[t] = [(x,q) for x,q in zip(row[2::2],row[3::2])
                             if x in inputs or (2638 <= x < 2889 and x in craftable)]
    external=materials(args.inputs)
    template=next(j for j in json.loads(files[ITEM_DIR+'compound_jewels.json'])['items'] if j['id']==3330)
    recipes=[]; second=[]; last=[]; by_key={}; items=[]; skills=[]
    for ident,(k,slots,i,grade,total) in enumerate(variants,FIRST):
        mult=[(t,points(len(set(skill[t][-4:])),grade,total)) for t in k]
        require(2<=len(mult)<=2*slots<=6 and all(x>0 and x!=4 for t,x in mult),'Points outside bounds')
        skills.append(mult)
        for offset,rows in enumerate((deco,second,last)):
            part=mult[2*offset:2*offset+2]
            if part:
                rows.append((slots if not offset else 0,*part[0],*(part[1] if len(part)>1 else (0,0))))
        by_key[k,grade]=ident
        recipes.append(recipe(k,slots,i,grade,ident,src,names,native,components))
        fee=(0,600,1800,3600)[slots]
        items.append(dict(template,id=ident,name={},description={},rarity=3+slots*2,sort_id=ident+1,
                          icon_color=4+slots,sell_price=fee//10,buy_price=fee))
    require((len(deco),len(second),len(last))==(OLD+n,extra,third),'Misplaced internal pairs')
    all_rows=deco+second+last
    files[DECO]=pack_decorations(struct.pack('<II',0x41aa6666,len(all_rows)),all_rows)
    update_member(files,RESIDENT,TABLES[DECO],files[DECO])
    made=struct.pack('<II',0x3f800000,548+n)+raw[8:]+b''.join(struct.pack(RECIPE_FORMAT,*r)for r in recipes)
    update_member(files,SMITHY,DECO_CREATE,made)
    for lang in ('chT','chS'):
        path,key,head,strings=messages(files,lang,'itemData')
        trees=messages(files,lang,'skillTypeData')[3][::2]
        require(set(strings[2*FIRST:2*(FIRST+n)])=={'dummy'},'Occupied item texts')
        for item,(k,slots,i,grade,total),mult in zip(items,variants,skills,strict=True):
            title=('Z改' if partial[i] else 'Z')+local_name(names[i],lang)+f'【{slots}】'
            labels=[f'{trees[t]}+{p}' for t,p in mult]
            desc='\n'.join('  '.join(labels[j:j+2]) for j in range(0,len(labels),2))
            item['name'][lang],item['description'][lang]=title,desc
            off=2*item['id']; strings[off:off+2]=[title,desc]
        require(len({strings[2*r[0]] for r in old+recipes})==548+n,'Duplicate displayed name')
        body='\0'.join(strings).encode()
        update_member(files,path,key,head[:32]+struct.pack('<I',len(body))+head[36:]+body)
    files[MANIFEST]=json.dumps({'items':items},ensure_ascii=False,separators=(',',':')).encode()
    require(len(files[MANIFEST])<4*1024*1024,'SDK manifest too large')
    gu_items=messages(files,'chS','itemData')[3][::2]
    def describe(ident): return gu_items[ident] if ident<len(gu_items) else external[ident]
    def detail(ident):return items[ident-FIRST]['description']['chS'].replace('\n','  ')
    def fmt(ps):return '、'.join(f'{FZ[t]}{p:+}' for t,p in ps)
    audit=[]; result=Counter()
    for i,(idx,slots,ps) in jewels.items():
        if i in lookup:
            ident=by_key[lookup[i]]
            label=('Z改' if partial[i] else 'Z') if variants[ident-FIRST][2]==i else '合并至同组合'
            output=(ident,describe(ident),detail(ident))
        else:
            label=unavailable[i]; output=('','','')
            if label=='底包已有同树':
                tree=next(GU[s][0]for s,p in ps if p>0)
                output=('、'.join(map(str,previous[tree])),'、'.join(map(describe,previous[tree])),trees[tree])
        result[label]+=1
        audit.append((i,idx,names[i],slots,fmt(ps),label,*output,partial[i],
                      '本机30，参考7' if i==14133 else '一致' if i in seen else '仅本机表',
                      ' / '.join('、'.join(f'{names[x]}×{y}' for x,y in row) for row in src.get(i,[]))))
    report=[]
    for j,((k,slots,i,grade,total),r) in enumerate(zip(variants,recipes,strict=True)):
        mats='、'.join(f'{describe(x)}×{q}（{x}）'for x,q in zip(r[2::2],r[3::2]) if x)
        packs='、'.join(p for p,ids in zip(PACKS,({25423,33353},{41510,40677},{50052,50043})) if set(r[2::2]) & ids)
        report.append((r[0],describe(r[0]),slots,len(k),detail(r[0]),i,names[i],fmt(jewels[i][2]),partial[i],
                       items[j]['buy_price'],mats,packs,1+(548+j)//8))
    require((n,extra,third)==(1517,1234,299) and len(items)==len(recipes), 'Z edition inventory drift')
    require(len({r[0] for r in old+recipes}) == 548+n, 'Repeated recipe output')
    for r in recipes:
        for x,q in zip(r[2::2],r[3::2]):
            require((not x and not q) or (0 < q <= 99 and (x in external or x in craftable or 0 < x < 2638)), f'Unreachable input {x}')
        craftable.add(r[0])
    print('audit:',result,'other:',len(other),'items:',n,'second:',extra,'third:',third,'rows:',len(all_rows))
    print('IPS:',len(patches),sum(len(v) for a,v in patches)//4,'recipes:',548+n,'size:',len(files[MANIFEST]))
    readme=Path(__file__).with_name('边境Z说明.txt').read_text(encoding='utf-8-sig')
    require(readme.startswith(TITLE) and result == {'Z':1032, 'Z改':485, '合并至同组合':646,
            '底包已有同树':111, '未加入：可用独立技能不足':494, '纯负面／无点数':4}, 'Release notes or audit mismatch')
    base_notes=files['README.txt'].decode('utf-8-sig')
    files['README.txt']=(readme+'\n\n底包原有外部素材清单\n'+base_notes[base_notes.index('2-frontier-monsters.zip（'):]).encode('utf-8-sig')
    path=args.output.parent
    csv_out(path/'边境Z-猎人珠全量审查.csv',['FZ物品ID','装饰索引','本机原名','原孔','原技能点','处理','GU物品ID','实际名称','GU实装点数或底包技能树','未移植效果','参考点数核对','原制作表（空白表示未列）'],audit)
    csv_out(path/'边境Z-新增珠子与配方.csv',['GU物品ID','简中名称','实际占孔','技能树数','实际加点','FZ物品ID','本机原名','原技能点','未移植效果','费用','GU制作素材及ID','额外素材包（不含前置珠）','工房页（全部素材包）'],report)
    csv_out(path/'边境Z-分类排除表.csv',['FZ物品ID','本机原名','分类'],((i,names[i],why) for i,why in other.items()))
    csv_out(path/'边境Z-技能映射.csv',['FZ树ID','边境技能','GU树ID','实际GU技能（GU效果，不复刻边境数值）','正点珠数'],
            ((s,FZ[s],'/'.join(map(str,GU.get(s,()))),'/'.join(trees[k]for k in GU.get(s,())) or '未移植',
              sum(any(t==s and p>0 for t,p in ps) for _,_,ps in jewels.values())) for s in sorted(FZ)))
    write_package(args.output,dict(sorted(files.items())))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path); p.add_argument('output',type=Path)
    p.add_argument('--game',type=Path,default='local/game')
    p.add_argument('--inputs',type=Path,default='local/inputs')
    p.add_argument('--dat',type=Path,default='local/mhfdat-current-v059.bin.decoded')
    p.add_argument('--zh',type=Path,default='local/zh/mhfdat.bin')
    p.add_argument('--reference',type=Path,default='local/deco.htm')
    p.add_argument('--prefix',default='arm-none-eabi-')
    build(p.parse_args())
