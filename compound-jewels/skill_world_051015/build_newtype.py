"""Build a single jewel mod for Newtype or Series Z with stable inventory and equipment jewel IDs."""
import argparse, hashlib, io, json, os, struct, subprocess, zipfile
from pathlib import Path
from build_compat import PLUGINS
from build_frontier import assemble, csv_out
from build_fz_skills import add_skills, CSV, SERIES_CSV
from build_mod import PATCH, game_text, ips_records, pack_ips, require, write_package
from build_dual import DECO_CREATE, RECIPE_FORMAT, SKILL, EFFECT, SMITHY, archive_members, overlay, skill_sheet, traditional, unpack
from build_z30 import write_strings
from build_dual import DECO, FIRST, ITEM_DIR, RESIDENT, RETURNS, START, TABLES, messages, pack, store_strings, table_rows, update_member

BASE = 'a1ff5896c5c857f91785f33693fc10e51dee65ffdb627938d83e011c3fcebc76'
NEWTYPE = '95710c4c9ab46bde3274a071a1911b2103f58172276d1db587dfd7a5ffe02370'
CHIFU = PLUGINS + 'post_chifu.nro'
DOUBA = PLUGINS + 'douba.nro'
BLOOD = PLUGINS + 'bloodsuck.nro'
GUARD = PLUGINS + 'mhgu_jewel_guard.nro'
PROOF = PLUGINS + 'proof_weapon.nro'
PROOFS = range(3255, 3289)
ADAPTED = {
    DOUBA: '8f4bbd25374a7139de0cca9a47741bb4da9e72ddeab4071e9d46b14acabea742',
    CHIFU: '6acc7777022789a46e17818223c60b376f10f889e7135c6b3bcfc8502cdbf915',
    BLOOD: '1d79f9a1d544cc4f71ba4957c0eb64e79c14ce14acbe57be74a72ee555e9c743',
    PLUGINS+'point_breakthrough.nro': 'b39f542f473f40eef05833982de75db8be37a2d09703d035213a605144426317',
    PLUGINS+'hungry_wolf.nro': '9ab0d12a8b7e598dae7020c62feae4c55c8a3564ceb009fdc327571954d3812b',
}
SERIES_SDK = '647caaa6c76c5a7e498f9064449215a586364889c86d914e865ae189f1a4bb30'
SERIES = {
    PROOF: '0f45cb656f886ca2a4c6b15c8ad5bf71ec40db9c7cc3f97bc17c21fcb6dc6c57',
    DOUBA: '249d1878049c2b71a2508ec534f862b943eac841b5848bc1782b2eecfe8dc99b',
    CHIFU: 'b53014101e6cf209c2d0b2d5ebf0bb539d96a4abe58173ae347a4e4fd3d2f409',
    BLOOD: '5927a27da522bd132729ddda270a770a2ab01ac73d1b46277c1aa65c81aae5ee',
    PLUGINS+'point_breakthrough.nro': 'bb3c4a320b9db2b35e6c9e2864051c41d3569713183861ab48a496395eb91635',
    PLUGINS+'hungry_wolf.nro': '411507320d3b0551fc42dfc43b71c11d23a4962c2f0748c51f2438d043f60d02',
}
PROBES = {
    BLOOD: [(0x78c, 0x8ac)],
    PLUGINS+'point_breakthrough.nro': [(0x814, 0x974)],
    PLUGINS+'hungry_wolf.nro': [(0x1578, 0x16cc), (0x1e84, 0x1fd8)],
}
ROOT = Path(__file__).resolve().parent


def check_newtype(path):
    # The skill code depends on this SDK build's internal layout, not just the public API.
    with path.open('rb') as f:
        require(hashlib.file_digest(f, 'sha256').hexdigest() == NEWTYPE, 'Expected Newtype 202612181121 (original 7z)')


def suspend_proofs(files, text_size):
    # The plugin only identifies the weapon. The reward loop and its lookup table live in the IPS.
    records = dict(ips_records(files[PATCH], text_size))
    for off, size in ((0x3878e0,192), (0x387b00,192), (0x387c7c,184),
                      (0x388554,164), (0x388600,20), (0x388648,4)):
        require(len(records.pop(off, b'')) == size, f'Unexpected weapon proof patch at {off:#x}')
    files[PATCH] = pack_ips(records.items())
    del files[PROOF]


