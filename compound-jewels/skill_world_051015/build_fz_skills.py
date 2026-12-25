"""Import the 0x59 fruit/歌スキル catalogs into the single Newtype package."""
import hashlib, json, os, struct, subprocess
from pathlib import Path
from build_compat import ITEM_DIR, PLUGINS, unpack
from build_frontier import DAT, local_name, update_member
from build_mod import archive_members, require, table_rows
from build_z30 import pack, traditional

ROOT = Path(__file__).resolve().parent / 'fz_skills'
NRO = PLUGINS + 'mhgu_fz_skills.nro'
MANIFEST = ITEM_DIR + 'fz_skills.json'
VILLAGE = 'romfs/nativeNX/loc/arc/village/common.arc'
SHOPS = [(b'table\\shopList0' + bytes([48+i]), 1637688287) for i in range(2)]
FRUITS = range(16101, 16132)
SONGS = range(16201, 16235)
IDS = (*FRUITS, *SONGS)
CSV = ('GU编号', '名称', '商店原价z', '本版实际效果', '边境物品ID', '边境技能ID／歌编号', 'GU效果ID', '与边境的差异')
SERIES_CSV = (*CSV[:2], '获得方式', *CSV[3:])

# FZ skill ID from mhfo-hd's fruit dispatcher, GU battle bits, effect text, differences.
# Stat and timer effects use the same stable item IDs in fz_skills/src/lib.rs.
FRUIT = [
    (288, (10,), '高级耳塞', 'GU最高耳塞等级'),
    (295, (), '防御力+120', ''),
    (169, (236,), '调和成功率+30%', '含猫之调和术【小】，与调合师不重复，装备+45%优先'),
    (223, (), '起身无敌时间×3', '与猫之起身术取高'),
    (190, (227,), '快吃+2', ''),
    (100, (), '五种属性耐性各+20', ''),
    (76, (224,), '通常饥饿消耗加倍', '负面效果；饥饿无效优先'),
    (28, (213,), '回复速度+2', ''),
    (11, (1,), '毒耐性', '按GU毒耐性处理'),
    (301, (205,258), '捕获精通、捕获名人', '改为捕获提示与捕获报酬，不含宠物'),
    (106, (), '火耐性+30', ''),
    (112, (), '水耐性+30', ''),
    (130, (), '龙耐性+30', ''),
    (289, (154,156), '长跑健将、体术+2', '消耗倍率按GU'),
    (354, (76,), '属性攻击强化', ''),
    (124, (), '雷耐性+30', ''),
    (118, (), '冰耐性+30', ''),
    (349, (12,), '风压【大】无效', 'GU最高风压等级'),
    (178, (163,), '闪避性能+2', ''),
    (8, (7,), '昏厥无效', ''),
    (242, (61,), '火属性攻击强化+2', '倍率按GU'),
    (244, (64,), '水属性攻击强化+2', '倍率按GU'),
    (248, (70,), '冰属性攻击强化+2', '倍率按GU'),
    (246, (67,), '雷属性攻击强化+2', '倍率按GU'),
    (250, (73,), '龙属性攻击强化+2', '倍率按GU'),
    (350, (14,), '耐震', '按GU耐震处理'),
    (414, (174,163,7), '吹笛名人、闪避+2、昏厥无效', '仅自身，不向队友广播'),
    (420, (213,211), '防御+90、回复速度+2、回复量UP', '用回复量代替回复药调和保底'),
    (458, (), '自身攻击力+15', '不改变队友'),
    (459, (), '自身防御力+50', '不改变队友'),
    (394, (), '任务15/20/25/30/35分逐步增攻', '按任务计时，累计+25/50/100/150/200'),
]

