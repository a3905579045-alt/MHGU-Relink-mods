-- Exercise the actual callbacks in the kit with deterministic memory and calls, not a live save.
package.path=arg[1]..'/?.lua;'..package.path
local callbacks,mem,fx={},{},{}
local a,e,q,manager,hit,enemy,status,part,zone,projectile,spec,rows,shot,vt,pouch=0x10000,0x20000,0x30000,0x40000,0x50000,0x60000,0x70000,0x80000,0x81000,0x90000,0xa0000,0xb0000,0xc0000,0xd0000,0xe0000
local state={a=a,e=e}
local function write(p,s) for i=1,#s do mem[p+i-1]=s:byte(i) end end
local function read(p,n) local t={} for i=0,n-1 do t[i+1]=string.char(mem[p+i] or 0) end return table.concat(t) end
local function put(p,n) write(p,string.pack('<I4',n)) end
local function half(p,n) write(p,string.pack('<I2',n&65535)) end
local function word(p) return (string.unpack('<I4',read(p,4))) end
local function short(p) return (string.unpack('<I2',read(p,2))) end
local function own(x) return x==a end
local function has(x) return fx[x] or false end
local function hook(off,phase,fn) assert(not callbacks[off]);callbacks[off]=fn end
local function invoke(off,c,nextfn) c.next=nextfn;callbacks[off](c);return c.result end
local function around(off,fn) hook(off,0,function(c) c.result=fn(c,table.unpack(c)) end) end
local pay,immune,refresh=true,0,0
local function call(off,x,id,n,force)
    if off==0x2ad288 then
        assert(x==a and id<0 and n==1);put(a+0x2774,word(a+0x2774)+id)
    elseif off==0x3a5ed0 then return 0
    elseif off==0x2fef48 then return 217
    elseif off==0x287fec then return pouch
    elseif off==0x123 then return immune
    elseif off==0x456 then
        assert(x==a and id==short(pouch) and n==-1 and force==1)
        if pay then half(pouch+2,short(pouch+2)-1) end
    elseif off==0x26fc24 then refresh=refresh+1
    else error(('unexpected GU call: %x'):format(off)) end
end
rm={guest_alloc=function() return 0xf0000 end,call_result=function(c) return c.result end,
    call_set_arg=function(c,i,n)c[i+1]=n;return true end,call_set_result=function(c,n)c.result=n;return true end}
package.loaded.gu={base=0,hook=hook,arg=function(c,i)return c[1+(i or 0)] or 0 end,around=around,call=call,
    next=function(c)if c.next then c.next() end;return c.result end,
    u16=short,i16=function(p)return (string.unpack('<i2',read(p,2))) end,u32=word,put=put,half=half,
    read=read,write=write,byte=function(p)return mem[p] or 0 end,
    global=function(i)return ({[0x188ad90]=q,[0x1851fe0]=manager})[i] or 0 end}
package.loaded.hunt={own=own,current=function()return state end,has=has}
require('hitzone');require('ranged')
put(q+80,2);put(a+5068,1);half(a+5078,100);put(manager+28,enemy);put(enemy+0x1428,status);put(status+0x370,100)
put(hit+12,a);half(hit+56,100);put(part+6,3)
local raw=string.char(51,44,37,1,2,3,4,5,6,7);write(zone,raw)
local function strike(t,shotpath,player)
    put(q+28,60000-t)
    local p,off,c=player or a,0x178030,{0,hit,enemy,part,0,player or a}
    if shotpath then off,c=0x178660,{0,hit,enemy,part,p} end
    local row
    invoke(off,c,function()
        row=invoke(0xbab60,{enemy,3,result=zone})
        assert(invoke(0xbab60,{enemy,3,result=zone})==zone)
    end)
    assert(read(zone,10)==raw and read(row+3,7)==raw:sub(4))
    return read(row,3)