def inherit_deviants(files, series):
    # Zero skill bytes hide an owned jewel from both GU inventory passes and My Sets.
    # Give each old ID its current single-edition row, never merge or renumber stacks.
    rows = list(table_rows(files[DECO], 0x41aa6666, 7511, '<BBbBb'))
    manifests = {k: json.loads(v) for k, v in files.items() if k.startswith(ITEM_DIR)}
    # Release the retired Z range to other mods, without moving the Iceborne IDs.
    legacy = manifests[RETURNS]['items']
    require([r['id'] for r in legacy if r['id'] >= FIRST] == list(range(FIRST, START)), 'Unexpected Z catalog')
    manifests[RETURNS]['items'] = [r for r in legacy if r['id'] < FIRST]
    require(not any(any(row[1:]) for row in rows[FIRST-2638:START-2638]), 'Active skill in retired Z range')
    rows[FIRST-2638:START-2638] = [(0, 0, 0, 0, 0)] * (START-FIRST)
    compound = manifests[ITEM_DIR+'compound_jewels.json']
    proofs = [r for r in compound['items'] if r['id'] in PROOFS]
    require([r['id'] for r in proofs] == list(PROOFS) and
            all(r['item_type'] == 0 and '之证･' in r['name']['chS'] and '之證･' in r['name']['chT']
                and not any(rows[r['id']-2638]) for r in proofs), 'Unexpected weapon proof items')
    if not series:
        compound['items'] = [r for r in compound['items'] if r['id'] not in PROOFS]
    sdk = {item['id']: item for doc in manifests.values() for item in doc['items']}
    kept = range(2991, 3171, 5)
    aliases = {}
    for lang, prefix in [('chS', '旧'), ('chT', '舊')]:
        path, key, head, text = messages(files, lang, 'itemData')
        current = {text[2*i]: i for i in kept}
        require(len(current) == 36 and not text[-1], 'Unexpected deviant catalog')
        for i in range(2977, 3171):
            if i in kept:
                continue
            name = text[2*i]
            tag = f'{prefix}{i}·'
            require(name.startswith(tag) and name[len(tag):] in current, f'Unmatched legacy jewel {i}')
            source = current[name[len(tag):]]
            require(aliases.setdefault(i, source) == source, f'Conflicting translations for jewel {i}')
            text[2*i:2*i+2] = text[2*source:2*source+2]
            if i >= 2991:
                require(sdk[i]['name'][lang] == name, f'Wrong SDK label {i}')
                sdk[i]['name'][lang] = text[2*i]
                sdk[i]['description'][lang] = text[2*i+1]
        if series:
            for r in proofs:
                i = r['id']
                require(text[2*i] == r['name'][lang], f'Wrong proof name {i}')
                desc = r['description'][lang].split('\r\n')[0] + '\r\n'
                desc += '2金或4银兑歌券，不混用。' if lang=='chS' else '2金或4銀兌歌券，不混用。'
                text[2*i+1] = r['description'][lang] = desc
        else:
            text[2*PROOFS.start:2*PROOFS.stop] = ['dummy'] * (2*len(PROOFS))
        text[2*FIRST:2*START] = ['dummy'] * (2*(START-FIRST))
        for i in range(3171, FIRST):
            name = text[2*i]
            if name.startswith(prefix+'·'):
                require(sdk[i]['name'][lang] == name, f'Wrong SDK label {i}')
                text[2*i] = sdk[i]['name'][lang] = name[2:]
        store_strings(files, path, key, head, text[:-1])
    for i, source in aliases.items():
        row = rows[source-2638]
        require(144 <= row[1] <= 179 and row[2:] == (10, 0, 0) and
                rows[i-2638] == (row[0], 0, 0, 0, 0), f'Wrong jewel {i}')
        rows[i-2638] = row
    for path, doc in manifests.items():
        files[path] = json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode()
    files[DECO] = pack(0x41aa6666, '<BBbBb', rows)
    update_member(files, RESIDENT, TABLES[DECO], files[DECO])


