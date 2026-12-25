-- SnS sigil 63/1. Wave parameters: mhgu-mods bb7437a2, sword-shield-extreme (MIT).
-- Use GU's own sword and Round Force shape groups, never a plugin HTS.
local g,moves=require('gu'),require('moves')
local key,live
local line,ring={count=1},{count=8}
local function clear(w)
    if w.owner then
        g.write(w.hit+5,'\0')
        if w==ring then -- Only the first half owns an HTS reference.
            g.write(w.hit+256+5,'\0');g.put(w.hit+256+132,0)
        end
        g.call(0x1688c8,w.hit) -- drop the reference retained by 168960
        w.owner=nil
    end
end
local function hunter()
    local a,e=g.hunter()
    if a and g.u32(e+332)==1 and g.byte(e+1236)==1 and g.u16(e+28)&31==8 and (2<<16|g.u16(e+30))==key
        and live(a,0x174a354) then return a end
end
-- Reuse the local hunter's loaded GU Round Force flash. No effects archive or fixed bank number.
local function flash(a,w,yaw)
    local m,bank=g.global(0x188a0d4),g.u32(a+13068)
    if m==0 or bank==0 or g.global(0x2126f48)==0 then return end
    local id=g.u32(bank+4)
    if id>=g.u32(m+92) then return end
    local unit=g.call(0x3288c4,416,16)
    if unit==0 then return end
    g.call(0x328900,unit)
    local p=unit+128
    g.put(p+4,0x4000001a);g.put(p+12,1);g.write(p+70,'\3\4')
    g.write(p+32,string.pack('<fff',0,yaw*180/math.pi,0))
    g.write(p+48,string.pack('<fff',0.60,0.60,0.60))
    g.write(p+176,string.pack('<fff',w.x+100*w.dx,w.y,w.z+100*w.dz))
    if g.call(0x3267d0,m,unit,id,1,840,0)==0 then g.call(g.u32(g.u32(unit)+4)-g.base,unit) end
end
-- Launch on the first expanded blade frame, even on a miss. No shape on cancelled startup.
g.hook(0x1696fc,rm.AFTER,function(c)
    moves.expand(c)
    if not key then return end
    local blade=g.arg(c)
    if g.byte(blade+16)~=0 then return end
    local group,count=g.u32(blade+136),rm.call_result(c)
    local w
    if group==0 and count==1 then w=line
    elseif group>=10 and group<=12 and count==4 then w=ring
    else return end
    if w.owner then return end
    local a=hunter()
    if not a or g.u32(blade+12)~=a or g.u16(a+0x2506)~=16 then return end
    local act=g.u16(a+0x250a)
    if w==line then
        if act~=15 or g.u16(a+1204)~=0x569 then return end
    else
        if act~=group+33 or g.u32(a+12716)~=1 then return end
        w.reach=(({175,200,300})[group-9]*math.sqrt(2)+125)*1.15
    end
    local hts=g.u32(blade+132)
    if hts==0 or hts~=g.u32(a+12700) then return end
    local src=g.call(0x2a8a88,a,1)
    if src==0 then return end
    w.hit=w.hit or assert(rm.guest_alloc(w==line and 256 or 448))
    local hit=w.hit
    local row=hit+192
    g.write(row,g.read(src,56))
    g.put(row,34<<16);g.half(row+4,16);g.write(row+32,'\0');g.write(row+37,'\0')
    g.call(0x1687a8,hit)
    g.call(0x168960,hit,0,a,row,hts,group,15,1)
    w.owner,w.area,w.age=a,g.byte(a+4180),0
    g.put(hit+48,0x0a000c28)
    g.call(0x2b76cc,a,hit,row,g.byte(a+10057)&8~=0 and 23 or 7)
    g.half(hit+80,g.u16(hit+80)//2)
    for _,off in ipairs{86,89} do g.write(hit+off,string.char(g.byte(hit+off)//2)) end
    w.x,w.y,w.z=g.float(a+64),g.float(a+68)+100,g.float(a+72)
    if w==line then
        local yaw=g.u16(a+4076)*math.pi/32768
        w.dx,w.dz=math.sin(yaw),math.cos(yaw)
        flash(a,w,yaw)
    end
end)
local function submit(w,a,m,dt)
    if not w.owner then return end
    if a~=w.owner or g.byte(a+4180)~=w.area or w.age>=34 then clear(w);return end
    if not (dt>0) then return end
    local age,hit,slot=w.age,w.hit,g.u32(m+10288)
    w.age=age+dt
    if slot+w.count>64 then return end
    local shape=hit+192
    g.put(hit+28,slot)
    if w==line then
        local d=math.floor(age/2)*10
        g.write(shape,string.pack('<fffffffff',w.x+d*w.dx,w.y,w.z+d*w.dz,0,0,0,0,0,200))
        g.call(0x1706a8,m,1,shape)
    else
        local r=w.reach*(0.10+0.78*math.min(1,age/30))
        local x,z=w.x,w.z+r
        for i=1,8 do
            local angle=i*math.pi/4
            local nx,nz=w.x+r*math.sin(angle),w.z+r*math.cos(angle)
            g.write(shape,string.pack('<fffffffff',x,w.y,z,0,nx,w.y,nz,0,w.reach*0.12))
            g.call(0x1706a8,m,2,shape)
            x,z=nx,nz
        end
        -- Retail groups 10..12 have four shapes. The other half borrows the same
        -- HTS and serial for this pass, so a monster cannot take both halves.
        g.write(hit+256,g.read(hit,184));g.put(hit+256+28,slot+4)
        g.call(0x1696e4,hit+256)
    end
    g.call(0x1696e4,hit)
end
-- Append after GU's expansion. Restore the original list before the next pass.
local head,top
g.hook(0x16abac,rm.AFTER,function(c)
    if not line.owner and not ring.owner then return end
    local m,clock=g.arg(c),g.global(0x2126764)
    if clock==0 or m~=g.global(0x1857830) then return end
    local a,dt=hunter(),g.float(clock+104)
    head=g.u32(m+8224)
    submit(line,a,m,dt);submit(ring,a,m,dt)
    top=g.u32(m+8224)
end)
g.hook(0x16b15c,rm.AFTER,function(c)
    if not top then return end
    local p=g.arg(c)+8224
    if top~=head and g.u32(p)==top then g.put(p,head) end
    top=nil
end)
return function(k,check)
    clear(line);clear(ring)
    key,live=k,check
end
