"""Build one 1439 level-mode test kit. G / EX rewards use Relink Runtime Mods API 1."""
import argparse, csv, hashlib, io, json, struct, zipfile
from pathlib import Path
import build_frontier_1439 as frontier
import build_fz_skills as fz
from build_mod import game_text, require, write_package
from build_newtype import PROOFS, ROOT, suspend_proofs
from build_dual import ITEM_DIR, messages, store_strings, archive_members

VARIANT = '等级制-允许免素材'
BASE = frontier.OUTPUT / frontier.package(VARIANT)
SHEETS = frontier.OUTPUT / '配套资料' / VARIANT
ITEM = ITEM_DIR + 'compound_jewels.json'
MOD = 'gu-levels-1439-song'
LUA = 'gu-song-tickets'
TICKET = 16235
INSTALL = '''歌姬票测试版｜GU 1.4.0 · 边境 1439 · 等级制 · 允许免素材
1. 先退出游戏，备份整个存档和现有 MOD 配置。停用旧复合珠、独立歌姬、旧发证补丁，勿覆盖旧目录。
2. 需要支持 Runtime Mods API 1、Lua 与增量 ARC 的新版 MHGUXX-Relink。把本压缩包内的 mods 和 runtime_mods 两个文件夹放到游戏用户目录，二者同级。不要把整个 ZIP 当普通单个 MOD 导入。
3. 在普通模组列表启用 gu-levels-1439-song，放在边境 1439 的 SDK、武器、怪物、极怪扩展之后。只开一份 0-mhgu-sdk。本包不含 SDK。
4. 在 Runtime Mods 中启用 gu-song-tickets；或在 runtime_mods/enabled.txt 另起一行写 gu-song-tickets（没有文件就新建）。不要替换原有启用列表。完全重启游戏。
5. 核对启动日志 G/EX ticket rewards ready 和 FZ: ticket shop 16235。仅安装普通 MOD 或使用不支持 Lua 的旧宿主不会发票。先用备份测试，异常时不要保存。
'''
RULES = '''• 村任务（含高难度）及集会所下位、上位不发歌姬票。符合条件的 G 位任务给 5～10 张，超特殊许可两次抽取合成一叠 15～30 张。请在任务报酬中领取；报酬全满时不覆盖原掉落。
• 歌姬票（16235）是通用兑换货币，上限 99，不发动技能。杂货店「购买」和「购买后送往道具箱」末尾可选 34 种技能歌券、17 种武器银证和 17 种武器金证。一次一件，不收钱，银证每枚 3 票，金证每枚 6 票。原库存保留。
• 技能歌券优先扣 1 张歌姬票。没有票时用 2 金证或 4 银证，金证优先，金银不可混用。同色可跨武器，按编号从小到大，同编号先背包后箱子。请关闭库存冻结。'''


def instructions(raw):
    lines = raw.decode('utf-8-sig').replace('\r','').splitlines()
    assert lines[37].startswith('• 武器之证：') and lines[41].startswith('• 启动日志：')
    lines[0] = lines[0].replace('等级制正式版', '等级制・通用歌姬票测试版')
    lines[37:40] = RULES.splitlines()
    lines[41] = '• 启动日志：确认「G/EX ticket rewards ready」「FZ: ticket shop 16235」「FZ: MonNyan ready」。'
    lines[42] = lines[42].replace('证不够','票或证不够').replace('实际扣证','实际扣票、扣证')
    lines[1:1] = INSTALL.splitlines()
    text = '\r\n'.join(lines)+'\r\n'
    return (text.replace('复合珠（三选一）',MOD).replace('导入本 ZIP 为一个新模组','按上方说明复制两个目录')
            .replace('16201～16234','16201～16235').replace('13 个插件','12 个普通插件和 1 个运行时脚本')
            .replace('用支持合并增量 ARC 的 Relink 分开导入','按上方说明分别启用').encode('utf-8-sig'))


