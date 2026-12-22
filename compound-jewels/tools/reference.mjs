import fs from "node:fs/promises";
import assert from "node:assert/strict";
import {Workbook, SpreadsheetFile, FileBlob} from "@oai/artifact-tool";
const tmp = process.env.TEMP, dest = process.env.OUTDIR;
const {skills, jewels, cons} = JSON.parse(await fs.readFile(`${tmp}/data.json`, "utf8"));
const tabs = [
  { name:"技能效果", key:"SkillEffects", rows:skills,
    header:["技能树","最低点数","发动技能","本档效果与触发条件","珠子孔数与单颗加点","分类","优先的 GU 技能树","树 ID","显示 ID"],
    widths:[198,99,190,445,204,150,152,78,88], formats:{C:"0"}, ids:"IJ",
    guide:["按合计点数取最高档。","冰原单独计点。同类 GU 技能或含它的复合技能发动时，GU 优先。"] },
  { name:"工房珠子", key:"JewelCatalog", rows:jewels.map(([a,b,c,d,e,f,g,h,i])=>[a,b,c,i,d,e,f,g,h]),
    header:["珠子名称","单颗点数","技能树","制作素材（括号内为物品 ID）","孔数","工房页","适用提示","分类","物品 ID"],
    widths:[202,99,190,465,75,86,135,100,95], formats:{C:"+0;-0;0",F:"0",G:"0"}, ids:"J",
    guide:["孔数指占用的装备槽位。","按技能树查第一张表。单档技能需要 10 点，单颗加 5 点不够发动。"] },
  { name:"果实与歌姬券", key:"HuntItems", rows:cons,
    header:["道具名称","类型","本版效果","使用条件与叠加限制","原价（z）","物品 ID","GU 效果 ID"],
    widths:[218,99,300,415,103,94,164], formats:{F:"#,##0"}, ids:"GH",
    guide:["果实在任务中吃，再吃会替换上一种。","背包只带一种歌券，开局自动消耗一张。可与一种果实同时生效。"] }
];
const font = "Helvetica Neue", wb = Workbook.create({defaultFont:font});
const col = n => String.fromCharCode(66+n);
const lines = (txt,w) => Math.ceil([...String(txt??"")].reduce((sum,ch)=>sum+(ch.charCodeAt(0)>255?14.6:8.2),0)/(w-14));
for(const t of tabs){
  const sh=wb.worksheets.add(t.name), end=col(t.widths.length-1), n=5+t.rows.length;
  const range = r=>sh.getRange(r);
  sh.showGridLines=false;
  range("A1").format.columnWidth=2;
  for(const [i,w] of t.widths.entries())range(`${col(i)}1`).format.columnWidthPx=w;
  range(`B2:${end}${n}`).format.font={name:font,size:10,color:"#203648"};
  range(`B2:${end}${n}`).format.verticalAlignment="center";
  range("B1").format.rowHeight=6;
  range("B2").values=[["MHGU 1.4 复合珠子"]];
  range("B2").format.font={name:font,bold:true,size:14,color:"#143751"};
  range("D2:E2").values=[["Series Z 5.0 兼容版","数据来源：2026-12-21 雌伏格挡修复版"]];
  range("D2:E2").format.font={name:font,size:10,bold:true,color:"#006B67"};
  range(`B2:${end}2`).format.borders={bottom:{style:"thin",color:"#9CCBC8"}};
  range("B2").format.rowHeight=27;
  range("B3").values=[[t.name]];
  range("B3").format.font={name:font,size:10,bold:true,color:"#006B67"};
  range("D3:E3").values=[t.guide];
  range("D3:E3").format.font={name:font,italic:true,size:10,color:"#435E70"};
  range("D3:E3").format.wrapText=true;
  range("B3").format.rowHeight=26;
  range("B4").format.rowHeight=5;
  const bounds=`B5:${end}${n}`;
  range(bounds).values=[t.header,...t.rows];
  const table=sh.tables.add(bounds,true,t.key);
  table.style="TableStyleLight1";
  table.showFilterButton=true;
  table.showBandedRows=false;
  range(`B5:${end}5`).format={fill:"#D4EAE9",font:{name:font,bold:true,size:10,color:"#103E4A"},horizontalAlignment:"center",verticalAlignment:"center",rowHeight:25};
  const body=range(`B6:${end}${n}`);
  body.format.wrapText=true;
  body.format.horizontalAlignment="left";
  body.format.rowHeight=22;
  for(const [index,r] of t.rows.entries()){
    const rr=range(`B${index+6}:${end}${index+6}`);
    if(index%2===1)rr.format.fill="#F1F7FA";
    const h=Math.max(1,...r.map((s,j)=>lines(s,t.widths[j])));
    if(h>1)rr.format.rowHeight=6+16*h;
  }
  range(`B6:B${n}`).format.font={name:font,bold:true,size:10,color:"#143A56"};
  range(`C6:C${n}`).format.font={name:font,bold:true,size:10,color:"#006B67"};
  for(const [c,pattern] of Object.entries(t.formats)){
    const cells=range(`${c}6:${c}${n}`);cells.setNumberFormat(pattern);cells.format.horizontalAlignment="right";
  }
  for(const c of t.ids){const ids=range(`${c}6:${c}${n}`);ids.setNumberFormat("@");ids.format.font.color="#536D7D";ids.format.horizontalAlignment="right";}
  sh.freezePanes.freezeRows(5);sh.freezePanes.freezeColumns(2);
}
wb.recalculate();
await fs.mkdir(dest,{recursive:true});
const file=`${dest}/MHGU1.4-复合珠子-SeriesZ5兼容-正式版技能效果表-20261221.xlsx`;
await (await SpreadsheetFile.exportXlsx(wb)).save(file);
const book=await SpreadsheetFile.importXlsx(await FileBlob.load(file));
for(const [i,t] of tabs.entries()){
  const sh=book.worksheets.getItemAt(i);assert.equal(sh.name,t.name);
  assert.deepEqual(sh.getRangeByIndexes(4,1,t.rows.length+1,t.header.length).values,[t.header,...t.rows]);
  const check=await book.inspect({kind:"table",sheetId:t.name,range:`B5:${col(t.header.length-1)}7`,include:"values,formulas",tableMaxRows:3,tableMaxCols:4,maxChars:520});
  console.log(t.name,t.rows.length,check.ndjson.slice(0,450));
  const preview=await wb.render({sheetName:t.name,range:`A1:${col(t.header.length-1)}12`,scale:1,format:"png"});
  await fs.writeFile(`${tmp}/${t.key}.png`,new Uint8Array(await preview.arrayBuffer()));
}
console.log((await book.inspect({kind:"match",searchTerm:"#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!",options:{useRegex:true,maxResults:5},summary:"error scan"})).ndjson);
console.log(file);
