-- Disposable quest only. Compare GU's hit query and settlement with the same rear attack.
local g=require('gu')
local custom,buf=require('fixture'),assert(rm.guest_alloc(8))
local frame,done=0,false
assert(rm.event('host.frame',-1,function()
    local q=g.global(0x188ad90)
    if done or q==0 or g.byte(q+80)~=2 then return end
    local a,e,out=g.hunter()
    if not a then return end
    frame=frame+1
    local w=g.byte(e+1236)
    local heavy,sigil=w==4,custom==0 and (w==0 or w==8)
    if sigil and frame==260 then g.call(0x2ab670,a,16,0,0) end
    if frame~=100 then
        if frame<180 or heavy and frame<390 then return end
        if sigil or custom==16 then
            if g.u16(a+9478)~=16 or g.call(0x2f2ba0,a,g.u16(a+5280))==0 then return end
        elseif not heavy and g.u32(a+9488)&16==0 then return end
    end
    done=frame~=100
    local face,gear,second,hit=g.u16(a+5280),g.read(e+122,6),g.read(e+78,6),g.read(a+12820,10)
    local mod=g.byte(e+40)
    local function rebuild()
        g.call(0xdea60,out);g.call(0xdf824,e+4);g.call(0x4d0720,g.global(0x1885b58),g.byte(e+1236),e);g.call(0x26fc24,e)
    end
    local function equip(id,other)
        g.write(e+122,string.pack('<I2I2I2',other or 0,0,0))
        g.write(e+78,string.pack('<I2I2I2',id,0,0))
        rebuild()
    end
    local function check(turn,flags,k)
        local angle=(face+turn)&65535
        g.write(a+12820,string.pack('<I2BBI2I2I2',flags or 0,k or 1,5,angle,0,1))
        local result=g.call(0x2f2ba0,a,angle)
        assert(g.u16(a+12820)==(flags or 0) and g.u16(a+12824)==angle,'hit data changed')
        return result
    end
    local function test()
        rm.log('info',('guard w=%d sdk=%d frame=%d action=%x:%x'):format(w,custom,frame,g.u16(a+9478),g.u16(a+9482)))
        if not done then
            equip(2798)
            assert(g.call(0x2864c4,a,334)==(heavy and 0 or 1))
            assert(check(0)==0 and check(32768)==0,'unrequested block')
            return
        end
        if heavy then g.write(e+40,string.char(mod|16)) end -- shield attachment
        local function compare(id,up,all,other)
            equip(id,other)
            assert(g.call(0x2864c4,a,171)==up and g.call(0x2864c4,a,334)==all,'activation '..id)
            assert(check(0)==1 and check(32768)==all and check(0,32)==up and check(32768,32)==all,'cone '..id)
            if all==1 then assert(check(16384)==1 and check(-16384)==1) end
            assert(check(32768,64)==1 and check(0,256)==0 and check(0,0,25)==0,'exclusions '..id)
        end
        compare(0,0,0);compare(10117,1,0);compare(2797,1,1,2797)
        for _,id in ipairs{2797,2798} do
            local expect=id==2798 and 1 or 0
            compare(id,1,expect);check(32768,32);g.put(buf,1)
            local before=g.byte(a+11138)
            local ok=g.call(0x2f0670,a,1,buf,buf+4)
            assert(ok==expect and g.u16(a+12820)==32,'guard settlement '..id)
            if sigil then assert(g.u32(buf)==1-expect) end
            rm.log('info',('rear up guard %d =%d damage=%d count=%d->%d'):format(id,ok,g.u32(buf),before,g.byte(a+11138)))
        end
    end
    local ok,err=pcall(test)
    g.write(e+122,gear);g.write(e+78,second);g.write(a+12820,hit)
    if heavy then g.write(e+40,string.char(mod)) end
    rebuild()
    assert(ok,err)
    if done then rm.log('info','guard angles passed') end
end))
