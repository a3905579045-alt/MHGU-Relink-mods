-- Frontier item service: use the RM asset registry and RM-owned guest memory, never an NRO.
local g=require('gu')
local read,write,u32,u16,byte=g.read,g.write,g.u32,g.u16,g.byte
local hook,around,global,call=g.hook,g.around,g.global,g.call
local data=assert(rm.asset_read('levels.bin',512*1024))
local magic,count,pos=string.unpack('<c4I2',data)
assert(magic=='FRM2' and count==543 and g.crc(data:sub(1,-5))==string.unpack('<I4',data,-4),'invalid item registry')
local vt=g.base+0x173ed80
local limit=0xc402 -- inclusive ARM cmp against (u16)(id-1) <= 0xc400
local valid,owned,acquired={},{},{}
local n=0
for i=1,count do
    local id=string.unpack('<I4',data,pos+4)
    assert(id>=2991 and id<limit and not valid[id])
    valid[id]=pos
    -- The last 29 rows are standalone smithy fallbacks, not our IDs in a shared inventory.
    if id<=16235 then owned[id]=true;n=n+1 end
    pos=pos+52
    for j=1,4 do
        local s
        s,pos=string.unpack('z',data,pos)
        assert(#s>0 and #s<1024)
    end
end
assert(pos==#data-3 and n==514)
local rows,orig,obj
local function standalone()
    rows=assert(rm.guest_alloc(8+56*limit))+8
    local strings=assert(rm.guest_alloc(#data))
    write(strings,data)
    write(rows-8,string.pack('<I4I4',56,limit))
    local blank=string.pack('<I4',vt)..string.rep('\0',52)
    local names={}
    for i=2991,limit-1,72 do write(rows+56*i,blank:rep(math.min(72,limit-i))) end
    for id,pos in pairs(valid) do
        write(rows+56*id,string.pack('<I4',vt)..data:sub(pos,pos+51))
        pos=pos+52
        for j=0,3 do
            names[id*4+j]=strings+pos-1
            pos=data:find('\0',pos,true)+1
        end
    end
    hook(0x19222c,rm.BEFORE,function(c)
        if g.arg(c)==obj and u32(obj+108)==rows then
            g.put(obj+108,orig);g.put(obj+100,2991);obj=nil
        end
    end)
    around(0xb84114,function(_,msg,index)
        if index<5982 or index>=2*limit or msg==0 or msg~=global(0x18583ac) then return end
        local sys=global(0x188ca48)
        local trad=sys~=0 and byte(sys+165)==7
        return names[(index//2)*4+(index%2)+(trad and 2 or 0)]
    end)
    -- Keep custom IDs outside the fixed 2991-bit GU discovery map.
    for op,off in ipairs{0x1943d4,0x194408,0x19443c} do
        around(off,function(_,mgr,id)
            if id<2991 then return end
            if op==3 then return acquired[id] and 1 or 0 end
            if valid[id] then acquired[id]=op==1 or nil end
            return mgr
        end)
    end
    hook(0x194460,rm.BEFORE,function() for id in pairs(acquired) do acquired[id]=nil end end)
    -- GU sorts into a preview and commits later. Its native scratch counters only have 3000 entries.
    around(0x199ae4,function(_,box)
        local size=call(0x198f04)
        if size==0 or size>2300 then return 0 end
        local orig=read(box+26,size*4)
        local totals,custom={},false
        for p=1,#orig,4 do
            local id,n=string.unpack('<I2I2',orig,p)
            if id>=2991 then custom=true end
            if id~=0 and n~=0 then totals[id]=(totals[id] or 0)+n end
        end
        if not custom then return end
        local stacks={}
        for id,n in pairs(totals) do
            local key=id<limit and u16(rows+id*56+16) or 65535
            while n>0 and #stacks<=size do
                stacks[#stacks+1]={key,math.min(n,99),id}
                n=n-99
            end
        end
        table.sort(stacks,function(a,b)
            if a[1]~=b[1] then return a[1]<b[1] end
            if a[2]~=b[2] then return a[2]>b[2] end
            return a[3]<b[3]
        end)
        if #stacks<=size then
            for j,s in ipairs(stacks) do stacks[j]=string.pack('<I2I2',s[3],s[2]) end
            orig=table.concat(stacks)..string.rep('\0',(size-#stacks)*4)
        end
        write(box+9226,orig);write(box+18426,string.rep('\xff',size*2))
        return 0
    end)
    g.patches('facility')
end

local initialized
local function register(mgr)
    local items,decorations=u32(mgr+28),u32(mgr+44)
    assert(items~=0 and decorations~=0 and u32(decorations+100)==7513,'level resource layer unavailable')
    local src,size=u32(items+108),u32(items+100)
    if src==rows then return end
    assert(src~=0 and u32(src)==vt,'invalid item table')
    -- At mod init the RomFS index does not exist yet. Here the old SDK has finished its scan.
    local split=rm.romfs_exists('nativeNX/plugins/mhgu-sdk.nro')
    if split then
        assert(size>16235 and size<=65536,'legacy SDK did not load the RM item manifest')
        for id in pairs(owned) do
            local p=valid[id]
            assert(read(src+id*56+4,52)==data:sub(p,p+51),'conflicting or missing RM item '..id)
        end
    else
        assert(size==2991,'unknown item table owner')
        if not initialized then standalone() end
        obj,orig=items,src
        write(rows,read(orig,2991*56))
        g.put(items+108,rows);g.put(items+100,limit)
    end
    if not initialized then
        require('storage')(valid,acquired,owned,split)
        initialized=true
    end
    rm.log('info',split and 'Frontier registry: split, 514 RM items, legacy SDK table, 7513 decoration rows'
        or 'Frontier registry: 543 items, 7513 decoration rows')
end
hook(0x19355c,rm.AFTER,function(c)
    if not rm.mod_loaded('gu-levels') then return end
    local ok,err=pcall(register,g.arg(c))
    if ok then
        -- AFTER only changes RM's copy of this argument, never the game registers or result.
        assert(rm.call_set_arg(c,3,g.registry_ready))
    else
        rm.log('error','Frontier registry: '..tostring(err))
        rm.notify('边境 SDK','道具表冲突或缺失，请退出并检查旧珠子包和 SDK 版本，不要保存。')
    end
end)
