-- GU 1.4.0. Only the equipped model's live hunter, never the shared motion or hit tables.
local g=require('gu')
local u32,u16,byte,arg=g.u32,g.u16,g.byte,g.arg
local vt={[0]=0x1749a88,0x174a354,0x174ac20,0x174b4f0,0x174bdc4,[6]=0x174c694,
    [7]=0x174cf64,[8]=0x174d838,[9]=0x174e110,[10]=0x174e9e0,[11]=0x174f2b4,[12]=0x174fb80,[17]=0x1749a88}
local key,kind,t,live,weapon,s,hud,meter
local function reset(a)
    s={actor=a,age=0,tick=0,edge=0,counter=0,heat=0,ex=0,hits=0,ttl=0,shots={},arrows={},contacts={}}
end
local function draw()
    if not s or not s.actor then return end
    local function bar(y,name,n,max)
        rm.ui_text_at(0,y,name,0xffefc4ff)
        rm.ui_progress(85,y+5,103,8,n/max,0xffbc59ff,0x18212bdf)
    end
    if t.heat then bar(0,'炮热 '..s.heat, s.heat,100)
    elseif t.just then
        local elapsed=s.tick-(s.last or -1000)
        bar(0,elapsed>=42 and elapsed<=78 and 'J  发射' or 'J  等待',elapsed<=78 and math.min(42,elapsed) or 0,42)
    else
        if t.ex then bar(0,'EX '..s.ex,s.ex,2500) end
        bar(t.ex and 21 or 0,'连击 '..(s.hits//500),s.ttl,s.duration or 1)
    end
end
local function bind(k,w,totals,alive,equipped)
    if hud then rm.ui_remove(hud);hud=nil end
    key,kind,t,live,weapon=vt[w] and k,w,totals,alive,equipped
    if not key then s=nil;return end
    reset()
    if w==17 and meter then g.hook(0xa4fb58,rm.BEFORE,meter);meter=nil end
    if t.ex or t.combo or t.heat or t.just then
        hud=assert(rm.ui_panel('纹章',draw,{hud=true,x=26,y=155,w=218,h=t.ex and 62 or 42}))
    end
end
local function own(a)
    if not key then return false end
    local actor,e=g.hunter()
    if not actor or actor~=a then return false end
    local scene=g.global(0x188ca48)
    if scene==0 or u32(scene+28)~=5 or not live(a,vt[kind]) or weapon(a,e)~=key then
        if s.actor then reset() end
        return false
    end
    if a~=s.actor then reset(a) end
    return true
end
local function act(a)
    if u16(a+9478)~=16 then return -1 end
    local n=u16(a+9482)
    if kind==17 then return n>=0x8000 and n<=0x80ff and n-0x8000 or -1 end
    return n
end
local function dance(n)
    if kind==11 then return n==18 end
    return n==57 or n==58 or n>=118 and n<=126 or n==137 or n==138
end
local function sweep(n) return n==0 or n==9 or n==44 end
local function spin(n) return n==16 or n==24 or n==25 end
local function enter(a,n)
    if s.n==n then return end
    s.n,s.age,s.spent=n,0,false
    if t.ex then
        if not dance(n) then s.dance=false
        elseif not s.dance and s.ex>=500 and (kind==11 or n==57 or n==137 or n==138) then
            s.ex,s.dance=s.ex-500,true
        end
    end
    if t.polish then
        if n==13 then s.edge=2 elseif n==14 then s.edge=0
        elseif spin(n) and s.edge>0 then s.edge=math.min(4,s.edge+1) end
    end
    if t.fade and (n==8 or n==11) and g.float(a+11072)<10 then g.write(a+11072,string.pack('<f',10)) end
end
-- FTFA 5.3: two source frames per gauge tick, slowed during evades and jumps.
local function decay(a,n,dt)
    local slow,air=false,1
    if kind==17 then
        local group,slot=u16(a+9478),u16(a+9482)
        slow=group==1 and slot==6 or group==32 and slot>=3 and slot<=5 or n==6 or n==7 or n==35 or n==39
            or n==46 or n==59 or n==63 or n==67 or n>=75 and n<=81 or n==84 or n==85 or n>=100 and n<=113
            or n==136 or n==200 or n>=202 and n<=209
        if n==11 or n==12 or n==23 or n>=40 and n<=43 or n>=114 and n<=117 then
            local clip=u16(a+1204)
            air=clip>=1022 and clip<=1027 and .25 or .5
        elseif n==9 or n==25 or n==26 or n==34 or n>=52 and n<=56 or n>=143 and n<=152 then air=.5 end
    end
    local elapsed=(s.fraction or 0)+dt
    s.fraction=elapsed%2
    s.ttl=math.max(0,s.ttl-(elapsed-s.fraction)*air*(slow and .25 or 1))
    if s.ttl==0 then s.hits=0 end
end
local function move(a,yaw,speed)
    local old=g.read(a+4112,12)
    local angle=yaw*math.pi/32768
    g.write(a+4112,string.pack('<fff',speed*math.sin(angle),0,speed*math.cos(angle)))
    local ok,err=pcall(g.call,0x539efc,a)
    g.write(a+4112,old);assert(ok,err)
end
-- GU input is already filtered, including the touch controller. Integrate before wall resolution.
g.hook(0x27ca28,rm.AFTER,function(c)
    local a=arg(c)
    if not own(a) then return end
    local dt=g.float(a+28)
    if not (dt>0 and dt<=8) then return end
    local n=act(a)
    enter(a,n);s.tick=s.tick+dt;s.age=s.age+dt
    if s.ttl>0 then decay(a,n,dt) end
    if kind==17 then return end
    if n<0 then
        if s.edge>0 and byte(a+10057)&1==0 then s.edge=0 end
        return
    end
    if t.shift and (n==28 or n==29) and s.age>=26 and s.age<54 then
        move(a,u16(a+4076)+(n==28 and 16384 or -16384),3)
    end
    if byte(a+5172)&64~=0 or byte(a+10096)&1~=0 then return end
    if t.chain and n==2 and not s.spent and u16(a+5112)&0x20~=0 and u16(a+5108)&0x140==0 then
        local f=g.float(a+1280)
        if f>=60 and f<=98 then s.spent=true;g.call(0x2ab670,a,16,0,0) end
    end
    local run=t.run and (n==22 or n==23) and u16(a+5108)&64~=0
    if (run or t.charge and (n==9 or n==35 or n==46)) and g.call(0x27e608,a,0)~=0 then
        move(a,g.call(0x27f5d0,a),run and 1.5*t.run or 2)
    end
end)
local function window(a,angle)
    if not key or not (t.guard or t.riposte) or not own(a) then return false end
    local n=act(a)
    if not (t.riposte and sweep(n) or t.guard and (n==0 or n==1 or n==21 or n==35)) then return false end
    enter(a,n)
    if s.spent or s.age>=14 or g.float(a+5088)<150 then return false end
    local flags,k=u16(a+12820),byte(a+12822)
    if g.i16(a+12828)<0 or flags&0x100~=0 or k>=0x19 and k<=0x1d or k==0x3a or k==0x43 or k==0x44 or k==0x46 then return false end
    if g.call(0x2864c4,a,334)==1 then return true end
    if flags&0x20~=0 and g.call(0x2864c4,a,171)==0 and g.call(0x2864c4,a,317)==0 then return false end
    local delta=math.abs(((u16(a+5280)-angle+32768)&65535)-32768)
    return flags&64~=0 or delta<=(t.guard and 21845 or 16384)
end
g.hook(0x2f2ba0,rm.AFTER,function(c)
    if rm.call_result(c)==0 and window(arg(c),arg(c,1)) then assert(rm.call_set_result(c,1)) end
end)
local function block(c)
    local a=arg(c)
    if not key or not (t.guard or t.riposte) or not window(a,u16(a+12824)) or g.call(0x27bcd0,a)~=1 then return false end
    local damage,special=arg(c,2),arg(c,3)
    if damage==0 or special==0 or u32(damage)==0 then return false end
    s.spent=true;g.put(damage,0);g.write(special,'\0')
    if t.guard then
        local heal=math.min(10,g.i16(a+5080)-g.i16(a+5078))
        if heal>0 then g.call(0x2a451c,a,heal,0) end
    else s.counter=2*t.riposte end
    assert(rm.call_skip(c,1));return true
end
local function power(h,pct)
    local v=g.i16(h+56)
    if pct~=100 and v>0 then g.half(h+56,math.min(32767,math.max(1,v*pct//100))) end
end
local function recital(n) return n==11 or n==15 or n==16 or n>=22 and n<=43 or n==49 or n==50 end
g.hook(0x2b76cc,rm.AFTER,function(c)
    if not key or kind==17 then return end
    local a,h=arg(c),arg(c,1)
    if byte(h+16)~=0 or u32(h+12)~=a or arg(c,2)==h+192 or not own(a) then return end
    local n,group=act(a),u32(h+136)
    if n<0 or u32(h+132)~=u32(a+12700) then return end
    enter(a,n)
    local up=t.chain and n<=2 and group==0 or t.sweep and sweep(n) and group==0
        or t.slash and spin(n) or t.upper and n==4 and group==4 or t.finish and n==6
        or t.fade and (n==8 or n==11) or t.lunge and (n==23 or n==25) or t.arc and n==3
        or t.play and recital(n) and group==0 or t.poke and (n==18 or n==54) and group==1 or t.rise and n==46
    local pct=up and 125 or 100
    if t.riposte and sweep(n) and group==0 then pct=pct+s.counter*10;s.counter=0 end
    if kind==11 and group<=1 then
        pct=pct+s.edge*5+(t.combo and s.hits//500*3 or 0)+(s.dance and 50 or 0)
    end
    power(h,pct)
end)
-- Read the old weapon's published HUD cells, never its private pointers. Its own EX is not ours to spend.
meter=function(c)
    if not key or kind~=17 or not s.actor then return end
    local sprite,p=arg(c),arg(c,1)
    if sprite==0 or p==0 or u32(sprite+256)~=0x465a5446 then return end
    local x,y=g.float(p),g.float(p+4)
    if x<0 or x>=4608 or y<0 or y>=1008 or x%144~=0 or y%72~=0 or g.float(p+8)~=x+144 or g.float(p+12)~=y+72 then return end
    local i=math.floor(x/144+32*(y/72))
    if i<130 then s.short,s.clock,s.tier,s.sample=i<65,i%65,0,s.tick
    elseif i>=131 and i<=135 and s.clock and s.clock>0 then s.tier=i-130 end
end
local gains={[0]=1000,1250,1500,2000,2500,3000}
local function charge(enemy,contact)
    local status=u32(enemy+5160)
    if status==0 then return end
    local sum,count,zone=0,0,contact.zone
    local value=zone>=8 and 100 or 0
    for i=0,7 do
        local row=u32(status+1048+4*i)
        local v=row~=0 and byte(row+1) or 0
        if v>0 then count=count+1;sum=sum+v end
        if i==zone then value=v end
    end
    if sum==0 or value==0 then return end
    local relative=zone>=8 and 100 or value*count*100//sum
    local base=(relative*2+4)//5
    if contact.short then base=base*1200//1000 end
    if base==0 then return end
    local tier=math.max(s.hits//500,contact.tier)
    s.duration=(300-18*tier)*(t.combo and 3 or 2)
    s.ttl=s.duration
    s.hits=math.min(2500,math.max(s.hits,tier*500)+base)
    if t.ex and not contact.dance then s.ex=math.min(2500,s.ex+(base*gains[s.hits//500]//1000)*3//2) end
    if not s.logged then
        rm.log('info',('Sigil: stance=%d tier=%d zone=%d gain=%d EX=%d clock=%d form=%s'):format(kind,contact.tier,zone,base,s.ex,s.duration,
            contact.short==nil and 'GU' or contact.short and 'short' or 'long'))
        s.logged=true
    end
end
local function capture(c)
    if not key or not (t.ex or t.combo) then return end
    local h,enemy,part=arg(c,1),arg(c,2),arg(c,6)
    if h==0 or enemy==0 or part==0 or byte(h+109)~=1 or byte(h+16)~=0 then return end
    local a=u32(h+12)
    if not own(a) then return end
    local n=act(a)
    if n<0 then return end
    if kind==17 then
        if h~=a+12320 and h~=a+12504 then return end
    elseif u32(h+132)~=u32(a+12700) then return end
    enter(a,n)
    local fresh=s.sample and s.tick-s.sample<=4 or nil
    -- collision+6 selects the hitzone, not the stagger part exposed as hit_context.part.
    s.contacts[enemy]={h=h,sn=u16(h+52),zone=byte(part+6),tick=s.tick,short=fresh and s.short,
        tier=fresh and s.tier or 0,dance=dance(n),boost=s.dance}
end
local function bonus(c,v)
    if kind~=17 then return end
    -- Only extend a lapsed chain, never apply the carrier's active tier twice.
    local extra=t.combo and s.ttl>0 and s.ttl<=s.duration//3 and math.max(0,s.hits//500-v.tier)*3 or 0
    local pct=extra+(v.boost and 50 or 0)
    local d=arg(c,2)
    if pct>0 and d>0 and d<32768 then assert(rm.call_set_arg(c,2,math.min(32767,d*(100+pct)//100))) end
end
assert(rm.hook('game.hit',rm.BEFORE,0,capture))
if rm.hit_context then
    local function matched(c,settle)
        if not key or not (t.ex or t.combo) then return end
        local h=rm.hit_context(c)
        if not h or not h.target then return end
        local v=s.contacts[h.target]
        if settle then s.contacts[h.target]=nil end
        if not v or not h.is_local or h.attribution~='matched' or h.aggregate or h.attack~=v.h
            or h.attack_number~=v.sn or h.attacker~=s.actor or s.tick-v.tick>4 or not own(h.attacker) then return end
        if not settle then v.instance=h.attack_instance_id;bonus(c,v)
        elseif v.instance and h.settled and h.positive and h.hp_confirmed and h.pending_count==1 and h.attack_instance_id==v.instance then
            charge(h.target,v)
        end
    end
    assert(rm.hook('game.hit.damage',rm.BEFORE,0,function(c) matched(c,false) end))
    assert(rm.hook('game.hit.settle',rm.AFTER,0,function(c) matched(c,true) end))
else
    -- P4 has no settled HP context. Only accept a positive delta inside this exact melee contact.
    local function queued(p)
        local n=0
        for off=0x488,0x496,2 do n=n+g.i16(p+off) end
        return n
    end
    g.hook(0x9d6f8,rm.BEFORE,function(c)
        if not key or kind~=17 or s.busy~=arg(c) then return end
        local v=s.contacts[s.busy]
        if v and v.h==s.blade then bonus(c,v) end
    end)
    g.hook(0x16c0c0,rm.AROUND,function(c)
        if not key or not (t.ex or t.combo) or s.busy then g.next(c);return end
        local h,enemy=arg(c,1),arg(c,2)
        if h==0 or enemy==0 or not own(u32(h+12)) then g.next(c);return end
        local status=u32(enemy+5160)
        if status==0 then g.next(c);return end
        local a,hp,old=s.actor,u32(status+880),queued(status)
        s.busy,s.blade,s.contacts[enemy]=enemy,h,nil
        g.next(c)
        local v=s.contacts[enemy]
        s.busy,s.blade,s.contacts[enemy]=nil,nil,nil
        if v and v.h==h and status==u32(enemy+5160) and hp<0x80000000 and hp>math.max(0,old) and queued(status)>old and own(a) then charge(enemy,v) end
    end)
end
-- Let GU choose the projectile, its hit count and coating cost from the new row.
g.hook(0x4784b8,rm.BEFORE,function(c)
    if not key or not t.pierce then return end
    s.arrows[arg(c)]=nil
    local spec=arg(c,1)
    if spec==0 or u32(spec)~=g.base+0x17619e8 or u32(spec+4)~=52 or byte(spec+33)==0 or u16(spec+20)~=0 then return end
    local a,row=u32(spec+12),byte(spec+34)
    if row>=1 and row<=15 and own(a) and act(a)==37 then
        g.write(spec+34,string.char(11+(row-1)%5));s.arrows[arg(c)]=spec
    end
end)
local function projectile(a,h)
    local shell=u32(h+12)
    if shell==0 then return end
    local spec=u32(shell+4972)
    if spec==0 or u32(spec+12)~=a then return end
    local family,id=u32(spec+4),u32(spec+8)
    if t.pierce and family==52 and id>=10 and id<=14 and s.arrows[shell]==spec then return 'pierce' end
    local sn=u16(h+52)
    if s.shots[h]==sn then return end
    s.shots[h]=sn
    if t.stun and family==46 and id<=1 then
        local ko=byte(h+86)
        if ko<128 then g.write(h+86,string.char(math.min(127,ko+30))) end
    elseif family==42 and (t.just or t.heat) then
        local dt=s.tick-(s.last or -1000)
        if t.just and dt>=42 and dt<=78 then power(h,130) end
        if t.heat then
            if s.heat==100 then s.heat=0;power(h,150) else s.heat=s.heat+25 end
        end
        s.last=s.tick
    end
end
local function stretch(p,a,mode)
    local form=byte(p)
    if form~=1 and form~=2 then return end
    local x,y,z=g.float(p+8),g.float(p+12),g.float(p+16)
    if mode=='reach' then
        local ax,az=g.float(a+64),g.float(a+72)
        for i=8,form==1 and 8 or 20,12 do
            local px,py,pz=g.float(p+i),g.float(p+i+4),g.float(p+i+8)
            g.write(p+i,string.pack('<fff',px+(px-ax)*0.2,py,pz+(pz-az)*0.2))
        end
        g.write(p+4,string.pack('<f',g.float(p+4)*1.2))
    elseif mode=='rise' then
        g.write(p,'\2');g.write(p+20,string.pack('<fff',x,y+160,z))
    else
        local owner=mode=='arc' and a or u32(a+12)
        local yaw=u16(owner+4076)*math.pi/32768
        local d=mode=='arc' and 120 or 45
        local dx,dz=math.cos(yaw)*d,-math.sin(yaw)*d
        g.write(p,'\2');g.write(p+8,string.pack('<ffffff',x-dx,y,z-dz,x+dx,y,z+dz))
    end
end
local function expand(c)
    if not key or kind==17 then return end
    local h,count=arg(c),rm.call_result(c)
    if count<1 or count>64 then return end
    local m,slot=g.global(0x1857830),u32(h+28)
    if m==0 or slot+count>u32(m+10288) or u32(m+10288)>64 then return end
    local mode,a
    if byte(h+16)==2 and byte(h+110)==0 then
        a=u32(h+112)
        if not own(a) then return end
        mode=projectile(a,h);a=h
    elseif byte(h+16)==0 then
        a=u32(h+12)
        if not own(a) or u32(h+132)~=u32(a+12700) then return end
        local n,group=act(a),u32(h+136)
        if n<0 then return end
        if t.drill and n==4 and group==0 then
            local sn=u16(h+52)
            if s.drill~=sn then s.drill=sn;s.split=s.tick+13
            elseif s.split and s.tick>=s.split then
                s.split=nil;s.drill=g.call(0x16b920,m);g.half(h+52,s.drill);power(h,50)
            end
        end
        if t.reach and ((kind==0 or kind==1 or kind==3 or kind==7) and group==0 or kind==11 and group<=1 or kind==2 and group<=4) then mode='reach'
        elseif t.rise and n==46 then mode='rise'
        elseif t.arc and n==3 then mode='arc' end
    end
    if mode then for i=slot,slot+count-1 do stretch(m+8240+32*i,a,mode) end end
end
return {bind=bind,expand=expand,block=block}
