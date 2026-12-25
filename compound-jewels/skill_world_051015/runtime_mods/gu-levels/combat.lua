-- Additional local battle effects for GU weapons. State belongs to one quest and is never serialized.
local g,h=require('gu'),require('hunt')
local arg,hook,u32,u16,byte,call=g.arg,g.hook,g.u32,g.u16,g.byte,g.call
local has,own,current=h.has,h.own,h.current
local function live(a)
    if not own(a) or g.i16(a+5078)<=0 or byte(a+5068)&4~=0 then return false end
    local q=g.global(0x188ad90)
    return q~=0 and byte(q+80)==2
end
local function kind() return byte(current().e+1236) end
local function time()
    local clock,q=g.global(0x2126764),g.global(0x188ad90)
    local fps=clock~=0 and g.float(clock+56) or 60
    if fps<1 or fps>240 then fps=60 end
    return -u32(q+28)/fps
end
local function virtual(a,offset) return call(u32(u32(a)+offset)-g.base,a) end
local function fput(p,v) g.write(p,string.pack('<f',v)) end
-- GU 1.4.0: all 14 hunter vtables point to 2a2444. Never call back into GU during the stat rebuild.
local function drawn(a) return byte(a+10057)&1~=0 end
local function wolf(a)
    if (has(337) or has(338)) and g.float(a+0x13e4)==150 and call(0x2a3dc4,a)==0 then return has(338) and 2 or 1 end
    return 0
end
local sharp={[0]=5,1,3,2,[7]=2,[8]=2,[9]=2,[11]=1,[12]=3,[13]=2,[14]=2}
local gain={[0]=30,[1]=40,[3]=40,[7]=20,[8]=30,[9]=40,[14]=40}
local chains={[0]={7,21,15},{20,46,10},{8,28,15},{13,36,12},{28,76,13},[6]={36,98,11},[7]={14,38,12},[8]={13,36,12},[9]={13,36,12},[10]={16,48,12},[11]={16,38,11},[12]={11,32,14},[13]={14,38,12},[14]={13,36,12}}
local function chain(s)
    if not has(346) or not s.untilHit or time()>=s.untilHit or s.weapon~=kind() then return 0 end
    local v=chains[s.weapon]
    return s.hits>=v[2] and 2 or s.hits>=v[1] and 1 or 0
end
hook(0xe1fe4,rm.AFTER,function(c)
    local holder,s=arg(c),current()
    if not h.active(holder) or not live(s.a) then return end
    local a,w=s.a,kind()
    local p=holder+826
    local raw=g.i16(p)
    if raw<=0 then return end
    if s.stacks and has(341) then
        raw=raw+(gain[w] or 0)*math.min(5,s.stacks)+(gain[w] or 0)*math.max(0,s.stacks-5)//2
    end
    if has(347) and sharp[w] then raw=raw+100 end
    if has(348) then
        local rate=g.i16(holder+828)+30
        raw=raw+math.floor(math.sqrt(9*math.max(0,rate-100)))
        g.half(holder+828,math.min(100,rate))
    end
    if has(342) and drawn(a) then raw=raw*6//5 end
    g.half(p,math.min(32767,raw))
end)
hook(0x29cec4,rm.AROUND,function(c)
    local a,s=arg(c),current()
    if not own(a) then g.next(c);return end
    if not live(a) then s.hits,s.stacks,s.untilHit,s.draw=nil,nil,nil,nil;g.next(c);return end
    if not has(342) then s.draw=nil;g.next(c);return end
    local draw=drawn(a)
    local dash=g.float(a+0x2904)
    local stamina=g.float(a+0x13e0)
    if draw~=s.draw then s.draw=draw;call(0x26fc24,s.e) end
    g.next(c)
    if dash>0 then
        local now=g.float(a+0x2904)
        if now>0 and now<dash and not (kind()==11 and virtual(a,0x4c4)==1) then fput(a+0x2904,math.max(0,2*now-dash)) end
    elseif draw and g.float(a+0x2904)<=0 and call(0x2a3dc4,a)==0 then
        fput(a+0x13e0,math.max(0,math.min(stamina,g.float(a+0x13e0))-g.float(a+28)))
    end
end)
-- Keep situational GU bonuses and the native positive/negative critical roll.
hook(0x17885c,rm.AROUND,function(c)
    local a,hit=arg(c,4),arg(c,1)
    if not live(a) or byte(hit+50)&2==0 then g.next(c);return end
    local w,m=wolf(a),chain(current())
    if w==0 and m==0 then g.next(c);return end
    local rate=g.i16(hit+144)
    local result=arg(c,5)
    g.half(hit+144,rate+(w>0 and 50 or 0)+(m==2 and 50 or m==1 and 35 or 0))
    g.next(c);g.half(hit+144,rate)
    if result~=0 and byte(hit+84)==2 then
        fput(result,g.float(result)+(w==2 and 0.10 or 0)+(m==2 and 0.15 or m==1 and 0.10 or 0))
    end
end)
hook(0x2a69dc,rm.AFTER,function(c)
    local a=arg(c)
    if live(a) then
        local n=wolf(a)
        if n>rm.call_result(c) then assert(rm.call_set_result(c,n)) end
    end
end)
local function queued(p)
    local n=0
    for off=0x488,0x496,2 do n=n+g.i16(p+off) end
    return n
