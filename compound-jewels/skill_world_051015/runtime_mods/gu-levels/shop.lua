local config=require('rules')
local g,registered=require('gu'),require('hunt').registered
local call,byte,u16,u32,global,hook,around=g.call,g.byte,g.u16,g.u32,g.global,g.hook,g.around
local ticket=16235
local function draw(m,n)
    local r
    repeat r=call(0x1c8b00,m) until r<0xffffffff-0xffffffff%n
    return r%n
end
hook(0x1ab030,rm.AFTER,function(c)
    local result,m=g.arg(c),global(0x185a270)
    local slots=u32(result+360)
    if m==0 or byte(m+192)~=2 or slots==0 or u32(result+364)~=48 then return end
    local empty,pool={},{}
    for j=0,47 do
        local p=slots+4*j
        if u16(p)>=16101 and u16(p)<=16131 then return end
        if u32(p)==0 and #empty<2 then empty[#empty+1]=p end
    end
    if #empty==0 then return end
    for id=16101,16131 do if registered(id) then pool[#pool+1]=id end end
    if #pool==0 then return end
    for i=1,math.min(#empty,draw(m,100)<3 and 2 or 1) do
        local id=pool[1+draw(m,#pool)]
        g.put(empty[i],65536+id);rm.log('info','FZ: MonNyan fruit '..id)
    end
end)
local trade=require('trade')
local stock,pay=trade.stock,trade.pay
local function offered(id) return id>=16201 and id<=16234 end
local function exchange(owner,id,commit)
    local mode=u16(owner+132)
    if not offered(id) or mode~=0 and mode~=2 or global(0x18584b8)==0 or global(0x1858438)==0 or not registered(id) then return 32 end
    local capacity=call(0x54fe48,id,mode)
    if capacity==0 or capacity>=0x80000000 then return 32 end
    if not registered(ticket) then return 32 end
    local bag,box=stock(ticket)
    local waived=config.free and g.material_patch()
    if not waived and bag+box<1 then return 4 end
    if commit then
        if not pay(waived and {} or {{ticket,1,bag,box}},id,mode,false) then return 32 end
        rm.log('info','FZ: exchanged song '..id..(waived and ' free' or ''))
    end
    return 0
end
around(0x72fa18,function(_,owner,id) if offered(id) then return 0 end end)
around(0x72fb04,function(_,owner,id,n) if offered(id) then return n==1 and exchange(owner,id,false) or 32 end end)
local msg=assert(rm.guest_alloc(256))
hook(0x72f67c,rm.AFTER,function(c)
    local o=g.arg(c)
    local slot=byte(o+73)
    local row=o+1200+12*slot
    if slot<8 and u16(row+2)==4 and offered(u16(row+4)) then
        local sys=global(0x188ca48)
        local text=sys~=0 and byte(sys+165)==7 and '請選擇要購買的道具。\r\n<COL FF0000FF>（票數不足）</COL>' or '请选择要购买的道具。\r\n<COL FF0000FF>（票数不足）</COL>'
        g.write(msg,text..'\0');call(0x65e5bc,4,0,1,14,0,1,msg)
    end
end)
around(0x72e294,function(_,o)
    local id,input=u16(o+166),global(0x188c670)
    if byte(o+5)~=4 or not offered(id) or byte(o+136)~=0 or input==0 or u32(input+27644)&0x6000~=0x2000 then return end
    local slot=byte(o+73)
    local ok=slot<8 and u16(o+1204+slot*12)==id and u16(o+1662)==1 and exchange(o,id,true)==0
    g.write(o+1660,'\0');g.put(o+1672,0);g.put(o+160,1);g.write(o+5,'\1')
    call(0x65cbc4,o,4);call(0x54ecc0,o+60,0);call(0x72f67c,o);call(0x72f13c,o);call(0x54f260,0,ok and 10 or 3)
    return 0
end)
hook(0x72ef60,rm.AFTER,function(c)
    local o=g.arg(c)
    local t,n,mode=u32(o+152),u16(o+80),u16(o+132)
    if rm.call_result(c)~=1 or t==0 or u32(t+100)~=73 or n<8 or n>73 or byte(o+74)~=8 or mode~=0 and mode~=2 then return end
    local function append(id,idx)
        if registered(id) then g.half(o+174+2*n,id);g.half(o+686+2*n,idx);n=n+1 end
    end
    for id=16201,16234 do append(id,73+id-16201) end
    call(0x54ee34,o+60,n,3)
end)
local recipes=assert(rm.asset_read('recipes.bin',8192))
assert(#recipes==(config.orders-242)*24 and g.crc(recipes)==config.crc,'unexpected smithy recipes')
local unlocks=require('unlocks')
assert(#unlocks.orders==config.orders-242)
-- Only the monster SDK can resolve custom IDs: stock GU aliases missing quests to bit zero.
local custom=rm.romfs_exists('nativeNX/plugins/mhgu-sdk.nro')
-- In 6-mh4u-monsters the G4 serpent is Shah, not the 5.3 Dalamadur. Keep the old bill if payable.
local shah,selected
if custom and rm.romfs_exists('nativeNX/table/item/dalamadur.json') then
    local manifest=rm.romfs_read('nativeNX/table/quest/dalamadur.json',32768)
    if manifest and manifest:find('"quest_id"%s*:%s*14000007%f[^%d]') then
        for pos=1,#recipes,24 do
            local id,idx=string.unpack('<I2I2',recipes,pos)
            if id==3317 then
                local r=recipes:sub(pos,pos+23)
                local p=assert(r:find(string.pack('<I2I2I2I2',41372,2,41371,1),9,true))
                shah={idx=idx,offset=(p-9)//2,alt=r:sub(1,p-1)..string.pack('<I2I2I2I2',41381,2,41380,1)..r:sub(p+8)}
            end
        end
    end
end
local function select_serpent(t)
    selected=nil
    local rows,mgr=u32(t+108),global(0x18583a8)
    if rows==0 or mgr==0 or global(0x18584b8)==0 or global(0x1858438)==0 then return end
    local row=rows+20*shah.idx
    if u16(row+4)~=3317 then return end
    local p=row+8+shah.offset
    local old,new=string.pack('<I2I2',41372,41371),string.pack('<I2I2',41381,41380)
    local current=g.read(p,4)
    if current~=old and current~=new then return end
    for _,id in ipairs{41381,41380} do
        local item=call(0x194228,mgr,id)
        if item==0 or u32(item+8)~=id then return end
    end
    local a,b=stock(41372)
    local c,d=stock(41371)
    if a+b<2 or c+d<1 then selected=shah.alt end
    local pair=selected and new or old
    if pair~=current then g.write(p,pair) end
    rm.log('info','GU recipe 3317: '..(selected and '41381 x2 + 41380 x1' or '41372 x2 + 41371 x1'))
end
local function cleared(group)
    local save=global(0x1897f78)
    if not custom or save==0 or global(0x188ad90)==0 then return false end
    for _,qid in ipairs(unlocks.quests[group]) do
        if call(0x523da4,save+1068,qid)==1 then return true end
    end
    return false
end
hook(0x6f2db0,rm.AFTER,function(c)
    local o=g.arg(c)
    local t=u32(o+7960)
    if t==0 or u32(t+100)~=config.orders then return end
    -- Keep the native material-discovery rows. Rebuild only the appended 6-byte order refs.
    local n=u16(o+98)
    if n>config.orders then return end
    local refs=n>0 and g.read(o+204,6*n) or ''
    local first=1
    while first<=#refs and string.unpack('<I2',refs,first)<242 do first=first+6 end
    local native=(first-1)//6
    if native>242 then return end
    if shah then select_serpent(t) end
    local seen,rows={},{}
    for i,group in ipairs(unlocks.orders) do
        if seen[group]==nil then seen[group]=cleared(group) end
        if seen[group] then rows[#rows+1]=string.pack('<I2BBI2',241+i,0,255,0) end
    end
    if #rows>0 then g.write(o+203+first,table.concat(rows)) end
    g.half(o+98,native+#rows)
    rm.log('info',('GU jewels: native=%d unlocked=%d/%d'):format(native,#rows,#unlocks.orders))
end)
local function order(o,cursor)
    local slot=byte(o+cursor)
    if slot>=8 then return false end
    local row=o+10452+48*slot
    local id,idx=u16(row+2),u16(row+4)
    if not (id>=2991 and id<=3330 or id>=10044 and id<=10150) then return nil end
    if idx<242 or idx>=config.orders or u16(row)~=0 then return false end
    local start=(idx-242)*24+1
    local r=id==3317 and selected or recipes:sub(start,start+23)
    if r~=g.read(row+2,4)..g.read(row+16,20) or not cleared(unlocks.orders[idx-241]) then return false end
    if g.material_patch() then
        if not config.free then return false end
        return r:sub(1,8)..string.rep('\0',16)
    end
    return r
end
local function make(r)
    local item,_,price=string.unpack('<I2I2I4',r)
    local player,chest=global(0x1897f78),global(0x1858438)
    if player==0 or chest==0 or global(0x18584b8)==0 or u32(player+36)<price or call(0x199830,chest,item)==0 then return false end
    local bill={}
    for i=9,21,4 do
        local id,n=string.unpack('<I2I2',r,i)
        if id~=0 then
            local a,b=stock(id)
            if a+b<n then return false end
            bill[#bill+1]={id,n,a,b}
        end
    end
    return pay(bill,item,2,price)
end
around(0x6f5064,function(_,o)
    if byte(o+5)==0 and u32(o+108)&0x6000==0x2000 and order(o,8049)==false then call(0x54f260,0,3);return 0 end
end)
around(0x6fdf14,function(_,o)
    local r=order(o,68)
    if r==nil then return end
    call(0x54f260,0,r and make(r) and 10 or 3);return 0
end)
rm.log('info','FZ: ticket shop 16235')
