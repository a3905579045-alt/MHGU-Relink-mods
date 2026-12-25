-- Observe the 5.3 completion bit on a disposable profile, never write it.
local g=require('gu')
local frame,prev,id=0,nil,nil
assert(rm.event('host.frame',4,function()
    if prev==1 then return end
    local q,save=g.global(0x188ad90),g.global(0x1897f78)
    if q==0 or save==0 or prev==nil and g.byte(q+80)~=2 then return end
    frame=frame+1
    if frame%30~=1 then return end
    if not id then
        local desc=g.u32(q+164)
        if desc==0 or g.u32(desc+8)==0 then return end
        id=g.u32(desc+8)
        rm.log('info',('MOD quest=%d level=%d rank=%d'):format(id,g.byte(desc+14),g.byte(desc+15)))
    end
    local flag=g.call(0x523da4,save+1068,id)
    if flag~=prev then rm.log('info','MOD clear flag='..flag..' quest='..id);prev=flag end
end))
