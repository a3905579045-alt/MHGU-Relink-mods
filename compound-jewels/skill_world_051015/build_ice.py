"""Build C levels from the exact Z30 charm-fix distribution. No writes to game or saves."""
import argparse, csv, hashlib, json, struct, zipfile
from pathlib import Path
from build_z30 import (ROOT, DECO, EFFECT, SKILL, PATCH, RESIDENT, TABLES, ITEM_DIR, FIRST, OLD,
                       pack, overlay, game_text, require, assemble, write_package, table_rows, csv_out,
                       traditional, update_member, messages, store_strings, write_strings)

BASE = 'bc132103025eecbb0af9bc684af4b1aee25df3940103c183a2e75a7eb6c365f9'
SHOP = '8e56266a5489bfb9f4bda76201f1e9dfd070c5d3a1f7eba82bf0afbcbc040660'
N = 6713
# Only add levels where the combat code implements each step. GU has no wound state.
ICE = {
    18: ('攻击', [f'基础攻击力+{3*i}。'+('会心率+5%。' if i>=4 else '') for i in range(1,8)]),
    19: ('防御', [f'防御力{v}。'+(f'全属性耐性+{r}。' if r else '') for v,r in
                zip(('+5','+10','×1.05+10','×1.05+20','×1.08+20','×1.08+35','×1.10+35'),(0,0,0,3,3,5,5))]),
    20: ('体力增强', [f'体力上限+{v}。含猫饭最多150。' for v in (15,30,50)]),
    40: ('拔刀术【技】', [f'拔刀攻击的会心率+{v}%。' for v in (30,60,100)]),
    70: ('看破', [f'会心率+{v}%。' for v in (5,10,15,20,25,30,40)]),
    71: ('弱点特效', [f'击中肉质45以上的弱点时，\r\n会心率+{v}%。无软化加成。' for v in (10,15,30)]),
    75: ('超会心', [f'正会心的物理伤害倍率为{v}。' for v in ('1.30','1.35','1.40')]),
    78: ('跑者', [f'持续消耗的耐力减少{v}%。' for v in (15,30,50)]),
    79: ('体术', [f'固定耐力消耗减少{v}%。' for v in (10,20,30,40,50)]),
    80: ('耐力急速回复', [f'耐力自然回复速度+{v}%。' for v in (10,20,30)]),
    87: ('击晕术', [f'近战昏厥值×{v}。' for v in ('1.2','1.3','1.4','1.5','1.6')]),
    88: ('夺取耐力', [f'减气威力×{v}。' for v in ('1.2','1.3','1.4','1.5','1.6')]),
    94: ('挑战者', [f'怪物愤怒时，攻击力+{4*i}，\r\n会心率+{v}%。' for i,v in enumerate((5,5,7,7,10,15,20),1)]),
    95: ('无伤', [f'体力全满时，攻击力+{v}。' for v in (5,10,20)]),
    100: ('怨恨', [f'体力槽有红色部分时，攻击力+{v}。' for v in (5,10,15,20,25)]),
    107: ('飞燕', ['跳跃攻击的物理威力×1.3。']),
    117: ('体力回复量上升', [f'一般体力回复量×{v}。' for v in ('1.1','1.2','1.3')]),
    118: ('回复速度', [f'红色体力槽的自然回复速度×{v}。' for v in (2,3,4)]),
    121: ('饥饿耐性', ['耐力上限自然减少的间隔延长50%。','耐力上限自然减少的间隔延长100%。','耐力上限不再自然减少。']),
    124: ('满足感', [f'使用适用道具时，{v}%概率不消耗。' for v in (25,50,75)]),
}
for i, element in enumerate('火水雷冰龙'):
    ICE[21+i]=(element+'耐性',[f'{element}耐性+{v}。'+('防御力+10。' if v==20 else '') for v in (6,12,20)])
    ICE[27+i]=(element+'属性攻击强化',[f'武器的{element}属性值{v}。' for v in ('+3','+6','+10','×1.05+10','×1.10+10','×1.20+10')])


def anchors(t,cap,ids):
    steps={18:(1,5,7),19:(1,4,6),70:(1,4,6),94:(1,6),79:(1,5)}.get(t)
    if steps is None:steps=(1,cap) if len(ids)==2 else (1,)
    return dict(zip(steps,ids,strict=True))


