"""Build a save-ID-preserving GU 1.4 Relink update from the verified Z release."""
import argparse, ctypes, hashlib, json, struct, zipfile
from pathlib import Path
from collections import Counter, defaultdict
from build_compat import PLUGINS, DECO_CREATE, ITEM_DIR, RECIPE_FORMAT, SMITHY, TABLES, unpack
from build_mod import (DECO, PATCH, RESIDENT, SKILL, archive_members, game_text, ips_records,
                       pack_ips, require, table_rows, write_package)
from build_frontier import (FIRST, OLD, GU, FZ, MANIFEST, assemble, csv_out, read_fz, select,
                            local_name, points, recipe, messages, materials, update_member)

ROOT = Path(__file__).parent
BASE_Z = '54ce74f4f9dbcdbab8cb19a836005f0bbbd9fbe8e846b371d9ee204e398f4953'
EFFECT = 'romfs/nativeNX/table/skillData.skd'
COMPOUND = ITEM_DIR+'compound_jewels.json'
PLUGIN = 'mhgu_z30.nro'
# The 14 GU flags use file order, not weapon enum order. Enum 5 is reserved.
WEAPONS = {129:1, 130:11, 131:0, 132:7, 133:2, 134:12, 135:3, 137:4, 138:6, 139:10, 211:8}
DYNAMIC = {
    216: ('猛进','命中或格挡累积攻击力。\n第1、3、6次分别+10、20、30。收刀重置。'),
    207: ('巧击','GU适配：拔刀回避后攻击力+100。\n片手、双刀14秒，重弩24秒，其余19秒。'),
    201: ('缠雷','GU适配：命中蓄1，拔刀回避蓄3。\n蓄满8后攻击力+30，持续20秒。'),
    206: ('不退之构','攻击力+50、会心率+100，附超会心、\n锋利度等级+1、火场怪力+2，抑制单独毅力。'),
    223: ('狮子奋迅','交替命中和回避或格挡，每组攻击力+10、\n会心率+5，最多三组。中断6秒清零。'),
    157: ('反射·改','GU反击强化：格挡后3秒攻击力+24。\n不会自行发出范围攻击。'),
    161: ('刚击Z','攻击力+{}。不与普通攻击技能叠加。',20,35,50),
    169: ('一闪','会心率+{}，并附加超会心。',5,10,20),
    **{s:(FZ[s],f'装备对应武器时攻击力+30。') for s in WEAPONS},
    155: ('一匹狼','同一区域内没有其他猎人时攻击力+100。'),
    224: ('磁斩锤技','本人装备 SDK 磁斩锤时攻击力+30。'),
    187: ('穿龙棍技','本人装备 SDK 穿龙棍时攻击力+30。'),
    184: ('适应击','体力至少100时择优折算其他物理肉质。\n近战／弹：{}。不改变断尾和气绝类型。','72%／64%','81%／72%'),
}
# Effect-level conversions only. These are NOT original Frontier procs.
ADAPT = {4:(85,),26:(21,22,23,24,25),44:(184,),61:(128,),63:(113,),70:(111,),73:(9,),
         74:(16,),79:(189,),90:(81,),91:(79,),92:(184,),94:(112,),95:(109,),100:(104,),
         104:(103,),118:(92,),120:(33,),121:(33,),122:(33,),123:(27,),124:(28,),125:(29,),
         126:(30,),127:(31,),144:(184,),149:(4,),150:(8,),152:(111,),153:(120,),154:(77,),
         163:(115,),166:(184,),167:(104,),179:(77,),181:(81,),182:(105,),185:(98,),186:(127,),
         189:(9,98),190:(33,),191:(116,),192:(109,),195:(120,210),197:(74,),202:(73,),
         203:(42,82),208:(8,),209:(30,),220:(33,73),221:(82,83)}
