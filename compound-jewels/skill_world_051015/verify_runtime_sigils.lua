-- Drive the shipped GU controllers and render callbacks against two disposable menu trees.
package.path=arg[1]..'/?.lua;'..package.path
local plans,cfg=require('sigil_data'),require('rules')
local frame,rebuild,notice,dialog,fail_draw,rebuilding
local mem,hooks,labels={},{},{}
local e,scene,player,bag,chest=10000,20000,30000,40000,50000
local smith,gear,shop_panel,box_panel,pad,hud,help,copy=60000,80000,81000,82000,90000,120000,121000,125000
local gfx,panel,item,bitmap=140000,141000,142000,143000
local desc,svc,buf,query=145000,146000,147000,148000
local extended,model,shown,fail_panel
local h=e+4
local globals={[0x188ad90]=0,[0x188ca48]=scene,[0x1897f78]=player,[0x18584b8]=bag,[0x1858438]=chest,
    [0x188c670]=pad,[0x1899458]=1,[0x1899220]=2,[0x2126998]=gfx,[0x18583a8]=3,[0x18583ac]=4}
local waived,freeze,fail=false,false,false
local function get(p) return mem[p] or 0 end
local function put(p,n) mem[p]=n end
local function weapon(kind,id)
    extended,model=nil,nil
    if kind>=16 then extended,model=0x10000+kind,id;kind,id=0,0 end
    put(e+332,kind);put(e+1236,kind);put(e+28,kind+7);put(e+30,id)
end
local function reset()
    put(h+826,365);put(h+828,30);put(h+838,500)
    put(h+830,1);put(h+832,5);put(h+834,30);put(h+836,122)
end
local function read(p,n)
    if p==bag+26 then return '' end
    if p==chest+26 then return string.pack('<II',get(343),get(344)) end
    local t={};for i=0,n-1 do t[i+1]=string.char(get(p+i)&255) end
    return table.concat(t)
end
local function write(p,s)
    if p==bag+26 then return end
    if p==chest+26 then mem[343],mem[344]=string.unpack('<II',s);return end
    assert(p>=copy and p+#s<=copy+96+16*384+84 or p==buf or p==query or p==desc+32 or #s==1 and
        (p==smith+8049 or p==gear+349 or p==help+84 or p==gear+864 or p==panel+80 or p>=bitmap+988 and p<bitmap+1032))
    for i=1,#s do put(p+i-1,s:byte(i)) end
end
local function str(p)
    if p<300 then return tostring(p) end
    assert(p>=copy+96 and p<copy+96+16*384)
    local s=string.unpack('z',read(p,384));assert(utf8.len(s));return s
end
local function call(off,x,y,n,v)
    if off==0x26fc24 then assert(x==e);reset();rebuild(h)
    elseif off==0x7cbdb4 then assert(x==buf and y==-1);return 0xc0000012
    elseif off==0x7aef68 then assert(x==0x40000012);return desc
    elseif off==0x19c21c then assert(x==bag);return get(bag+y)
    elseif off==0x199048 then assert(x==chest);return get(y)
    elseif off==0x54ff80 then assert(x==343 or x==344);if not freeze then put(x,get(x)-y) end
    elseif off==0x523150 then assert(x==player and y<0);if not fail then put(x+36,get(x+36)+y) end
    elseif off==0x65d9e8 then return dialog and 1 or 0
    elseif off==0x54edec then assert(x==copy and y>=1 and y<=6);put(x+14,y)
    elseif off==0x55d2b4 then return hud
    elseif off==0x65cb3c then if x==smith and y==10 then return panel end;assert(x==hud and y==4);return help
    elseif off==0x65cba0 or off==0x65cbc4 then assert(x==smith and y==10);shown=off==0x65cba0
    elseif off==0x194228 then
        assert(x==3 and (y==343 or y==344));put(item+8,y);put(item+24,44);put(item+25,y==343 and 11 or 1);return item
    elseif off==0xb84114 then assert(x==4 and y==2*get(item+8));return 1000+y
    elseif off==0x560d3c then assert(x==1 and n==1);return 0xff000000|y
    elseif off==0x56e808 then assert(x==help);labels.help=str(v)
    elseif off==0x56ea08 then assert(x==box_panel);labels[y]=str(v)
    elseif off==0x55bac0 then return v
    elseif off==0x550354 then return y
    elseif off~=0x54f260 and off~=0x56e6fc then error(('unexpected call: %x'):format(off)) end
    return 0
