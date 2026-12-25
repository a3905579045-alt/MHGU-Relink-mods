-- (gain, decay, active decay, grace, seconds) from the Frontier profile.
local g,h,b=require('gu'),require('hunt'),require('combat')
local byte,u32,u16,arg,hook=g.byte,g.u32,g.u16,g.arg,g.hook
local rules={[0]={960,250,550,180,55},{350,130,1435,60,30},{880,250,688,180,50},
    {550,175,942,120,35},{660,200,700,120,45},[6]={250,100,1450,60,30},[7]={550,150,1425,120,30},
    [9]={550,175,942,120,40},[10]={300,120,960,120,35},[11]={250,100,1450,60,30},[12]={770,225,925,180,40}}
local preview={[8]=40,[13]=30,[14]=40}
local function advance(t,now,r)
    if not r then
        if t.active and now>=t.ends then
            t.active=nil
            for _,v in pairs(t.parts) do v.n=0 end
        end
        return
    end
    -- A decay step is two ticks; a zero pulse fires on the next step, not this one.
    while t.tick+2<=now do
        t.tick=t.tick+2
        if t.active and t.tick>=t.ends then t.active=nil end
        if t.tick>=t.block then
            if t.grace>=2 then t.grace=t.grace-2
            elseif t.pulse>=2 then t.pulse=t.pulse-2
            else
                t.pulse=600
                local any=false
                for i,p in pairs(t.parts) do
                    if not t.active or i==t.active then p.n=math.max(0,p.n-(t.active and r[3] or r[2])) end
                    if p.n>0 then any=true end
                end
                if not any and not t.active then t.tick=now;break end
            end
        end
    end
    if t.active and now>=t.ends then t.active=nil end
end
local function accumulate(t,i,now,w,power)
    if t.active then return t.active==i and 5 or 0 end
    if power<=0 then return 0 end
    local p,r=t.parts[i] or {n=0},rules[w]
    t.parts[i]=p
    if r then
        if now<t.block then t.grace=0;return 0 end
        t.grace=r[4]
        if not p.start or now-p.start>=60 then p.start,p.initial,p.gain=now,p.n,0 end
        p.gain=p.gain+r[1]
        if p.gain>=1200 then t.block=p.start+60;p.n=p.initial+1200 else p.n=p.n+r[1] end
        for j,v in pairs(t.parts) do if j~=i then v.n=math.max(0,v.n-r[2]) end end
        if p.n<5000 then return 0 end
        p.n,t.grace,t.pulse=5000,0,600
    else
        p.n=p.n+power
        if p.n<(p.prior and 180 or 300) then return 0 end
        p.prior=true
    end
    t.active,t.ends=i,now+60*(r and r[5] or preview[w])
    return 0
end
local function breakthrough(s,w,hit,enemy,part)
    local source,kind=byte(hit+16),byte(hit+58)
    if kind==29 or kind==66 or not (rules[w] or preview[w]) then return 0 end
    if not (source==0 and u32(hit+12)==s.a or source==2 and byte(hit+110)==0 and u32(hit+112)==s.a) then return 0 end
    local m=g.global(0x1851fe0)
    if m==0 then return 0 end
    local zone,now=byte(s.a+0x1054),math.floor(b.time()*60)
    if s.zone~=zone or s.pbKind~=w then s.targets,s.zone,s.pbKind={},zone,w end
    local target,other
    for i=0,9 do
        local e=u32(m+28+i*4)
        local t=s.targets[i]
        if t and (e~=t.enemy or u32(e+0x1428)~=t.status or u16(t.status+0x1b6)~=t.serial or byte(e+0x1054)~=zone
            or u32(t.status+0x370)-1>=0x7fffffff or u32(t.status+0x370)==0) then s.targets[i]=nil;t=nil end
        if t then advance(t,now,rules[w]) end
        if e==enemy then
            if not t then
                local status,id=u32(e+0x1428),u16(e+0xb5f0)
                if status==0 or id&0x1000~=0 or id&255==12 or byte(e+0x1054)~=zone or u32(status+0x370)==0 or u32(status+0x370)>=0x80000000 then return 0 end
                t={enemy=e,status=status,serial=u16(status+0x1b6),parts={},tick=now,block=now,grace=0,pulse=600}
                s.targets[i]=t
            end
            target=t
        elseif t and t.active then other=true end
    end
    if not target or other then return 0 end
    if target.last~=now then target.last,target.contacts=now,{} end
    local key=(hit<<16)|u16(hit+52)
    local prior=target.contacts[key]
    if prior then return prior[1]==part and prior[2] or 0 end
    local bonus=accumulate(target,part,now,w,g.i16(hit+56))
    target.contacts[key]={part,bonus}
    return bonus
end
local function distance(a,w,hit)
    if byte(hit+16)~=2 or byte(hit+110)~=0 or u32(hit+112)~=a or byte(hit+48)&1==0 or g.i16(hit+56)<=0 or byte(hit+82)~=12 then return false end
    if not (h.has(351) or h.has(352) or h.has(353) or h.has(354) or h.has(355)) then return false end
    local projectile=u32(hit+12)
    local spec=projectile~=0 and u32(projectile+4972) or 0
    if spec==0 or u32(spec+12)~=a then return false end
    local family,id=u32(spec+4),u32(spec+8)
    return (w==4 or w==6) and family==42 and id<=5 and byte(projectile+5584)==1
        or w==10 and family==52 and id<=14 and u32(projectile+5624)==1
end
local scope
local rows=assert(rm.guest_alloc(16*16))
for i,off in ipairs{0x178030,0x178660} do
    hook(off,rm.AROUND,function(c)
        local a,hit,e,collision=arg(c,6-i),arg(c,1),arg(c,2),arg(c,3)
        local prev=scope
        scope=nil
        if b.live(a) and hit~=0 and e~=0 and collision~=0 then
            scope={a=a,hit=hit,enemy=e,part=byte(collision+6),shot=i==2,depth=prev and prev.depth+1 or 0}
        end
        g.next(c);scope=prev
    end)
end
hook(0xbab60,rm.AFTER,function(c)
    local d=scope
    if not d or d.used or d.depth>=16 or arg(c)~=d.enemy or arg(c,1)~=d.part then return end
    d.used=true
    local row=rm.call_result(c)
    if row==0 then return end
    local w=b.kind()
    local pb=h.has(336) and breakthrough(h.current(),w,d.hit,d.enemy,d.part) or 0
    local cd=d.shot and distance(d.a,w,d.hit) and 5 or 0
    if pb+cd==0 then return end
    local raw=g.read(row,10)
    local p=rows+d.depth*16
    g.write(p,string.char(math.min(255,raw:byte(1)+pb),math.min(255,raw:byte(2)+pb),math.min(255,raw:byte(3)+pb+cd))..raw:sub(4))
    assert(rm.call_set_result(c,p))
end)
-- Charge after Razor Sharp, on the physical path only. GU still updates its own sharpness HUD.
hook(0x2ad288,rm.AROUND,function(c)
    local d,a=scope,arg(c)
    if not d or d.shot or d.charged or d.a~=a or arg(c,1)<0x80000000 or not h.has(347) then g.next(c);return end
    local cost=b.sharp[b.kind()]
    if not cost then g.next(c);return end
    d.charged=true
    local before=u32(a+0x2774)
    g.next(c)
    if u32(a+0x2774)<before or arg(c,2)==0 and (h.has(85) or h.has(268) or h.has(286) or h.has(303) or h.has(278) or h.has(296)) then
        g.call(0x2ad288,a,-cost,1)
    end
end)