def series_jewels(files):
    # 3251 is already a two-slot jewel in saves. Append the original three-slot recipe under a new ID.
    deco = list(table_rows(files[DECO], 0x41aa6666, 7511, '<BBbBb'))
    trees = list(table_rows(files[SKILL], 0x42080000, 329, '<IB7H'))
    fx = list(table_rows(files[EFFECT], 0x42080000, 592, '<I14B'))
    require(trees[207][5:] == (329,0,0,0) and not any(fx[328][1:]), 'Unexpected Fortress ranks')
    require(not any(trees[206][1:]), 'Spirit tree already in use')
    trees[206] = (206,0,0,0,0,592,0,0,0)
    fx.append((592,0,1)+(0,)*12)  # w07 is the second weapon column.
    trees[207] = (*trees[207][:5],328,329,0,0)
    for i in (328,329):
        fx[i] = (i,)+(1,)*14
    deco.extend([(3,207,15,0,0),(2,206,5,0,0)])
    files[DECO] = pack(0x41aa6666, '<BBbBb', deco)
    files[SKILL] = pack(0x42080000, '<IB7H', trees)
    files[EFFECT] = pack(0x42080000, '<I14B', fx)
    for path in (DECO,SKILL,EFFECT):
        update_member(files, RESIDENT, TABLES[path], files[path])
    raw = unpack(archive_members(files[SMITHY]), DECO_CREATE)
    shop = list(table_rows(raw, 0x3f800000, 472, RECIPE_FORMAT))
    shop.append((10149,0,3250,1,2798,2,2796,2,0,0))
    shop.append((10150,0,50052,2,50053,1,50054,1,0,0))
    update_member(files, SMITHY, DECO_CREATE, pack(0x3f800000, RECIPE_FORMAT, shop))
    path = ITEM_DIR+'compound_jewels.json'
    doc = json.loads(files[path])
    template = next(r for r in doc['items'] if r['id']==3251)
    for i,name,desc in ((10149,'要塞珠Ⅲ【3】','要塞 +15'),(10150,'气刃珠【2】','气刃 +5')):
        jewel = dict(template,id=i,sort_id=i+1,name={'chS':name,'chT':traditional(name)},
                     description={'chS':desc,'chT':traditional(desc)})
        for lang in ('chS','chT'):
            write_strings(files,lang,'itemData',{i:(jewel['name'][lang],jewel['description'][lang])})
        doc['items'].append(jewel)
    files[path] = json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode()


def frontier_text(files):
    guard = '主动防御成功后逐次提高攻击力，最多10次。\r\n第6次起每次增量减半，被击飞时清零。'
    douba = '拔刀时攻击力×1.20，持续耗耐。\r\n强走时正常回耐，药效消耗翻倍，收刀也生效。'
    crit = '连续命中时会心率提高35%／50%，\r\n正会心倍率增加0.10／0.15。中断过久解除。'
    cost = '近战攻击力+100，额外消耗斩味。\r\n弓额外消耗1瓶，物理倍率+0.2。'
    spirit = '太刀专用，10点发动。练气槽积蓄量翻倍，\r\n极之型的斩量表积蓄量也翻倍。'
    trees = {206:spirit,207:'10点发动要塞+1，15点发动要塞+2。\r\n强化格挡，节省耐力，加快收刀与普通拔刀。',
             214:guard, 215:douba, 216:'命中时有概率恢复体力，不增加攻击力。\r\n10点发动吸血+1，15点发动吸血+2。', 218:crit, 219:cost}
    effects = {328:'10点发动。格挡性能+1，持续耐力消耗减半。\r\n收刀与普通拔刀速度提高40%。',
               329:'15点发动。格挡性能+2、格挡强化。\r\n持续和固定耐力消耗减半，收刀与普通拔刀加速40%。',
               341:guard, 342:douba, 343:'10点发动。命中时有20%概率\r\n恢复伤害量10%的体力，最多20点。',
               344:'15点发动。命中时有40%概率\r\n恢复伤害量15%的体力，最多30点。',
               346:crit, 347:cost, 586:'GU替代：雌伏。\r\n'+guard,592:spirit}
    for lang in ('chS','chT'):
        for table, edits in (('skillTypeData',trees),('skillData',effects)):
            path, key, head, strings = messages(files,lang,table)
            name = '气刃' if lang=='chS' else '氣刃'
            if table=='skillData':
                require(len(strings)==1185 and not strings[-1], 'Unexpected effect strings')
                strings[-1:-1] = [name,'']
                strings[656], strings[658] = '要塞+1', '要塞+2'
            else:
                require(not any(strings[412:414]), 'Unexpected spirit tree strings')
                strings[412] = name
            for i, desc in edits.items():
                strings[2*i+1] = traditional(desc).replace('防御','防禦').replace('成功后','成功後') if lang=='chT' else desc
            store_strings(files,path,key,head,strings[:-1])