end
local A,B,Y,up,down,left,right=0x2000,0x4000,0x8000,0x10,0x40,0x80,0x20
local function native(c)
    assert(not c.used);c.used=true
    if c.extract then return c.extract() end
    if c.result~=nil then return c.result end
    if c[1]==shop_panel then
        local cur,rows=get(shop_panel+76),get(shop_panel+84)
        if cur==smith+8036 then assert(rows==smith+11540 and not shown);return 0 end
        assert(cur==copy and rows==copy+36);assert(not fail_draw,'fixture render failure')
        for j=1,get(cur+14) do labels[j]=str(string.unpack('<I',read(rows+8*j,4))) end
    elseif c[1]==panel then
        local p=get(panel+76)
        assert(p==copy+96+16*384 and not fail_panel,'fixture material failure')
        local _,color,icon,on,_,need,owned,_,name=string.unpack('<I4I4I2BBI2I2I4I4',read(p,24))
        local id=(name-1000)//2
        assert((id==343 or id==344) and icon==44 and on==1 and color==0xff000000+(id==343 and 11 or 1))
        assert(read(p+24,60)==string.rep('\0',60) and owned==get(id)+get(bag+id))
        labels.id,labels.owned,labels.need=id,owned,need
    elseif c[1]==copy then
        local row,count=get(copy+13),get(copy+14)
        assert(row<count and row>=0)
        put(copy+13,(row+(c[2]==down and 1 or c[2]==up and -1 or 0))%count)
    elseif c[1]==smith or c[1]==gear then
        local shop=c[1]==smith
        local p=shop and smith+8036 or gear+336
        if not dialog and c.key&(A|B)==0 and get(scene+28)==2 then
            local sub={p,c.key};hooks[0x54ee98](sub);assert(sub.used)
            if not shop then put(gear+132,get(gear+349)) end
        end
        c.original=get(p+13);assert(c.original<(shop and 4 or 6))
        if not shop then assert(c.original==get(gear+132)) end
    end
    return 0
end
package.loaded.gu={base=0,u32=get,byte=get,u16=get,i16=get,put=put,half=put,call=call,read=read,write=write,
    global=function(off) return assert(globals[off]) end,material_patch=function() return waived end,
    hunter=function() return 1,e,bitmap end,arg=function(c,i) if type(c)=='number' then return c end;return c[1+(i or 0)] end,
    hook=function(off,phase,fn) assert(not hooks[off]);hooks[off]=fn end,next=native}
rm={BEFORE=1,AFTER=2,AROUND=3,call_result=function(c)return c.result end,hook=function(off,phase,prio,fn)
        if type(off)=='string' then assert(not hooks[off]);hooks[off]=fn;return true end
        assert(off==0xe1fe4 and phase==2)
        rebuild=function(c) rebuilding=true;fn(c);rebuilding=false end
        return true
    end,
    romfs_exists=function(path) return path=='nativeNX/plugins/mhgu-sdk.nro' end,
    guest_alloc=function(n)
        if n==20 then return query elseif n==#'mhgu::WeaponRegistryV9\0' then return buf end
        assert(n==96+16*384+84);return copy
    end,
    guest_exec=function(p,entry,v)
        assert(not rebuilding and p==query,'WPN9 nested in stat rebuild')
        if entry==1 then return extended or get(e+332) end
        assert(entry==2 and v==buf)
        if not model then return 0 end
        put(buf,1);put(buf+4,model);return 1
    end,
    call_set_arg=function(c,i,v) c[i+1]=v;return true end,
    call_set_result=function(c,v) c.result=v;return true end,
    call_skip=function(c,r) assert(not c.used and r==0);c.used=true;return true end,
    notify=function(title,msg) assert(title=='纹章装备' and msg:find('保留第一枚')) end,
    event=function(ev,fn) assert(ev=='host.frame');frame=fn;return true end,
    log=function(_,s) if s:match('^Sigil: ') and not s:match('scene=') then notice=s end end}
