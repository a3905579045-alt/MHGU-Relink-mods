// node build.mjs <release directory> <output directory> <preview directory> [atlas.sqlite for 0.9.4]
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';
import { FileBlob, SpreadsheetFile, Workbook } from '@oai/artifact-tool';
import JSZip from 'jszip';

const [base, out, preview, atlas] = process.argv.slice(2);
const version = atlas ? '0.9.4-WASM' : '0.6.0';
const hashes = await fs.readFile(path.join(base, atlas ? 'SHA256.txt' : 'SHA256SUMS.txt'), 'utf8');
const modules = [];
async function load(edition) {
  const name = `MHGU-${version}-${edition}.zip`;
  const bytes = await fs.readFile(path.join(base, name));
  assert(hashes.includes(`${createHash('sha256').update(bytes).digest('hex')}  ${name}`), name);
  const zip = await JSZip.loadAsync(bytes);
  const text = file => zip.file(file).async('string');
  const binary = file => zip.file(`runtime_mods/gu-levels/${file}`).async('nodebuffer');
  if (atlas) modules.push(await binary('points.wasm'));
  return {
    quests: await text('对照清单/珠子解锁任务.csv'),
    catalog: await text('对照清单/工房与珠子.csv'),
    items: await binary('recipes.bin'),
    ...(atlas ? { sigils: await text('对照清单/纹章配方.csv'), registry: await binary('levels.bin') }
              : { unlocks: await text('runtime_mods/gu-levels/unlocks.lua') }),
  };
}
async function csv(text) {
  const input = await Workbook.fromCSV(text.replace(/^\uFEFF/, '').trimEnd(), { sheetName: 'Input' });
  return input.worksheets.getItemAt(0).getUsedRange().values.slice(1);
}
const points = await load('点数制-允许免素材');
assert.deepEqual(await load('点数制-限制免素材'), points);
const tasks = await csv(points.quests);
const quests = tasks.filter(q => q[4] !== '不计');
const names = new Map(quests.map(([id, , name]) => [id, name]));
const specials = quests.filter(q => q[4] === '超特').map(q => q[0]);
assert.equal(names.size, atlas ? 167 : 161);
assert.equal(specials.length, 13);
const catalog = await csv(points.catalog);
const stock = catalog.slice(0, 242);
assert(stock.every(r => r[5] === 'GU原条件' && !r[6]));
const effect = text => text.replace(/<[^>]+>/g, '').replace(/\s*\r?\n\s*/g, ' ');

function questGroups(pack, rows) {
  if (!atlas) {
    const groups = [...pack.unlocks.matchAll(/\{([\d,]+)\}/g)].map(m => m[1].split(','));
    const order = groups.pop().map(Number);
    return { groups, order };
  }
  // The first two groups are all qualifying hunts and the EX subset. Compare the actual WASM tables in both editions.
  const added = rows.slice(stock.length);
  const specific = [...new Set(added.map(r => r[6]).filter(Boolean))];
  const groups = [[...names.keys()], specials, ...specific.map(ids => ids.split('、'))];
  const order = added.map(r => r[6] ? 3 + specific.indexOf(r[6]) : r[5] === '任一超特MOD狩猎' ? 2 : 1);
  const data = Buffer.alloc(groups.length * 168 * 4);
  groups.forEach((ids, g) => ids.forEach((id, i) => data.writeUInt32LE(Number(id), (168*g+i)*4)));
  for (const wasm of modules) assert(wasm.includes(data) && wasm.includes(Buffer.from(order)), 'WASM quest gates');
  return { groups, order };
}

