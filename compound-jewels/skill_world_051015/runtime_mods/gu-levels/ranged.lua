-- Only the local release owns the extra coating. Additional arrows inherit its payment.
local g,h,b=require('gu'),require('hunt'),require('combat')
local u32,u16,byte,call,arg,hook=g.u32,g.u16,g.byte,g.call,g.arg,g.hook
local function gun() return b.kind()==4 or b.kind()==6 end
local function rapid(a) return b.live(a) and (h.has(349) or h.has(354)) end
local function row(a)
    local rows,id=u32(h.current().e+1060),u32(a+11128)
    if byte(a+11136)<50 and id<74 and rows~=0 then return byte(rows+12*id+4) end
    return 0
end
hook(0x2fec70,rm.AFTER,function(c)
    local a=arg(c)
    if rapid(a) and gun() and row(a)&1~=0 then
        local n=byte(a+11140)
        if n>0 and n<=13 then g.write(a+11140,string.char(2*n)) end
    end
end)
local siege
for _,off in ipairs{0x1182604,0x11828d0} do
    hook(off,rm.AROUND,function(c)
        local old,a=siege,arg(c)
        siege=rapid(a) and b.kind()==4 and a
        g.next(c);siege=old
    end)
end
hook(0xe1118,rm.AFTER,function(c)
    if siege and row(siege)&5==5 then assert(rm.call_set_result(c,math.min(32767,rm.call_result(c)*2))) end
end)
local function saved(a)
    return b.live(a) and h.has(350) and u16(a+0x2522)%100<30
end
local kneeling
hook(0x1187aec,rm.AROUND,function(c)
    local old=kneeling;kneeling=arg(c);g.next(c);kneeling=old
end)
g.around(0x2ad4f4,function(_,a,n)
    if n~=0xffffffff or not saved(a) or not gun() then return end
    if call(0x3a5ed0,g.global(0x188ad90),5,1)~=0 or call(0x2fef48,a,byte(a+11136))==100 then return end
    if kneeling==a and g.i16(a+0x3326)>0 then g.half(a+0x3326,u16(a+0x3326)+1) end
    return a+0x2b80
end)
-- The same GU roll is used by magazine and inventory, so level 1 cannot proc on a level 2 miss.
g.around(0x3016f0,function(_,a,id,n)
    if n==0xffffffff and saved(a) and (gun() or b.kind()==10) then return 1 end
end)
hook(0x11b7674,rm.BEFORE,function(c)
    if rapid(arg(c)) and b.kind()==10 and arg(c,1)<256 then assert(rm.call_set_arg(c,1,arg(c,1)|0x80000000)) end
end)
hook(0x11b88cc,rm.AROUND,function(c)
    local a=arg(c)
    if not rapid(a) or b.kind()~=10 then g.next(c);return end
    local p=a+0x2b74
    local elapsed=g.float(p)
    if not (elapsed>0 and elapsed<65536) then g.next(c);return end
    local scaled=elapsed/0.85
    local nextFrame=math.floor(scaled)+1
    if string.unpack('<f',string.pack('<f',nextFrame*0.85))<=elapsed then scaled=nextFrame end
    g.write(p,string.pack('<f',scaled));g.next(c);g.write(p,string.pack('<f',elapsed))
end)
local release
hook(0x4784b8,rm.AROUND,function(c)
    local shot=arg(c,1)
    if shot==0 or u32(shot)~=g.base+0x17619e8 or u32(shot+4)~=52 or u16(shot+20)~=0 or byte(shot+16)==4 then g.next(c);return end
    local a,k=u32(shot+12),u32(shot+28)
    if not b.live(a) or b.kind()~=10 or not h.has(347) or k>11 then g.next(c);return end
    local old=release;release={a=a,k=k};g.next(c);release=old
end)
hook(0x11b7af4,rm.BEFORE,function(c)
    local r=release
    if not r or arg(c)~=r.a or arg(c,2)~=r.k or arg(c,5)==4 then return end
    if r.paid==nil then
        r.paid=false
        local vt=u32(r.a)
        local check=u32(vt+440)
        if call(check-g.base,r.a,check,0x2000,0)~=0 then return end
        local p=call(0x287fec,r.a,byte(r.a+11136),0)
        local id=r.k==11 and 254 or 208+r.k
        if p==0 or u16(p)~=id or u16(p+2)<2 then return end
        local n=u16(p+2)
        call(u32(vt+864)-g.base,r.a,id,-1,1,0)
        r.paid=u16(p)==id and u16(p+2)==n-1
    end
    if r.paid then assert(rm.call_set_arg(c,2,r.k+256)) end
end)