# Song index 1..34. Prices are GU z, not GP or points deducted from the save.
SONG = [
    (300, (), '剥取、采集、挖矿及捕虫加速', 'GU对应动作正常速度时调至1.5倍，不加次数'),
    (600, (93,), '收刀术', '不改变拔刀速度'),
    (600, (152,), '集中', 'GU单档'),
    (300, (206,203), '猎人生活、自动标记', ''),
    (600, (1,3,5), '毒耐性、麻痹及睡眠无效', '按GU毒耐性处理'),
    (800, (1,3,5,15,23,25,27,60), '防毒麻眠、雪人、降防、菌、裂伤及属性异常', '用GU现有异常代替边境专属异常'),
    (800, (338,), '饿狼+2', '沿用本包饿狼判定'),
    (800, (), '采集、剥取、进食及磨刀抗硬直', '按GU剥取铁人判定，不能挡住所有击飞或伤害'),
    (1000, (), '同区无其他猎人时攻击力+100', '不计随从猫'),
    (1000, (344,), '吸血+2', '与吸血珠取高，命狼汲命独立'),
    (1000, (166,), '闪避距离UP', ''),
    (1000, (236,239), '调和成功率+30%、满额调和', '含猫之调和术【小】，与果实不重复，装备+45%优先，无专属配方保底'),
    (1000, (95,), '刃鳞打磨', '按GU刃鳞回复条件'),
    (2000, (253,), '幸运', ''),
    (5000, (251,), '激运', ''),
    (10000, (256,), '剥取名人', ''),
    (5000, (147,93,166,1,3,5), '连击、收刀、闪避距离、防毒麻眠', '没有缠雷槽，改为GU连击与常驻效果'),
    (10000, (150,186,84,76,146), '会心+100、超会心、火事+2、匠+1、属强、弱特', 'GU组合，不改肉质或复活规则'),
    (5000, (186,192), '火场怪力+2、毅力', '毅力门槛按GU'),
    (300, (196,), '号令随从', '用呼喊使撤退的随从出战，不改NPC计时'),
    (300, (211,), '体力回复量UP', ''),
    (600, (221,), '饥饿无效', ''),
    (600, (81,89), '急速磨刀、刚刃打磨', '按GU刚刃时长，不附加临时匠'),
    (600, (213,), '回复速度+2', ''),
    (800, (168,), '格挡性能+2', ''),
    (800, (227,), '快吃+2', ''),
    (5000, (174,163,7), '吹笛名人、闪避+2、昏厥无效', '仅自身，不向队友广播'),
    (600, (160,), '耐力急速回复', 'GU单档'),
    (600, (85,), '利刃', 'GU单档'),
    (1000, (163,), '闪避性能+2', ''),
    (800, (192,), '毅力', '门槛和触发次数按GU'),
    (800, (3,60), '麻痹及属性异常无效', 'GU无边境磁力状态，替代效果'),
    (800, (15,27), '雪人及裂伤无效', 'GU无边境结晶状态，替代效果'),
    (10000, (84,), '攻击力+50、锋利度等级+1', '匠+2优先'),
]


def sources(fz, dat):
    zh = next(fz.glob('MHFZ*/MHFZ*/zh'))
    def checked(path, digest):
        raw = path.read_bytes()
        require(hashlib.sha256(raw).hexdigest() == digest, f'Unexpected FZ build: {path}')
        return raw
    raw = checked(dat, DAT)
    loc = checked(zh/'mhfdat.bin', '461c3a455d4cf5de03f8c53f951ce1fb92c359b178510e76937b6fdb40e6c190')
    songs = checked(zh/'mhfsqd.bin', '89579a16bda6a2254a28de6a40e65f16007afd977707d04bfb535f8b41f44bd8').decode('cp932','replace').split('\0')
    code = checked(fz/'mhfo-hd.dll','95c580195f4080d2e9582c8c9df36abeb280476e088b6366583c5f138da8f301')
    def u(p): return struct.unpack_from('<I', raw, p)[0]
    fx = []
    for p in range(0xa76000,0xa7a7b0):
        if code[p] == 0xe8 and p+5+struct.unpack_from('<i',code,p+1)[0] == 0xa7a7b0:
            require(code[p-1]==0x53 and (code[p-3]==0x6a or code[p-6]==0x68), 'Unknown fruit action')
            fx.append(code[p-2] if code[p-3]==0x6a else struct.unpack_from('<I',code,p-5)[0])
    require(fx == [r[0] for r in FRUIT], 'Unexpected fruit effect order')
    for i in range(16701):
        row = u(0xfc)+i*36
        if raw[row+5]!=82: continue
        p = u(u(0x100)+4*i)
        name = raw[p:p+90].split(b'\0')[0]
        require(name == loc[p-3040:p-2950].split(b'\0')[0] and raw[row+3]==5, f'Unexpected fruit {i}')
        yield i, name.decode('cp932'), raw[row+6]
    for n in range(1,35):
        yield 0, songs[48+2*n], 7