def update_items(files, *, ticket_only=True):
    for path, raw in files.items():
        if path.startswith(ITEM_DIR) and path.endswith('.json'):
            assert not any(r['id']==TICKET for r in json.loads(raw)['items'])
    doc = json.loads(files[ITEM])
    proofs = [r for r in doc['items'] if r['id'] in PROOFS]
    assert [r['id'] for r in proofs] == list(PROOFS)
    weapons = {r['id']:r['description']['chS'].split('完成')[0][2:] for r in proofs}
    for lang in ('chS','chT'):
        path, key, head, text = messages(files,lang,'itemData')
        old = archive_members(files[path])
        for row in proofs:
            i = row['id']
            assert text[2*i:2*i+2] == [row[k][lang] for k in ('name','description')]
            assert row['rarity']==(5 if i<3272 else 8) and row['item_type']==0 and row['sort_id']==i+1
            price, count = (3,4) if i<3272 else (6,2)
            weapon = row['description'][lang].split('完成')[0][2:]
            desc = (
                f'{weapon}凭证，{price}张歌姬票兑换。\r\n同色{count}枚可换1张歌券。' if lang=='chS' else
                f'{weapon}憑證，{price}張歌姬票兌換。\r\n同色{count}枚可換1張歌券。')
            if ticket_only:
                desc = f'{weapon}凭证。暂不开放兑换。' if lang=='chS' else f'{weapon}憑證。暫不開放兌換。'
            text[2*i+1] = row['description'][lang] = desc
        store_strings(files,path,key,head,text[:-1])
        new = archive_members(files[path])
        assert old.keys()==new.keys() and {k for k in old if old[k]!=new[k]}=={key}
        assert messages(files,lang,'itemData')[-1]==text
    manifest = json.loads(files[fz.MANIFEST])
    songs = [r for r in manifest['items'] if 16201<=r['id']<TICKET]
    assert [r['id'] for r in songs]==list(range(16201,TICKET))
    for row in songs:
        for lang,val in row['description'].items():
            first, tail = val.split('\r\n',1)
            assert first.startswith('2金或4')
            price = '歌姬票1張' if lang=='chT' else '歌姬票1张'
            if not ticket_only: price += '，無票用2金或4銀' if lang=='chT' else '，无票用2金或4银'
            row['description'][lang] = price+'\r\n'+tail
    langs = songs[-1]['name']
    manifest['items'].append(dict(songs[-1],id=TICKET,sort_id=TICKET,rarity=6,sell_price=0,buy_price=0,max_carry=99,icon_color=5,
        name={k:'歌姬票' for k in langs}, description={k:('雜貨店兌換歌券1票、\r\n武器銀證3票、金證6票。' if k=='chT' else
        '杂货店兑换歌券1票、\r\n武器银证3票、金证6票。') for k in langs}))
    if ticket_only:
        manifest['items'][-1]['description']={k:('雜貨店兌換技能歌券，每張1票。' if k=='chT' else '杂货店兑换技能歌券，每张1票。') for k in langs}
    for path,data in ((ITEM,doc),(fz.MANIFEST,manifest)):
        files[path] = json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
    guide = io.StringIO()
    writer = csv.writer(guide)
    if ticket_only:
        writer.writerow(['物品ID','兑换物品','普通兑换所需歌姬票','获得数量'])
        writer.writerows([row['id'],row['name']['chS'],1,1] for row in songs)
        return guide.getvalue().encode('utf-8-sig')
    writer.writerow(['物品ID','兑换物品','歌姬票用量','获得数量','对应武器','无歌姬票时可改用'])
    for row in songs+proofs:
        i = row['id']
        writer.writerow([i,row['name']['chS'],1 if i>=16201 else 3 if i<3272 else 6,1,weapons.get(i,''),'2金证或4银证' if i>=16201 else '无'])
    return guide.getvalue().encode('utf-8-sig')


def build(game):
    require(__debug__, 'Run without -O')
    size = len(game_text((game/'exefs/main').read_bytes()))
    raw = BASE.read_bytes()
    require(hashlib.sha256(raw).hexdigest()=='d6e42379b411179d3cf7e465d6dccc44083c0b6dc0a2249f3cd015a6741b6e70','Unexpected 1439 input')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files = {k:z.read(k) for k in z.namelist()}
    suspend_proofs(files,size)
    guide = update_items(files, ticket_only=False)  # historical mixed Forge build only
    bits = b''.join(struct.pack('<8H',*flags,*([0]*(8-len(flags)))) for _,flags,_,_ in (*fz.FRUIT,*fz.SONG))
    assert bits in files[fz.NRO]
    fz.build_plugin(files,bits,True,tickets=True)
    files['README.txt'] = instructions(files['README.txt'])
    kit = {'安装与使用.txt':files['README.txt'], '对照清单/歌姬票兑换表.csv':guide}
    for name in ('工房与珠子.csv','技能对照.csv','技能果实与歌姬.csv'):
        sheet = (SHEETS/name).read_bytes()
        if name.startswith('技能果实'):
            old = '杂货店：2金或4银武器之证换1张，不可混用，优先扣金，不收钱'.encode()
            assert sheet.count(old)==34
            sheet = sheet.replace(old,'杂货店：1歌姬票，无票时2金证或4银证，不混用，优先金证'.encode())
        kit['对照清单/'+name] = sheet
    for name in ('mod.ini','main.lua'):
        path = f'runtime_mods/{LUA}/{name}'
        kit[path] = (ROOT/path).read_bytes()
    kit.update({f'mods/{MOD}/{name}':raw for name,raw in files.items()})
    return kit


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('game', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    write_package(a.output,build(a.game))
