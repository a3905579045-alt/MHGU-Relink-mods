-- Scratch profile only. Simulate a weak incoming hit and let GU resolve the guard and phials.
local g=require('gu')
local buf=assert(rm.guest_alloc(8))
local frame,success,last=0,0,0
assert(rm.event('host.frame',4,function()
    local q=g.global(0x188ad90)
    if q==0 or g.byte(q+80)~=2 or frame>=760 then return end
    local a,e=g.hunter()
    if not e then return end
    frame=frame+1
    if frame==1 then
        rm.log('info',('CB actor=%x vt=%x kind=%d model=%d'):format(a,g.u32(a),g.u32(e+332),g.u16(e+30)))
    end
    if g.u32(a)~=g.base+0x1750d20 or frame<100 then return end
    local n,cap=g.byte(a+11138),g.byte(a+11140)
    assert(n==last,'phials changed without a block')
    if frame%60~=40 then return end
    local old=g.read(a+12820,10)
    -- Keep the test hunter above GU's stamina threshold for the full-cap case.
    if frame>480 then g.write(a+5088,string.pack('<f',600)) end
    g.write(a+12820,string.pack('<BBBBI2I2I2',64,0,1,5,0,0,1));g.put(buf,1)
    local mode,move,gp=g.u16(a+9478),g.u16(a+9482),g.u32(a+13124)
    local ok=g.call(0x2f0670,a,1,buf,buf+4)
    g.write(a+12820,old)
    last=g.byte(a+11138)
    rm.log('info',('CB frame=%d %x:%d gp=%d guard=%d phials=%d->%d/%d'):format(frame,mode,move,gp,ok,n,last,cap))
    assert(last==math.min(cap,n+ok) and g.byte(a+11140)==cap)
    success=success+ok
    if success>cap and cap>=5 then rm.log('info','CB guard cap passed');frame=760 end
end))