end
fx[336]=true;put(e+1236,8)
assert(strike(0)==raw:sub(1,3) and strike(0)==raw:sub(1,3))
assert(strike(4)==raw:sub(1,3) and strike(8)==raw:sub(1,3))
assert(strike(12)==string.char(56,49,42) and strike(20,false,a+4)==raw:sub(1,3))
assert(strike(2500)==raw:sub(1,3))
put(e+1236,0)
for i=0,5 do assert(strike(2600+62*i)==raw:sub(1,3)) end
assert(strike(3000)==string.char(56,49,42))
fx[336]=false;fx[347]=true;put(a+0x2774,60)
local function wear()invoke(0x2ad288,{a,0xffffffff,0},function()put(a+0x2774,word(a+0x2774)-1)end)end
wear();assert(word(a+0x2774)==59)
invoke(0x178030,{0,hit,enemy,part,0,a},wear);assert(word(a+0x2774)==53)
fx[355]=true;put(e+1236,10);put(hit+12,projectile);put(projectile+4972,spec);put(spec+4,52);put(spec+12,a)
put(hit+16,2);put(hit+112,a);put(hit+48,1);put(hit+82,12);put(projectile+5624,1)
assert(strike(3004,true)==string.char(51,44,42));put(projectile+5624,0);assert(strike(3006,true)==raw:sub(1,3))
put(a,vt);put(vt+440,0x123);put(vt+864,0x456);put(shot,0x17619e8);put(shot+4,52);put(shot+12,a)
local function bow(k,n,boost)
    put(shot+28,k);half(pouch,k==11 and 254 or 208+k);half(pouch+2,n)
    invoke(0x4784b8,{0,shot},function()
        for i=1,3 do
            local args={a,0,k,0,0,0};invoke(0x11b7af4,args)
            assert(args[3]==(boost and k+256 or k))
        end
    end)
    assert(short(pouch+2)==(boost and n-1 or n))
end
for k=0,11 do bow(k,2,true);bow(k,1,false) end
pay=false;bow(0,2,false);pay=true;immune=1;bow(1,2,false);immune=0;put(shot+16,4);bow(1,2,false)
fx[349]=true;fx[350]=true;put(e+1236,4);put(e+1060,rows);put(rows+4,5);put(a+11140,5)
invoke(0x2fec70,{a});assert(mem[a+11140]==10)
invoke(0x1182604,{a},function()assert(invoke(0xe1118,{result=18})==36)end)
assert(invoke(0xe1118,{result=18})==18)
for i=0,99 do
    half(a+0x2522,i)
    assert((invoke(0x2ad4f4,{a,0xffffffff})~=nil)==(i<30))
    assert((invoke(0x3016f0,{a,217,0xffffffff})==1)==(i<30))
end
fx[341]=true;put(e+1236,3);put(a+12768,1)
local function guard(manual,key)
    state.contact=key
    invoke(0x2ee508,{a},function()
        invoke(0x2f0670,{a,result=1},function()
            invoke(0x2f2ba0,{a,result=1},function()invoke(0x282f58,{a,0,16,0,result=manual})end)
        end)
    end)
end
-- A style can reject a hit both at contact and inside settlement. Never leak the direction bit.
local flags=a+12820
half(flags,0x120);fx[171]=true
invoke(0x2f2ba0,{a},function()assert(short(flags)==0x120)end)
fx[334]=true
invoke(0x2f2ba0,{enemy},function()assert(short(enemy+12820)==0)end)
invoke(0x2f0670,{a},function()
    assert(short(flags)==0x160)
    invoke(0x2f2ba0,{a},function()assert(short(flags)==0x160)end)
    assert(short(flags)==0x160);half(flags,0x161)
end)
assert(short(flags)==0x121)
assert(not pcall(invoke,0x2f2ba0,{a},function()error('fixture')end) and short(flags)==0x121)
guard(0,1);assert(not state.stacks);guard(1,2);guard(1,2);guard(1,3);assert(state.stacks==1 and refresh==1)
assert(short(flags)==0x121)
print('PASS: Lua breakthrough, physical distance, sharpness, 12 coatings, magazine, siege, saving roll, manual vs automatic guard')

-- Reset the isolated hunter and use the package's real FRM2 records, not invented item fields.
mem,callbacks={},{}
local bag,scene,desc,out,registry=0x111000,0x112000,0x113000,0x114000,0x120000
local globals={[0x1885b58]=manager,[0x188ca48]=scene,[0x188ad90]=q,[0x18584b8]=bag,[0x18583a8]=registry,[0x185a270]=spec}
put(manager+28,a);put(a+5060,e);put(a+5068,1);put(e+396,out);put(scene+28,5);put(q+80,2);put(q+164,desc);put(registry+28,registry)
local function asset(name)
    local file=assert(io.open(arg[1]..'/'..name,'rb'));local data=file:read('a');file:close();return data
end
local data,pos=asset('../frontier-sdk/levels.bin'),7
for i=1,543 do
    local id=string.unpack('<I4',data,pos+4)
    write(registry+id*56+4,data:sub(pos,pos+51));pos=pos+52
    for j=1,4 do local s;s,pos=string.unpack('z',data,pos) end
