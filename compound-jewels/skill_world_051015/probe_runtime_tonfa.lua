-- Only the offline, disposable quest 1009 fixture. No edits to weapons or monsters.
local g=require('gu')
local function log(fmt,...) rm.log('info',fmt:format(...)) end
local a,target,slot,panel
local seen,tick,count={},0,0
g.hook(0xa4fb58,rm.BEFORE,function(c)
    local sprite,p=g.arg(c),g.arg(c,1)
    if a and g.u32(sprite+256)==0x465a5446 then
        local i=g.float(p)//144+32*(g.float(p+4)//72)
        if not seen[i] then log('gauge frame %.0f',i);seen[i]=true end
        if i<130 then panel=true end
    end
end)
assert(rm.hook('game.hit',rm.BEFORE,0,function(c)
    local h=g.arg(c,1)
    if a and g.u32(h+12)==a then
        log('contact %d sn%d kind%d slot%x col%x',h-a,g.u16(h+52),g.byte(h+109),g.u16(a+9482),g.arg(c,6))
        if not rm.hit_context and g.arg(c,2)==target then count=count+1 end
    end
end))
for _,stage in ipairs(rm.hit_context and {'game.hit.damage','game.hit.settle'} or {}) do
    assert(rm.hook(stage,rm.AFTER,4,function(c)
        local h=assert(rm.hit_context(c))
        if a and h.target==target then
            log('%s owner %s local %s delta %d dmg %d hp_loss %s attr %s',stage,tostring(h.attacker==a),tostring(h.is_local),h.attack-a,h.damage,tostring(h.hp_loss),h.attribution)
            if h.settled and h.positive and h.is_local and h.attacker==a and h.attribution=='matched' then count=count+1 end
        end
    end))
end
assert(rm.event('host.frame',4,function()
    local q=g.global(0x188ad90)
    if q==0 or g.byte(q+80)~=2 then return end
    a=g.hunter();if not a then return end
    local m=g.global(0x1851fe0);if m==0 then return end
    target=g.u32(m+28)
    if target==0 or g.byte(target+4180)~=g.byte(a+4180) then return end
    tick=tick+1
    local n=g.u16(a+9482)
    if n~=slot then log('action %d:%x at %d',g.u16(a+9478),n,tick);slot=n end
    if tick<550 and n>=0x8000 and g.u16(a+9478)==16 then
        local yaw=g.u16(a+4076)*math.pi/32768
        g.write(a+64,string.pack('<fff',g.float(target+64)-125*math.sin(yaw),g.float(target+68),g.float(target+72)-125*math.cos(yaw)))
    end
    if tick==575 then
        log('tonfa %s %d meter %s',rm.hit_context and 'settled hits' or 'P4 contacts',count,tostring(panel))
        assert(panel and count>0);log('tonfa probe passed')
    end
end))
