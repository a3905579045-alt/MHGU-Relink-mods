-- Exercise the shipped callbacks and their HUD, without exporting test state from moves.lua.
package.path=arg[1]..'/?.lua;'..package.path
local a,enemy,status,part,zone,scene,sprite,rect,m=100000,200000,210000,220000,230000,240000,250000,260000,270000
local h=a+12320
local mem,hooks,draw,labels,alive,key,skill
local function get(p) return mem[p] or 0 end
local function put(p,n) mem[p]=n end
local function register(off,phase,fn) assert(not hooks[off]);hooks[off]=fn;return true end
package.loaded.gu={base=0,hook=register,byte=get,u32=get,u16=get,i16=get,float=get,global=get,put=put,half=put,
    hunter=function() return a,1 end,arg=function(c,i) return c[i or 0] end,
    write=function(p,s) assert(#s==1);put(p,s:byte()) end,next=function(c) c.next() end,
    call=function(off,x,id)
        assert(x==a)
        if off==0x2864c4 then return id==skill and 1 or 0 end
        assert(off==0x27bcd0);return 1
    end}
rm={BEFORE=1,AFTER=2,AROUND=3,log=function() end,
    hook=function(off,phase,prio,fn) return register(off,phase,fn) end,
    call_result=function(c) return c.result end,call_skip=function(c,n) c.result=n;return true end,
    call_set_result=function(c,n) c.result=n;return true end,
    call_set_arg=function(c,i,n) c[i]=n;return true end,
    ui_panel=function(_,fn) draw=fn;return 1 end,ui_remove=function() draw=nil end,
    ui_text_at=function(_,y,name) labels[y]=name end,ui_progress=function() end}
local function meter()
    labels={};draw();return labels[0],labels[21]
end
local function tick(n,dt)
    put(a+9482,n);put(a+28,dt or 1);hooks[0x27ca28]({[0]=a})
end
local function cell(i)
    local x,y=i%32*144,i//32*72
    put(rect,x);put(rect+4,y);put(rect+8,x+144);put(rect+12,y+72)
    hooks[0xa4fb58]({[0]=sprite,rect})
end
local function hit(bad)
    local c={[1]=h,[2]=enemy,[6]=part}
    local d={[0]=enemy,0,100,attacker=a,target=enemy,attack=h,attack_number=7,is_local=true,attribution='matched',attack_instance_id=3}
    if rm.hit_context then
        hooks['game.hit'](c);hooks['game.hit.damage'](d)
        d.positive,d.settled,d.hp_confirmed,d.pending_count=true,true,true,1
        for k,v in pairs(bad or {}) do d[k]=v end
        hooks['game.hit.settle'](d);hooks['game.hit.settle'](d)
    else
        c.next=function()
            hooks['game.hit'](c);hooks[0x9d6f8](d)
            if not bad then put(status+0x488,get(status+0x488)+d[2]) end
        end
        hooks[0x16c0c0](c)
    end
    return d[2]
end
for _,p5 in ipairs{true,false} do
    mem,hooks,alive,key,skill={},{},true,1,nil
    rm.hit_context=p5 and function(c) return c end or nil
    package.loaded.moves=nil
    local moves=require('moves')
    put(0x188ca48,scene);put(scene+28,5);put(a+9478,16);put(h+109,1);put(h+12,a);put(h+52,7)
    put(enemy+5160,status);put(status+880,50000);put(status+1048,zone);put(zone+1,50);put(sprite+256,0x465a5446)
    local function bind(kind,t)
        moves.bind(1,kind,t,function() return alive end,function() return key end)
    end
    bind(17,{ex=1,combo=1});tick(0x8000);cell(129)
    if p5 then
        for _,bad in ipairs{{aggregate=true},{positive=false},{settled=false},{is_local=false},{hp_confirmed=false},
            {attribution='ambiguous'},{attack_number=8},{attack_instance_id=4},{pending_count=2}} do hit(bad) end
    else hit(true) end
    assert(meter()=='EX 0')
    for i=1,9 do assert(hit()==100) end
    assert(meter()=='EX 540');tick(0x8039);assert(hit()==150 and meter()=='EX 40')
    tick(0x803a);assert(hit()==150 and meter()=='EX 40')
    alive=false;tick(0x8000);assert(not meter());alive=true;tick(0x8000);assert(meter()=='EX 0')
    cell(64);cell(131);hit();local ex,chain=meter();assert(ex=='EX 90' and chain=='连击 1')
    for i=1,71 do tick(0x8000,8) end
    cell(65);assert(hit()==103)
    for i=1,106 do tick(0x8000,8) end
    assert(select(2,meter())=='连击 0')
    key=2;tick(0x8000);assert(not meter());key=1;tick(0x8000);assert(meter()=='EX 0')
    bind(11,{ex=1});tick(0);for i=1,9 do hit() end
    tick(18);put(h+56,30);hooks[0x2b76cc]({[0]=a,h,0});assert(get(h+56)==45 and meter()=='EX 40')
    bind(0,{riposte=1});tick(0);put(a+5088,150);put(enemy,10)
    local c={[0]=a,0,enemy,part}
    put(a+12824,32768);assert(not moves.block(c) and get(enemy)==10)
    put(a+12824,0);assert(moves.block(c) and c.result==1 and get(enemy)==0)
    put(enemy,10);assert(not moves.block(c));put(h+56,30);hooks[0x2b76cc]({[0]=a,h,0});assert(get(h+56)==36)
    for _,w in ipairs{0,8} do
        bind(w,w==0 and {riposte=1} or {guard=1});tick(0)
        local function check(angle,flags)
            local hit={[0]=a,angle,result=0};put(a+12820,flags);put(a+12824,angle)
            hooks[0x2f2ba0](hit);return hit.result
        end
        skill=nil;assert(check(0,32)==0)
        skill=171;assert(check(0,32)==1 and check(32768,32)==0 and not moves.block(c))
        skill=334;assert(check(32768,256)==0 and not moves.block(c))
        put(a+5088,149);assert(check(32768,0)==0 and not moves.block(c));put(a+5088,150)
        put(enemy,10);assert(check(32768,32)==1 and moves.block(c) and get(enemy)==0)
        assert(check(32768,0)==0 and not moves.block(c))
    end
    bind(4,{heat=1});put(0x1857830,m);put(m+10288,1);put(h+16,2);put(h+112,a);put(h+12,enemy)
    put(enemy+4972,part);put(part+12,a);put(part+4,42);put(h+56,20)
    for i=1,5 do
        put(h+52,i);for j=1,2 do moves.expand({[0]=h,result=1}) end
        assert(get(h+56)==(i==5 and 30 or 20))
    end
    assert(meter()=='炮热 0');moves.bind();assert(not draw)
end
print('PASS: P5 settlement / P4 delta, HUD tiers, EX and expiry, death, swap, dual stance, guard and projectile deduplication')