put(desc+4,buf);write(desc+32,'WPN9');put(desc+36,svc);put(svc+4,1);put(svc+16,2)
local s=require('sigils')
put(smith+52,1);put(panel,0x176e640);put(panel+76,smith+11808)
put(smith+4,1);put(smith+8050,4);put(smith+11540,7)
put(shop_panel+76,smith+8036);put(shop_panel+84,smith+11540)
put(gear+64,3);put(gear+88,1);put(gear+116,5);put(gear+350,6)
put(box_panel+156,3);put(box_panel+36,1);put(box_panel+180,1);put(box_panel+84,gear+300);put(box_panel+92,9)
put(hud+52,1);put(help,0x1777bc0);put(help+36,1)
local function key(root,b,delay)
    frame()
    local c={root,key=b};put(pad+27644,b);notice=nil;labels={}
    hooks[root==smith and 0x6f1ae8 or 0x713db8](c);assert(c.used)
    if not delay then frame() end
    if root==smith then
        if get(scene+28)==2 and get(smith+4)==1 then hooks[0x592ffc]({shop_panel}) end
        if shown then hooks[0x58a924]({panel}) end
        assert(get(panel+76)==smith+11808)
        assert(get(shop_panel+76)==smith+8036 and get(shop_panel+84)==smith+11540)
    else hooks[0x5c1fa4]({box_panel}) end
    return c.original
end
local groups={-1,13,14,17,16,0,7,1,11,2,12,3,9,8,6,4,10}
local function enter(root,kind)
    put(smith+8049,0);put(gear+349,0);put(gear+132,0)
    if root==smith then
        key(smith,up);assert(labels[5]:match('ICON OT_FIGHT.*纹章制作'))
    else
        for i=1,3 do key(gear,down) end
        assert(labels[0x15]:match('ICON OT_FIGHT.*纹章装备') and get(gear+349)==3)
    end
    assert(not key(root,A))
    if root==smith then
        assert(labels.help:find('请选择想生产的纹章。'))
        local at=1
        while groups[at]~=(kind or -1) do at=at+1;assert(groups[at]) end
        for _=1,(at-1)//6 do key(smith,right) end
        for _=1,(at-1)%6 do key(smith,down) end
        if kind==13 or kind==14 then assert(labels.help:find('3 项配方')) end
        key(smith,A);assert(shown and labels.help:find('请选择想生产的纹章。'))
        if kind and kind>=0 then
            if kind==13 or kind==14 then assert(labels[3] and not labels[4])
            else assert(labels[1]:find('%[皇%]') and labels[2]:find('%[极%]') and not labels[3]) end
        end
    end
end
local function result(expected) assert(notice and notice:find(expected,1,true),tostring(notice)) end
local function make(expected)
    enter(smith);key(smith,A);assert(labels[1]:find('确认制作'));key(smith,A);result(expected)
    key(smith,B);assert(not shown);key(smith,B);put(smith+4,0);key(smith,B);put(smith+4,1)
