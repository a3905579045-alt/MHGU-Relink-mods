-- Loaded only as a third mod in a disposable GU profile; never put this file into the kit.
local g=require('gu')
local config=require('rules')
local level=config.orders==433
local done,testing,frozen=false,false,false
local buf=assert(rm.guest_alloc(12000))
local function sockets()
    local mgr,strings=g.global(0x18583a8),g.global(0x18583ac)
    local part,req=buf,buf+80
    local function insert(n,a,b,c)
        g.write(part,string.rep('\0',64));g.write(req,string.pack('<I2I2I2',a,b or 0,c or 0))
        g.call(0x3c2d34,0,part,req,n)
        return g.read(part+10,6)
    end
    for _,v in ipairs{{2841,1,'技延珠【1】'},{3303,1,'吸血珠Ⅰ【1】',216},
        {3306,2,level and '斗霸珠【2】' or '斗霸珠Ⅱ【2】',215},{3327,3,'扇射珠Ⅲ【3】'},
        {10044,1,'冰原·攻击珠【1】',224}} do
        local id,cost,name,tree=table.unpack(v)
        local item=g.call(0x194228,mgr,id)
        local row=g.call(0x194230,mgr,id)
        local msg=g.call(0xb84114,strings,id*2)
        local title=msg~=0 and g.read(msg,64):match('^[^%z]*') or ''
        rm.log('info',('socket id=%d title=%s item=%d slots=%d'):format(id,title,item~=0 and g.u32(item+8) or -1,row~=0 and g.byte(row+4) or -1))
        assert(item~=0 and g.u32(item+8)==id and title==name,'name '..id)
        assert(row~=0 and g.byte(row+4)==cost and g.call(0x18e898,item)==cost,'cost '..id)
        if tree then assert(g.call(0x18e8bc,item,0)==tree,'skill '..id) end
        for n=0,3 do assert(insert(n,id)==string.pack('<I2I4',n>=cost and id or 0,0),'insert '..id..' free '..n) end
    end
    assert(insert(3,2841,3303,10044)==string.pack('<I2I2I2',2841,3303,10044))
    assert(insert(3,3306,2841,3303)==string.pack('<I2I2I2',3306,2841,0))
    -- The box checks different functions than My Sets. A disposable three-hole charm needs no weapon DLC.
    g.write(buf,string.rep('\0',128));g.half(buf+32,6);g.half(buf+34,1);g.write(buf+48,'\3')
    assert(g.call(0x144e6c,buf,0)==3,'empty sockets')
    for i,id in ipairs{2841,3303,10044} do
        assert(g.call(0x144f94,buf,0,id)==1,'empty check '..id)
        g.call(0x14526c,buf,0,i-1,id);assert(g.u16(buf+36+i*2)==id,'insert check '..id)
    end
    assert(g.call(0x144f94,buf,0,2841)==0 and g.call(0x1450f0,buf,0,1,3306)==0)
    assert(g.call(0x1450f0,buf,0,1,2841)==1)
    rm.log('info','probe sockets passed')
end
for _,off in ipairs{0x65cbc4,0x54ecc0,0x72f67c,0x72f13c,0x54f260} do
    g.around(off,function() if testing then return 0 end end)