end
local stock,rolls,frame,h={}
rm.log=function()end;rm.asset_read=asset
rm.event=function(name,fn)assert(name=='host.frame');frame=fn;return true end
local g=package.loaded.gu
local cleared,save,smith,book={},0x161000,0x170000,0x174000
globals[0x1897f78]=save
rm.romfs_exists=function(path) return path=='nativeNX/plugins/mhgu-sdk.nro' or path=='nativeNX/table/item/dalamadur.json' end
rm.romfs_read=function(path) assert(path=='nativeNX/table/quest/dalamadur.json');return '[{"quest_id": 14000007}]' end
g.material_patch=function() return true end
g.hunter=function()return a,e,out end
g.crc=function()return require('rules').crc end -- real hash checked independently in verify_runtime_levels.py
g.global=function(i)return globals[i] or 0 end
g.call=function(off,x,y,n)
    if off==0x523da4 then assert(x==save+1068);return cleared[y] and 1 or 0
    elseif off==0x54f260 then assert(y==3)
    elseif off==0x194228 then return registry+y*56
    elseif off==0x54ee34 then assert(x==pouch+60 and y==107 and n==3);half(pouch+80,y)
    elseif off==0x199048 then return 0
    elseif off==0x19c21c or off==0x28813c then return stock[y] or 0
    elseif off==0x19b7fc then stock[y]=stock[y]+n
    elseif off==0x26fc24 then
        assert(x==e);write(out+988,string.rep('\0',44));half(e+830,300)
        invoke(0xdf824,{e+4});invoke(0xe3ff8,{e+4})
    elseif off==0x2864c4 then return h.has(y) and 1 or 0
    elseif off==0x1c8b00 then return assert(table.remove(rolls,1))
    elseif off==0x2f9238 then return 1
    elseif off==0x282f58 then return 0
    else error(('unexpected item call %x'):format(off)) end
    return 0
end
package.loaded.hunt=nil;h=require('hunt');require('shop')
local config=require('rules')
local recipes=asset('recipes.bin')
put(smith+7960,book);put(book+100,config.orders)
invoke(0x6f2db0,{smith});assert(short(smith+98)==0)
cleared[12010150]=true;invoke(0x6f2db0,{smith});assert(short(smith+98)==(config.orders==433 and 142 or 147))
local function listing(...)
    cleared={};for _,id in ipairs{...} do cleared[id]=true end
    local original=string.pack('<I2I4I2I4I2I4',2,0xff00,241,0xff00,242,0xff00)
    half(smith+98,3);write(smith+204,original);invoke(0x6f2db0,{smith})
    assert(read(smith+204,12)==original:sub(1,12))
    local seen,prev={},241
    for k=2,short(smith+98)-1 do
        local p=smith+204+k*6;local idx=short(p)
        assert(idx>prev and idx<config.orders and word(p+2)==0xff00);prev=idx
        seen[string.unpack('<I2',recipes,1+(idx-242)*24)]=true
    end
    return seen
end
assert(not next(listing(101,40116,41400011,41400025,41400053,41400103,41400106,12010168)))
assert(not next(listing(41400097,41400098,41400099,41400100,41400101,41400102,41400104,41400105)))
for _,id in ipairs{41400107,41400108,41400071,41400109,12010174,41400089,41400092,12010171} do
    local r=listing(id);assert(r[2991] and not r[3081])
end
assert(not next(listing(14000003)))
for _,id in ipairs{41400047,41400088,14000001,14000002,14000007} do
    local r=listing(id);assert(r[2991] and r[3317] and not r[3323] and not r[3081] and (not not r[3316])==(config.orders==474))
end
for _,id in ipairs{41400037,41400079,14000004,14000005,14000006} do
    local r=listing(id);assert(r[2991] and r[3323] and not r[3317] and not r[3081])
end
local base=listing(11000076);assert(base[2991] and base[10044] and not base[3081] and not base[10150])
local water=listing(12010151);assert(water[10150] and not water[3081] and not water[3304])
local combo=listing(12010171);assert(combo[10150] and combo[3304] and combo[3308] and not combo[3309])
local ex=listing(12010173);assert(ex[3081] and ex[3308] and not ex[10150] and (not not ex[3309])==(config.orders==474))
do
    local idx=config.orders==433 and 320 or 357
    local row=0x180000+idx*20
    local pair=row+(config.orders==433 and 10 or 12)
    local pos=(idx-242)*24+1
    local original=recipes:sub(pos,pos+23)
    local alt,n=original:gsub(string.pack('<I2I2I2I2',41372,2,41371,1),string.pack('<I2I2I2I2',41381,2,41380,1))
    assert(n==1)
    globals[0x1858438]=0x190000;put(book+108,0x180000);half(row+4,3317)
    for _,id in ipairs{41380,41381} do put(registry+id*56+8,id) end
    local line=smith+10452;put(smith+108,0x2000)
    local function preview(r)
        write(line+2,r:sub(1,4));write(line+16,r:sub(5));return invoke(0x6f5064,{smith})
    end
    half(pair,41372);half(pair+2,41371);listing(14000007)
    assert(short(pair)==41381 and short(pair+2)==41380 and preview(original)==0 and (preview(alt)==nil)==config.free)
    stock[41372]=2;stock[41371]=1;listing(14000007)
    assert(short(pair)==41372 and short(pair+2)==41371 and preview(alt)==0 and (preview(original)==nil)==config.free)
    half(pair,900);listing(14000007);assert(short(pair)==900)
    put(book+108,0);globals[0x1858438]=nil;stock={}