end
local function roundtrip()
    local data=s.pack();local saved,pos=s.load(data,1)
    assert(pos==#data+1);s.bind(saved);frame();assert(s.pack()==data);return saved
end
weapon(10,14);s.bind({});put(scene+28,5);assert(key(smith,A)==0);put(scene+28,2)
put(gear+116,4);assert(key(gear,A)==0 and not labels[0x15]);put(gear+116,5)
enter(gear);assert(labels.help:find('尚无纹章'));key(gear,A);assert(not notice);key(gear,B)
assert(key(gear,down)==3 and get(gear+349)==4);assert(key(gear,down)==4)
assert(key(gear,down)==5 and labels[0x1e]=='21');assert(key(gear,down)==0)
assert(key(gear,up)==5);assert(key(gear,up)==4);assert(key(gear,up)==3)
assert(key(gear,up)==3 and get(gear+349)==2);assert(not key(gear,A|B));assert(key(gear,up)==2);assert(key(gear,up)==1);assert(key(gear,up)==0)
enter(smith);fail_draw=true;assert(not pcall(hooks[0x592ffc],{shop_panel}));fail_draw=false
assert(get(shop_panel+76)==smith+8036 and get(shop_panel+84)==smith+11540)
fail_panel=true;assert(not pcall(hooks[0x58a924],{panel}));fail_panel=false;assert(get(panel+76)==smith+11808)
put(bag+343,12);put(343,102);key(smith,0);assert(labels.owned==114 and labels.need==1 and labels.help:find('持有 114'))
put(bag+343,0);put(343,0);key(smith,0);assert(labels.owned==0 and labels.need==1)
key(smith,A);key(smith,B);dialog=true;key(smith,A);assert(not notice);dialog=false
key(smith,A);key(smith,right);assert(not labels[1]:find('确认制作'));key(smith,left);key(smith,B);assert(not shown);key(smith,B)
assert(key(smith,down)==0);s.bind({})
enter(smith,14);key(smith,A);key(smith,down);assert(not labels[2]:find('确认制作'))
weapon(17,4353);key(smith,A);assert(not shown and not notice and #s.pack()==1)
weapon(10,14);s.bind({});enter(smith);put(smith+4,0);key(smith,B);assert(not shown);put(smith+4,1)
make('资金不足');put(player+36,2000);make('素材不足')
waived=true;enter(smith);assert(labels.need==(cfg.free and 0 or 1));key(smith,A);key(smith,A,true);waived=false;frame();result('已变化');key(smith,B)
s.bind({});waived=true;make(cfg.free and '制作成功' or '请先关闭');waived=false
assert(#roundtrip()==(cfg.free and 1 or 0) and get(player+36)==(cfg.free and 1000 or 2000))
s.bind({});put(343,2);fail=true;make('扣款失败');fail=false
assert(get(343)==2 and #roundtrip()==0)
freeze=true;make(cfg.free and '制作成功' or '扣款失败');freeze=false
assert(get(343)==2 and get(player+36)==(cfg.free and 0 or 2000))
assert(#plans==44)
put(gfx,0x1754a58);put(gfx+0x44bac4,540);put(gfx+0x44bac8,1280)
for _,w in ipairs{960,1080,1200} do
    put(gfx+0x44bac0,w);s.bind({});enter(smith)
    local name=labels[1];assert(name:find('ICON OT_FIGHT.*攻击'))
    if w==1200 then assert(name:match('攻击 +$')) else assert(#name:match('^ +')==(w==960 and 10 or 26)) end
    key(smith,A);assert(labels[1]:find('ICON OT_FIGHT.*确认') and labels.help:find(plans[1].name,1,true))
    key(smith,B);key(smith,B);key(smith,B)
end
put(gfx+0x44bac0,960)
local counts={}
for _,r in ipairs(plans) do
    s.bind({});put(player+36,r.cost);put(r.item,r.n)
    local i=(counts[r.kind] or 0)+1;counts[r.kind]=i
    enter(smith,r.kind)
    for _=1,(i-1)//6 do key(smith,right) end
    for _=1,(i-1)%6 do key(smith,down) end
    local at=(i-1)%6+1
    local short=r.skill or r.name:match('^(.+) %[') or r.name:match('/ (.+)$') or r.name
    local color=r.kind>=0 and 'F3A0FFFF' or r.item==344 and '79E6FFFF' or 'FFD760FF'
    local icon='<COL '..color..'><ICON OT_FIGHT></COL> '
    assert(labels[at]:find(icon..short,1,true) and labels.help:find('请选择想生产的纹章。'))
    assert(labels.id==r.item and labels.owned==r.n and labels.need==r.n)
    key(smith,A);assert(labels[at]:find(icon..'确认制作',1,true) and labels.help:find(r.name,1,true) and get(player+36)==r.cost)
    local random=math.random
    if r.others then math.random=function(n) assert(n==100);math.random=random;return 50 end end
    if r.id==304 then math.random=function(n) assert(n==100);math.random=random;return 95 end end
    key(smith,A);result('制作成功');assert(get(r.item)==0 and get(player+36)==0)
    if r.id==304 then result('真空回旋斩');assert(random==math.random) end
    assert(labels.help:find('制作成功',1,true) and labels.owned==0 and labels.need==r.n)
    key(smith,B);assert(not shown and labels.help:find('请选择想生产的纹章。'))
    key(smith,A);assert(shown and labels[1]);key(smith,B);key(smith,B)
    local v=assert(roundtrip()[1]);assert(v.plan==r and v.key==0)
    local w=r.kind>=0 and r.kind or 10
    local id=w==17 and 4353 or w==16 and 4097 or 14
    if r.kind>=0 then
        weapon(w==13 and 14 or 13,14);enter(gear);key(gear,A);result('武器类型不符');assert(v.key==0)
        weapon(w,id);key(gear,A);assert(not notice and v.key==0)
    end
    weapon(w,id);enter(gear);assert(labels[0x12]:find('ICON OT_FIGHT') and get(gear+349)==0)
    if r.id==304 then assert(labels[0x12]:find('真空回旋斩') and labels.help:find('真空回旋斩')) end
    key(gear,A);result('装备成功');assert(v.key==((w+1)<<16|id) and labels[0x12]:find('ICON Check'))
    local atk=365+(v.skill==1 and v.value or 0)+v.extra-(v.roll[5]=='reach' and 3 or 0)
    for j=1,2 do reset();rebuild(h);assert(get(h+826)==atk) end
    weapon(w,id+1);frame();reset();rebuild(h);assert(get(h+826)==365)
    weapon(w,id);key(gear,A);result('已回收');assert(v.key==0 and get(h+826)==365)
    key(gear,Y);key(gear,B);assert(s.pack():byte()==1)
    key(gear,Y);key(gear,A);result('已丢弃');assert(s.pack():byte()==0)
end
for _,r in ipairs(plans) do
    if r.others then
        for _,n in ipairs{1,50,51,75,76,100} do
            s.bind({});put(player+36,r.cost);put(r.item,r.n);enter(smith,r.kind)
            for i=1,3 do if labels[i]:find(r.skill,1,true) then break end;key(smith,down) end
            key(smith,A);assert(labels.help:find('同名50%%') and labels.help:find(r.name,1,true))
            local rand=math.random
            math.random=function(max) assert(max==100);math.random=rand;return n end
            key(smith,A);assert(math.random==rand)
            local noticeText=labels.help;key(smith,B);key(smith,B)
            local got=roundtrip()[1];local id=n<=50 and r.id or r.others[n<=75 and 1 or 2]
            assert(got.plan.id==id and got.skill==id-995 and got.plan.kind==r.kind and got.extra==0 and got.value==1)
            assert(noticeText:find(got.plan.skill,1,true) and get(player+36)==0 and get(r.item)==0)
            enter(gear);assert(labels[0x12]:find(got.plan.skill,1,true));key(gear,B)
        end
    end
end
local bow=11<<16|14
local function row(id,skill,val,extra,k) return string.pack('<I2BBBI4',id,skill,val,extra,k) end
local function bind(...)
    local saved=s.load(string.char(select('#',...))..table.concat({...}),1);s.bind(saved);frame()
end
local atk=row(365,1,8,0,bow)
local cb=15<<16|14
local phial=row(1001,6,1,0,cb)
local q=155000
globals[0x188ad90]=q;put(q+80,2);put(1,0x1750d20);put(1+5078,90);put(1+11140,5)
do
    local mapped=0
    for _,r in ipairs(plans) do
        if r.id>=304 and r.id<=330 and r.id%2==0 then
            local id=r.kind>=16 and 6000 or 14
            local k=(r.kind+1)<<16|id
            local sum=0
            for _,v in ipairs(r.roll) do
                assert(v[2]>sum and v[2]<=100);sum=v[2]
                local data=row(r.id,v[1],v[3],10,k)
                weapon(r.kind,id);bind(data);assert(roundtrip()[1].roll==v)
                reset();rebuild(h);assert(get(h+826)==375+(v[1]==1 and v[3] or 0)-(v[5]=='reach' and 3 or 0))
                if v[1]==3 then
                    for i=6,9 do reset();put(h+830,i);rebuild(h);assert(get(h+834)==31 and get(h+836)==122) end
                elseif v[1]==63 then
                    assert(r.id==304 and v[2]==100 and r.roll[#r.roll-1][2]==94 and not v[5] and v[6]=='真空回旋斩')
                elseif v[5] then
                    mapped=mapped+1
                    assert(type(v[5])=='string' and #v[6]>0 and not hooks[0xdf824])
                    if v[1]==94 then
                        bind(row(r.id,94,v[3],10,0));weapon(11,14);enter(gear);key(gear,A);result('装备成功')
                        assert(roundtrip()[1].key==12<<16|14)
                    end
                end
            end
            assert(sum==100)
        end
    end
    assert(mapped==30,mapped)
    weapon(8,14);bind(row(320,97,2,10,9<<16|14))
    local function admits(id,gear)
        local c={0,8,gear or e,id,result=0};hooks[0x4d0788](c);return c.result==1
    end
    assert(admits(171) and admits(334) and not admits(170) and not admits(334,e+1))
    weapon(8,15);assert(not admits(334))
    weapon(8,14);bind(row(320,97,1,10,9<<16|14));assert(not admits(334))
    bind(row(365,1,8,0,1<<16));weapon(17,4353)
    for _,k in ipairs{16,17,18} do weapon(k,6000);frame();reset();rebuild(h);assert(get(h+826)==365) end
    weapon(17,nil);frame();reset();rebuild(h);assert(get(h+826)==365)
    weapon(0,0);frame();reset();rebuild(h);assert(get(h+826)==373)
    for _,bad in ipairs{row(321,1,5,15,18<<16|14),row(323,1,5,15,18<<16|4353),row(322,94,3,10,0),row(324,94,1,10,0),row(321,1,5,10,12<<16|14),row(322,94,1,10,bow)} do
        assert(not pcall(s.load,'\1'..bad,1))
    end
end
local g=package.loaded.gu
g.call=function(off,a,n)
    if off~=0x2ad4f4 then return call(off,a,n) end
    assert(a==1 and n==1 and get(a+11138)<get(a+11140));put(a+11138,get(a+11138)+1)
end
local function block(expect,ok,a)
    local c={a or 1,result=ok or 1};hooks[0x2f0670](c);assert(c.used and get(11139)==expect)
end
weapon(14,14);bind();block(0);bind(phial,row(1001,6,1,0,0));block(0,0);block(0,1,3)
weapon(10,14);block(0);weapon(14,15);block(0);weapon(14,14)
put(q+80,1);block(0);put(q+80,2);put(1+5078,0);block(0);put(1+5078,99)
block(1);frame();frame();block(2);put(11139,4);block(5);block(5);put(11141,10);block(6)
g.call=call;enter(gear);key(gear,down);key(gear,A);result('不可重复');assert(roundtrip()[2].key==0)
assert(not pcall(s.load,'\1'..row(1001,6,1,0,bow),1))
do
    local ig=14<<16|14
    local one,boost,long=row(1002,7,1,0,ig),row(1003,8,1,0,ig),row(1004,9,1,0,ig)
    local radius,damage=row(1005,10,1,0,cb),row(1006,11,1,0,cb)
    local shell,setup=180000,190000
    local hit=shell+5032
    g.float=function(p) return string.unpack('<f',read(p,4)) end
    g.write=function(p,v)
        if p==13097 and #v==12 or p==hit+20 and #v==4 then
            for i=1,#v do put(p+i-1,v:byte(i)) end
        else write(p,v) end
    end
    local function lights(r,w,o) g.write(13097,string.pack('<fff',r,w,o)) end
    local heals=0
    local function receive(color,expected,other)
        local a=other or 1
        put(a+13136,color)
        local c={a,extract=function()
            if color==0 then return end
            if color>=5 then lights(600,600,600)
            elseif color==4 then heals=heals+1
            else put(13097+4*(color-1)+3,0x40) end
            hooks[0x11d3340]({a});put(a+13136,0)
            if color<=4 and g.float(13097)>0 and g.float(13101)>0 and g.float(13105)>0 then lights(3600,3600,3600) end
        end}
        hooks[0x11d3350](c);assert(c.used)
        if expected then for i=13097,13105,4 do assert(g.float(i)==expected) end end
    end
    weapon(13,14);put(1,0x1750450);lights(0,0,0);bind(one)
    receive(0,0);receive(4,3600);assert(heals==1)
    reset();rebuild(h);assert(get(h+826)==365)
    bind(long);lights(0,0,0);receive(1);assert(g.float(13101)==0)
    receive(2);assert(g.float(13105)==0);receive(3,5400);receive(3,5400)
    receive(5,900);receive(7,900)
    bind(boost);lights(80,80,0);frame();assert(get(h+826)==365)
    lights(80,80,80);frame();frame();assert(get(h+826)==401 and get(h+838)==550)
    lights(0,0,0);frame();assert(get(h+826)==365 and get(h+838)==500)
    bind(one,long,boost);roundtrip();receive(1,5400);lights(0,0,0)
    for _,skip in ipairs{'remote','switched','dead','town'} do
        weapon(13,skip=='switched' and 15 or 14);put(5079,skip=='dead' and 0 or 99);put(q+80,skip=='town' and 1 or 2)
        receive(1,nil,skip=='remote' and 2 or 1);assert(g.float(13101)==0);lights(0,0,0)
    end
    put(q+80,2);weapon(13,14);bind(one,row(1002,7,1,0,0));enter(gear);key(gear,down);key(gear,A);result('不可重复')
    assert(not pcall(s.load,'\2'..one..one,1));assert(not pcall(s.load,'\1'..row(1003,8,1,0,cb),1))
    weapon(14,14);put(1,0x1750d20);put(shell+4972,setup);put(setup+4,67);put(setup+17,5)
    put(setup+12,1);put(hit+12,shell);put(hit+16,2);put(hit+112,1);put(hit+5,1)
    local function burst(mode,scale,raw,elem)
        put(setup+8,mode);put(hit+56,120);put(hit+80,233);g.write(hit+20,string.pack('<f',2))
        hooks[0x488fc0]({shell});assert(g.float(hit+20)==scale and get(hit+56)==raw and get(hit+80)==elem)
    end
    bind(phial);burst(1,2,120,233)
    bind(damage);burst(1,2,156,233);burst(4,2,120,302)
    bind(radius);burst(2,3,120,233)
    bind(phial,radius,damage);roundtrip();burst(0,3,156,233);burst(27,3,120,302);burst(28,2,120,233)
    for _,p in ipairs{setup+4,setup+17,hit+5,hit+12,hit+16,hit+112,q+80,5079} do
        local v=get(p);put(p,p==setup+4 and 66 or 0);burst(1,2,120,233);put(p,v)
    end
    put(setup+12,2);put(hit+112,2);burst(2,2,120,233)
    g.write=write
end
weapon(10,14)
bind(row(366,2,8,0,bow),row(367,4,7,0,bow),row(1,5,5,0,bow),row(365,1,8,0,0))
enter(gear);key(gear,up);key(gear,A);result('已满');assert(roundtrip()[4].key==0)
reset();rebuild(h+4);assert(get(h+838)==500);rebuild(h)
assert(get(h+828)==37 and get(h+838)==505 and get(h+834)==38 and get(h+836)==128)
reset();put(h+828,98);put(h+838,1999);rebuild(h);assert(get(h+828)==100 and get(h+838)==2000)
for _,status in ipairs{0,6,7,8,9} do
    reset();put(h+830,status);put(h+836,0);rebuild(h);assert(get(h+834)==30 and get(h+836)==0)
end
bind(atk,row(365,1,5,0,bow),atk);reset();rebuild(h);assert(get(h+826)==373)
do
    local list=roundtrip()
    assert(#list==3 and list[1].key==bow and list[2].value==5 and list[2].key==0 and list[3].key==0)
    enter(gear);key(gear,down);assert(labels.help:find('同种已装备'));key(gear,A);result('同种纹章不可重复装备')
    key(gear,up);key(gear,A);result('已回收');key(gear,down);key(gear,A);result('装备成功')
    list=roundtrip();assert(list[1].key==0 and list[2].key==bow and get(h+826)==370)
end
put(h+826,1599);rebuild(h);assert(get(h+826)==1600);put(h+826,1700);rebuild(h);assert(get(h+826)==1700)
for _,bad in ipairs{'',string.char(97),'\1'..atk:sub(1,-2),'\4'..atk:rep(4),'\1'..row(366,1,8,0,bow),
    '\1'..row(365,1,11,0,bow),'\1'..row(303,1,8,10,bow),'\1'..row(365,1,8,0,6<<16),
    '\1'..row(365,1,8,1,bow),'\1'..row(999,1,8,0,bow)} do assert(not pcall(s.load,bad,1)) end
s.bind((s.load(string.char(96)..row(313,1,15,15,0):rep(96),1)))
enter(gear)
for p=1,16 do
    assert(labels[13]:find(p..'/16',1,true));key(gear,up);assert(get(gear+349)==5)
    key(gear,Y);key(gear,down);assert(not labels[0x12]:find('确认丢弃'));key(gear,right)
end
make('已满');assert(#roundtrip()==96)
print('PASS: native smithy/material/gear menus, 17 groups, 44 recipes, icons, IG extracts/expiry, CB guard/SAED, WPN9, fees, refund, waiver='..tostring(cfg.free)..', weapon limits, stats, recovery, discard, 96 slots and malformed saves')

-- Only the local equipped SnS may start a wave. Simulate pressure on GU's shared shape list.
local sns=row(304,63,1,12,2<<16|14)
local m,clock,b,line,ring=200000,220000,221000,222000,223000
local starts,clears=0,0
globals[0x1857830],globals[0x2126764],globals[0x188a0d4]=m,clock,0
rm.guest_alloc=function(n) assert(n==256 or n==448);return n==256 and line or ring end
g.float=get
g.write=function(p,v)
    assert(p>=line and p+#v<=line+256 or p>=ring and p+#v<=ring+448)
    for i=1,#v do put(p+i-1,v:byte(i)) end
end
g.call=function(off,x,y,...)
    if off==0x2a8a88 then return b+512
    elseif off==0x1687a8 then starts=starts+1
    elseif off==0x168960 then put(x+5,1);put(x+132,7)
    elseif off==0x2b76cc then put(y+80,31);put(y+86,15);put(y+89,9)
    elseif off==0x1688c8 then assert(get(x+5)==0 and get(x+132)==7);put(x+132,0);clears=clears+1
    elseif off==0x1706a8 then assert(x==m and get(m+10288)<64);put(m+10288,get(m+10288)+1)
    elseif off==0x1696e4 then put(x+44,get(m+8224));put(m+8224,x)
    else return call(off,x,y,...) end
end
local function swing(act,owner,count)
    put(b+12,owner);put(b+136,act==45 and 12 or 0);put(1+0x250a,act)
    hooks[0x1696fc]({b,result=count})
end
local function pass(slot,dt,shapes,first)
    put(clock+104,dt);put(m+10288,slot);put(m+8224,b);hooks[0x16abac](m)
    assert(get(m+10288)==slot+shapes and get(m+8224)==(first or b))
    hooks[0x16b15c](m);assert(get(m+8224)==b)
end
put(1,0x174a354);put(5079,99);put(1+0x2506,16);put(1205,0x569);put(b+132,7);put(12701,7);put(scene+28,5)
weapon(1,14);bind();frame();swing(15,1,1)
weapon(1,15);bind(sns);frame();swing(15,1,1)
weapon(1,14);bind(sns,sns);frame();swing(15,2,1);swing(12,1,1);swing(15,1,0)
put(12717,2);swing(45,1,4);assert(starts==0)
swing(15,1,1);swing(15,1,1);put(12717,1);swing(45,1,4);swing(45,1,4)
assert(starts==2 and get(line+80)==15 and get(line+86)==7 and get(ring+89)==4)
pass(0,0,0);pass(64,1,0);pass(56,1,1,line);pass(55,1,9,ring)
assert(get(ring+44)==ring+256 and get(ring+256+44)==line and get(line+44)==b)
put(4181,3);pass(0,1,0);assert(clears==2 and get(ring+256+5)==0 and get(ring+256+132)==0)
swing(15,1,1);put(5079,0);pass(0,1,0);swing(15,1,1);assert(starts==3 and clears==3)
put(5079,99);swing(15,1,1);weapon(1,15);pass(0,1,0);assert(clears==4)
weapon(1,14);swing(15,1,1);bind();swing(15,1,1);assert(starts==5 and clears==5)
print('PASS: SnS 304 craft, equip, scope, wave + ring overlap, deduplication, half scaling, pause, shape cap and cleanup')
