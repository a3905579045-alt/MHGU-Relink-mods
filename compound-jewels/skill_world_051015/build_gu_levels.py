"""Rebuild the latest direct-save distribution with the original compound effects, not Z or custom slots."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import zipfile

from build_compat import ITEM_PATH, build_compat
from build_ice import levels, jewels
from build_z30 import (ROOT, PATCH, RESIDENT, SKILL, EFFECT, DECO, TABLES, ITEM_DIR, PLUGINS,
                       SMITHY, DECO_CREATE, COMPOUND, RECIPE_FORMAT, FIRST, OLD, pack, table_rows, messages,
                       materials, archive_members, unpack, update_member, store_strings, csv_out,
                       assemble, overlay, game_text, require, write_package)

BASE = '0b2d84600522675007a4ba274db2c4c2e7726e266052358a6f3e71d3782f9770'
REMOVED = {PLUGINS+'mhgu_z30.nro', PLUGINS+'mhgu_slots.nro', ITEM_DIR+'frontier_z.json', ITEM_DIR+'z30.json'}


def level_patch(a, compound):
    # Rebuild from the compound IPS, not an overlay on a live slot, Z or Iceborne hook.
    text = game_text((a.game/'exefs/main').read_bytes())
    p = assemble(ROOT/'z30_arm.s', a.prefix, a.output.parent, COUNT=0, LAST_TREE=223)
    # Shared page/charm fixes only. Leave GU's original three socket reads and the
    # compound smithy in place; neither needs the Z shadow rows or large-workshop ABI.
    expansion = {
        0xde524, 0xde5ac, 0xe0410, 0xde5c0, 0x2f4b28, 0x2dfa08, 0xe0984,  # event hooks and bonus flags
        0xe066c, 0xe0698, 0xe03f0, 0x630b1c,  # Unyielding vs Guts
        0xddfe0, 0xddff0, 0xddffc, 0xde00c,  # extra skill pairs
        0x1781f8, 0x178690, 0x1786a8,  # Adaptive Strike
    }
    require(len(p)==106 and expansion <= p.keys(), 'Unexpected page/charm ARM layout')
    shared = {k:v for k,v in p.items() if k not in expansion and not 0x6f2ea0 <= k <= 0x6fdd84}
    patch = assemble(ROOT/'gu_levels.s', a.prefix, a.output.parent)
    require(not shared.keys() & patch.keys() and len(shared)==79, 'Unexpected level patch overlap')
    return overlay(text, compound, shared | patch)


def build(a):
    require(hashlib.sha256(a.base.read_bytes()).hexdigest()==BASE, 'Expected the direct-save item-box build')
    out = a.output
    out.parent.mkdir(parents=True,exist_ok=True)
    skill_csv, shop_csv, notes = (out.with_name(out.stem+'-'+s) for s in ('技能对照.csv','工房与珠子.csv','安装说明.txt'))
    require(not any(p.exists() for p in (out,skill_csv,shop_csv,notes)), 'Choose an unused output stem')
    clean = build_compat(a.game,a.inputs)
    with zipfile.ZipFile(a.base) as z:
        require(set(z.namelist())==clean.keys() | REMOVED and len(z.namelist())==len(clean)+4, 'Changed package layout')
        files = {k:z.read(k) for k in clean}
    require(all(files[k]==v for k,v in clean.items() if k.startswith(PLUGINS)), 'Unexpected compound plugin')
    files[PATCH] = level_patch(a,clean[PATCH])

    # Leave holes rather than renumbering the remaining decorations in existing saves.
    retired = set(range(2977,3171)) - set(range(2991,3171,5))
    manifest = json.loads(files[COMPOUND])
    manifest['items'] = [r for r in manifest['items'] if r['id'] not in retired]
    files[COMPOUND] = json.dumps(manifest,ensure_ascii=False).encode()
    retail = (a.game/ITEM_PATH).read_bytes()  # 2977..2990 were GU dummy items.
    require(retail[:8+2977*44]==files[ITEM_PATH][:8+2977*44], 'Unexpected base item changes')
    for lang in ('chS','chT'):
        for tag,keep,source in [('itemData',FIRST,10044),('skillTypeData',224,247),('skillData',356,384)]:
            path,key,head,strings = messages(files,lang,tag)
            require(len(strings)==source*2+1 and not strings[-1], 'Bad GMD table: '+tag)
            if tag=='itemData':
                for i in retired:
                    strings[2*i:2*i+2] = ['dummy','dummy']
            store_strings(files,path,key,head,strings[:2*keep])
    sk = list(table_rows(files[SKILL],0x42080000,247,'<IB7H'))[:224]
    fx = list(table_rows(files[EFFECT],0x42080000,384,'<I14B'))[:356]
    require(pack(0x42080000,'<IB7H',sk)==clean[SKILL] and pack(0x42080000,'<I14B',fx)==clean[EFFECT], 'Changed native skill')
    deco = list(table_rows(files[DECO],0x41aa6666,20832,'<BBbBb'))[:OLD]
    for ident in retired:
        require(144<=deco[ident-2638][1]<=179, 'Not a deviant duplicate')
        deco[ident-2638] = (0,0,0,0,0)
    ranks,audit = levels(files,sk,fx,ice={})
    require(Counter(map(len,ranks.values()))=={1:164,2:49,3:8} and len(fx)==356,'Unexpected native levels')
    labels = jewels(files,deco,ranks,by_slot=ranks,extra=0)
    for path,data in [(ITEM_PATH,retail),(SKILL,pack(0x42080000,'<IB7H',sk)),(EFFECT,clean[EFFECT]),(DECO,pack(0x41aa6666,'<BBbBb',deco))]:
        files[path]=data
        update_member(files,RESIDENT,TABLES[path],data)

    raw = unpack(archive_members(files[SMITHY]),DECO_CREATE)
    recipes = [r for r in table_rows(raw,0x3f800000,7117,RECIPE_FORMAT) if r[0]<FIRST]
    require(len(recipes)==404 and len({r[0] for r in recipes})==404, 'Unexpected workshop size')
    require(not retired.intersection(i for r in recipes for i in (r[0],*r[2::2])), 'Retired jewel in a recipe')
    mats = materials(a.inputs)
    shop = []
    for j,r in enumerate(recipes):
        i = r[0]
        require(2638<=i<FIRST and r[1]==0,'Bad recipe ID or flag')
        s,t,lv,u,q = deco[i-2638]
        require(s in (1,2,3) and lv==min(s,len(ranks[t])) and not u and not q and labels[2*i].endswith(f'【{s}】'), 'Bad slot data')
        costs = '、'.join(f'{mats.get(k) or labels[2*k]}×{n}({k})' for k,n in zip(r[2::2],r[3::2]) if k)
        cat = ('二名' if t<162 else '真二名') if 144<=t<=179 else ('GU' if i<2991 else '复合包')
        shop.append((1+j//8,i,labels[2*i],s,labels[2*i+1].split('<COL')[0].strip(),costs,cat))
    update_member(files,SMITHY,DECO_CREATE,pack(0x3f800000,RECIPE_FORMAT,recipes))
    files['README.txt'] = (ROOT/'GU等级制说明.txt').read_text(encoding='utf-8-sig').replace('\n','\r\n').encode('utf-8-sig')
    original = messages(clean,'chS','skillData')[3]
    csv_out(skill_csv,['树ID','GU技能树原名','结算方式','上限','等级','显示名','效果','原发动名','GU效果ID'],
            [(*r[:-2],original[2*r[-1]],r[-1]) for r in audit])
    csv_out(shop_csv,['工房页','GU物品ID','名称','孔','实际技能','素材','分类'],shop)
    with notes.open('xb') as f:
        f.write(files['README.txt'])
    write_package(out,files)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--game',type=Path,default='local/game');p.add_argument('--inputs',type=Path,default='local/inputs')
    p.add_argument('--prefix',default='arm-none-eabi-')
    build(p.parse_args())