end
local all=listing(12010171,12010172,12010173,12010180,12010174,41400048,41400041,11000008,11000011)
assert(short(smith+98)==config.orders-240 and all[2991] and all[10150])
local line=smith+10452
put(smith+108,0x2000)
for i=1,#recipes,24 do
    write(line+2,recipes:sub(i,i+3));write(line+16,recipes:sub(i+4,i+23))
    assert((invoke(0x6f5064,{smith})==nil)==config.free)
    local old=cleared;cleared={}
    assert(invoke(0x6f5064,{smith})==0 and invoke(0x6fdf14,{smith})==0)
    cleared=old
end
half(line+2,2639);assert(invoke(0x6f5064,{smith})==nil and invoke(0x6fdf14,{smith})==nil)
print('PASS: GU orders untouched, MOD/EX/specific monster and multi-hunt gates, all orders revalidated at confirmation even with free materials')
for mode=0,2,2 do
    write(pouch,string.rep('\0',1200));put(pouch+152,part);put(part+100,73)
    write(pouch+74,'\8');half(pouch+80,73);half(pouch+132,mode)
    invoke(0x72ef60,{pouch,result=1});assert(short(pouch+80)==107)
    for j=0,33 do
        assert(short(pouch+174+(73+j)*2)==16201+j and short(pouch+686+(73+j)*2)==73+j)
    end
    for id=3255,3288 do assert(invoke(0x72fb04,{pouch,id,1})==nil) end
end
print('PASS: both shop lists append exactly 34 song vouchers; no silver or gold proof offers')
for w=0,18 do
    put(e+1236,w)
    for id=349,355 do
        local ranged=w==4 or w==6 or w==10
        local allowed=ranged or (id>=351 and id<=353 and w~=5 and w~=15)
        assert(invoke(0x4d0788,{0,w,e,id})==(allowed and 1 or 0))
    end
end
put(e+1236,10);put(desc+8,100);stock={[16201]=1,[16234]=2};frame()
assert(h.current().song==0 and stock[16201]==1 and stock[16234]==2)
for id=16201,16234 do
    stock={[id]=2};put(desc+8,id);frame();frame()
    assert(h.current().song==id and stock[id]==1)
    for _,v in ipairs(require('flags')[id]) do assert(h.has(v)) end
end
assert(short(e+830)==350)
for id=16101,16131 do
    stock[id]=1;half(a+9504,id)
    local select={a,hit,hit+2,0,0,id}
    assert(invoke(0x2f80f8,select)==1 and short(hit)==1 and short(hit+2)==85)
    invoke(0x2fafc4,{a},function()stock[id]=0 end)
    assert(h.current().fruit==id and h.has(84) and invoke(0x2f80f8,select)==0)
    for _,v in ipairs(require('flags')[id]) do assert(h.has(v)) end
    assert(short(e+830)==(id==16129 and 365 or 350))
end
put(scene+28,3);frame();assert(not h.current() and short(e+830)==300)
put(shot+360,rows);put(shot+364,48);put(spec+192,2)
for _,n in ipairs{0,1,2,48} do
    for roll=0,99 do
        write(rows,string.rep('\0',192));for j=n,47 do put(rows+j*4,65537) end
        rolls={roll,0,30};invoke(0x1ab030,{shot});local saved=read(rows,192);invoke(0x1ab030,{shot});assert(read(rows,192)==saved)
        if n>0 then assert(word(rows)==65536+16101) end
        if n>1 then assert(word(rows+4)==(roll<3 and 65536+16131 or 0)) end
        if n<48 then assert(word(rows+4*n)==65537) end
    end
end
print('PASS: packaged inventory, 19 weapon kinds, 34 songs, mixed songs, 31 fruit actions, effect reset, MonNyan chance and capacity')