def levels(files, sk, fx, ice=ICE):
    ranks={}; audit=[]
    for t,row in enumerate(sk):
        require(row[0]==t and not any(row[2:5]),'Expected Z30 table layout')
        ids=list(dict.fromkeys(e for e in row[-4:] if e))
        if not ids:
            require(t in (0,203,206),'Missing GU effect')
            continue
        if t in ice:
            cap=len(ice[t][1]); require(len(ids)<=cap<=7,'Unsupported level count')
            # Use the GU compound filter tier closest to each actual bonus.
            native=anchors(t,cap,ids); ids=[]
            for lv in range(1,cap+1):
                if lv in native:
                    ref=native[lv]; ids.append(ref)
                else:
                    ids.append(len(fx)); fx.append((len(fx),*fx[ref][1:]))
        ranks[t]=ids
        slots=ids+[0]*(7-len(ids))
        sk[t]=(*row[:2],*slots[4:],*slots[:4])
    require(ice.keys()<=ranks.keys(), 'Missing ice tree')
    require(len(ranks)==len(sk)-3 and len(set(sum(ranks.values(),[])))==sum(map(len,ranks.values())), 'Shared effect')
    for lang in ('chS','chT'):
        def tr(s):
            return traditional(s).replace('防御','防禦') if lang=='chT' else s
        names=messages(files,lang,'skillTypeData')[3]
        old=messages(files,lang,'skillData')[3]
        trees={}; labels={}
        for t,ids in ranks.items():
            tree,about=names[2*t:2*t+2]
            if t in ice:
                title,desc=ice[t]
                about=tr(f'{title}，最高Lv{len(ids)}。\r\n'+desc[-1])
            elif t in (204,205,209,213,215,216,217):
                about=tr({204:'已装备的技能等级+2，不超过上限。',205:'护石提供的技能等级加倍。',209:'按等级发动三界守护。',
                          216:'攻击命中时有概率恢复体力并积累攻击力。\r\nLv2提高概率和回复量。'}[t]) if t in (204,205,209,216) else old[ids[0]*2+1]
            trees[t]=(tr(ice[t][0]) if t in ice else tree,about)
            for lv,e in enumerate(ids,1):
                if t in ice:
                    title,text=tr(ice[t][0]),tr(ice[t][1][lv-1])
                else:
                    title,text=old[2*e:2*e+2]
                    if len(ids)>1:
                        if not title.endswith('+'+str(lv)) and title!=tree:
                            text=title+'：'+text
                        title=tree
                    if t in (204,205): title,text=tree,about
                label=f'{title} Lv{lv}'
                labels[e]=(label,text)
                if lang=='chS':
                    audit.append((t,tree,'冰原数值·GU适配' if t in ice else 'GU／整合包原效果',len(ids),lv,label,text.replace('\r','').replace('\n',''),e,next(k for k in reversed(ids[:lv]) if k<384)))
        write_strings(files,lang,'skillTypeData',trees)
        write_strings(files,lang,'skillData',labels)
    return ranks,audit


def jewels(files,deco,ranks,by_slot=ICE,extra=N):
    require(len(deco)==OLD+3*extra,'Unexpected jewel layout')
    equipped={}
    for i,(slots,t,p,u,q) in enumerate(deco):
        ident=2638+i if i<OLD else FIRST+(i-OLD)%extra
        def value(tree,score):
            if not tree:
                require(not score,'Empty tree with points'); return 0
            require(score in (3,5,6,10,15,20), 'Unexpected score')
            v=slots if i<OLD and tree in by_slot else 1+(score>=15)+(score>=20)
            return min(v,len(ranks[tree]))
        p,q=value(t,p),value(u,q)
        deco[i]=(slots,t,p,u,q)
        for tree,points in ((t,p),(u,q)):
            if tree:
                group=equipped.setdefault(ident,{})
                require(tree not in group and 0<points<=len(ranks[tree]),'Duplicate or invalid level')
                group[tree]=points
    require(len(equipped)==(562+extra if extra else 404),'Unexpected jewel count')
    descriptions={}
    for lang in ('chS','chT'):
        path,key,head,strings=messages(files,lang,'itemData')
        n,=struct.unpack_from('<I',head,24)
        require(n==2*(FIRST+extra) and not any(strings[n:]),'Item GMD count')
        del strings[n:]
        trees=messages(files,lang,'skillTypeData')[3]
        for ident,values in equipped.items():
            parts=[f'{trees[2*t]} Lv+{v}' for t,v in values.items()]
            text='\n'.join('  '.join(parts[j:j+2]) for j in range(0,len(parts),2))
            prev=strings[2*ident+1]
            if '<COL ' in prev: text+='\n'+prev[prev.index('<COL '):]
            strings[2*ident+1]=text
        store_strings(files,path,key,head,strings)
        descriptions[lang]=strings
    for path,raw in files.items():
        if not (path.startswith(ITEM_DIR) and path.endswith('.json')):continue
        doc=json.loads(raw); changed=False
        for item in doc['items']:
            i=item['id']
            if 3255<=i<=3288 or i==16000:continue
            require(i in equipped,'Missing registered jewel')
            for lang,texts in descriptions.items():
                item['description'][lang]=texts[2*i+1]
            changed=True
        if changed:
            files[path]=json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode()
            require(len(files[path])<4*1024*1024,'SDK manifest limit')
    return descriptions['chS']