# FZ partner cat indices have a separate namespace. Convert the intended bonus to a hunter counterpart.
CAT = (0,6,5,18,19,70,21,22,24,23,25,7,1,3,2,4,89,117,19,130,49,91,33,33,33,92,102,26,37,
       37,229,27,28,30,29,31,109,20,82,118,94,135,104,105,81,33,120,131,113,120,19,118,32,70,115,89)
# SZ-only records: use the corresponding skill, not a fabricated extra socket.
SZ = {8:205,10:207,12:197,13:201,15:209,32:183,34:190,35:195,17:36,20:54,24:77,26:46,28:57,
      30:25,36:180,38:5,40:184,42:162,44:157,47:194,48:199,49:214,50:182,52:216,51:218}


def merge_patch(args, old, count, last):
    text = game_text((args.game/'exefs/main').read_bytes())
    patch = assemble(ROOT/'z30_arm.s', args.prefix, args.output.parent, COUNT=count, LAST_TREE=last)
    return overlay(text, old, patch)


def overlay(text, old, patch):
    words = {}
    for sections in (ips_records(old,len(text)), sorted(patch.items())):
        end = 0
        for a, data in sections:
            require(a>=end and not (a%4 or len(data)%4) and a+len(data)<=len(text), 'ARM overlap')
            end = a+len(data)
            words.update((a+j,data[j:j+4]) for j in range(0,len(data),4))
    records = []
    for a, data in sorted(words.items()):
        if records and records[-1][0]+len(records[-1][1])==a:
            records[-1][1].extend(data)
        else:
            records.append((a,bytearray(data)))
    result = pack_ips(records)
    require(len(list(ips_records(result,len(text))))==len(records), 'IPS readback')
    return result


def pack(magic,fmt,rows):
    return struct.pack('<II',magic,len(rows))+b''.join(struct.pack(fmt,*r) for r in rows)


def traditional(s):
    buf=ctypes.create_unicode_buffer(len(s)+1)
    require(ctypes.windll.kernel32.LCMapStringW(0x404,0x4000000,s,len(s),buf,len(buf))==len(s),'chT')
    return buf.value


def write_strings(files,lang,tag,edits):
    path,key,head,strings=messages(files,lang,tag)
    n,=struct.unpack_from('<I',head,24)
    require(len(strings)>n and not any(strings[n:]),tag)
    del strings[n:]  # Trim the old item table's eight alignment NULs before appending.
    for i,(name,desc) in sorted(edits.items()):
        require(i*2<=len(strings) and name and desc and '\0' not in name+desc,'Bad GMD edit')
        if tag=='itemData' and i>=4848:
            require(all(x in ('','dummy') for x in strings[2*i:2*i+2]),'Item text collision')
        strings[2*i:2*i+2]=[name,desc]
    store_strings(files,path,key,head,strings)
    return strings[::2]


def store_strings(files,path,key,head,strings):
    require(not len(strings)%2 and all('\0' not in t for t in strings),'Invalid GMD strings')
    body=('\0'.join(strings)+'\0').encode()
    update_member(files,path,key,head[:24]+struct.pack('<I4xI',len(strings),len(body))+head[36:]+body)


def add_skills(files,sk,fx):
    trees,actions,lookup={},{},GU.copy()
    lookup.update(ADAPT)
    for s,(name,desc,*steps) in DYNAMIC.items():
        t=len(sk); lookup[s]=(t,); trees[t]=(name,desc.format('／'.join(map(str,steps))))
        ranks=[]
        flags=[1]*14
        if s in WEAPONS:
            w=WEAPONS[s]; pos=((0x1b0c5420 if w<8 else 0x0a973d68)>>((w%8)*4))&15
            flags=[int(j==pos) for j in range(14)]
        elif s in (224,187):
            flags=[0]*14  # Only WPN9 can identify these weapons; never match a GU fallback.
        for n,v in enumerate(steps or [0],1):
            e=len(fx); ranks.append(e); fx.append((e,*flags))
            actions[e]=(name+(f'+{n}' if steps else ''),desc.format(v))
        sk.append((t,0,0,0,0,*ranks,*([ranks[-1]]*(4-len(ranks)))))
    require((len(sk),len(fx),lookup[157],lookup[224],lookup[187],lookup[184])==(247,384,(229,),(244,),(245,),(246,)), 'Plugin ABI changed')
    for lang in ('chS','chT'):
        for tag, edits in [('skillTypeData',trees),('skillData',actions)]:
            write_strings(files,lang,tag,edits if lang=='chS' else {i:tuple(map(traditional,r)) for i,r in edits.items()})
    return lookup


