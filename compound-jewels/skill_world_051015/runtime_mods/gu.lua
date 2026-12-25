-- GU 1.4.0, Lua 5.4. Loaded independently in the two Runtime Mod states.
assert(rm.api_version()==1 and rm.guest_alloc and rm.save_tx_begin and rm.romfs_read and rm.guest_call and rm.call_set_arg,
       'Need Phase 4 Runtime Mods (7189d433 or newer), Lua 5.4')
local base=rm.game_base()
local function read(p,n)
    if n<=4096 then return (assert(rm.guest_read_bytes(p,n))) end
    local data={}
    for i=0,n-1,4096 do data[#data+1]=assert(rm.guest_read_bytes(p+i,math.min(4096,n-i))) end
    return table.concat(data)
end
local function write(p,s)
    for i=1,#s,4096 do assert(rm.guest_write_bytes(p+i-1,s:sub(i,i+4095))) end
end
local function u32(p) return (assert(rm.guest_read_u32(p))) end
local function put(p,v) assert(rm.guest_write_u32(p,v)) end
local function u16(p) return (string.unpack('<I2',read(p,2))) end
local function i16(p) return (string.unpack('<i2',read(p,2))) end
local function byte(p) return read(p,1):byte() end
local function half(p,v) write(p,string.pack('<I2',v&65535)) end
local function float(p) return (string.unpack('<f',read(p,4))) end
local function global(off) return u32(base+off) end
local function call(off,...) return (assert(rm.guest_call(base+off,...))) end
local function hook(off,phase,fn) assert(rm.hook(base+off,phase,0,fn)) end
local function arg(c,i) return (assert(rm.call_arg(c,i or 0))) end
local function nextcall(c)
    local _,err=rm.call_next(c)
    assert(not err,err)
    return (assert(rm.call_result(c)))
end
local function around(off,fn)
    hook(off,rm.AROUND,function(c)
        local v=fn(c,arg(c),arg(c,1),arg(c,2))
        if v==nil then nextcall(c) else assert(rm.call_skip(c,v)) end
    end)
end
local crc={}
for i=0,255 do
    local v=i
    for j=1,8 do v=(v>>1)~((v&1)==1 and 0xedb88320 or 0) end
    crc[i]=v
end
local function crc32(s)
    local h=0xffffffff
    for i=1,#s do h=(h>>8)~crc[(h~s:byte(i))&255] end
    return h~0xffffffff
end
local function patches(name)
    local list=require(name)
    for _,row in ipairs(list) do
        local p,hash,s=table.unpack(row)
        assert(crc32(read(base+p,#s))==hash,('GU version/patch conflict at +%x'):format(p))
    end
    for _,row in ipairs(list) do assert(rm.patch_add(base+row[1],row[3],name)) end
    rm.log('info',name..': '..#list..' managed patches')
end
local function hunter()
    local m,scene=global(0x1885b58),global(0x188ca48)
    if m==0 or scene==0 or byte(m+40028)~=0 then return end
    local slot=u32(scene+48)
    if slot>=4 then return end
    local a=u32(m+28+slot*4)
    if a==0 or u32(a+5068)&1==0 then return end
    local e=u32(a+5060)
    if e~=0 and u32(e+332)~=15 and u32(e+396)~=0 then return a,e,u32(e+396) end
end
local function material_patch()
    return global(0x54fec0)~=0xe0800005 or crc32(read(base+0x54ff2c,256))~=0x90dc0b9e
        or crc32(read(base+0x6fdf1c,120))~=0x1ff0eb4b
end
return {hunter=hunter,material_patch=material_patch,registry_ready=0x46524d32,base=base,read=read,write=write,u32=u32,put=put,u16=u16,i16=i16,byte=byte,half=half,float=float,
    global=global,call=call,hook=hook,arg=arg,next=nextcall,around=around,crc=crc32,patches=patches}
