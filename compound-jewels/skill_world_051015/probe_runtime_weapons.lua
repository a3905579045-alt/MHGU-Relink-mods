-- Only loaded by live_song_tickets.py in a disposable offline profile.
local g=require('gu')
local function log(fmt,...) rm.log('info',fmt:format(...)) end
local frame,base,attack,defense,shell,scale,power=0
local originalAtk,originalDef
assert(rm.hook(g.base+0xe1fe4,rm.AFTER,1,function(c)
    if frame<100 or frame>=900 then return end
    local a,e=g.hunter()
    if e and g.arg(c)==e+4 and g.u32(e+332)==13 and g.float(a+13096)>0 then
        originalAtk,originalDef=g.i16(e+830),g.i16(e+842)
    end
end))
local function ig(a,e)
    local p=a+13096
    local function timers() return g.float(p),g.float(p+4),g.float(p+8) end
    local function extract(i)
        g.write(a+13136,string.char(i))
        g.call(0x11d3350,a)
        log('IG return %d: %.1f %.1f %.1f',i,timers())
        assert(g.byte(a+13136)==0)
    end
    if frame==100 then
        assert(g.u32(a)==g.base+0x1750450 and g.u16(e+30)==1)
        attack,defense=g.i16(e+830),g.i16(e+842)
        -- Compare GU's unbound three returns with a single return on the saved model.
        g.half(e+30,2);extract(1);assert(g.float(p)>0 and g.float(p+4)==0)
        extract(2);extract(3);base=timers();assert(base>0);g.half(e+30,1)
        for i=0,4 do
            g.write(p,string.rep('\0',12));extract(i)
            local t=i==0 and 0 or base*1.5
            assert(g.float(p)==t and g.float(p+4)==t and g.float(p+8)==t)
        end
        extract(1);assert(timers()==base*1.5)
    elseif frame==155 then
        local atk,def=g.i16(e+830),g.i16(e+842)
        log('IG boosted attack %d -> %d defense %d -> %d time %.1f',originalAtk,atk,originalDef,def,timers())
        assert(atk==originalAtk*11//10 and def==originalDef*11//10 and timers()<base*1.5 and timers()>base)
        local left=timers();extract(2);assert(left==timers())
        g.call(0x26fc24,e);assert(atk==g.i16(e+830) and def==g.i16(e+842))
        -- Fast-forward the tail, leaving the actual expiry to GU.
        g.write(p,string.pack('<fff',3,3,3))
    elseif frame==180 then
        log('IG expired: %.1f atk=%d def=%d',timers(),g.i16(e+830),g.i16(e+842))
        assert(timers()<=0 and attack==g.i16(e+830) and defense==g.i16(e+842))
        log('IG weapon probe passed');frame=999
    end
end
local function values(s)
    local setup=g.u32(s+4972)
    local mode=g.u32(setup+8)
    return g.float(s+5052),g.i16(s+(mode<4 and 5088 or 5112)),mode
end
assert(rm.hook(g.base+0x488fc0,rm.AFTER,-4,function(c)
    shell=g.arg(c);scale,power=values(shell)
end))
assert(rm.hook(g.base+0x488fc0,rm.AFTER,4,function(c)
    local k,d,mode=values(g.arg(c))
    log('CB shell=%x mode=%d collision scale %.3f -> %.3f phial %d -> %d',shell,mode,scale,k,power,d)
    local _,e=g.hunter()
    assert((mode>=4)==(g.u16(e+30)==31) and k==scale*1.5 and scale>0 and power>0 and d==power*13//10)
end))
g.hook(0x16dddc,rm.AFTER,function(c)
    if not shell or g.arg(c,1)~=shell then return end
    local radius=g.float(g.arg(c,2)+12)
    local world=g.float(g.arg(c,3)+32)
    log('CB native shape radius %.2f -> %.2f',radius*scale,world)
    assert(radius>0 and math.abs(radius*scale*1.5-world)<0.01)
    shell=nil;frame=999;log('CB weapon probe passed')
end)
assert(rm.event('host.frame',4,function()
    local q=g.global(0x188ad90)
    if q==0 or g.byte(q+80)~=2 or frame>=900 then return end
    local a,e=g.hunter()
    if not e then return end
    frame=frame+1
    if frame==100 then log('weapon probe vt=%x kind=%d id=%d',g.u32(a),g.u32(e+332),g.u16(e+30)) end
    if g.u32(e+332)==13 then ig(a,e)
    elseif frame==100 then
        assert(g.u32(a)==g.base+0x1750d20)
        -- Use the real SAED factory with a five-phial release, not a fabricated hit record.
        local old=g.u32(a+13140);g.put(a+13140,5)
        local ok=g.call(0x11de7e4,a,0);g.put(a+13140,old)
        log('CB native factory result=%d',ok)
    end
end))
