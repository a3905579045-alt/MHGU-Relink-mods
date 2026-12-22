"""Build the native Item Box boards on Z30 without changing GU or SDK save paths."""
import argparse, csv, hashlib, json, struct, subprocess, zipfile
from pathlib import Path
from build_z30 import (ROOT, DECO, PATCH, ITEM_DIR, FIRST, OLD, PLUGINS, overlay, game_text,
                       require, assemble, ips_records, write_package, table_rows, csv_out, traditional,
                       messages, store_strings)

BASE = 'bc132103025eecbb0af9bc684af4b1aee25df3940103c183a2e75a7eb6c365f9'
SHOP = '8e56266a5489bfb9f4bda76201f1e9dfd070c5d3a1f7eba82bf0afbcbc040660'
FZ = 'cdbb4e3d7028ee658060c1e2ac7d7a554e225d015e02a1e7822a163aa41e5597'
CUFF = range(6098,9416)
CAT = range(9588,10044)
SLOTS = ROOT/'slots'
PLUGIN = 'mhgu_slots.nro'
# Positive Frontier cat effects only. These are Palico IDs, NOT hunter trees.
# On GU, horns, traps and ailments require a corresponding move or weapon.
FZ_CAT = (0,26,31,3,5,8,72,73,75,74,76,30,25,32,27,28,46,46,46,43,42,56,
          13,13,13,11,89,7,10,87,17,69,83,84,53,85,29,1,81,78,39,92,40,45,
          88,14,22,44,41,20,6,2,12,9,92,46)
PASSIVES = {10:'锋利度+1',11:'爆弹强化',14:'KO术',17:'格挡性能大',20:'支援强化',22:'抢夺强化',
            25:'毒耐性',26:'风压无效',27:'麻痹无效',28:'昏厥无效',29:'混乱无效',30:'耐震',31:'防音',
            32:'睡眠无效',39:'愤怒强化',40:'反击支援',41:'怪物探查',42:'擅长回力标',43:'陷阱强化',
            44:'采集专家（停止攻击）',45:'处罚偷懒',46:'善使笛子',78:'回复速度',81:'善于闪避',
            87:'弱点特效',88:'擅长钻地',89:'毅力',92:'猫加护'}
STATS = {1:'体力',2:'体力',3:'攻击',4:'攻击',5:'防御',6:'防御',7:'全耐性',8:'会心',9:'会心',
         12:'属性值',13:'异常值',53:'雷属性',56:'远攻',69:'火属性',72:'火耐',73:'水耐',74:'雷耐',
         75:'冰耐',76:'龙耐',83:'水属性',84:'冰属性',85:'龙属性'}


def cat_effects(raw, number):
    skills,items=struct.unpack_from('<II',raw,0xf8)
    idx,=struct.unpack_from('<H',raw,items+36*number+22)
    effects={}
    for src,points in struct.iter_unpack('<Bb',raw[skills+idx*20+8:skills+idx*20+16]):
        if points<=0: continue
        require(1<=src<len(FZ_CAT),'unknown cat effect')
        key=FZ_CAT[src]
        if key in (1,3,5,8) and points>=10: key+=1
        score={1:20,2:40,3:10,4:20,5:20,6:40,8:10,9:20,56:10}.get(key,0)
        if key==7 or 72<=key<=76: score=20 if points>=20 else 10
        if key in (12,13,53,69,83,84,85): score=10 if points>=20 else 5
        require((score>0 and key in STATS) or key in PASSIVES,'cat skill missing label')
        effects[key]=max(score,effects.get(key,0))
    return effects


def cat_label(effects):
    return [PASSIVES[k] if not v else f'{STATS[k]}+{v}'+('%' if k in (8,9) else '') for k,v in effects.items()]


def catalog(files,rows,raw):
    deco=list(table_rows(files[DECO],0x41aa6666,OLD+3*6713,'<BBbBb'))
    shop={int(row[1]):row for row in rows}
    entries,labels=bytearray(),bytearray()
    edits={}
    for i in (*CUFF,*CAT):
        row=shop[i]; cost=deco[i-2638][0]
        require(cost in (1,2,3) and cost==int(row[3]) and row[2].endswith(f'【{cost}】'),'slot cost mismatch')
        if i in CAT:
            require(row[6]=='猫珠','wrong category')
            pairs=cat_effects(raw,int(row[7]))
            parts=cat_label(pairs)
            row[4]='  '.join(parts)
            row[9]='GU随从效果适配，非原版边境机制'
            edits[i]='\n'.join('  '.join(parts[j:j+2]) for j in range(0,len(parts),2))
            row.append('随从猫专用')
        else:
            require(row[6]=='钮扣','wrong category')
            pairs={t:v for j in range(3) for d in [deco[i-2638+6713*j]] for t,v in zip(d[1::2],d[2::2]) if t}
            require(all(t<=246 and t not in (203,206) and 0<v<=20 for t,v in pairs.items()),'bad cuff')
            row.append('猎人纽扣板')
        require(1<=len(pairs)<=2*cost,'invalid effect count')
        payload=bytes(x for pair in pairs.items() for x in pair).ljust(12,b'\0')
        entries+=struct.pack('<BB12sI',cost,len(pairs),payload,len(labels))
        labels+=f'{row[2]}  #{i}\0{row[4]}\0'.encode()
    for i,row in shop.items():
        if i not in CAT and i not in CUFF: row.append('普通猎人孔')
    texts={}
    for lang in ('chS','chT'):
        path,key,head,strings=messages(files,lang,'itemData')
        n,=struct.unpack_from('<I',head,24)
        require(n==2*CAT.stop and not any(strings[n:]),'unexpected GMD length')
        del strings[n:]
        for i in (*CUFF,*CAT):
            if i in CAT:
                s='【随从猫专用】'+edits[i]
                if lang=='chT':s=traditional(s)
            else:
                s=('【猎人纽扣板】' if lang=='chS' else '【獵人紐扣板】')+strings[i*2+1]
            strings[i*2+1]=s
        store_strings(files,path,key,head,strings)
        texts[lang]=strings
    seen=set()
    for name,data in files.items():
        if not name.startswith(ITEM_DIR) or not name.endswith('.json'): continue
        doc=json.loads(data);changed=False
        for item in doc['items']:
            i=item['id']
            if i not in CAT and i not in CUFF:continue
            require(i not in seen and item['name']['chS']==shop[i][2],'duplicate/missing SDK item')
            for lang,strings in texts.items():item['description'][lang]=strings[i*2+1]
            changed=True;seen.add(i)
        if changed:
            files[name]=json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode()
            require(len(files[name])<4*1024*1024,'oversized manifest')
    require(len(seen)==3774 and len(entries)==18*3774,'dedicated item count')
    return bytes(entries+labels)