function jewels(pack, rows, counts) {
  assert.deepEqual(rows.slice(0, stock.length), stock);
  assert.equal(new Set(rows.map(r => r[1])).size, rows.length);
  const { groups, order } = questGroups(pack, rows);
  assert.equal(rows.length - stock.length, order.length);
  assert.equal(pack.items.length, order.length * 24);
  assert.deepEqual(new Set(groups[0]), new Set(names.keys()));
  assert.deepEqual(new Set(groups[1]), new Set(specials));
  assert.deepEqual([1, 2, 3].map(t => order.filter(n => Math.min(n, 3) === t).length), counts);
  return order.map((group, i) => {
    const [, id, name, slots, skill, target, ids] = rows[i + stock.length];
    assert.equal(pack.items.readUInt16LE(i * 24), Number(id));
    assert.equal(pack.items.readUInt16LE(i * 24 + 2), i + stock.length);
    const specific = group > 2 ? groups[group - 1] : [];
    assert.equal(specific.join('、'), ids);
    assert(specific.every(q => names.has(q)));
    if (group <= 2) assert.equal(target, group === 1 ? '任一MOD狩猎（含超特）' : '任一超特MOD狩猎');
    const example = group === 1 ? (atlas ? '12010150' : '41400107') : '12010152';
    const label = q => `${q}  ${names.get(q)}`;
    const options = specific.length ? specific.map(label).join('\n') : `例如：${label(example)}`;
    const kind = group === 1 ? '普通任选' : group === 2 ? '超特任选' : '指定任务';
    const scope = group === 1 ? '任一 MOD 狩猎（含超特）' : group === 2 ? '任一 MOD 超特狩猎' : target;
    const rank = group > 2 ? group : groups.length + 3 - group;
    return { rank, specific, i, data: [name, kind, scope, options, effect(skill), Number(slots), id] };
  }).sort((a, b) => a.rank - b.rank);
}
const point = jewels(points, catalog, [145, 72, 15]);
const granted = (list, id) => list.filter(j => j.specific.includes(id)).map(j => j.data[0]).join('\n') || '无';
assert.deepEqual(point.find(j => j.data[0] === '吸血珠Ⅲ【3】').specific, ['12010100', '12010173']);