def smithy_lines(files, count):
    # Keep an independent copy of the mod recipes in the guard, not in editable UI memory.
    raw = unpack(archive_members(files[SMITHY]), DECO_CREATE)
    prices = {r['id']: r['buy_price'] for k,v in files.items() if k.startswith(ITEM_DIR)
              for r in json.loads(v)['items']}
    lines = bytearray()
    for index, (product, _, *parts) in enumerate(table_rows(raw, 0x3f800000, count, RECIPE_FORMAT)):
        require((product < 2991) == (index < 242), 'Unexpected GU recipe order')
        if index < 242:
            continue
        ids = [i for i in parts[::2] if i]
        require(ids and len(set(ids)) == len(ids) and product not in ids and
                all(bool(i) == bool(n) for i,n in zip(parts[::2],parts[1::2])), f'Invalid materials: {product}')
        lines += struct.pack('<HHI', product, index, prices[product])
        lines += b''.join(struct.pack('<HBB', i,n,0) for i,n in zip(parts[::2],parts[1::2]))
    return bytes(lines)


def build_guard(files, count, allow_free_craft):
    guard = ROOT / 'jewel_guard'
    (guard / 'target').mkdir(exist_ok=True)
    lines = smithy_lines(files, count)
    (guard / 'target/smithy.bin').write_bytes(lines)
    env = os.environ.copy()
    env.pop('MHGU_ALLOW_FREE_CRAFT', None)
    if allow_free_craft:
        env['MHGU_ALLOW_FREE_CRAFT'] = '1'
    subprocess.run(['cargo', 'forge', 'build', '--release'], cwd=guard, check=True, env=env)
    files[GUARD] = (guard / Path(GUARD).name).read_bytes()
    require(files[GUARD][16:20] == b'NRO0' and b'JewelGuard: paired SDK snapshot enabled' in files[GUARD]
            and b'JewelGuard: smithy' in files[GUARD] and lines in files[GUARD], 'Stale guard')
    require((b'JewelGuard: free craft compatible' in files[GUARD]) == allow_free_craft, 'Wrong crafting mode')


