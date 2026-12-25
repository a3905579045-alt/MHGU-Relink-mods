"""Series Z release: level compound, Spirit and Iceborne jewels, not GU gear."""
import argparse, hashlib, io, json, re, zipfile
from pathlib import Path
from build_dual import (ROOT, PATCH, DECO, SKILL, RESIDENT, TABLES, ITEM_DIR, SMITHY, DECO_CREATE,
                        RECIPE_FORMAT, archive_members, unpack, update_member, table_rows, pack,
                        messages, store_strings, skill_sheet, csv_out, game_text, overlay, assemble,
                        write_package, require)
from build_newtype import build_guard

DIST = ROOT.parent / 'dist'
BASE_NAME = 'MHGU1.4-复合珠子-武器之证换歌券修复-允许免素材-20261223'
BASE_SHA = 'd94a4a1ce622e3d0ef54f3c81ca051e3f9f2cd95e8a875b4ac4365378d44055b'
OUTPUT = DIST / '复合珠与冰原珠等级制正式版-允许免素材-20261223'
PACKAGE = f'MHGU1.4-{OUTPUT.name}.zip'
LEVEL_IPS = 'fb9ec5a0cf42736f38729c2a1654867695d0baf5c7c92d0fad19109efc82e712'


def baseline():
    raw = (DIST / f'{BASE_NAME}.zip').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == BASE_SHA, 'Expected the 20261223 Series Z free-craft release')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        return {k: z.read(k) for k in z.namelist()}


def jewels(files, sk):
    deco = list(table_rows(files[DECO], 0x41aa6666, 7513, '<BBbBb'))
    levels = {}
    for i, (size, lo, pts, hi, extra) in enumerate(deco, 2638):
        t = lo + 256*hi
        if t < 144:
            continue
        cap = sum(map(bool, sk[t][2:]))
        require(1 <= size <= 3 and cap and not extra, f'Unexpected decoration {i}')
        rank = 1 if t >= 224 else min(size, cap)
        levels[i] = (t, rank, cap)
        deco[i-2638] = (size, lo, rank, hi, extra)
    require(len(levels) == 427 and sum(t >= 224 for t,_,_ in levels.values()) == 105, 'Jewel coverage')
    files[DECO] = pack(0x41aa6666, '<BBbBb', deco)
    update_member(files, RESIDENT, TABLES[DECO], files[DECO])

    # Dedupe only the workbench. All previously issued IDs stay usable at their original cost.
    raw = unpack(archive_members(files[SMITHY]), DECO_CREATE)
    shop = list(table_rows(raw, 0x3f800000, 474, RECIPE_FORMAT))
    two = {levels[i][:2]:i for i,*_ in shop if i in levels and deco[i-2638][0] == 2}
    drop = {i for i,*_ in shop if i in levels and two.get(levels[i][:2], i) != i}
    recipes, made = [], set()
    for row in shop:
        i = row[0]
        if i in drop:
            continue
        if row[2] in drop:
            require(two[levels[row[2]][:2]] == i and row[3] == 1, f'Unexpected prerequisite for {i}')
            row = (*row[:2], *row[4:], 0, 0)
        require(row[2] and all(not 2638 <= m < 3331 or m in made for m in row[2::2]), f'Missing recipe for {i}')
        made.add(i)
        recipes.append(row)
    require(len(drop) == 41 and len(made) == len(recipes) == 433, 'Recipe count')
    update_member(files, SMITHY, DECO_CREATE, pack(0x3f800000, RECIPE_FORMAT, recipes))
    return levels, deco, recipes


def localize(files, sk, levels):
    names = {}
    for lang in ('chS', 'chT'):
        data = [messages(files, lang, key) for key in ('skillTypeData','skillData','itemData')]
        trees, effects, items = (row[3] for row in data)
        unit = '级' if lang == 'chS' else '級'
        trees[2*206+1] = effects[2*592+1] = trees[2*206+1].replace('10点' if lang=='chS' else '10點', '1'+unit)
        trees[2*207+1] = trees[2*207+1].split('\r\n')[1]
        trees[2*216+1] = trees[2*216+1].split('\r\n')[0]
        for e in (328,329,343,344):
            effects[2*e+1] = effects[2*e+1].split('。',1)[1]
        for i,(t,rank,cap) in levels.items():
            if cap == 1:
                items[2*i] = re.sub(r'[ⅠⅡⅢ]【', '【', items[2*i])
            if t == 206:
                items[2*i+1] = f'{trees[2*t]} +1{unit}（上限1）'
            elif t >= 224:
                items[2*i+1] = trees[2*t] + (f' +1{unit}（上限{cap}）' if cap > 1 else '')
            else:
                items[2*i+1] = effects[2*sk[t][4+rank]]
        for path,key,head,strings in data:
            require(not strings[-1], 'GMD terminator')
            store_strings(files, path, key, head, strings[:-1])
        names[lang] = items
        if lang == 'chS':
            report = trees, effects, items
    for path, raw in files.items():
        if not path.startswith(ITEM_DIR):
            continue
        doc = json.loads(raw)
        changed = False
        for row in doc['items']:
            i = row['id']
            if i in levels:
                for lang, items in names.items():
                    row['name'][lang], row['description'][lang] = items[2*i:2*i+2]
                changed = True
        if changed:
            files[path] = json.dumps(doc, ensure_ascii=False, separators=(',',':')).encode()
    return report