def records(dat,names,jewels,other,lookup):
    raw=dat.read_bytes(); it,=struct.unpack_from('<I',raw,0xfc); start,=struct.unpack_from('<I',raw,0xf8)
    for category in ('猎人珠','钮扣','技能石','猫珠'):
        for i in (jewels if category=='猎人珠' else [k for k,v in other.items() if v==category]):
            idx,=struct.unpack_from('<H',raw,it+36*i+22)
            r=struct.unpack_from('<BBHI'+'Bb'*4+'BBH',raw,start+idx*20)
            ps=[(s,p) for s,p in zip(r[4:12:2],r[5:12:2]) if p>0]
            missing=[]; changed=category=='猫珠'
            if category=='钮扣' and r[-1]:
                if r[-1] in SZ:
                    ps.append((SZ[r[-1]],10))
                else:
                    missing.append('技能格扩张（已固定上限30）' if r[-1]==1 else '强化#'+str(r[-1]))
                changed=True
            matches=[]
            for s,p in ps:
                if category=='猫珠':
                    require(0<s<len(CAT), 'Unverified cat skill')
                    matches.append((CAT[s],))
                elif s in lookup:
                    matches.append(lookup[s]); changed |= s in ADAPT
                else:
                    missing.append(FZ[s])
            priority=list(dict.fromkeys(t for n in range(5) for k in matches for t in k[n:n+1]))
            if len(priority)>6: missing.append('超过六项')
            yield i,category,r[0],sum(p for s,p in ps),tuple(sorted(priority[:6])),changed,missing


