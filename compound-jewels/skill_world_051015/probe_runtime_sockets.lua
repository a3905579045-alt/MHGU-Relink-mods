-- RAM-only fixture: the mixed profile's first page is full. Never save it.
local g=require('gu')
local axe=require('fixture')
local seeded,gear,box,done
local slot=1
g.hook(0x713db8,rm.BEFORE,function()
    if seeded then return end
    box=g.global(0x1858438)
    gear=g.global(0x1856fe8)
    assert(box~=0 and gear~=0)
    local p=gear+32+44*slot
    if axe then g.write(p,string.rep('\0',36))
    else
        g.write(p,string.pack('<I2I2',6,1)..string.rep('\0',12)..'\3'..string.rep('\0',19))
        assert(g.call(0x144e6c,gear,slot)==3,'charm')
    end
    local ids={2841,3303,3306,3327,10044,3255,3272}
    for i,id in ipairs(ids) do g.put(box+26+4*(i-1),id+8*65536) end
    rm.log('info','jewel menu '..(axe and '4623' or 'charm')..' slot '..slot);seeded=true
end)
assert(rm.event('host.frame',4,function()
    if seeded and not done and g.u16(box+26)==2841 and g.u16(box+28)==7 and (axe or g.u16(gear+38+44*slot)==2841) then
        rm.log('info','jewel inserted 2841');done=true
    end
end))