def notes(data):
    s=data.decode('utf-8-sig').splitlines()
    s[0]='C类技能树｜冰原数值＋GU与边境Z特色｜三页30技能・护石修复｜测试版 2026-12-20'
    i=next(i for i,x in enumerate(s) if x.startswith('• 工房中普通二名'))
    s[i:i+3]=[
        '• 244条技能树从Lv1起算，身体系统加倍仍是特殊规则。装备、护石每1点正值计1级，负值不抵消。各技能独立封顶，因此旧配装可能一件就满级。不会重写旧装备或护石的数据。护石自身面板仍显示原始点数，最终等级以技能页为准。按有效等级从高到低排序，同级按GU效果编号。',
        f'• {len(ICE)}条树按冰原档位做GU适配：攻击、防御、体力增强、五种属性耐性和五种属性攻击、拔刀术【技】、看破、弱点特效、超会心、跑者、体术、耐力急速回复、击晕术、夺取耐力、挑战者、无伤、怨恨、飞燕、回复速度、体力回复量上升、饥饿耐性、满足感。珠名保留GU叫法（例如达人珠），珠子说明和技能页统一使用适配后的名称（看破）。其余树使用原包实际正向档位，单档最高Lv1。详见技能对照表。',
        '• 普通珠：上述冰原适配技能按占孔给1／2／3级，其他树和边境Z每项按旧3～10、15、20点换为1、2、3级，各自封顶。名称【数字】仍是占孔，不是等级。单档的不同孔位珠效果相同。二名／真二名各18款，分别占1／2孔，一颗发动。多余旧编号不再生产，仍可识别。',
        '• GU没有飞翔爪软化，弱点特效按未软化肉质45以上+10／15／30%。体力含饭上限150；属性用GU武器数值（世界面板的十分之一），沿用GU倍率上限，不保证属性弹。击晕术只改近战气绝路径，弓弩保留GU处理。体力回复量上升适用于一般回复，个别武器自带的回复效果仍按GU结算。满足感保留GU可节省的道具范围。可直接升到技能上限，不另设极意套装门槛。不增加四级孔。',
        '• 复合技保留GU的触发条件和独立数值。同类效果被更高档复合技覆盖时，单独技能可能不显示，也不再加算，如攻击Lv3配黑炎王之魂仍为+20。扇射和普通攻击取较高攻击力，同值优先普通攻击。',
        '• 冰原等级与数值参考：Kiranico《怪物猎人：世界》技能数据库。GU适配规则和边境Z效果见本说明及技能对照表。',
        '• 先用不带攻击技能的配装，镶一颗攻击珠【1】应见攻击Lv1、基础攻击+3。叠到Lv4为+12、会心+5%；Lv7为+21、会心+5%。脱下后应恢复。再检查弱点命中、状态第2／3页和旧护石。']
    s=[x.replace('适应击+10','适应击Lv+1').replace('适应击+15','适应击Lv+2').replace('请查随附两份CSV','请查工房表及底包的未加入CSV') for x in s]
    s[-1]='验证边界：GU 1.4.0离线ARM／Forge模拟，不等同于实机。遇异常请退出且不要保存，保留同次运行的崩溃日志、普通日志、模组列表，注明出错场景和装备。'
    return ('\r\n'.join(s)+'\r\n').encode('utf-8-sig')


def build(a):
    require(hashlib.sha256(a.base.read_bytes()).hexdigest()==BASE,'Wrong Z30 charm build')
    shop=a.base.with_name('三页30技能-工房与珠子-20261220.csv')
    require(hashlib.sha256(shop.read_bytes()).hexdigest()==SHOP,'Wrong shop CSV')
    with zipfile.ZipFile(a.base) as z: files={k:z.read(k) for k in z.namelist()}
    text=game_text((a.game/'exefs/main').read_bytes())
    patch=assemble(ROOT/'ice_arm.s',a.prefix,a.output.parent)
    files[PATCH]=overlay(text,files[PATCH],patch)
    tables=[(SKILL,0x42080000,247,'<IB7H'),(EFFECT,0x42080000,384,'<I14B'),(DECO,0x41aa6666,OLD+3*N,'<BBbBb')]
    sk,fx,deco=[list(table_rows(files[path],magic,n,fmt)) for path,magic,n,fmt in tables]
    ranks,audit=levels(files,sk,fx)
    labels=jewels(files,deco,ranks)
    for (path,magic,_,fmt),data in zip(tables,(sk,fx,deco)):
        files[path]=pack(magic,fmt,data); update_member(files,RESIDENT,TABLES[path],files[path])
    files['README.txt']=notes(files['README.txt'])
    with shop.open(encoding='utf-8-sig',newline='') as f: header,*entries=csv.reader(f)
    require(len(entries)==7117,'Recipe count')
    for row in entries:
        i=int(row[1]);require(labels[2*i]==row[2] and int(row[3])==deco[i-2638][0],'Changed item ID')
        row[4]=labels[2*i+1].split('<COL')[0].strip().replace('\n','  ')
    prefix=a.output.stem+'-'
    csv_out(a.output.with_name(prefix+'技能对照.csv'),['树ID','GU技能树原名','结算方式','上限','等级','显示名','效果','显示ID','GU效果ID'],audit)
    csv_out(a.output.with_name(prefix+'工房与珠子.csv'),header,entries)
    with a.output.with_name(prefix+'安装说明.txt').open('xb') as f: f.write(files['README.txt'])
    write_package(a.output,files)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--game',type=Path,default='local/game')
    p.add_argument('--prefix',default='arm-none-eabi-')
    build(p.parse_args())