def build(a):
    require(not a.allow_free_craft or a.series, '--allow-free-craft requires --series')
    notes = a.output.with_name(a.output.stem + '-安装说明.txt')
    guide = a.output.with_name(a.output.stem + '-技能果实与歌姬.csv')
    sheet = a.output.with_name(a.output.stem + '-技能对照.csv')
    require(not any(p.exists() for p in (a.output, notes, guide)) and not (a.series and sheet.exists()), 'Output already exists')
    raw = a.base.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == BASE, 'Expected the 17:42 MHXR return fix ZIP')
    if a.series:
        require(hashlib.sha256(a.newtype.read_bytes()).hexdigest() == SERIES_SDK, 'Expected Series Z 5.0 mhgu-sdk.nro')
    else:
        check_newtype(a.newtype)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files = {name: z.read(name) for name in z.namelist()}
    del files[PLUGINS + 'mhgu-sdk.nro'], files[PLUGINS + 'gunlance_extreme.nro']
    a.output.parent.mkdir(parents=True, exist_ok=True)
    text = game_text((a.game/'exefs/main').read_bytes())
    if not a.series:
        suspend_proofs(files, len(text))
    inherit_deviants(files, a.series)
    if a.series:
        require(hashlib.sha256(files[PATCH]).hexdigest() == 'f9c66eab65d97c84252503d446e23cec5807259e0dd9a66fdbee2bdaab409d53', 'Unexpected proof patch')
        files[PATCH] = overlay(text, files[PATCH], assemble(ROOT / 'series_points.s', a.prefix, a.output.parent))
        require(hashlib.sha256(files[PATCH]).hexdigest() == '575814fa3c07170e9a05a54ed3623c2706ef0e3ee9a0757bed1092128e6725ec', 'Unexpected Series points/rewards')
        series_jewels(files)
        frontier_text(files)
    build_guard(files, 474 if a.series else 472, a.allow_free_craft)
    flags = {'SERIES':1} if a.series else {}
    for name, digest in (SERIES if a.series else ADAPTED).items():
        plugin = bytearray(files[name])
        if name == PROOF:
            # The old probe expects a different SDK. Keep its native fallback and reward hook.
            start, ro = struct.unpack_from('<II', plugin, 0x24)
            probe = assemble(ROOT / 'newtype_weapon.s', a.prefix, a.output.parent, SITE=start, **flags)[0]
            end = start + len(probe)
            require(start == 0x550 and end <= ro and not any(plugin[start:end]), 'Unexpected proof padding')
            struct.pack_into('<I', plugin, 0x24, end)
            edits = {0x250:struct.pack('<I',0xea000000 | ((start-0x258)//4)),start:probe}
        elif name in (DOUBA, CHIFU):
            asm = 'newtype_douba.s' if name == DOUBA else 'newtype_chifu.s'
            edits = assemble(ROOT / asm, a.prefix, a.output.parent, **flags)
            if a.series:
                asm, expected = ('series_douba.s', 0x13a0) if name == DOUBA else ('series_consumption.s', 0x2d50)
                extra = assemble(ROOT / asm, a.prefix, a.output.parent)
                start, ro = struct.unpack_from('<II', plugin, 0x24)
                end = start + len(extra[expected])
                require(start == expected and end <= ro and not any(plugin[start:end]), f'Unexpected padding: {name}')
                struct.pack_into('<I', plugin, 0x24, end)
                edits.update(extra)
        else:
            edits = assemble(ROOT / 'newtype_bloodsuck.s', a.prefix, a.output.parent, **flags) if name == BLOOD else {}
            if a.series and name == BLOOD:
                edits.update(assemble(ROOT / 'series_heal.s', a.prefix, a.output.parent))
            if a.series and name == PLUGINS+'hungry_wolf.nro':
                edits.update(assemble(ROOT / 'series_wolf.s', a.prefix, a.output.parent))
            for start, end in PROBES[name]:
                code = assemble(ROOT / 'newtype_weapon.s', a.prefix, a.output.parent, SITE=start, **flags)[0]
                require(start + len(code) <= end, f'Weapon probe too large for {name}')
                edits[start] = code
        for offset, code in edits.items():
            plugin[offset:offset+len(code)] = code
        require(hashlib.sha256(plugin).hexdigest() == digest, f'Unexpected build: {name}')
        files[name] = bytes(plugin)

    report = add_skills(files, a.fz, a.dat, a.series)
    intro = (ROOT / 'Newtype兼容说明.txt').read_text(encoding='utf-8-sig').rstrip()
    if a.series:
        header, rewards, install = (ROOT / 'SeriesZ兼容说明.txt').read_text(encoding='utf-8-sig').split('---')
        header = header.replace('{工房版本}', '允许免素材' if a.allow_free_craft else '限制免素材')
        intro = header.rstrip() + '\n\n' + intro[intro.index('猫饭修改 1.0（'):intro.index('安装和顺序')] + install.strip()
        intro = intro[:intro.index('• 在杂货店购买')] + rewards.strip() + '\n' + intro[intro.index('• 歌姬：'):]
        intro = intro.replace('歌券·技能名','歌券：技能名')
        intro = intro[:intro.index('武器之证暂时停发')] + intro[intro.index('怪物素材修复'):]
        intro = intro.replace('商店中的果实和歌券','猫饭和歌券兑换入口').replace('不改任务报酬、剥取表或存档','不改怪物素材报酬、剥取表或存档')
        intro = intro.replace('230 条新增珠子配方（复合 89','232 条新增珠子配方（气刃 1、复合 90').replace('工房仍是 472','工房现有 474')
        if a.allow_free_craft:
            intro = (intro[:intro.index('• 只限制本包')] +
                     '• 只对本包 232 条新增配方兼容免素材或不扣素材，GU 原有 242 条走原流程。仍需配方有效、钱够、箱子有空间。\n'
                     '• 本包不自带金手指，正常情况照常扣料。检测到素材判定或扣料代码改动时不扣料；只冻结库存时需先凑够素材，完全未扣会退回此前已扣的素材并复核。少扣、库存异常时请勿保存。\n'
                     '• 允许版额外日志：「JewelGuard: free craft compatible」。\n' + intro[intro.index('• 两处检查安装成功'):])
    original = files['README.txt'].decode('utf-8-sig').replace('\r\n', '\n')
    tail = original[original.index('取回装备上的珠子'):].replace('保留原复合包的 13 个插件', '本包提供 12 个插件')
    tail = tail.replace('请关闭其他模组的免素材制作功能。', '制作本包珠子前请先关闭免素材或不扣素材的金手指。')
    require(tail.count('旧二名重复款和已停用的边境 Z 珠') == 1, 'Unexpected legacy notes')
    tail = ''.join(line for line in tail.splitlines(True) if '旧二名重复款和已停用的边境 Z 珠' not in line)
    tail = tail.replace('旧扩展物品 ID 3331～10043 仅供回收，不会转换成冰原珠。', '')
    tail = tail.replace('名称加「旧·」，', '')
    if a.series:
        tail = tail.replace('本包提供 12 个插件','本包提供 13 个插件')
        tail = tail.replace('仅做离线数据与 ARM／SDK 回放，未做客户端实机测试。','已做 ARM／SDK 回放，并在 Windows Relink 抽测商店和任务，未在安卓端实测。')
        tail = tail.replace('6-mh4u-monsters', '22-mh4u-de-sdk')
        tail = tail.replace('472 条配方，59 页','474 条配方，60 页').replace('非二名复合珠 89','非二名复合珠 90、气刃珠 1')
        tail = tail.replace('14 条配方用到 28 种','15 条配方用到 29 种')
        tail = tail.replace('37 组单档珠','36 组单档珠').replace('射手、豪放、饿狼、吸血','要塞、射手、豪放、饿狼、吸血')
        if a.allow_free_craft:
            tail = tail.replace('缺料不能制作。制作本包珠子前请先关闭免素材或不扣素材的金手指。','素材规则见上方工房扣料校验。')
    require(not any(s in tail for s in ('旧·', '仅供回收', '仅可卸下回收')), 'Outdated jewel names in notes')
    files['README.txt'] = (intro + '\n\n' + tail).replace('\n', '\r\n').encode('utf-8-sig')
    write_package(a.output, dict(sorted(files.items())))
    csv_out(guide, SERIES_CSV if a.series else CSV, report)
    if a.series:
        sk = table_rows(files[SKILL], 0x42080000, 329, '<IB7H')
        skill_sheet(sheet, sk, messages(files,'chS','skillTypeData')[3], messages(files,'chS','skillData')[3])
    with notes.open('xb') as out:
        out.write(files['README.txt'])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('base', 'newtype', 'output'):
        p.add_argument(arg, type=Path)
    p.add_argument('--series', action='store_true', help='Use the Series Z 5.0 SDK NRO instead of the Newtype archive')
    p.add_argument('--allow-free-craft', action='store_true', help='Allow Series Z jewel recipes with no-material patches')
    p.add_argument('--fz', type=Path, default='local/fz')
    p.add_argument('--dat', type=Path, default='local/mhfdat-current-v059.bin.decoded')
    p.add_argument('--game', type=Path, default='local/game')
    p.add_argument('--prefix', default='arm-none-eabi-')
    build(p.parse_args())
