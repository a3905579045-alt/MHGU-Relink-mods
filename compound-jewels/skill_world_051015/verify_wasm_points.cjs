// Exercise the shipping module through the public rm ABI. All guest memory and files are disposable buffers.
const assert = require('node:assert/strict'), fs = require('node:fs'), {crc32} = require('node:zlib');
const dir = process.argv[2], rolls = JSON.parse(fs.readFileSync(dir+'/../rolls.json'));
const wasm = new WebAssembly.Module(fs.readFileSync(dir+'/points.wasm'));
const imports = WebAssembly.Module.imports(wasm);
assert(imports.every(x => x.module==='rm' && x.kind==='function' && x.name.startsWith('rm_')));
const guest=Buffer.alloc(64<<20), base=0x200000;
fs.readFileSync(0).copy(guest,base);
const set=(p,n)=>guest.writeUInt32LE(n>>>0,p), get=p=>guest.readUInt32LE(p);
const mgr=0x2000000, table=mgr+100, deco=mgr+300, src=mgr+500, state=mgr+0x30000, buf=state+0x1000;
const chest=0x2400000,bag=chest+30000, file='save_0/frontier-rm-0-0.bin';
set(mgr+28,table);set(mgr+44,deco);set(deco+100,7513);set(table+100,2991);set(table+108,src);set(src,base+0x173ed80);
set(state+40,buf);set(buf,198);guest[buf+4]=1;set(buf+16,28);set(buf+20,28+1178000);
const stamp=crc32(guest.subarray(buf+28,buf+28+1178000));
function snapshot(rows) {
    let b=Buffer.alloc(22+9*rows.length); b.write('FS04'); b.writeUInt32LE(1,5); b.writeUInt32LE(stamp,9); b[17]=rows.length;
    rows.forEach(([id,skill,val,extra,key],i)=>{
        const p=18+9*i; b.writeUInt16LE(id,p);b[p+2]=skill;b[p+3]=val;b[p+4]=extra;b.writeUInt32LE(key,p+5);
    });
    b.writeUInt32LE(crc32(b.subarray(0,-4)),b.length-4);return b;
}
function test(failHook,brokenAsset) {
    let mem,api,heap=0x2600000,logs=[],patches=new Set(),callbacks=new Map(),id=0,files=new Map(),tx=null;
    const args=[], str=(p,n)=>mem.toString('utf8',p,p+n);
    function hook(p,n) {
        let name=str(p,n);assert.equal(typeof api[name],'function',name);
        if(name===failHook)return -1;
        callbacks.set(++id,name);return id;
    }
    const assets=new Map(['levels.bin','recipes.bin'].map(k=>[k,fs.readFileSync(dir+'/'+k)]));
    if(brokenAsset) assets.get(brokenAsset)[7]^=1;
    const rm=Object.fromEntries(imports.map(({name})=>[name,()=>assert.fail(name)]));
    Object.assign(rm,{
        rm_log:(level,p,n)=>logs.push(str(p,n)),rm_notify:()=>{},rm_game_base:()=>base,
        rm_guest_alloc:n=>{const p=heap;heap+=(n+63)&~63;assert(heap<guest.length);return p},
        rm_asset_size:(p,n)=>assets.get(str(p,n)).length,
        rm_asset_read:(p,n,d,l)=>assets.get(str(p,n)).copy(mem,d,0,l),
        rm_guest_read_bytes:(a,p,n)=>{assert(n<=4096);assert.equal(guest.copy(mem,p,a,a+n),n);return 0},
        rm_guest_write_bytes:(a,p,n)=>{assert(n<=4096);assert.equal(mem.copy(guest,a,p,p+n),n);return 0},
        rm_hook_add_addr:(a,s,q,p,n)=>{
            if(str(p,n)==='draw_gear') assert.deepEqual([a,s],[base+0x5c1fa4,3],'draw after legacy box menus repaint the left column');
            return hook(p,n);
        },
        rm_hook_add:(k,l,s,q,p,n)=>hook(p,n),rm_event_add:(k,l,q,p,n)=>hook(p,n),
        rm_hook_remove:k=>{assert(callbacks.delete(k));return 0},rm_patch_remove:k=>{assert(patches.delete(k));return 0},
        rm_patch_add:(a,p,n)=>{assert(n>0 && n<=64);patches.add(++id);return id},
        rm_romfs_exists:()=>0,rm_call_arg:(c,i)=>args[c]?.[i]??0,
        rm_save_tx_status:()=>tx===null?-1:0,rm_save_tx_recover:()=>1,
        rm_save_exists:(p,n)=>+files.has(str(p,n)),rm_save_read:(p,n,d,l)=>files.get(str(p,n)).copy(mem,d,0,l),
        rm_save_tx_begin:()=>{assert(!tx);tx=new Map(files);return 1},
        rm_save_tx_write:(p,n,d,l)=>{let name=str(p,n);assert(!tx.has(name));tx.set(name,Buffer.from(mem.subarray(d,d+l)));return 1},
        rm_save_tx_delete:(p,n)=>+tx.delete(str(p,n)),rm_save_tx_commit:()=>{files=tx;tx=null;return 1},
        rm_call_next:c=>{
            if(c===1){
                const step=get(state+60);
                if(step===14){api.load_box(2);api.load_bag(3);set(state+60,17)}
                else if(step===18){api.save_box(2);api.save_bag(3);set(state+60,21)}
                else {assert.equal(step,21);guest[state+108]=1;set(state+60,24)}
            } else {assert(c===2 || c===3);assert.equal(get(args[c][0]+26),0,'must mask before GU save')}
            return 0;
        }
    });
    api=new WebAssembly.Instance(wasm,{rm}).exports;mem=Buffer.from(api.memory.buffer);
    if(brokenAsset) {assert.notEqual(api.rmod_init(),0);assert.equal(callbacks.size,0);return}
    assert.equal(api.rmod_init(),0);args.push([mgr],[state],[chest],[bag]);api.registry(0);
    if(failHook){assert.deepEqual([...callbacks.values()],['registry']);assert.equal(patches.size,0);assert.equal(get(table+108),src);return}
    assert.equal(patches.size,338);assert.equal(get(table+100),0xc402);assert(logs.includes('GU skills ready (WASM)'));
    assert([...callbacks.values()].includes('draw_gear'));
    let hooks=callbacks.size;api.registry(0);assert.equal(callbacks.size,hooks);
    function load(rows) {
        files.clear();files.set(file,snapshot(rows));set(state+56,1);set(state+60,14);api.save_state(1);
        return logs.at(-1);
    }
    for(let i=0;i<rolls.length;i+=96) assert.equal(load(rolls.slice(i,i+96)),'Frontier: slot=0 snapshot='+stamp);
    let cb=[1001,6,1,0,15<<16|1];
    for(let bad of [[cb,cb],[[1001,6,2,0,0]],[[1001,6,1,0,2<<16|1]],[[65535,1,1,0,0]],Array(4).fill([365,1,3,0,65537])])
        assert.match(load(bad),/invalid sigil/);
    // Real FS04 entries: same weapon/plan with different rolls, a spare, and another model.
    const gs=65537, other=65538;
    const old=[[308,57,2,10,gs],[308,74,3,15,gs],[308,57,3,12,gs],
               [308,57,2,11,other],[365,1,8,0,other],[367,4,5,0,other],[365,1,6,0,0]];
    const fixed=old.map((row,i)=>i===1||i===2?[...row.slice(0,4),0]:row);
    load(old);
    assert.equal(logs.at(-1),'Sigil: recovered duplicates=2');
    assert.deepEqual(files.get(file),snapshot(old),'no automatic writes on load');
    set(state+56,2);set(state+60,18);api.save_state(1);api.save_state(1);
    const migrated=files.get('save_0/frontier-rm-0-1.bin');
    assert.deepEqual(migrated.subarray(17,-4),snapshot(fixed).subarray(17,-4));
    assert.deepEqual(files.get(file),snapshot(old));
    set(state+56,1);set(state+60,14);api.save_state(1);
    assert.equal(logs.at(-1),'Frontier: slot=0 snapshot='+stamp,'old generation must not trigger another recovery');
    assert.equal(load([cb]),'Frontier: slot=0 snapshot='+stamp);
    set(chest+26,3303|3<<16);set(bag+26,16235|2<<16);
    for(let seq=2;seq<=4;seq++) {
        set(state+56,2);set(state+60,18);api.save_state(1);api.save_state(1);
        assert.equal(get(chest+26),3303|3<<16);assert.equal(get(bag+26),16235|2<<16);
        assert.equal(files.size,2);assert.equal(logs.at(-1),`Frontier: saved slot=0 seq=${seq} stamp=${stamp}`);
        const b=[...files.values()].find(x=>x.readUInt32LE(5)===seq);
        assert.equal(b.readUInt32LE(b.length-4),crc32(b.subarray(0,-4)));assert.deepEqual(b.subarray(-14,-4),snapshot([cb]).subarray(-14,-4));
        set(chest+26,0);set(bag+26,0);set(state+56,1);set(state+60,14);api.save_state(1);
        assert.equal(get(chest+26),3303|3<<16);assert.equal(get(bag+26),16235|2<<16);
    }
    guest[buf+28]=1;set(state+60,14);api.save_state(1);assert.match(logs.at(-1),/no matching RM snapshot/);
    api.detach_items(4); // a non-owner cannot tear down the table
    assert.equal(get(table+100),0xc402);args[4]=[table];api.detach_items(4);assert.equal(get(table+108),src);
}
test(null,'levels.bin');test(null,'recipes.bin');test('hit_settle');test();
console.log(JSON.stringify(imports.map(x=>x.name)));