def add_skills(files, fz, dat, series):
    template = json.loads(files[ITEM_DIR+'temperate_drink.json'])['items'][0]
    items, report, bits = [], [], bytearray()
    for ident, (source, original, color) in zip(IDS,sources(fz,dat),strict=True):
        fruit = ident in FRUITS
        require(fruit == bool(source), 'Unexpected fruit count')
        if fruit:
            fid, flags, text, note = FRUIT[ident-16101]
            price = 500
        else:
            fid = ident-16200
            price, flags, text, note = SONG[fid-1]
        require(len(flags)<=8 and all(0<i<352 for i in flags), f'Effect overflow {ident}')
        bits += struct.pack('<8H',*flags,*([0]*(8-len(flags))))
        name = local_name(original,'chS').replace('３０','30').replace('状態','状态')
        if not fruit:
            name = '歌券：'+name if series else '歌券·'+name.replace('【多种】','·多种')
        desc = '任务中食用，替换原果实。' if fruit else '只带一种，任务开始消耗1张。'
        if series:
            desc = '猫猫探险获得，任务中食用。' if fruit else '2金或4银换1张，不可混用'
        desc += '\r\n'+text[:14]+(('\r\n'+text[14:]) if len(text)>14 else '')
        def languages(s):return dict(chS=s,chT=traditional(s),eng=s,jpn=s)
        items.append(dict(template, id=ident, sort_id=ident, name=languages(name), description=languages(desc),
                          buy_price=0 if series else price, sell_price=price//10, icon_type=8 if fruit else 36, icon_color=color,
                          eatable=fruit, show_window=fruit, max_carry=5))
        source_text = '猫猫探险队：随机1颗，3%再随机1颗' if fruit else '杂货店：2金或4银武器之证换1张，不可混用，优先扣金，不收钱'
        report.append((ident,name,source_text if series else price,text,source or '',fid,'、'.join(map(str,flags)),note))
    files[MANIFEST] = json.dumps({'items':items},ensure_ascii=False,separators=(',',':')).encode()
    for key in SHOPS:
        raw = unpack(archive_members(files[VILLAGE]),key)
        require(hashlib.sha256(raw).hexdigest()=='2fd9d69aaaac006520348c3252fcbf61813fbaa86e4b7d0c22f437b62d962872', 'Unexpected shop')
        # Series exposes tickets only after the proof transaction hooks are installed.
        if series: continue
        shop = list(table_rows(raw,0x3f800000,73,'<4I'))
        shop += [(n,i,0,0) for n,i in enumerate(IDS,len(shop))]
        update_member(files,VILLAGE,key,pack(0x3f800000,'<4I',shop))
    build_plugin(files, bits, series)
    return report


def build_plugin(files, bits, series, tickets=False):
    (ROOT/'target').mkdir(exist_ok=True)
    (ROOT/'target/fz.bin').write_bytes(bits)
    env = os.environ.copy()
    env.pop('MHGU_SPIRIT', None)
    env.pop('MHGU_TICKETS', None)
    if series:
        env['MHGU_SPIRIT'] = '1'
    if tickets:
        env['MHGU_TICKETS'] = '1'
    subprocess.run(['cargo','forge','build','--release'],cwd=ROOT,check=True,env=env)
    plugin = (ROOT/Path(NRO).name).read_bytes()
    require((b'FZ: Extreme LS mismatch' in plugin)==series, 'Wrong Spirit build')
    require((b'FZ: proof exchange ready' in plugin)==series and (b'FZ: MonNyan ready' in plugin)==series, 'Wrong rewards build')
    require((b'FZ: ticket shop' in plugin)==tickets, 'Wrong ticket build')
    require(plugin[16:20]==b'NRO0' and bits in plugin and b'FZ: fruit and song ready' in plugin, 'Stale FZ plugin')
    files[NRO] = plugin