def notes(raw):
    text = raw.decode('utf-8-sig').replace('\r\n','\n')
    intro = '''MHGU 1.4.0 Relink｜复合珠与冰原珠等级制正式版・允许免素材｜Series Z 5.0｜2026-12-23
完全退出游戏，备份整个 Saves/save_0。停用旧正式包或等级制测试包，再把本包作为新模组导入，不覆盖、不叠装。
保留 Series Z 5.0 的 0-mhgu-sdk，并让它先加载。允许免素材指兼容已有金手指，本包不会自动开启免素材。

等级制范围
• 以 12 月 23 日武器之证换歌券修复版为基准。GU 原珠、装备、护石自带点数仍按该版结算。
• 太刀气刃珠只有二孔款，单颗 +1 级，满级 1 级。已做的珠子不用重做，重复镶嵌不叠加。
• 二名、真二名和单档复合珠一颗发动，多颗不叠加。要塞、射手、豪放、饿狼、吸血：一孔给第 1 档，二孔给第 2 档，两颗一孔也能满档。扇射一至三孔分别给 1、2、3 级，累加上限 3。武器与触发条件照旧。
• 冰原 105 款每颗 +1 级，孔数只决定占位。单档一颗生效，多档按技能封顶。冰原·攻击每级 +3，4 级起另加会心 5%，最高 7 级。GU 或复合技能已发动对应效果时优先用它；卸下后冰原恢复。
• 同树的装备点数和复合珠等级分别结算，取较高一档；负点不抵消珠级。秘术对已装备的等级制技能加 2 级，不突破上限；护石强化和身体系统加倍仍生效。任务日志 gear 中间一项：原生为点数，等级制珠为最终档位。例如吸血 (216, 1, 343) 或 (216, 2, 344)。
• 只从工房去掉 41 款同效珠，优先保留二孔；36 条配方取消已下架的一孔前置。已有旧款保留原编号和孔位，仍可装备、卸下。如旧要塞珠Ⅲ【3】仍给第 2 档。不要卖掉旧珠来换版。
• 要塞+1：格挡性能+1、持续耐力消耗减半。要塞+2：格挡性能+2、格挡强化、持续及固定耐力消耗减半。两档均加快收刀与普通拔刀（1.4 倍），不加速拔刀攻击。

武器与战斗效果
'''
    text = (intro + text[text.index('• 斗霸与强走药'):text.index('• 新增要塞珠')] +
            text[text.index('• 雌伏：'):text.index('• 以上为边境')] + text[text.index('Build ID'):])
    text = text[:text.index('珠子与技能')] + '技能显示\n' + text[text.index('• 最多同时发动'):]
    text = text[:text.index('• 已做 ARM')] + '未在安卓实机或联机环境验证。升级后请先核对库存、装备、技能详情和任务日志，异常时勿保存。\n'
    for old,new in [('第 60 页','第 55 页'),('474 条配方','433 条配方'),('60 页','55 页'),('232 条新增','191 条新增'),
                    ('只有二孔 +5，合计 10 点发动','二孔，一颗发动'),('两颗合计 4／2／2，800z。',''),
                    ('(206, 10, 592)','(206, 1, 592)'),
                    ('两版都要实际扣证','免素材不免武器之证'),('允许版额外日志','免素材兼容日志'),
                    ('复合 90','复合 49'),('复合珠 90','复合珠 49'),('15 条配方用到 29 种','11 条配方用到 21 种'),
                    ('狙击合计至少 10 点','装备一颗狙击珠'),('（树ID，点数，战斗效果ID）','（树ID，点数或档位，战斗效果ID）'),
                    ('（211, 10, 336）表示一点突破达到 10 点','（211, 1, 336）表示一点突破发动'),('，详见《冰原收录》',''),
                    ('再在这版正常保存一次','再决定是否在副本上保存')]:
        text = text.replace(old,new)
    require('433 条配方，55 页' in text and '191 条新增' in text, 'Outdated notes')
    return text.replace('\n','\r\n').encode('utf-8-sig')


def build(a):
    text = game_text((a.game/'exefs/main').read_bytes())
    guide = (DIST/f'{BASE_NAME}-技能果实与歌姬.csv').read_bytes()
    require(hashlib.sha256(guide).hexdigest() == '03cbc5d51f7d39492cf52c67c37ec5496e5730fd3fa205c25157049d17e44f74', 'Unexpected song/fruit table')
    a.output.mkdir(parents=True, exist_ok=True)
    require(not any(a.output.iterdir()), 'Choose an empty release directory')
    asm = assemble(ROOT/'jewel_levels.s', a.prefix, a.output)
    files = baseline()
    files[PATCH] = overlay(text, files[PATCH], asm)
    require(hashlib.sha256(files[PATCH]).hexdigest() == LEVEL_IPS, 'Unexpected level patch')
    sk = list(table_rows(files[SKILL], 0x42080000, 329, '<IB7H'))
    levels, deco, shop = jewels(files, sk)
    trees, effects, names = localize(files, sk, levels)
    build_guard(files, len(shop), allow_free_craft=True)
    files['README.txt'] = notes(files['README.txt'])
    write_package(a.output/PACKAGE, files)
    with (a.output/'安装说明.txt').open('xb') as out:
        out.write(files['README.txt'])
    skill_sheet(a.output/'技能对照.csv', sk, trees, effects)
    with (a.output/'技能果实与歌姬.csv').open('xb') as out:
        out.write(guide)
    rows = [(1+j//8, i, names[2*i], deco[i-2638][0], names[2*i+1], levels[i][2] if i in levels else '',
             '、'.join(f'{m}×{q}' for m,q in zip(r[::2],r[1::2]) if m)) for j,(i,_,*r) in enumerate(shop)]
    csv_out(a.output/'工房与珠子.csv', ['页','物品ID','珠子','占孔','单颗效果或点数','等级上限','素材ID×数量'], rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, default=OUTPUT)
    p.add_argument('--game', type=Path, default='local/game')
    p.add_argument('--prefix', default='arm-none-eabi-')
    build(p.parse_args())