def notes(data):
    lines=data.decode('utf-8-sig').splitlines()
    lines[0]='世界珠子＋复合珠子＋边境Z扩展版｜原档直读・道具箱扩展装饰槽 T3 按孔显示空位｜三页30技能・护石修复｜2026-12-20 测试版'
    lines=[s.replace('14 个插件，包含','15 个插件，包含 mhgu_slots.nro、').replace('请查随附两份CSV','请查工房表及三页版未加入表').replace('405颗有未带入项。','') for s in lines]
    i=next(i for i,s in enumerate(lines) if s.startswith('• 边境物品 ID'))
    lines[i]='• 2767颗边境猎人珠和172颗技能石仍装在原来的猎人孔。3318颗纽扣和456颗猫珠改为独立装配，不再从普通孔提供效果。'
    lines[3:3]=['', *(ROOT/'独立槽说明.txt').read_text(encoding='utf-8').splitlines()]
    return ('\r\n'.join(lines)+'\r\n').encode('utf-8-sig')


def load(base,fz):
    require(hashlib.sha256(base.read_bytes()).hexdigest()==BASE,'wrong base package')
    shop=base.with_name('三页30技能-工房与珠子-20261220.csv')
    require(hashlib.sha256(shop.read_bytes()).hexdigest()==SHOP,'wrong shop manifest')
    raw=fz.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==FZ,'wrong Frontier reference')
    with zipfile.ZipFile(base) as z: files={k:z.read(k)for k in z.namelist()}
    with shop.open(encoding='utf-8-sig',newline='') as f: header,*rows=csv.reader(f)
    require(len(rows)==7117 and len(header)==10,'workshop rows')
    pack=catalog(files,rows,raw)
    return files,header+['装配位置'],rows,pack


def build(a):
    files,header,rows,blob=load(a.base,a.fz)
    text=game_text((a.game/'exefs/main').read_bytes())
    require(struct.unpack_from('<II',text,0x714254)==(0xeb000f8a,0xe3500000),'unexpected item box dispatcher')
    out=a.output;out.parent.mkdir(exist_ok=True,parents=True)
    require(not out.exists() and not any(out.with_name(out.stem+s).exists() for s in ('-工房与珠子.csv','-安装说明.txt')), 'choose an unused output name')
    files[PATCH]=overlay(text,files[PATCH],assemble(ROOT/'slots_arm.s',a.prefix,out.parent))
    for offset,block in ips_records(files[PATCH],len(text)):
        require(offset+len(block)<=0x8778cc or offset>=0x879310, 'unexpected GU save patch')
    require(b':/mhgu-sdk-' in files[PLUGINS+'mhgu-sdk.nro'], 'wrong SDK save path')
    (SLOTS/'catalog.bin').write_bytes(blob)
    subprocess.run(['cargo','forge','build','--release'],cwd=SLOTS,check=True)
    plugin=(SLOTS/PLUGIN).read_bytes()
    require(plugin[16:20]==b'NRO0' and blob in plugin and b'native Item Box menu ready (Kaiwa T3)' in plugin and
            '扩展装饰槽'.encode() in plugin and b'no save redirection' in plugin and
            b':/mhgu-slots-' in plugin and not any(s in plugin for s in
            (b'forge_onImGuiRender',b'igButton',b'Z30 save active',b'Z30 save blocked','技能系统 A装饰'.encode())), 'stale plugin')
    files[PLUGINS+PLUGIN]=plugin
    files['README.txt']=notes(files['README.txt'])
    csv_out(out.with_name(out.stem+'-工房与珠子.csv'),header,rows)
    with out.with_name(out.stem+'-安装说明.txt').open('xb') as f:f.write(files['README.txt'])
    write_package(out,files)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--game',type=Path,default='local/game')
    p.add_argument('--prefix',default='arm-none-eabi-')
    p.add_argument('--fz',type=Path,default='local/mhfdat-current-v059.bin.decoded')
    build(p.parse_args())