end
hook(0x16c0c0,rm.AROUND,function(c)
    local s,hit,enemy=current(),arg(c,1),arg(c,2)
    if not s or not (has(343) or has(344) or has(346)) or not live(s.a) or byte(hit+109)~=1 then g.next(c);return end
    local a=s.a
    local owner=byte(hit+16)==0 and u32(hit+12) or byte(hit+110)==0 and u32(hit+112)
    local status=u32(enemy+0x1428)
    if owner~=a or status==0 or s.busy then g.next(c);return end
    local hp,old=u32(status+0x370),queued(status)
    s.busy=true;g.next(c);s.busy=nil
    if hp>=0x80000000 or status~=u32(enemy+0x1428) or not live(a) then return end
    local damage=math.min(hp-math.max(0,old),queued(status)-old)
    if damage<=0 then return end
    if has(346) and chains[kind()] then
        local now=time()
        if not s.untilHit or now>=s.untilHit or kind()~=s.weapon then s.hits=0 end
        s.hits,s.untilHit,s.weapon=s.hits+1,now+chains[kind()][3],kind()
    end
    local high=has(344)
    if not high and not has(343) then return end
    local roll
    repeat roll=call(0x27c8f8) until roll<65500
    if roll%100>=(high and 40 or 20) then return end
    local heal=math.min(g.i16(a+5080)-g.i16(a+5078),high and 30 or 20,math.max(1,damage*(high and 15 or 10)//100))
    if heal>0 then call(0x2a451c,a,heal,0) end
end)
-- Follow only accepted monster contacts, keeping a separate history for each local hunt.
hook(0x178b00,rm.AROUND,function(c)
    local hit,a,s=arg(c,1),arg(c,2),current()
    if not live(a) or not has(341) then g.next(c);return end
    local via=byte(hit+16)
    local owner=via==1 and u32(hit+12) or via~=0 and via~=3 and byte(hit+110)==1 and u32(hit+112)
    local ring,key=byte(a+12776),owner and owner~=0 and (owner<<16|u16(hit+52))
    g.next(c)
    if byte(a+12776)~=ring and byte(a+12768)~=0 then s.contact=key end
end)
-- Style guards recheck the cone at both contact and settlement. GU's 0x40 skips only direction.
local function resolveGuard(c)
    local a=arg(c)
    if not own(a) or not has(334) then return g.next(c) end
    local p=a+12820
    local flags=byte(p)
    if flags&0x40~=0 then return g.next(c) end
    g.write(p,string.char(flags|0x40))
    local ok,result=pcall(g.next,c)
    g.write(p,string.char(byte(p)&~0x40))
    assert(ok,result)
    return result
end
-- An automatic fallback may make the guard succeed even when its manual input check failed.
local checking
hook(0x282f58,rm.AFTER,function(c)
    if checking and arg(c)==checking.a and arg(c,2)==16 and arg(c,3)==0 then checking.manual=rm.call_result(c)~=0 end
end)
hook(0x2f2ba0,rm.AROUND,function(c)
    local s,old=current(),checking
    checking=s and s.guard and s.guard.testing and own(arg(c)) and {a=s.a}
    local ok=resolveGuard(c)
    if checking and checking.manual==false and ok~=0 then s.guard.auto=true end
    checking=old
end)
hook(0x2f0670,rm.AROUND,function(c)
    local s=current()
    if not s or not s.guard or not own(arg(c)) then resolveGuard(c);return end
    local frame=s.guard
    frame.testing,frame.auto=true,false
    local ok=resolveGuard(c);frame.testing=false
    if ok==1 and not frame.auto then frame.ok=true end
end)
local launches={[4]=true,[6]=true,[25]=true,[64]=true,[65]=true,[67]=true,[98]=true,[117]=true,[141]=true}
hook(0x2f22e8,rm.BEFORE,function(c)
    local s=current()
    if s and s.guard and own(arg(c)) and launches[arg(c,2)] then s.guard.launch=true end
end)
hook(0x2ee508,rm.AROUND,function(c)
    local a,s=arg(c),current()
    if not live(a) or not has(341) or not s.contact or byte(a+12768)==0 then g.next(c);return end
    local key,frame,prev=s.contact,{},s.guard
    s.guard,s.contact=frame,nil;g.next(c);s.guard=prev
    if frame.ok and gain[kind()] then
        s.contacts=s.contacts or {}
        for _,k in ipairs(s.contacts) do if k==key then return end end
        table.insert(s.contacts,key);if #s.contacts>20 then table.remove(s.contacts,1) end
        if s.untilGuard and time()<s.untilGuard or s.stacks==10 then return end
        s.stacks=(s.stacks or 0)+1;s.untilGuard=time()+1
    elseif frame.launch and s.stacks then s.stacks,s.untilGuard=nil,nil
    else return end
    call(0x26fc24,s.e)
end)
return {live=live,kind=kind,time=time,sharp=sharp}
