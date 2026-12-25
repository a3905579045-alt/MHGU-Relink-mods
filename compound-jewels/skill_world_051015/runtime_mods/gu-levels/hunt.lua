-- Temporary skills are merged into the local hunter bitmap after GU rebuilds it, never into the 30 gear rows.
local g,flags=require('gu'),require('flags')
local u32,u16,byte,global,call=g.u32,g.u16,g.byte,g.global,g.call
local arg,hook,around=g.arg,g.hook,g.around
local s
local hunter=g.hunter
local function active(h)
    return s and s.e+4==h and u32(h+392)==s.out and u32(h+328)~=15
end
local function own(a)
    return s and s.a==a and u32(a+5060)==s.e and active(s.e+4) and u32(a+5068)&1~=0
end
local function registered(id)
    local mgr=global(0x18583a8)
    if mgr==0 or u32(mgr+28)==0 then return false end
    local row=call(0x194228,mgr,id)
    if row==0 or u32(row+8)~=id then return false end
    if id==16000 then return u16(row+16)==id and byte(row+24)==22 and u32(row+28)==25 end
    if flags[id] then
        return u16(row+16)==id and byte(row+14)==5 and u16(row+20)==(id<16201 and 257 or 0)
            and byte(row+24)==(id<16201 and 8 or 36)
    end
    return id==16235 and byte(row+12)==0 and byte(row+14)==99 and u16(row+16)==id and byte(row+13)==6
end
local function song(bag)
    local item,count=0,0
    for id=16201,16234 do
        local n=call(0x19c21c,bag,id)
        if n>0 then
            if item~=0 then rm.log('warn','FZ: multiple songs, none spent');return 0 end
            item,count=id,n
        end
    end
    if item==0 or count>5 or not registered(item) then return 0 end
    call(0x19b7fc,bag,item,-1,0)
    if call(0x19c21c,bag,item)~=count-1 then rm.log('warn','FZ: song not consumed');return 0 end
    rm.log('info',('FZ: song %d stock %d -> %d'):format(item,count,count-1));return item
end
local function bonus(quest)
    local n=s.song==16234 and 50 or 0
    if s.song==16209 then
        n=100
        local m=global(0x1885b58)
        for i=0,3 do
            local other=u32(m+28+i*4)
            if other~=0 and other~=s.a and byte(other+4180)==byte(s.a+4180) then n=0;break end
        end
    end
    if s.fruit==16129 then return n+15 end
    if s.fruit==16131 then
        local clock=global(0x2126764)
        local fps=clock~=0 and math.floor(g.float(clock+56)) or 0
        if fps>=1 and fps<=240 then
            local minutes=(call(0x3a5364,quest)-u32(quest+28))//(60*fps)
            n=n+(minutes<15 and 0 or minutes<20 and 25 or minutes<25 and 50 or minutes<30 and 100 or minutes<35 and 150 or 200)
        end
    end
    return n
end
local function gathering(a)
    local m=u16(a+9482)
    return u16(a+9478)==1 and (m==77 or m==78 or m>=81 and m<=84 or m>=209 and m<=214)