const book = Workbook.create({ defaultFont: 'Helvetica Neue' });
const pages = [];
const colors = { '普通任选': ['#E3F4F0', '#12665E'], '超特任选': ['#F1EAFD', '#69469D'], '指定任务': ['#FFF0D9', '#8B4A0F'] };
colors['不计'] = ['#FCE8E6', '#9D352C'];
colors['无需任务'] = colors['普通任选'];
const font = (color, bold = false, size = 10) => ({ name: 'Helvetica Neue', size, color, bold });
function sheet(tab, tableName, title, subtitle, note, headers, rows, widths, centered, textIds, badge) {
  const ws = book.worksheets.add(tab);
  const end = String.fromCharCode(65 + headers.length);
  const last = rows.length + 6;
  const r = addr => ws.getRange(addr);
  ws.showGridLines = false;
  r('A1').format.columnWidth = 2;
  widths.forEach((w, i) => { ws.getRangeByIndexes(0, i + 1, 1, 1).format.columnWidthPx = w; });
  r(`B1:${end}5`).format.verticalAlignment = 'center';
  r('B1').format.rowHeight = 7;
  r('B2').values = [[title]];
  r('B2').format.font = font('#17384B', true, 14);
  r(`B2:${end}2`).format.borders = { bottom: { style: 'thin', color: '#9DCBC7' } };
  r('B2').format.rowHeight = 26;
  r('B3:C3').values = [[tab, subtitle]];
  r('B3').format.font = font('#11665E', true);
  r('C3').format.font = font('#42596D');
  r('B3').format.rowHeight = 20;
  r('B4').format.rowHeight = 5;
  r('B5').values = [[note]];
  r('B5').format.font = font('#344D62');
  r('B5').format.rowHeight = 20;
  const address = `B6:${end}${last}`;
  const data = [headers, ...rows];
  for (const c of textIds) r(`${c}7:${c}${last}`).setNumberFormat('@');
  r(address).values = data;
  const table = ws.tables.add(address, true, tableName);
  table.style = 'TableStyleLight1';
  table.showFilterButton = true;
  table.showBandedRows = false;
  const body = r(`B7:${end}${last}`).format;
  body.font = font('#20384B');
  body.wrapText = true;
  body.rowHeight = 21;
  body.horizontalAlignment = 'left';
  body.borders = { insideHorizontal: { style: 'thin', color: '#DFE9ED' } };
  r(address).format.verticalAlignment = 'center';
  r(`B7:B${last}`).format.font = font('#163F55', true);
  for (const c of centered) r(`${c}7:${c}${last}`).format.horizontalAlignment = 'center';
  const header = r(`B6:${end}6`).format;
  header.font = font('#164957', true);
  header.fill = '#DCEEEE';
  header.rowHeight = 24;
  header.horizontalAlignment = 'center';
  let start = 0;
  rows.forEach((row, i) => {
    const lines = Math.max(...row.map(value => String(value).split('\n').length));
    if (lines > 1) r(`B${i + 7}`).format.rowHeight = lines * 16 + 7;
    if (badge == null || rows[i + 1]?.[badge] === row[badge]) return;
    const [fill, ink] = colors[row[badge]] || colors[`${row[badge]}任选`];
    const block = ws.getRangeByIndexes(6 + start, badge + 1, i - start + 1, 1).format;
    block.font = font(ink, true);
    block.fill = fill;
    start = i + 1;
  });
  ws.freezePanes.freezeRows(6);
  ws.freezePanes.freezeColumns(2);
  pages.push({ tab, address, data, end });
  return ws;
}
async function legacy() {
  const levels = await load('等级制-允许免素材');
  assert.equal(levels.quests, points.quests);
  const level = jewels(levels, await csv(levels.catalog), [140, 40, 11]);
  const reverse = quests.map(([id, folder, title, target, type]) => [
    id, title, type, target, type === '超特' ? '普通任选＋超特任选' : '普通任选',
    granted(level, id), granted(point, id), folder,
  ]).sort((a, b) => Number(b[2] === '超特') - Number(a[2] === '超特') || Number(a[5] === '无') - Number(b[5] === '无'));
  assert.equal(reverse.filter(r => r[5] !== '无' || r[6] !== '无').length, 41);
  assert.equal(reverse.find(r => r[0] === '12010171')[5].split('\n').length, 4);
  for (const [tab, id, list, version] of [['等级制', 'LevelGems', level, '允许免素材版'], ['点数制', 'PointGems', point, '允许免素材版和限制免素材版通用']]) {
    sheet(tab, id, 'MHGU 0.6.0　珠子解锁任务表',
      `${version}。当前角色通关结算后，到加工店的「装饰品生产」制作。免素材也要先解锁。`,
      '指定任务只需完成同一格中的一项。普通任选和超特任选各列一个例子，只有「任务反查」中的 MOD 任务才计入解锁。',
      ['珠子名称', '解锁类型', '目标怪物或范围', '任务 ID 与名称（任选一项）', tab === '等级制' ? '单颗效果' : '单颗点数', '占孔', '物品 ID'],
      list.map(j => j.data), [174, 106, 198, 386, 265, 75, 102], 'CDGH', 'H', 1);
  }
  sheet('任务反查', 'QuestRewards', 'MHGU 0.6.0　通关后能制作哪些珠子？',
    '只列有效的 MOD 任务。超特也解锁普通任选组，指定珠子按版本另列。同名任务以 ID 为准。',
    '任务 11000076 仅新版 MHXR 提供，旧版可改打 11000067。需要安装对应的怪物模组和旧 SDK 才能读取通关记录。',
    ['任务 ID', '任务名称', '分类', '主目标', '解锁的通用组', '等级制指定珠子', '点数制指定珠子', '任务模组目录'],
    reverse, [114, 290, 82, 280, 162, 178, 178, 252], 'BDEFGH', 'B', 2);
  sheet('原版珠子', 'OriginalGems', 'MHGU 0.6.0　原版装饰品制作条件',
    '三版共用。保留 GU 原版的制作条件，不需要完成 MOD 任务。',
    '数据来源：MHGU 0.6.0 三版正式包的《工房与珠子》和《珠子解锁任务》。',
    ['珠子名称', '解锁条件', '单颗效果或点数', '占孔', '物品 ID'],
    stock.map(([, id, name, slots, skill]) => [name, '按 GU 原版条件', effect(skill), Number(slots), id]),
    [186, 172, 302, 96, 110], 'CEF', 'F');
}

