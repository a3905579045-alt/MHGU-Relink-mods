-- Disposable test profile only. GU processes the inputs, contact list and monster HP.
local g,tier=require('gu'),require('tier')
local arts=string.pack('<I2I2I2I2',tier==0 and 0 or 25+tier,0,0,0)
local function log(fmt,...) rm.log('info',fmt:format(...)) end
local actor,target,blade,serial,wave,group,first,origin,half
local age,launches,flashes,hits,damage=0,0,0,0,0
local attacks={}
local function status() return g.u32(target+5160) end
local function hp() return g.u32(status()+880) end
local function queued()
    local total=0
    for off=0x488,0x496,2 do total=total+g.i16(status()+off) end
    return total
end
local function near(v,n) assert(math.abs(v-n)<.02,('%g ~= %g'):format(v,n)) end
assert(rm.event('host.frame',4,function()
    local a,e=g.hunter()
    if not a then return end
    if g.u32(g.global(0x188ca48)+28)==2 and g.u32(e+332)==1 and (g.byte(e+0x4d9)~=0 or g.read(e+576,8)~=arts) then
        -- Guild in RAM; ordinary spin must work with no Hunter Arts equipped.
        for _,r in ipairs{e,g.global(0x1885b58)+0x5dc} do
            g.write(r+0x4d9,'\0');g.write(r+576,arts)
        end
    end
    local q=g.global(0x188ad90)
    if q==0 or g.byte(q+80)~=2 then return end
    if not actor then
        assert(g.u32(a)==g.base+0x174a354 and g.u32(e+332)==1 and g.u16(e+30)==1 and g.byte(e+0x4d9)==0)
        local quest=g.u32(g.u32(q+164)+8)
        assert((quest==1009 or quest==101) and g.read(e+576,8)==arts)
        if quest==1009 then
            target=g.u32(g.global(0x1851fe0)+28)
            if target==0 or g.byte(target+4180)~=g.byte(a+4180) then target=nil;return end
        end
        actor=a;log('SnS 1/1 quest=%d, %s',quest,tier==0 and 'blade miss test, no equipped arts' or 'Round Force tier '..tier)
    end
    -- Only set the hunter's starting distance; never move the monster or change its health.
    if target and launches==0 and g.u16(a+0x2506)==16 then
        local act=g.u16(a+0x250a)
        if tier==0 and blade and act==15 and g.float(a+1280)<20 or tier>0 and act==42+tier then
            local yaw=g.u16(a+4076)*math.pi/32768
            local d=tier==0 and 462 or 260
            g.write(a+64,string.pack('<fff',g.float(target+64)-d*math.sin(yaw),g.float(target+68),g.float(target+72)-d*math.cos(yaw)))
        end
    end
end))
g.hook(0x2b76cc,rm.AFTER,function(c)
    local a,h,row=g.arg(c),g.arg(c,1),g.arg(c,2)
    if a~=actor then return end
    local act,sn=g.u16(a+0x250a),g.u16(h+52)
    if row~=h+192 then
        attacks[act]=(attacks[act] or 0)+1
        if act==15 then assert(row==g.call(0x2a8a88,a,13) and g.u16(a+1204)==0x569 and g.i16(h+56)==24) end
        if act==15 or act>=43 and act<=45 then blade=sn end
        log('native act=%d sn=%d power=%d',act,sn,g.i16(h+56));return
    end
    assert(not wave and blade and sn~=blade and g.i16(h+56)==16 and g.u32(h+132)==g.u32(a+12700))
    wave,serial,group,age=h,sn,g.u32(h+136),0
    launches=launches+1
    if target then first=hp() end
    if tier==0 then
        assert(launches==1 and group==0 and act==15 and attacks[12]==1 and attacks[13]==1 and attacks[15]==1)
    else
        assert(launches==1 and act==42+tier and group==9+tier and g.u32(a+12716)==1)
    end
    half={g.u16(h+80)//2,g.byte(h+86)//2,g.byte(h+89)//2}
    origin={g.float(a+64),g.float(a+68)+100,g.float(a+72)}
    log('new projectile sn=%d group=%d power=16',sn,group)
end)
assert(rm.hook(g.base+0x16abac,rm.AFTER,4,function(c)
    if not wave then return end
    local m=g.arg(c)
    assert(g.u32(m+8224)==wave and g.u16(wave+52)==serial and g.u32(wave+12)==actor and g.byte(wave+16)==0)
    assert(g.u16(wave+80)==half[1] and g.byte(wave+86)==half[2] and g.byte(wave+89)==half[3])
    local dt=g.float(g.global(0x2126764)+104)
    local slot=g.u32(wave+28)
    local p=m+8240+32*slot
    local x,y,z=table.unpack(origin)
    assert(age<34 and g.u32(m+10288)==slot+(tier==0 and 1 or 8))
    if tier==0 then
        assert(g.byte(p)==1 and g.float(p+4)==200);near(g.float(p+12),y)
        near(math.sqrt((g.float(p+8)-x)^2+(g.float(p+16)-z)^2),age//2*10)
    else
        local other=g.u32(wave+44)
        assert(other==wave+256 and g.u16(other+52)==serial and g.u32(other+28)==slot+4)
        local reach=(({175,200,300})[tier]*math.sqrt(2)+125)*1.15
        local r=reach*(.10+.78*math.min(1,age/30))
        for i=0,7 do
            local b=p+i*32
            assert(g.byte(b)==2);near(g.float(b+4),.12*reach)
            for j=0,1 do
                local angle=(i+j)*math.pi/4
                near(g.float(b+8+12*j),x+r*math.sin(angle));near(g.float(b+12+12*j),y);near(g.float(b+16+12*j),z+r*math.cos(angle))
            end
        end
        if age<30 and age+dt>=30 then log('tier=%d 8 capsules, one serial, max reach=%.2f',tier,reach) end
    end
    age=age+dt
end))
assert(rm.hook(g.base+0x16b15c,rm.AFTER,4,function(c)
    if wave then assert(g.u32(g.arg(c)+8224)==g.u32((tier==0 and wave or wave+256)+44),'contact list not restored') end
end))
g.hook(0x3267d0,rm.AFTER,function(c)
    if target and actor and g.arg(c,4)==840 and rm.call_result(c)~=0 then flashes=flashes+1 end
end)
local function wave_hit(c)
    if not target or not wave or g.arg(c,2)~=target then return false end
    local h=g.arg(c,1)
    return h==wave or tier>0 and h==wave+256
end
g.hook(0x178030,rm.BEFORE,function(c)
    if not target or g.arg(c,2)~=target or g.arg(c,5)~=actor then return end
    if not wave_hit(c) then assert(tier>0,'blade or unexpected hit');return end
    assert(g.u16(g.arg(c,1)+52)==serial)
    hits=hits+1;log('melee sn=%d time=%.2f HP=%d',serial,age,hp())
end)
local pending
g.hook(0x16c0c0,rm.BEFORE,function(c) if wave_hit(c) then pending=queued() end end)
g.hook(0x16c0c0,rm.AFTER,function(c) if wave_hit(c) then damage=damage+queued()-pending end end)
g.hook(0x1688c8,rm.AFTER,function(c)
    if not wave or g.arg(c)~=wave then return end
    assert(age>=34 and age<37 and g.byte(wave+5)==0 and g.u32(wave+132)==0)
    wave=nil
    if tier>0 then assert(attacks[42+tier]==tier) end
    if target then
        log('tier=%d wave sn=%d hits=%d queued=%d HP %d -> %d',tier,serial,hits,damage,first,hp())
        assert(hits==1 and damage>0 and first-hp()>=damage)
        if tier==0 then
            assert(first-hp()==damage and flashes==1)
            log('blade sn=%d miss, one flash',blade)
        end
    end
    log('spin probe passed: launches=%d lifetime=34',launches)
end)
