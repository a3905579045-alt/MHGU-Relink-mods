-- Offline probe: request GU actions on a disposable hunter. Never shipped.
local g=require('gu')
-- One Extreme roll per run, in the order of the disposable loadouts in live_song_tickets.py.
local branch=require('fixture')
local expected={
 [0]={{'r62.40 pow48'},{'pow 40 (32)','pow 60 (48)'}},[1]={{'r58.80 pow14'},{'pow 17 (14)','pow 25 (20)'}},
 [2]={{'r60.00 pow42'},{'pow 112 (90)'},{'motion 539efc 22'}},[3]={{'r48.00 pow16'},{'pow 62 (50)'},{'pow8 sn'}},
 [4]={{'type 42/0 pow 21','type 42/0 pow 31'}},[6]={{'type 42/0 pow 19','type 42/0 pow 24'}},
 [7]={{'r62.40 pow26'},{'pow 30 (24)'},{'motion 539efc 28','motion 539efc 29'}},[8]={{'ko 30'},{'motion 539efc 9','motion 539efc 46'}},
 [9]={{'pow 35 (28)','pow 33 (27)'},{'pow 35 (28)'}},[10]={{'pow 30 (24)'},{'shot 37 t12 main1 row13'}},
 [11]={{'r63.60 pow12'},{'pow 25 (18)'},{'pow 37 (29)'}},[12]={{'pow 43 (35)','pow 50 (40)'},{'pow 12 (10)'}}}
local frame,w,actor,old,seen=0
local function log(fmt,...)
    local msg=fmt:format(...)
    for i,token in pairs(w and expected[w][branch] or {}) do if msg:find(token,1,true) then expected[w][branch][i]=nil end end
    rm.log('info',msg)
end
local actions={[0]={3,0,9,4,44},[1]={0,1,2,12,13,15},[2]={1,4,6,12,14,22,23},[3]={0,3,4,6,64},
 [4]={2,5,5,5,5,5,5},[6]={2,5,5,5,5,5,5},[7]={1,4,8,11,28,29},[8]={2,4,9,10,35,42,46},
 [9]={0,3,23,25,18,19,29},[10]={8,10,17,20,38,46,0,20},[11]={0,1,12,13,16,18,24,25},[12]={1,11,18,23,54}}
-- Reproduce the point-mode skill load without writing any equipment or save data.
if require('rules').orders~=433 then
    local skills={{18,20},{5,15},{94,15},{216,15},{36,10},{71,10},{75,10},{77,10},{150,10},
        {153,10},{154,10},{157,10},{205,10},{211,10},{214,10},{215,10},{218,10},{219,10},{220,5}}
    g.hook(0xddd48,rm.AFTER,function(c)
        local p=g.arg(c);local _,e=g.hunter()
        if not e then return end
        local idx=(p-e-24)//44
        if idx<0 or idx>6 or p~=e+24+idx*44 or g.u32(p+40)==0 then return end
        -- GU drops Razor Sharp on bows and bowguns. Use Shot Master to keep all 19 slots active.
        local kind=g.u32(e+332)
        local ranged=kind==4 or kind==6 or kind==10
        local rows={}
        for i=1,11 do
            local v=skills[3*idx+i]
            if ranged and v and v[1]==36 then v={188,10} end
            rows[i]=i<=3 and v and string.pack('<I2BB',v[1],v[2],0) or '\0\0\0\0'
        end
        g.write(g.u32(p+40),table.concat(rows))
    end)
