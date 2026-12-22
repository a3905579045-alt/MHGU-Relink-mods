"""Add independent Iceborne trees to the verified, Z-free direct-save distribution."""
import argparse, csv, hashlib, json, tempfile, zipfile
from ice_extra import EXTRA, CUSTOM, SUBSTITUTE, MORE_COMPONENTS
from pathlib import Path
from build_ice import ICE, anchors
from build_mod import score_decorations
from build_compat import ITEM_PATH, source, COMPOUND as COMPOUND_SHA
from build_gu_levels import BASE as LEGACY_SHA
from build_z30 import (ROOT, PATCH, RESIDENT, SKILL, EFFECT, DECO, TABLES, ITEM_DIR, SMITHY,
                       DECO_CREATE, COMPOUND, RECIPE_FORMAT, FIRST, OLD, pack, table_rows, messages,
                       materials, archive_members, unpack, update_member, store_strings, csv_out,
                       assemble, overlay, game_text, require, write_package, traditional)

BASE = '15265dcfe5eff1209d527a9b5577c976d18e15361c4cfda31cfac953e2792103'
START = 10044  # Keep even the last old Z item (10043) inert.
RETURNS = ITEM_DIR+'legacy_returns.json'
SKILLS = ICE | {57:('毒瓶追加',['使用弓时可以装备毒瓶。']),58:('麻痹瓶追加',['使用弓时可以装备麻痹瓶。'])}
# Keep the distributed first 32 indices. Negative catalog keys cannot alias GU tree keys.
TREES = {t:224+i for i,t in enumerate([*sorted(SKILLS), *(-i for i in sorted(EXTRA))])}
GROUP = {k:k if k>0 else EXTRA[-k][1] for k in TREES}
ITEMS = {t:START+i for i,t in enumerate(TREES)}
# Only named component skills, not unrelated conditional stat buffs.
COMPOUNDS = MORE_COMPONENTS | {
    18:(152,161,170,178,179,187,222),19:(193,),21:(138,202),22:(141,),23:(139,),24:(140,),25:(142,),
    70:(150,158,168,176,194),71:(194,),75:(159,177),78:(160,162,178,180),79:(153,164,171,191),
    80:(145,163,195),87:(143,184),88:(180,184),94:(151,158,169,176),95:(196,),100:(144,162),
    117:(185,),121:(138,149,167),
}
# Slot and rarity facts: MHWorldData/source_data/decorations, not game resources.
with (ROOT/'ice_jewels.csv').open(encoding='utf-8-sig') as fp:
    catalog = list(csv.DictReader(fp))
def key(r):return int(r['gu_tree']) if r['gu_tree'] else -int(r['id'])
JEWELS = {key(r):r for r in catalog}
require(len(catalog)==len(TREES)==105 and TREES.keys()==JEWELS.keys(), 'Iceborne catalog changed')


