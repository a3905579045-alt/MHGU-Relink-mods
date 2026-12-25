local g=require('gu')
local dishes={[0]={-60,50},{50,-75},{-60,-75}}
g.hook(0x1a6168,rm.AFTER,function(c)
    local v=dishes[g.arg(c,1)]
    if v then assert(rm.call_set_result(c,v[2])) end
end)
g.hook(0x1a5d5c,rm.AFTER,function(c)
    local v=dishes[g.arg(c,1)]
    local owner=g.global(0x1896c20)
    if v and owner~=0 then g.write(owner+32,string.pack('bbbb',v[1],v[2],7,15)) end
end)
g.hook(0x1a737c,rm.AFTER,function(c)
    if not dishes[g.arg(c,3)] then return end
    local msg=g.u32(g.global(0x1838bd4))
    if msg~=0 then
        g.put(g.arg(c,1),g.call(0x55bc7c,msg,19,228))
        g.put(g.arg(c,2),g.call(0x55bc7c,msg,19,231))
    end
end)