// GU supplies the native material names. FRM2 adds MOD items and translated monster materials.
function materials(db) {
  const names = new Map(db.prepare("SELECT record_key, name FROM game_records WHERE kind='道具'").all().map(x => [x.record_key, x.name]));
  const b = points.registry;
  assert.equal(b.toString('ascii', 0, 4), 'FRM2');
  let pos = 6;
  for (let i = 0; i < b.readUInt16LE(4); i++) {
    const id = String(b.readUInt32LE(pos + 4));
    pos += 52;
    for (let j = 0; j < 4; j++) {
      const end = b.indexOf(0, pos);
      assert(end > pos);
      if (!j) names.set(id, b.toString('utf8', pos, end));
      pos = end + 1;
    }
  }
  assert.equal(pos, b.length - 4);
  for (const [,id,name] of catalog) names.set(id, name);
  return row => {
    const parts = row[7].split('（')[0].split('、').map(pair => {
      const [id,n] = pair.split('×');
      assert(names.has(id) && Number(n) > 0, pair);
      return `${names.get(id)}×${n}`;
    });
    const lines = [parts.slice(0, 2).join('、')];
    if (parts.length > 2) lines.push(parts.slice(2).join('、'));
    if (row[1] === '3317') lines.push('新版边境中，蛇王龙素材不足时改用：', '蛇帝龙的刚钩爪×2、蛇帝龙的重胸壳×1');
    return lines.join('\n');
  };
}

function orbQuests(db) {
  // Only the two primary reward tables. Multiple slots are alternatives, not additive or guaranteed.
  const records = db.prepare(`SELECT r.quest_key id, r.quest_name name, o.quest_level lvl, g.summary,
      r.item_id item, r.quantity qty, r.role FROM quest_rewards r
    JOIN quest_overview o USING(quest_key)
    JOIN game_records g ON g.kind='任务' AND g.record_key=r.quest_key AND g.name=r.quest_name
    WHERE r.role IN ('mRemTbl_1','mRemTbl_2') AND r.item_id IN (343,344)
      AND r.quantity>0 AND r.rate_raw>0 ORDER BY r.quest_key`).all();
  const byId = new Map();
  for (const { id, name, lvl, summary, item, qty, role } of records) {
    const goal = summary.match(/^主要目标：([^。]+)/)[1].replace(/\s+/g, '');
    const grade = lvl === 10 ? '村 10 星' : lvl === 116 ? '超特殊许可' : lvl > 110 ? `特殊许可 G${lvl-110}` :
      `${id.startsWith('101') ? '活动' : id.startsWith('011') ? '猎猫' : '集会酒吧'} G${lvl-10}`;
    const row = byId.get(id) || { name, grade, goal, id };
    if (row[item]) assert.equal(row[item], qty);
    row[item] = qty;
    if (role === 'mRemTbl_1') row.primary = true;
    byId.set(id, row);
  }
  assert.equal(records.length, 441);
  assert.equal(byId.size, 306);
  const rank = r => (r[343] && r[344] ? 0 : 2) + (r.primary ? 0 : 1);
  return [...byId.values()].sort((a,b) => rank(a) - rank(b)).map(r => [
    r.name, r.grade, r[343] || null, r[344] || null, r.goal, r.id,
  ]);
}

async function sigilRows() {
  const rows = await csv(points.sigils);
  const weapons = ['通用','操虫棍','盾斧','穿龙棍','磁斩锤','大剑','太刀','片手剑','双刀','大锤','狩猎笛','长枪','铳枪','斩斧','轻弩','重弩','弓'];
  assert.equal(rows.length, 44);
  assert.equal(new Set(rows.map(r => r[0])).size, 44);
  assert.deepEqual(new Set(rows.map(r => r[5])), new Set(weapons));
  return rows.sort((a,b) => weapons.indexOf(a[5]) - weapons.indexOf(b[5])).map(([id,,name,mat,fee,weapon,fixed,odds]) => {
    const [orb, qty] = mat.split('×');
    const parts = odds.split('；');
    assert.equal(parts.reduce((s,p) => s + parseInt(p), 0), 100);
    const chunks = [];
    for (let i = 0; i < parts.length; i += 2) chunks.push(parts.slice(i, i+2).join('；'));
    // The first five fields of Plan are ID, GU weapon kind, material, quantity and price.
    const kind = [-1,13,14,17,16,0,7,1,11,2,12,3,9,8,6,4,10][weapons.indexOf(weapon)];
    const fields = Buffer.alloc(20);
    [id, kind, { 金刚原珠:343, 明王原珠:344 }[orb], qty, fee].forEach((x,i) => fields.writeInt32LE(Number(x), i*4));
    for (const wasm of modules) assert(wasm.includes(fields) && wasm.includes(name.replace('铳', '炮')), name);
    return [name, weapon, '无需任务', mat, Number(fee), fixed || '无', chunks.join('\n'), id];
  });
}