def build(args):
    require(hashlib.sha256(args.base.read_bytes()).hexdigest()==BASE_Z,'Wrong Z archive')
    with zipfile.ZipFile(args.base) as z: files={p:z.read(p) for p in z.namelist()}
    sk=list(table_rows(files[SKILL],0x42080000,224,'<IB7H'))
    fx=list(table_rows(files[EFFECT],0x42080000,356,'<I14B'))
    old=list(table_rows(files[DECO],0x41aa6666,3743,'<BBbBb'))
    prev=list(table_rows(unpack(archive_members(files[SMITHY]),DECO_CREATE),0x3f800000,2065,RECIPE_FORMAT))
    names,jewels,other,_,src=read_fz(args.dat,args.zh,args.reference)
    variants=select(jewels,messages(files,'chS','skillTypeData')[3][::2])[0]
    legacy={v[2]:i for i,v in enumerate(variants,FIRST)}
    require(len(legacy)==1517, 'Lost legacy FZ ID')
    lookup=add_skills(files,sk,fx)
    labels=messages(files,'chS','skillTypeData')[3][::2]
    mats=materials(args.inputs)
    items={i['id']:i for path in (COMPOUND,MANIFEST) for i in json.loads(files[path])['items']}
    deco=old[:OLD]; recipes=[]
    for row in prev:
        ident=row[0]
        if 2991<=ident<=3170 and (ident-2991)%5: continue
        if 3081<=ident<=3170:
            require(row[4]==ident-86,'Unexpected true deviant chain')
            row=(*row[:4],ident-90,*row[5:])
        recipes.append(row)
    require(len(recipes)==1921 and recipes[:242]==prev[:242] and recipes[278:]==prev[422:], 'Old recipes')
    for ident in range(2977,3171):
        t=deco[ident-2638][1]
        require(144<=t<=179 and (ident<2991 or t==144+(ident-2991)//5),'Deviant ID')
        deco[ident-2638]=(1+int(t>=162),t,10,0,0)
    native_names=messages(files,'chS','itemData')[3][::2]
    inputs={x for r in recipes[:404] for x in r[2::2] if 0<x<2638 and not 339<=x<=344}
    native={native_names[x]:x for x in inputs if native_names[x] not in ('dummy','')}
    parts={}
    for r in recipes[:404]:
        parts.setdefault(deco[r[0]-2638][1],[(x,q) for x,q in zip(r[2::2],r[3::2]) if x in inputs])
    groups=defaultdict(set); extra={}; skipped=[]
    data=list(records(args.dat,names,jewels,other,lookup))
    for i,cat,s,score,key,changed,missing in data:
        if i not in legacy and key: groups[cat,key].add((score,s))
    for i,cat,s,score,key,changed,missing in data:
        if not key:
            skipped.append((cat,i,names[i],s,'、'.join(missing) or '无正技能点')); continue
        if i in legacy:
            ident=legacy[i]; orig,slots,_,rank,total=variants[ident-FIRST]
            require(old[ident-2638][0]==slots,'Legacy slot change')
            if len(key)>slots*2:
                first=[t for t in key if t in orig] + [t for t in key if t not in orig]
                missing.append('原孔容量：'+'、'.join(labels[t] for t in first[slots*2:]))
                key=tuple(sorted(first[:slots*2]))
        else:
            ident=FIRST+len(recipes)-404
            scores=sorted(groups[cat,key]); start=(len(key)+1)//2
            total=min(4-start,len(scores)); rank=round(scores.index((score,s))*(total-1)/max(1,len(scores)-1))
            slots=start+rank
            if total==2 and rank and start==1 and {h for p,h in scores}=={1,3}: slots=3
            fee=(0,600,1800,3600)[slots]
            items[ident]=dict(items[3331],id=ident,name={},description={},rarity=3+slots*2,sort_id=ident+1,
                              icon_color=4+slots,sell_price=fee//10,buy_price=fee)
            recipes.append(recipe(key,slots,i,0,ident,src,names,native,parts))
        mult=[(t,points(len(set(sk[t][-4:])),rank,total)) for t in key]
        require(ident not in extra and 0<len(mult)<=slots*2<=6 and all(t and p>0 and p!=4 for t,p in mult),'Bad jewel')
        extra[ident]=(i,cat,slots,mult,changed,missing)
    extra=dict(sorted(extra.items())); count=len(extra)
    require(set(extra)==set(range(FIRST,FIRST+count)) and FIRST+count<16000,'ID conflict')
    require(len(recipes)==404+count<=7552 and not set(extra).intersection(mats),'Capacity')
    outputs=set()
    for r in recipes:
        require(r[0] not in outputs and r[1]==0,'Duplicate recipe')
        for x,q in zip(r[2::2],r[3::2]):
            require((x==q==0) or (0<q<=99 and (x in mats or 0<x<2638 or x in outputs)),f'Ingredient {r[0]}: {x}')
        outputs.add(r[0])
    for j in range(0,6,2):
        for _,_,s,mult,_,_ in extra.values():
            pair=(mult+[(0,0)]*6)[j:j+2]
            deco.append((0 if j else s,*pair[0],*pair[1]))
    for path,magic,fmt,rows in [(DECO,0x41aa6666,'<BBbBb',deco),(SKILL,0x42080000,'<IB7H',sk),(EFFECT,0x42080000,'<I14B',fx)]:
        files[path]=pack(magic,fmt,rows); update_member(files,RESIDENT,TABLES[path],files[path])
    update_member(files,SMITHY,DECO_CREATE,pack(0x3f800000,RECIPE_FORMAT,recipes))
    for lang in ('chS','chT'):
        tr=messages(files,lang,'skillTypeData')[3][::2]; edits={}; used=set()
        for ident in range(2977,3171):
            s,t,*_=deco[ident-2638]; prefix='' if ident in outputs else ('旧' if lang=='chS' else '舊')+str(ident)+'·'
            edits[ident]=(prefix+tr[t].replace('･','')+f'珠【{s}】',f'{tr[t]}+10')
        for ident,(i,cat,s,mult,changed,missing) in extra.items():
            nm=local_name(names[i],lang)
            if cat=='钮扣':
                for word in ('鈕釦','紐釦','鈕扣','紐扣','扭扣','钮扣','纽扣','カフ'):
                    nm=nm.replace(word,'纽扣' if lang=='chS' else '鈕扣')
            name=('Z改' if missing or changed else 'Z')+nm+f'【{s}】'
            if name in used: name=name[:-3]+f'·{i}【{s}】'
            used.add(name)
            labels=[f'{tr[t]}+{v}' for t,v in mult]
            edits[ident]=(name,'\n'.join('  '.join(labels[j:j+2]) for j in range(0,len(labels),2)))
        for ident,(nm,desc) in edits.items():
            if ident>=2991:
                items[ident]['name'][lang]=nm;items[ident]['description'][lang]=desc
        titles=write_strings(files,lang,'itemData',edits)
        require(len({titles[i] for i in outputs})==len(outputs),'Duplicate visible label')
        require(all(titles[i].endswith(f'【{deco[i-2638][0]}】') for i in outputs),'Wrong slot text')
    for path,lo,hi in [(COMPOUND,2991,3331),(MANIFEST,3331,4848),(ITEM_DIR+'z30.json',4848,FIRST+count)]:
        group=[item for i,item in sorted(items.items()) if lo<=i<hi]
        files[path]=json.dumps({'items':group},ensure_ascii=False,separators=(',',':')).encode()
        require(len(files[path])<4*1024*1024,'SDK JSON limit')
    files[PATCH]=merge_patch(args,files[PATCH],count,len(sk)-1)
    plugin=(ROOT/'z30'/PLUGIN).read_bytes();require(plugin[16:20]==b'NRO0','Bad NRO')
    files[PLUGINS+PLUGIN]=plugin
    stats=Counter(x[1] for x in extra.values()); print('recipes',len(recipes),'pages',(len(recipes)+7)//8,'FZ',stats,'excluded',Counter(r[0] for r in skipped),'rows',len(deco))
    notes=(ROOT/'三页版说明.txt').read_text(encoding='utf-8-sig')
    files['README.txt']=notes.format(count=len(recipes),pages=(len(recipes)+7)//8,last=FIRST+count-1,**stats).encode('utf-8-sig')
    labels=messages(files,'chS','itemData')[3]
    audit=[]
    for j,r in enumerate(recipes):
        ident=r[0]; s,t,p,*_=deco[ident-2638]
        i,cat,_,_,_,unmapped=extra.get(ident,(None,'二名' if 144<=t<=179 else '原版／复合',0,None,None,[]))
        costs='、'.join(f'{mats.get(k) or labels[2*k]}×{q}({k})'for k,q in zip(r[2::2],r[3::2]) if k)
        audit.append((1+j//8,ident,labels[ident*2],s,labels[ident*2+1].replace('\n','  '),costs,cat,i,names[i] if i else '', '、'.join(unmapped)))
    csv_out(args.output.parent/'三页版-工房与珠子.csv',['工房页','GU物品ID','名称','孔','实际技能','素材','分类','边境编号','原名','未带入'],audit)
    csv_out(args.output.parent/'三页版-未加入.csv',['分类','边境编号','原名','原孔','原因或未适配技能'],skipped)
    write_package(args.output,dict(sorted(files.items())))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--game',type=Path,default='local/game');p.add_argument('--inputs',type=Path,default='local/inputs')
    p.add_argument('--dat',type=Path,default='local/mhfdat-current-v059.bin.decoded')
    p.add_argument('--zh',type=Path,default='local/zh/mhfdat.bin')
    p.add_argument('--reference',type=Path,default='local/deco.htm')
    p.add_argument('--prefix',default='arm-none-eabi-')
    build(p.parse_args())