def arm_patch(a, previous, battle):
    text=game_text((a.game/'exefs/main').read_bytes())
    with tempfile.TemporaryDirectory(dir=a.output.parent) as tmp:
        src=Path(tmp)/'dual.s'
        def mapping(name,values):
            values=bytes(values)
            return f'.macro {name}\n.byte '+','.join(map(str,values+bytes(-len(values)%4)))+'\n.endm\n'
        pairs=[v for gu,group in COMPOUNDS.items() for t in group for v in (gu,t)]
        high=sorted({v for v in battle if v>=249})
        require(len(high)<=7 and max(battle[:129])<249,'Unexpected native map')
        codes=[v if v<249 else 249+high.index(v) for v in battle[129:]]
        macros=(mapping('tree_map',GROUP.values())+mapping('effect_map',battle[:129])+
                mapping('extended_map',codes)+mapping('high_map',(b for v in high for b in (v%256,v//256)))+
                mapping('compound_map',pairs+[0,0]))
        if a.world_points:macros+='.equ WORLD_POINTS, 1\n'
        parts=['ice_arm.s','dual_arm.s']
        if a.world_points:parts.append('returns_arm.s')
        src.write_text(macros+'\n'.join((ROOT/p).read_text('ascii') for p in parts),encoding='ascii')
        patch=assemble(src,a.prefix,tmp,DUAL=1,FIRST_ICE=START,N_ICE=len(ITEMS),LAST_TREE=max(TREES.values()),
                       EXTRA_ROWS=len(codes),**{f'TREE{i}':TREES[-i] for i in (*CUSTOM,85,91,95)})
    del patch[0x1776d4]  # Airborne dispatches on the actor, not GU's shared constant.
    return overlay(text,previous,patch)


def gu_variants(sk,deco,world_points):
    if world_points:
        single={t for t,row in enumerate(sk) if row[5] and not row[6]}
        double={t for t,row in enumerate(sk) if row[6] and not row[7]}
        # Keep old single-tier compound IDs usable, but offer only one 2-slot recipe.
        two={t:i for i,(s,t,*_) in enumerate(deco,2638) if t>=180 and s==2}
        legacy={i:two[t] for i,(s,t,*_) in enumerate(deco,2638) if t>=180 and t in single and s==3}
        require(len(two)==42 and len(legacy)==37,'Unexpected compound sizes')
        for i,kept in legacy.items():deco[i-2638]=deco[kept-2638]
        deco[:]=[(s,t,5*s if t>=180 and (s==1 or t in double) else p,u,q)
                 for s,t,p,u,q in score_decorations(deco,single,double)]
        require(len(single)==164 and len(double)==49 and sum(bool(r[1]) for r in deco)==404,'Unexpected world trees')
        return legacy
    # GU only: prefer 2 to an identical 3, otherwise keep the highest original cost.
    variants={}
    for i,(cost,t,rank,*_) in enumerate(deco,2638):
        if t:variants.setdefault((t,rank),{})[cost]=i
    best={k:v[2] if 2 in v else v[max(v)] for k,v in variants.items()}
    retired={i:best[k] for k,v in variants.items() for i in v.values() if i!=best[k]}
    require(len(best)==268 and len(retired)==136 and len(set(retired.values()))==99,'Unexpected jewel variants')
    for i in retired:deco[i-2638]=(0,0,0,0,0)
    return retired


def skills(sk,fx,deco,world_points=False):
    retired=gu_variants(sk,deco,world_points)
    require(not any(u or q for _,_,_,u,q in deco),'Secondary field needed for 16-bit IDs')
    deco.extend([(0,0,0,0,0)]*(START-FIRST))
    battle=[];refs={}
    for k,tree in TREES.items():
        gu=GROUP[k];seq=[e for e in sk[gu][5:] if e]
        if k>0:
            cap=len(SKILLS[k][1]); native=anchors(gu,cap,seq)
            refs[k]=[native[max(j for j in native if j<=lv)] for lv in range(1,cap+1)]
        else:
            chosen=EXTRA[-k][2]
            refs[k]=[0]*len(CUSTOM[-k]) if chosen is None else list(chosen or seq)
        require(len(sk)==tree and 1<=len(refs[k])<=7 and not sk[gu][1], 'Invalid ice mapping')
        ids=[]
        for ref in refs[k]:
            # Rank-aware policies use their full display ID outside the GU bitset.
            battle.append(ref);ids.append(len(fx))
            flags=fx[ref or 1][1:]
            if k==-63:flags=fx[85][1:]
            fx.append((len(fx),*flags))
        ids.extend([0]*(7-len(ids)))
        sk.append((tree,0,*ids[4:],*ids[:4]))
        # cDecoBase is still five bytes. The two consecutive runtime type bytes
        # form one LE halfword. No change to armor, charms or save storage.
        points=(10 if len(refs[k])==1 else 5) if world_points else 1
        deco.append((int(JEWELS[k]['slot']),tree&255,points,tree>>8,0))
    return retired,battle,refs


def category(k):
    if k>0 or -k in CUSTOM:return '独立数值' if k not in (57,58) else 'GU对应'
    return 'GU替代' if -k in SUBSTITUTE else 'GU对应'


def localize(files,original,sk,deco,retired,refs,world_points=False):
    by_lang={}
    for lang in ('chT','chS'):
        def tr(s):return traditional(s).replace('防御','防禦') if lang=='chT' else s
        data=[messages(files,lang,key) for key in ('skillTypeData','skillData','itemData')]
        trees,texts,names=[r[-1] for r in data]
        def point_text(i,t):return f'{trees[2*t]} +{deco[i-2638][2]}'
        for strings,count in zip((trees,texts,names),(224,356,FIRST)):
            require(len(strings)==2*count+1 and not strings.pop(),'GMD size')
        names.extend(['dummy']*(2*(START-FIRST)))
        # Recover exact GU/pack names, including UP【小】 and integral +1/+2 suffixes.
        native=messages(original,lang,'skillData')[3]
        require(len(native)==len(texts)+1,'Compound effect names')
        texts[:]=native[:-1]
        trees[2*209+1]=tr('提供三界守护。')
        trees[2*216+1]=tr('攻击命中时有概率恢复体力并积累攻击力。')
        if world_points:
            trees[2*204+1]=tr('已装备的技能点数合计增加2点。')
            trees[2*205+1]=tr('护石提供的技能点数加倍。')
        for i,(size,t,lv,_,_) in enumerate(deco[:OLD],2638):
            if not t:continue
            prev=names[2*i+1]
            if world_points:
                names[2*i+1]=point_text(i,t)
            else:
                if not sk[t][6]:names[2*i]=names[2*i].replace('Ⅱ【','【').replace('Ⅲ【','【')
                names[2*i+1]=texts[2*sk[t][4+lv]]
            if '<COL ' in prev:names[2*i+1]+='\n'+prev[prev.index('<COL '):]
        for i,kept in retired.items():
            if world_points:
                names[2*i]=tr('旧·')+names[2*kept]
                continue
            names[2*i]=tr('已停用·')+names[2*i]
            names[2*i+1]=tr('旧款已停用。请改用')+names[2*kept]+'。'
        for k,t in TREES.items():
            if k>0:title,steps=SKILLS[k]
            else:
                title=EXTRA[-k][0]
                if -k in CUSTOM:steps=CUSTOM[-k]
                else:
                    prefix='GU替代：' if -k in SUBSTITUTE else 'GU适配：'
                    steps=[prefix+texts[2*e]+'。\r\n'+texts[2*e+1] for e in refs[k]]
                    if k==-85:steps=['增加铳枪的装填数或盾斧装填时获得的能量。']
                    if k==-91:steps=['GU替代：增加轻弩、重弩的装填数。没有隐藏属性解放。']
                    if k==-95:steps=['使用弓时提升蓄力阶段。']
                    if k==-96:steps=['近战攻击不弹刀。远程扩大部分弹、箭的最佳距离。']
            title=tr('冰原·'+title)
            if world_points:about='同类GU技能发动时优先。'
            else:about='同类GU技能优先。\r\n'+('叠加上限：' if len(steps)>1 else '')+steps[-1]
            trees.extend([title,tr(about)])
            for desc in steps:texts.extend([title,tr(desc)])
            r=JEWELS[k]
            names.extend([tr(f"冰原·{r['name']}【{r['slot']}】"),point_text(ITEMS[k],t) if world_points else title])
        for path,key,head,strings in data:store_strings(files,path,key,head,strings)
        by_lang[lang]=names
        if lang=='chS':report_strings=trees,texts,names
    for path,raw in files.items():
        if not path.startswith(ITEM_DIR) or not path.endswith('.json'):continue
        doc=json.loads(raw)
        if path==COMPOUND:
            for gu,i in ITEMS.items():
                doc['items'].append(dict(doc['items'][0],id=i,sort_id=i+1,rarity=int(JEWELS[gu]['rarity']),
                    name={lang:v[2*i] for lang,v in by_lang.items()},icon_color=12))
        for item in doc['items']:
            i=item['id']
            if i==16000 or 3255<=i<=3288:continue
            item['name']={lang:v[2*i] for lang,v in by_lang.items()}
            item['description']={lang:v[2*i+1] for lang,v in by_lang.items()}
        files[path]=json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode()
    return report_strings


def restore_returns(files,deco,path):
    # A saved socket stores only its item ID. Restore identity and cost, never the old skill bytes.
    require(hashlib.sha256(path.read_bytes()).hexdigest()==LEGACY_SHA,'Expected direct-save legacy catalog')
    with zipfile.ZipFile(path) as z:
        old=list(table_rows(z.read(DECO),0x41aa6666,20832,'<BBbBb'))
        items=z.read(ITEM_PATH)
        sdk={r['id']:r for k in z.namelist() if k.startswith(ITEM_DIR) for r in json.loads(z.read(k))['items']}
        texts={k:z.read(k) for k in z.namelist() if k.endswith(('resident_chS.arc','resident_chT.arc'))}
    ids=[i for i in range(2638,START) if old[i-2638][0] and not any(deco[i-2638])]
    require(set(ids)==(set(range(2977,3171))-set(range(2991,3171,5)))|set(range(FIRST,START)), 'Unknown retired ID')
    require(items[:8+2977*44]==files[ITEM_PATH][:8+2977*44] and len(items)==len(files[ITEM_PATH]),'Unexpected retail item changes')
    files[ITEM_PATH]=items
    update_member(files,RESIDENT,TABLES[ITEM_PATH],items)
    returns=[]
    for i in ids:
        size=old[i-2638][0]
        require(1<=size<=3,'Invalid legacy jewel cost')
        deco[i-2638]=(size,0,0,0,0)
        if i>=2991:returns.append(sdk[i])
    for lang in ('chS','chT'):
        key,member,head,names=messages(files,lang,'itemData')
        previous=messages(texts,lang,'itemData')[3]
        desc='旧珠，仅可卸下回收。无技能效果。' if lang=='chS' else '舊珠，僅可卸下回收。無技能效果。'
        for i in ids:
            name=previous[2*i]
            if i>=FIRST:name=('旧·' if lang=='chS' else '舊·')+name
            names[2*i:2*i+2]=[name,desc]
            if i>=2991:
                sdk[i]['name'][lang]=name
                sdk[i]['description'][lang]=desc
        store_strings(files,key,member,head,names[:-1])
    files[RETURNS]=json.dumps({'items':returns},ensure_ascii=False,separators=(',',':')).encode()
    return set(ids)


def priority_name(trees,k):
    if k==-96:return trees[74]+'／'+trees[132]
    return trees[2*GROUP[k]] if GROUP[k] else ''


def skill_sheet(path,sk,trees,texts):
    audit=[];reverse={t:g for g,t in TREES.items()}
    for t,row in enumerate(sk):
        for e in row[5:]+row[2:5]:
            if not e:continue
            kind='冰原' if t>=224 else '自创／太刀' if t==206 else 'GU／原复合包'
            audit.append((t,trees[2*t],kind,texts[2*e],texts[2*e+1].replace('\r\n',''),e,priority_name(trees,reverse[t]) if t in reverse else ''))
    csv_out(path,['树ID','技能树','系列','显示名','效果','显示ID','同类优先的GU树'],audit)


def build(a):
    require(hashlib.sha256(a.base.read_bytes()).hexdigest()==BASE,'Expected GU-only 404-jewel ZIP')
    out=a.output; out.parent.mkdir(parents=True,exist_ok=True)
    skill_csv,shop_csv,list_csv,notes=[out.with_name(out.stem+'-'+s) for s in ('技能对照.csv','工房与珠子.csv','冰原收录.csv','安装说明.txt')]
    require(not any(p.exists() for p in (out,skill_csv,shop_csv,list_csv,notes)),'Choose an unused output stem')
    with zipfile.ZipFile(a.base) as z:files={k:z.read(k) for k in z.namelist()}
    tables=[(SKILL,0x42080000,224,'<IB7H'),(EFFECT,0x42080000,356,'<I14B'),(DECO,0x41aa6666,OLD,'<BBbBb')]
    sk,fx,deco=[list(table_rows(files[k],magic,count,fmt)) for k,magic,count,fmt in tables]
    before={i:r for i,r in enumerate(deco,2638)}
    retired,battle,refs=skills(sk,fx,deco,a.world_points)
    files[PATCH]=arm_patch(a,files[PATCH],battle)
    original=source(a.inputs/'复合珠子.zip',COMPOUND_SHA)
    trees,texts,names=localize(files,original,sk,deco,retired,refs,a.world_points)
    returns=restore_returns(files,deco,a.legacy) if a.world_points else set()
    for (k,magic,_,fmt),rows in zip(tables,(sk,fx,deco)):
        files[k]=pack(magic,fmt,rows);update_member(files,RESIDENT,TABLES[k],files[k])
    mats=materials(a.inputs)
    require(not (set(ITEMS.values())|returns).intersection(mats),'Monster material ID collision')
    raw=unpack(archive_members(files[SMITHY]),DECO_CREATE)
    old=list(table_rows(raw,0x3f800000,404,RECIPE_FORMAT))
    recipes=[]
    for r in old:
        if r[0] in retired:continue
        # Drop a lower edition of the output itself, never require the output to make itself.
        ingredients=[]
        for ident,qty in zip(r[2::2],r[3::2]):
            if ident in retired:
                ident=retired[ident]
                if ident==r[0]:continue
                qty=(qty+before[ident][0]-1)//before[ident][0]
            ingredients.extend((ident,qty))
        recipes.append((*r[:2],*ingredients,*([0]*(8-len(ingredients)))))
    kept=[r for r in old if r[0] not in retired]
    if a.world_points:require(recipes==kept,'World recipes changed')
    else:require(len(recipes)==268 and sum(a!=b for a,b in zip(recipes,kept,strict=True))==41,'Recipe remap')
    # Use the original GU material sets, without requiring a retired jewel as an ingredient.
    pool=[r for r in old if r[0]<2991 and max(r[2::2])<2638]
    for k,i in ITEMS.items():
        size=deco[i-2638][0];gu=GROUP[k] or {-63:18,-86:70}[k]
        template=min(pool,key=lambda r:(before[r[0]][1]!=gu,abs(before[r[0]][0]-size),r[0]))
        recipes.append((i,*template[1:]))
    craftable=set()
    for r in recipes:
        require(r[2] and all(not 2638<=i<FIRST or i in craftable for i in r[2::2]),f'Invalid prerequisite for {r[0]}')
        craftable.add(r[0])
    require(len(craftable)==len(recipes)==(472 if a.world_points else 373),'Duplicate recipe')
    update_member(files,SMITHY,DECO_CREATE,pack(0x3f800000,RECIPE_FORMAT,recipes))
    shop=[]
    for j,r in enumerate(recipes):
        i=r[0];s,t,lv,*_=deco[i-2638]
        cat='冰原' if i>=START else 'GU' if i<2991 else '二名' if i<3081 else '真二名' if i<3171 else '复合包'
        costs='、'.join(f'{mats.get(k) or names[2*k]}×{q}({k})' for k,q in zip(r[2::2],r[3::2]) if k)
        shop.append((1+j//8,i,names[2*i],s,names[2*i+1].split('<COL')[0].strip(),costs,cat))
    coverage=[]
    for r in catalog:
        k=key(r);t=TREES[k]
        extra=(deco[ITEMS[k]-2638][2],) if a.world_points else ()
        coverage.append((r['name'],r['slot'],category(k),ITEMS[k],trees[2*t],t,priority_name(trees,k),
                         texts[2*(sk[t][5:]+sk[t][2:5])[len(refs[k])-1]+1].replace('\r\n',''),*extra))
    guide='世界冰原说明.txt' if a.world_points else '双树说明.txt'
    files['README.txt']=(ROOT/guide).read_text(encoding='utf-8-sig').replace('\n','\r\n').encode('utf-8-sig')
    skill_sheet(skill_csv,sk,trees,texts)
    csv_out(shop_csv,['工房页','物品ID','名称','孔','实际技能','素材','分类'],shop)
    csv_out(list_csv,['冰原珠','孔','本版状态','物品ID','独立树','树ID','优先GU','最终效果']+(['每颗点数'] if a.world_points else []),coverage)
    with notes.open('xb') as f:f.write(files['README.txt'])
    write_package(out,files)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--world-points',action='store_true',help='Use points for GU and Iceborne with compact compound jewels')
    p.add_argument('--legacy',type=Path,default=ROOT.parent/'dist'/'MHGU1.4.0-世界珠子＋复合珠子＋边境Z扩展版-道具箱扩展装饰槽-原档直读-20261220-Relink.zip')
    p.add_argument('--game',type=Path,default='local/game');p.add_argument('--inputs',type=Path,default='local/inputs')
    p.add_argument('--prefix',default='arm-none-eabi-')
    build(p.parse_args())