async function current() {
  const { DatabaseSync } = await import('node:sqlite');
  const db = new DatabaseSync(atlas, { readOnly:true });
  db.exec('PRAGMA temp_store=MEMORY');
  const bill = materials(db), sources = orbQuests(db);
  db.close();
  const added = point.map(({i, data}) => {
    const row = catalog[stock.length+i], offset = i*24;
    assert.equal(points.items.readUInt32LE(offset+4), 400);
    const pairs = [];
    for (let n=offset+8; n<offset+24; n+=4) {
      const id = points.items.readUInt16LE(n);
      if (id) pairs.push(`${id}×${points.items.readUInt16LE(n+2)}`);
    }
    assert.equal(row[7].split('（')[0], pairs.join('、'));
    return [...data.slice(0,5), bill(row), ...data.slice(5)];
  });
  const scope = { 普通:'普通任选', 超特:'普通任选＋超特任选', 不计:'不解锁' };
  const priority = { 超特:0, 普通:1, 不计:2 };
  const reverse = tasks.map(([id, folder, title, target, type]) => [
    id, title, type, granted(point,id), scope[type], target, folder,
  ]).sort((a,b) => priority[a[2]]-priority[b[2]] || Number(a[3]==='无')-Number(b[3]==='无'));
  assert.equal(new Set(reverse.map(r=>r[0])).size,172);
  assert.equal(reverse.filter(r => r[3] !== '无').length,47);
  assert.equal(reverse.find(r => r[0] === '12010171')[3].split('\n').length,4);
  assert(reverse.filter(r=>r[2]==='不计').every(r=>r[3]==='无'));

  sheet('珠子解锁', 'PointGems', 'MHGU 0.9.4 点数制新增珠子解锁任务',
    '两版通用。15 条指定配方各选所列任务之一。145 条普通任选也接受超特，72 条超特任选只认表内的 MOD 超特。',
    '通关结算后重新打开加工店的「装饰品生产」。免素材不能跳过任务，每颗仍需 400 z。完整名单见「任务反查」。',
    ['珠子名称', '解锁类型', '目标或范围', '任务 ID 与名称（任选一项）', '单颗点数', '正常制作素材（含前置珠）', '占孔', '物品 ID'],
    added, [175,112,191,406,256,365,78,94], 'CHI', 'I', 1);

  const sigils = await sigilRows();
  const gear = sheet('纹章解锁', 'SigilPlans', 'MHGU 0.9.4 纹章制作条件',
    '全部 44 条配方均无前置任务。到加工店选「纹章制作」，再到道具箱选「纹章装备」。原珠可在「原珠来源」查询。',
    '同型号武器的三个孔位每种限一枚。盾斧和操虫棍按抽中的能力入箱。允许版开免素材仍付钱，限制版要先关闭免素材。',
    ['纹章配方', '武器分类', '解锁任务', '正常制作素材', '费用（z）', '固定加成', '随机结果（抽一项）', '配方 ID'],
    sigils, [189,102,107,140,103,187,358,94], 'CDGI', 'I', 2);
  gear.getRange(`F7:F${6+sigils.length}`).setNumberFormat('#,##0');
  gear.getRange(`F7:F${6+sigils.length}`).format.horizontalAlignment = 'right';

  sheet('任务反查', 'QuestRewards', 'MHGU 0.9.4 按任务查珠子',
    '154 个普通任务、13 个超特任务可解锁珠子。另有 5 个任务不计入。只认当前角色的通关记录，同名任务请核对 ID。',
    '需配套怪物模组和旧 SDK 通关记录。旧 22 与新版 SDK 混用时白一角龙可能不出场。11000076 仅新版 MHXR 提供，普通任选也可打 11000067。',
    ['任务 ID', '任务名称', '分类', '额外解锁的指定珠子', '可解锁的通用组', '主目标', '任务模组目录'],
    reverse, [116,318,86,202,190,289,244], 'BD', 'B', 2);

  sheet('原珠来源', 'OrbSources', 'GU 1.4.0 纹章素材的任务报酬',
    '这些原版任务只供刷素材参考，不是纹章解锁条件，也不计入新增珠子的 MOD 任务。',
    '来源：GU 1.4.0 的两张主报酬表。数量指抽中一格所得，并非必出。空白表示该任务的主报酬表未列出此原珠。',
    ['原版任务名称', '任务级别', '金刚原珠（个/格）', '明王原珠（个/格）', '主目标', '原版任务 ID'],
    sources, [304,151,166,166,346,125], 'CDEG', 'G');

  sheet('原版珠子', 'OriginalGems', 'GU 1.4.0 原版装饰品制作条件',
    '这 242 条配方保留 GU 的原有条件，不需要新增 MOD 任务。具体开放进度以游戏为准。',
    '来源：点数制 0.9.4 两版的《工房与珠子》《珠子解锁任务》《纹章配方》及 GU 1.4.0 道具表。',
    ['珠子名称', '解锁条件', '单颗点数', '制作素材', '占孔', '物品 ID'],
    stock.map(row => [row[2], '按 GU 原版条件', effect(row[4]), bill(row), Number(row[3]), row[1]]),
    [186,160,292,365,80,108], 'CFG', 'G');
}