end
g.around(0x1990dc,function() if frozen then return 5 end end)
g.around(0x55bc7c,function(_,m,group,index)
    if testing and group==19 then assert(m~=0);return group*65536+index end
end)
local function trade(a)
    local bag,box=g.global(0x18584b8),g.global(0x1858438)
    local input,cash=g.global(0x188c670)+27644,g.global(0x1897f78)+36
    local saves={{bag+26,128},{box+26,9200},{input,4},{cash,4}}
    for _,v in ipairs(saves) do v[3]=g.read(v[1],v[2]) end
    local function stock(p,id,n) g.put(p,id+(n<<16)) end
    local function count(id) return g.call(0x19c21c,bag,id)+g.call(0x199048,box,id) end
    local function buy(id,mode,expected)
        g.write(buf+5,'\4');g.half(buf+132,mode);g.half(buf+166,id);g.half(buf+1204,id);g.half(buf+1662,1)
        local ok=g.call(0x72fb04,buf,id,1)
        assert(ok==expected,('quote %d got %d'):format(id,ok))
        if ok==0 then g.call(0x72e294,buf);assert(g.byte(buf+5)==1) end
    end
    local hidden=0
    testing=true
    local ok,err=pcall(function()
        g.write(buf,string.rep('\0',12000));g.put(input,0x2000);g.put(cash,500)
        g.write(bag+26,string.rep('\0',128));g.write(box+26,string.rep('\0',9200))
        local tickets=count(16235)
        if tickets>0 then
            frozen=true;buy(16201,2,0);frozen=false
            assert(count(16235)==tickets and count(16201)==0,'virtual refund')
            g.call(0x1995b4,box,16235,tickets);hidden=tickets
            assert(count(16235)==0)
            rm.log('info','probe virtual refund passed')
        end
        stock(bag+26,16000,1)
        assert(g.call(0x2f80f8,a,buf,buf+2,buf+4,buf+8,16000,buf+12,buf+16)==1,'drink')
        assert(g.u16(buf)==1 and (g.u16(buf+2)==85 or g.u16(buf+2)==109));g.put(buf,0)
        stock(bag+26,3255,4);stock(box+26,3272,2)
        local mgr=g.global(0x18583a8)
        local list=assert(rm.guest_alloc(9200+7513*2))
        g.put(list+44,g.u32(mgr+44));g.put(list+9156,list+9200);g.put(list+9160,7513)
        for j,id in ipairs{2841,3303,3306,3327,10044} do stock(box+26+j*4,id,1) end
        g.call(0x1951fc,list,1)
        local stockIds={}
        for i=1,g.call(0x195374,list) do
            local id=g.call(0x195400,list,i-1)
            assert(id<3255 or id>3288,'proof in jewel list '..id)
            if id==2841 or id==3303 or id==3306 or id==3327 or id==10044 then stockIds[#stockIds+1]=id end
        end
        local order=table.concat(stockIds,',');rm.log('info','probe jewel list '..order)
        assert(order=='2841,3303,10044,3306,3327','list order')
        g.write(box+30,string.rep('\0',20))
        buy(16201,0,4);assert(count(16201)==0 and count(3255)==4 and count(3272)==2,'proofs rejected')
        stock(box+30,16235,1);stock(bag+30,16235,1)
        frozen=true;buy(16234,2,0);frozen=false
        assert(count(16235)==2 and count(16234)==0,'refund')
        buy(16201,0,0);assert(count(16201)==1 and g.call(0x199048,box,16235)==1 and count(16235)==1,'bag first')
        buy(16234,2,0);assert(count(16234)==1 and count(16235)==0 and count(3255)==4 and count(3272)==2,'box second')
        assert(not g.material_patch(),'unexpected material patch')
        local patch=assert(rm.patch_add(g.base+0x54fec0,string.pack('<I4',0xe3a000ff),'test material toggle'))
        assert(g.material_patch())
        buy(16202,0,config.free and 0 or 4);assert(count(16202)==(config.free and 1 or 0))
        stock(box+42,16235,2);buy(16203,2,0)
        assert(count(16203)==1 and count(16235)==(config.free and 2 or 1) and count(3272)==2 and count(3255)==4,'waiver')
        local row=buf+10452
        g.half(row+2,2991);g.half(row+4,242);g.put(row+16,400)
        for j,id in ipairs{342,1843,1844} do stock(row+16+4*j,id,1) end
        assert(count(342)+count(1843)+count(1844)==0)
        local unlocked=rm.romfs_exists('nativeNX/plugins/mhgu-sdk.nro') and g.call(0x523da4,g.global(0x1897f78)+1068,12010152)==1
        g.call(0x6fdf14,buf)
        local allowed=config.free and unlocked
        assert(count(2991)==(allowed and 1 or 0) and g.u32(cash)==(allowed and 100 or 500),'smithy waiver')
        assert(count(3255)==4 and count(3272)==2)
        g.put(cash,500)
        assert(rm.patch_remove(patch));assert(not g.material_patch())
        rm.log('info','probe waiver passed: '..tostring(config.free))
        for id=16201,16234 do
            for mode=0,2,2 do
                g.write(bag+26,string.rep('\0',128));g.write(box+26,string.rep('\0',9200))
                stock(bag+26,16235,2);buy(id,mode,0)
                assert(count(id)==1 and g.call(0x199048,box,id)==mode//2 and count(16235)==1 and g.u32(cash)==500,'exchange '..id)
            end
        end
        for j,id in ipairs{342,1843,1844} do stock(box+34+4*j,id,1) end
        g.put(row+16,1);g.call(0x6fdf14,buf);assert(count(2991)==0 and count(342)==1 and g.u32(cash)==500,'bad order');g.put(row+16,400)
        frozen=true;g.call(0x6fdf14,buf);frozen=false
        assert(count(2991)==0 and count(342)+count(1843)+count(1844)==3 and g.u32(cash)==500,'craft refund')
        g.call(0x6fdf14,buf)
        assert(count(2991)==(unlocked and 1 or 0) and count(342)+count(1843)+count(1844)==(unlocked and 0 or 3) and g.u32(cash)==(unlocked and 100 or 500),'craft')
        rm.log('info','probe jewel gate: '..tostring(unlocked))
        rm.log('info','probe drink, 34 x 2 shop and smithy passed')
        if rm.romfs_exists('nativeNX/plugins/custom_meals.nro') and g.global(0x736394)~=0xe5d0200d then return end
        -- The village table is unloaded in a quest. Exercise the actual preview with three fixture rows.
        local kitchen=buf+2048
        g.write(kitchen+29,'\1');g.put(kitchen+484,kitchen+512)
        g.put(kitchen+612,99);g.put(kitchen+620,kitchen+1024)
        for i=0,2 do
            assert(g.call(0x1a6168,kitchen,i)==(i==0 and 50 or 0xffffffb5),'meal stamina')
            g.call(0x1a737c,kitchen,buf,buf+4,i)
            assert(g.u32(buf)==0x1300e4 and g.u32(buf+4)==0x1300e7,'preview')
        end
        rm.log('info','probe meals passed')
    end)
    testing,frozen=false,false
    for _,v in ipairs(saves) do g.write(v[1],v[3]) end
    if hidden>0 then assert(g.call(0x1990dc,box,16235,hidden,0)<=1) end
    assert(ok,err)
end
-- Check finished updates, not a UI-thread memsave in the middle of a GU stat rebuild.
local samples,low,high=0,65535,0
assert(rm.event('host.frame',5,function()
    if not done or samples==120 then return end
    if samples==0 and g.call(0x19c21c,g.global(0x18584b8),16129)~=1 then return end
    local _,e=g.hunter()
    local atk=g.i16(e+830)
    samples=samples+1;low=math.min(low,atk);high=math.max(high,atk)
    if samples==120 then rm.log('info',('probe fruit frames=120 attack=%d..%d'):format(low,high)) end
end))
-- Exercise the equipped hunter after the level mod has attached its per-quest state.
assert(rm.event('host.frame',-1,function()
    local q=g.global(0x188ad90)
    if done or q==0 or g.byte(q+80)~=2 then return end
    local scene,m=g.global(0x188ca48),g.global(0x1885b58)
    if scene==0 or m==0 or g.u32(scene+48)>3 then return end
    local a=g.u32(m+28+4*g.u32(scene+48))
    if a==0 or g.u32(a+5068)&1==0 then return end
    local e=g.u32(a+5060)
    if e==0 or g.u32(e+396)==0 then return end
    rm.log('info',('actor kind=%d vt=%x carrier=%d/%d hp=%d flags=%x'):format(g.byte(e+1236),g.u32(a)-g.base,g.u32(e+332),g.u16(e+30),g.i16(a+5078),g.u32(a+5068)))
    done=true
    local out,h=g.u32(e+396),e+4
    local function rebuild()
        g.call(0xdea60,out);g.call(0xdf824,h);g.call(0x4d0720,m,g.byte(e+1236),e);g.call(0x26fc24,e)
    end
    local old={}
    for i=0,6 do old[i]=g.read(h+30+i*44,6) end
    local function equip(ids)
        for i=0,6 do g.write(h+30+i*44,string.pack('<I2I2I2',ids[3*i+1] or 0,ids[3*i+2] or 0,ids[3*i+3] or 0)) end
        rebuild()
        local list={}
        for j=0,29 do
            local id=g.u16(out+928+j*2)
            if id>0 then list[#list+1]=('%d/%d/%d:%d'):format(g.u16(out+6+j*12),g.byte(out+15+j*12),id,g.call(0x2864c4,a,id)) end
        end
        local gear,atk=table.concat(list,' '),g.i16(h+826)
        rm.log('info','probe '..gear..' atk='..atk..' affinity='..g.i16(h+828))
        return atk,gear,g.i16(h+828)
    end
    local ok,err=pcall(function()
        sockets()
        -- Forge owns the custom weapon's carrier and restores its own decorations on rebuild.
        local sdk=require('fixture')
        if sdk~=0 then
            local atk=g.i16(h+826)
            for i=1,3 do
                g.call(0x26fc24,e)
                assert(g.i16(h+826)==atk and g.read(h+30,6)==old[0])
            end
            trade(a)
            rm.log('info','probe SDK '..sdk..' rebuild passed')
            return
        end
        local baseline,_,rate=equip({})
        local atk,gear,aff=equip({3306,3303})
        assert(gear:find('/342:1') and (not not gear:find('/343:1'))==level)
        atk,gear=equip({3303,3303});assert(gear:find(level and '216/2/344:1' or '216/10/343:1'))
        atk,gear=equip({3303,3303,3303});assert(gear:find('/344:1'))
        atk,gear,aff=equip({10044,10044,10044,10044});assert(gear:find(level and '224/4/31:1' or '224/20/31:1') and atk==baseline+12 and aff==rate+5)
        atk,gear=equip({3299,0,0,3311,0,0,3327})
        assert(gear:find('/353:1') and gear:find('/340:1') and gear:find('/345:1') and atk==baseline+20)
        for _,id in ipairs{338,186,20,21,29} do assert(g.call(0x2864c4,a,id)==1,'missing child '..id) end
        trade(a)
        atk,gear=equip({3317});assert(gear:find('/347:1') and atk==baseline+(g.byte(e+1236)==10 and 0 or 100),'consumption')
        atk,gear,aff=equip({3320});assert(aff==math.min(rate+30,100),'affinity')
        for _,row in ipairs{{3323,349},{2761,350},{3325,351},{3326,352},{3327,353},{3195,310},{3196,level and 355 or 310},{3197,355}} do
            atk,gear=equip({row[1],not level and (row[1]==3195 or row[1]==3325) and row[1] or 0});assert(gear:find('/'..row[2]..':1'),'inactive jewel '..row[1])
            if row[2]==355 then assert(g.call(0x2864c4,a,310)==1,'shooter child') end
        end
        for _,row in ipairs{{3323,3329,349,354},{3292,3299,337,340},{2659,3311,21,345},{2728,3196,112,355},{2668,3326,30,352}} do
            atk,gear=equip({row[1],0,0,row[2],0,0,not level and row[2]==3196 and 3195 or 0})
            assert(gear:find('/'..row[4]..':1') and not gear:find('/'..row[3]..':1'),'covered skill '..row[3])
        end
        atk,gear=equip({3329});assert(gear:find('/354:1'),'sniper')
        if g.byte(e+1236)==10 then
            local p=a+0x2b74
            local original=g.read(p,4)
            g.write(p,string.pack('<f',53));local rapid=g.call(0x11b88cc,a)
            equip({});g.write(p,string.pack('<f',53));local normal=g.call(0x11b88cc,a)
            g.write(p,original);rm.log('info',('probe charge %d vs %d'):format(rapid,normal))
            assert(rapid>normal,'bow charge')
        end
        equip({});assert(g.i16(h+826)==baseline)
    end)
    for i=0,6 do g.write(h+30+i*44,old[i]) end
    rebuild();assert(ok,err)
    rm.log('info','probe restored')
end))