end
local function act(a) return g.u16(a+0x250a) end
g.hook(0x2b76cc,rm.AFTER,function(c)
    local a,h,row=g.arg(c),g.arg(c,1),g.arg(c,2)
    if a==actor then log('init %d m%x hts %d %x/%x pow %d (%d) ko %d delay %.1f dur %.1f',act(a),g.u16(a+1204),g.u32(h+136),g.u32(h+132),g.u32(a+12700),g.i16(h+56),g.i16(row+4),g.byte(h+86),g.float(h+92),g.float(h+96)) end
end)
g.hook(0x1696fc,rm.AFTER,function(c)
    local h=g.arg(c)
    if actor and g.byte(h+16)==2 and g.u32(h+112)==actor and seen~=g.u16(h+52) then
        seen=g.u16(h+52);log('ko %d',g.byte(h+86));local sh=g.u32(h+12);local setup=g.u32(sh+4972)
        if setup~=0 then log('bullet %d type %d/%d pow %d sn%d hts%d slot%d cnt%d',act(actor),g.u32(setup+4),g.u32(setup+8),g.i16(h+56),seen,g.u32(h+136),g.u32(h+28),rm.call_result(c)) end
    end
    if actor and g.u32(h+12)==actor and seen~=g.u16(h+52) then
        local p=g.global(0x1857830)+8240+32*g.u32(h+28);log('shape form%d r%.2f pow%d sn%d',g.byte(p),g.float(p+4),g.i16(h+56),g.u16(h+52));seen=g.u16(h+52);log('live %d m%x f%.0f shapes=%d slot=%d speed=%.2f',act(actor),g.u16(actor+1204),g.float(actor+1280),rm.call_result(c),g.u32(h+28),g.float(h+20))
    end
end)
g.hook(0x488fc0,rm.AFTER,function(c)
    local h=g.arg(c)+5032
    if actor and g.u32(h+112)==actor then log('shell %d type %d pow %d group %d',act(actor),g.u32(g.u32(h-60)+4),g.i16(h+56),g.u32(h+136)) end
end)
local inputs=0
g.hook(0x27ca28,rm.AFTER,function(c)
    local a=g.arg(c);if a~=actor then return end
    inputs=inputs+1
    if inputs%30==3 then log('input %d act%d dt %.2f yaw %d f%.1f ifr%.1f',inputs,act(a),g.float(a+28),g.u16(a+4076),g.float(a+1280),g.float(a+11072)) end
end)
g.hook(0x4784b8,rm.AFTER,function(c)
 local p=g.arg(c,1);if actor and g.u32(p+12)==actor then log('shot %d t%d main%d row%d',act(actor),g.u32(p+8),g.byte(p+33),g.byte(p+34)) end
end)
local prev={}
for _,off in ipairs{0x539efc,0x539f4c} do
 g.hook(off,rm.BEFORE,function(c)
  if actor and g.arg(c)==actor and prev[off]~=act(actor) then prev[off]=act(actor);log('motion %x %d vx %.1f vz %.1f',off,act(actor),g.float(actor+4112),g.float(actor+4120)) end
 end)
end
assert(rm.event('host.frame',4,function()
    local a,e=g.hunter();if not a then return end
    if g.u32(g.global(0x188ca48)+28)==2 then
        for _,r in ipairs{e,g.global(0x1885b58)+0x5dc} do
            g.write(r+0x4d9,'\0');g.write(r+576,string.rep('\0',8))
        end
        return
    end
    local q=g.global(0x188ad90);if q==0 or g.byte(q+80)~=2 then return end
    frame=frame+1
    if frame==90 then
        actor,w=a,g.u32(e+332);log('w%d vt=%x model %d',w,g.u32(a)-g.base,g.u16(e+30))
        local sp=assert(rm.guest_alloc(8))
        g.write(sp,string.pack('<I4I4',0xe1a0000d,0xe12fff1e))
        local top=assert(rm.guest_exec(sp))
        for i=1,3 do
            g.call(0x26fc24,e)
            log('rebuild sp=%x return=%x,%x atk=%d skills=%d',top,g.u32(top-4),g.u32(top-36),g.i16(e+830),g.u16(g.u32(e+396)+964))
            assert(g.u32(top-4)~=0xfffffffe and g.u32(top-36)==g.base+0x26fc94,'nested guest stack overwritten')
            if require('rules').orders~=433 then assert(g.u16(g.u32(e+396)+964)==348,'missing 19th skill') end
        end
    end
    if not actor then return end
    if frame%20==0 then log('pos f%d %.1f %.1f vx%.2f vz%.2f b%x ammo%d/%d %d',frame,g.float(a+64),g.float(a+72),g.float(a+4112),g.float(a+4120),g.u16(a+5108),g.byte(a+11138),g.byte(a+11140),g.u32(a+11128)) end
    if act(a)~=old then old=act(a);log('f%d action %x:%d m%x',frame,g.u16(a+0x2506),old,g.u16(a+1204)) end
    if frame>=120 and frame%60==0 then
        local n=actions[w][frame//60-1]
        if not n then
            local _,missing=next(expected[w][branch]);assert(not missing,'missing move: '..tostring(missing))
            log('moves probe passed');frame=-10000;return
        end
        if w==4 or w==6 then g.call(0x2ad4f4,a,5) end
        log('ask %d: %d',n,g.call(0x2ab670,a,16,n,0))
    end
end))