if (atlas) await current();
else await legacy();

book.recalculate();
await fs.mkdir(out, { recursive: true });
await fs.mkdir(preview, { recursive: true });
const dest = path.join(out, atlas ? 'MHGU-0.9.4-点数制-珠子与纹章解锁任务表.xlsx' : 'MHGU-0.6.0-珠子与解锁任务对照表.xlsx');
await (await SpreadsheetFile.exportXlsx(book)).save(dest);
const saved = await SpreadsheetFile.importXlsx(await FileBlob.load(dest));
const xml = await JSZip.loadAsync(await fs.readFile(dest));
for (const [i, { tab, address, data, end }] of pages.entries()) {
  const ws = saved.worksheets.getItemAt(i);
  assert.equal(ws.name, tab);
  assert.deepEqual(ws.getRange(address).values, data);
  const part = await xml.file(`xl/worksheets/sheet${i + 1}.xml`).async('string');
  assert(!/ t="e"/.test(part));
  const sequence = ['hyperlinks', 'printOptions', 'pageMargins', 'pageSetup', 'headerFooter', 'drawing', 'tableParts'];
  let prev = -1;
  for (const element of sequence) {
    const occurrences = [...part.matchAll(new RegExp(`<(?:\\w+:)?${element}\\b`, 'g'))];
    assert(occurrences.length <= 1 && (!occurrences.length || occurrences[0].index > prev), element);
    if (occurrences.length) prev = occurrences[0].index;
  }
  const panes = part.match(/<(?:\w+:)?pane\b[^>]+>/g) || [];
  assert.equal(panes.length, 1);
  assert(panes[0].includes('topLeftCell="C7"'));
  const table = await xml.file(`xl/tables/table${i + 1}.xml`).async('string');
  assert(table.includes(`autoFilter ref="${address}"`));
  console.log(tab, data.length - 1, panes);
  const image = await saved.render({ sheetName: tab, range: `A1:${end}${i === 0 ? 10 : 14}`, scale: 1, format: 'png' });
  await fs.writeFile(path.join(preview, `${tab}.png`), new Uint8Array(await image.arrayBuffer()));
}
console.log((await saved.inspect({ kind: 'table', sheetId: pages[0].tab, range: 'B6:H8', include: 'values,formulas', tableMaxRows: 3, tableMaxCols: 7, maxChars: 650 })).ndjson);
console.log((await saved.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!', options: { useRegex: true, maxResults: 5 } })).ndjson);
console.log(dest);