end
local function gear(out)
    local rows={}
    for i=0,29 do
        local fx=u16(out+928+2*i)
        if fx==0 then break end
        rows[#rows+1]=('(%d, %d, %d)'):format(u16(out+6+12*i),string.unpack('b',g.read(out+15+12*i,1)),fx)
    end
    return table.concat(rows,', ')
end
local function apply(q,force)
    local n=bonus(q)
    if force or n~=s.attack then
        s.attack=n
        call(0x26fc24,s.e)
        if s.song~=0 and #flags[s.song]>0 then rm.log('info','FZ: flag '..flags[s.song][1]..'='..call(0x2864c4,s.a,flags[s.song][1])) end
    end
end
local function frame()
    local scene=global(0x188ca48)
    if scene==0 then return end
    local mode=u32(scene+28)
    if mode>=2 and mode<=4 and s then
        local prev=s;s=nil
        local _,e,out=hunter()
        if prev.e==e and prev.out==out and (prev.song~=0 or prev.fruit~=0) then call(0x26fc24,e) end
    end
    if mode~=5 and mode~=6 and mode~=8 then return end
    local q,bag=global(0x188ad90),global(0x18584b8)
    if q==0 or bag==0 or byte(q+80)~=2 then return end
    local desc=u32(q+164)
    if desc==0 or u32(desc+8)==0 then return end
    local a,e,out=hunter()
    if not a then return end
    local number=u32(desc+8)
    local fresh=not s or s.number~=number
    if fresh then
        rm.log('info',('FZ: quest=%d gear=[%s]'):format(number,gear(out)))
        s={number=number,song=song(bag),fruit=0,attack=0}
    end
    local changed=s.a~=a or s.e~=e or s.out~=out
    s.a,s.e,s.out=a,e,out
    if s.song==16201 and gathering(a) and g.float(a+5296)==1 then g.write(a+5296,string.pack('<f',1.5)) end
    apply(q,changed)
end
local extra=assert(rm.guest_alloc(4))
local function held(a,id)
    if not own(a) or not registered(id) then return false end
    local n=call(0x28813c,a,id)
    return n>0 and n<0x80000000
end
around(0x2f80f8,function(c,a,group,motion)
    local id=arg(c,5)
    if id~=16000 and (id<16101 or id>16131) then return end
    g.half(group,255);g.half(motion,255);g.put(extra,0)
    if not held(a,id) or call(0x2f9238,a,id==16000 and 23 or 303,extra)==0 then return 0 end
    g.half(group,1);g.half(motion,call(0x282f58,a,0,0x4000,0)~=0 and 109 or 85)
    return 1
end)
hook(0x2fafc4,rm.AROUND,function(c)
    local a=arg(c)
    local id=u16(a+9504)
    local drink=id==16000 and held(a,id)
    local use=id>=16101 and id<=16131 and held(a,id)
    local before=(drink or use) and call(0x28813c,a,id)
    g.next(c) -- GU owns the actual debit and the free meal roll.
    if before and own(a) then rm.log('info',('FZ: used %d stock %d -> %d'):format(id,before,call(0x28813c,a,id))) end
    if drink and a==hunter() and own(a) then
        local status=u32(u32(a)+0x3ac)-g.base
        -- GU returns duration via s0, not the integer result of guest_call.
        local seconds=(call(0x2864c4,a,217)==1 or call(0x2864c4,a,319)==1) and 900
            or call(0x2864c4,a,218)==1 and 396 or 600
        for i=0,1 do
            g.write(a+0x287c+4*i,string.pack('<f',seconds*60))
            call(status,a,1,31+i)
        end
    end
    if use and a==hunter() and own(a) then
        local q=global(0x188ad90)
        if q~=0 and byte(q+80)==2 then
            s.fruit=id;apply(q,true)
            rm.log('info','FZ: fruit '..id)
        end
    end
end)
local function has(fx)
    if not s then return false end
    if fx<352 then return byte(s.out+988+fx//8)&(1<<(fx%8))~=0 end
    for i=0,29 do
        local id=u16(s.out+928+2*i)
        if id==fx then return true end
        if id==0 then break end
    end
    return false
end
local function set(fx,on)
    assert(fx>=0 and fx<352)
    local p,mask=s.out+988+fx//8,1<<(fx%8)
    g.write(p,string.char(on and (byte(p)|mask) or (byte(p)&~mask)))
end
-- The first pass is provisional. Hide a covered row only if its parent was actually admitted.
local parents={[20]={345},[21]={345},[337]={340},[338]={340},[186]={340},[187]={340},[349]={354}}
for i=29,31 do parents[i]={382-i,353} end
for i=112,114 do parents[i]={310,310,355} end
hook(0x4d0788,rm.AFTER,function(c)
    local fx=arg(c,3)
    local cover=parents[fx]
    if not cover and (fx<335 or fx>355) then return end
    local e,valid=arg(c,2),arg(c)
    if cover and valid~=0 then
        local out=u32(e+396)
        local selected=g.read(valid,77)
        for i=0,76 do
            local id=u16(out+4+i*12)
            if id==0 then break end
            if selected:byte(i+1)==1 and (id==cover[3] or id>=cover[1] and id<=(cover[2] or cover[1])) then
                assert(rm.call_set_result(c,0));return
            end
        end
    end
    if fx>=335 and fx<=355 then
        local w=byte(e+1236)
        local ranged=fx==349 or fx==350 or fx>=354
        local ok=w==4 or w==6 or w==10 or not ranged and w<=18 and w~=5 and w~=15
        assert(rm.call_set_result(c,ok and 1 or 0))
    end
end)
local lower={}
for _,v in ipairs{7,10,12,61,64,67,70,73,156,163,168,213,221,227,251,258} do lower[v]=true end
hook(0xdf824,rm.AFTER,function(c)
    local h=arg(c)
    if not active(h==0 and arg(c,2)+4 or h) then return end
    -- Never index the 352-bit GU bitmap by the higher display-only effect IDs.
    if has(340) then set(338,true);set(186,true) elseif has(339) then set(337,true);set(187,true) end
    if has(345) then set(20,true);set(21,true) end
    local fan=has(351) and 31 or nil
    for i=0,29 do
        local id=u16(s.out+928+2*i)
        if id==0 then break end
        if id==352 or id==353 then fan=382-id end
        if id==355 then set(310,true) end
    end
    if fan then
        if has(29) then fan=29 elseif has(30) then fan=math.min(30,fan) end
        for k=29,31 do set(k,k==fan) end
    end
    for _,id in ipairs{s.song,s.fruit} do
        for _,fx in ipairs(flags[id] or {}) do
            if not (fx==84 and has(83) or fx==253 and (has(251) or has(252)) or fx==224 and has(221) or fx==236 and has(235)) then
                if lower[fx] then set(fx+1,false) end
                if fx==251 then set(253,false) end
                if fx==338 or fx==344 then set(fx-1,false) end
                set(fx,true)
            end
        end
    end
end)
hook(0x2864d4,rm.AFTER,function(c)
    local id=arg(c,1)
    if s and (id==28 and s.fruit==16104 or id==13 and (s.fruit==16103 or s.song==16212) and not has(235)) and own(arg(c)) then
        assert(rm.call_set_result(c,1))
    end
end)
hook(0x2f4ee0,rm.AFTER,function(c)
    local a=arg(c)
    if s and s.song==16208 and own(a) and u16(a+9478)==1 then
        local m=u16(a+9482)
        if gathering(a) or m>=85 and m<=87 or m==90 or m==109 or m==110 or m==312 then assert(rm.call_set_result(c,1)) end
    end
end)
hook(0xe0da0,rm.AFTER,function(c)
    if not s then return end
    local fx=arg(c,1)
    if (fx==251 and s.song==16215 or fx==253 and s.song==16214 or fx==258 and s.fruit==16110)
        and arg(c)==global(0x1885b58)+128 then assert(rm.call_set_result(c,1)) end
end)
local function add(h,off,n,cap)
    local old=g.i16(h+off)
    local v=math.min(cap,old+n)
    if v>old then g.half(h+off,v);g.put(h+932+(off-820)*2,1) end
end
local resist={[16111]=840,[16112]=842,[16113]=848,[16116]=844,[16117]=846}
hook(0xe3ff8,rm.AFTER,function(c)
    local h=arg(c)
    if not active(h) then return end
    local before=g.i16(h+826)
    add(h,826,s.attack,1600)
    if s.last~=s.attack and s.attack>0 then
        rm.log('info',('FZ: attack %d -> %d (+%d)'):format(before,g.i16(h+826),s.attack));s.last=s.attack
    end
    if s.song==16218 then add(h,828,100,100) end
    local id=s.fruit
    if id==16102 or id==16128 or id==16130 then add(h,838,id==16102 and 120 or id==16128 and 90 or 50,2000)
    elseif id==16106 then for i=840,848,2 do add(h,i,20,100) end
    elseif resist[id] then add(h,resist[id],30,100) end
end)
hook(0x2a59e0,rm.AROUND,function(c)
    local a=arg(c)
    if not s or s.fruit~=16107 or not own(a) or has(221) or has(271) or has(289) then g.next(c);return end
    local before=g.float(a+5096);g.next(c)
    local after=g.float(a+5096)
    if after>0 and after<before then g.write(a+5096,string.pack('<f',math.max(0,after-g.float(a+28)))) end
end)
assert(rm.event('host.frame',frame))
rm.log('info','FZ: fruit and song ready')
return {registered=registered,has=has,own=own,active=active,current=function() return s end}
