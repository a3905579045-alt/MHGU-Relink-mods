-- Sigils use their own character inventory. GU's weapon records and decoration slots are never edited.
local g,trade,cfg=require('gu'),require('trade'),require('rules')
local plans=require('sigil_data')
local names={[0]='大剑','片手剑','大锤','长枪','重弩',[6]='轻弩',[7]='太刀',[8]='斩斧',[9]='炮枪',
    [10]='弓',[11]='双刀',[12]='狩猎笛',[13]='操虫棍',[14]='盾斧',[16]='磁斩锤',[17]='穿龙棍'}
local skills={'攻击','属性','异常值','会心','防御'}
local groups={-1,13,14,17,16,0,7,1,11,2,12,3,9,8,6,4,10}
local byid,recipes={},{}
for _,k in ipairs(groups) do recipes[k]={} end
for _,r in ipairs(plans) do
    byid[r.id]=r
    table.insert(recipes[r.kind],r)
end
local limit,fmt=96,'<I2BBBI4'
local box,request,last,menu
local choice,index,notice=1,1,''
local function kind(key) return (key>>16)-1 end
-- 5.3 represents custom weapons with a stock carrier. Query its published WPN9
-- equipped() and instance(0,out) on the game thread, not the last saved JSON.
local query,current,instance,out
if rm.romfs_exists('nativeNX/plugins/mhgu-sdk.nro') then
    local name='mhgu::WeaponRegistryV9\0'
    out=assert(rm.guest_alloc(#name))
    g.write(out,name)
    local d=g.call(0x7aef68,g.call(0x7cbdb4,out,-1)&0x7fffffff)
    if d~=0 and g.u32(d+4)~=0 and g.read(g.u32(d+4),#name)==name and g.read(d+32,4)=='WPN9' and g.u32(d+36)~=0 then
        local api=g.u32(d+36)
        current,instance=g.u32(api+4),g.u32(api+16)
        if current~=0 and instance~=0 and rm.guest_exec then
            query=assert(rm.guest_alloc(20))
            -- AAPCS read-only service adapter: push {r4,lr}; mov r4,r0; mov r0,#0; blx r4; pop {r4,pc}
            g.write(query,string.pack('<I4I4I4I4I4',0xe92d4010,0xe1a04000,0xe3a00000,0xe12fff34,0xe8bd8010))
        end
    end
    rm.log('info',query and 'Sigil: WPN9 ready' or 'Sigil: WPN9 unavailable')
end
local function stock(e)
    local w=g.u32(e+332)
    if w<=14 and names[w] and g.byte(e+1236)==w and g.u16(e+28)&31==w+7 then
        return ((w+1)<<16)|g.u16(e+30)
    end
end
local function sample(e)
    if query then
        local id=rm.guest_exec(query,current)
        if not id then return end
        if id>14 then
            if id~=0x10010 and id~=0x10011 then return end
            if rm.guest_exec(query,instance,out)~=1 or g.u32(out)==0 then return end
            local model=g.u16(out+4)
            if model>=256 then return ((id-0x10000+1)<<16)|model end
            return
        end
    end
    return stock(e)
end
-- guest_exec and guest_call share a scratch stack. Never run WPN9 from a game hook.
local function weapon(a,e)
    if not query then return stock(e) end
    if last and last.a==a and last.e==e and last.mode==g.u32(g.global(0x188ca48)+28)
        and last.carrier==stock(e) then return last.key end
end
local function label(key) return names[kind(key)]..' #'..(key&65535) end
local function title(s)
    if s.roll[6] then return s.roll[6] end
    if s.plan.skill and s.skill~=6 then return s.plan.skill end
    return (s.plan.skill or skills[s.skill])..' +'..s.value
end
local function effect(s)
    if s.plan.effect and s.skill~=6 then return s.plan.effect end
    return title(s)..(s.extra>0 and ' / '..names[s.plan.kind]..'强化 +'..s.extra or '')
end
local function compatible(r,skill,key)
    return r.kind==-1 or r.kind==kind(key) or (skill==94 and kind(key)==11)
end
local function load(data,pos)
    local n;n,pos=string.unpack('B',data,pos);assert(n<=limit,'sigil capacity exceeded')
    local list,slots,unique={},{},{}
    for i=1,n do
        local id,skill,value,extra,key
        id,skill,value,extra,key,pos=string.unpack(fmt,data,pos)
        local r=assert(byid[id],'unknown sigil recipe')
        local roll
        for _,v in ipairs(r.roll) do
            if skill==v[1] and value>=v[3] and value<=v[4] then roll=v;break end
        end
        assert(roll and extra>=r.low and extra<=r.high,'invalid sigil roll')
        if key~=0 then
            slots[key]=(slots[key] or 0)+1
            assert(names[kind(key)] and compatible(r,skill,key) and slots[key]<=3,'invalid sigil binding')
            assert(kind(key)<16 or key&65535>=256,'invalid extended weapon model')
            if r.skill then
                local id=key<<8|skill
                assert(not unique[id],'duplicate weapon sigil');unique[id]=true
            end
        end
        list[i]={plan=r,roll=roll,skill=skill,value=value,extra=extra,key=key}
    end
    return list,pos
end
local function pack()
    assert(box and #box<=limit)
    local bytes={string.char(#box)}
    for i,s in ipairs(box) do bytes[i+1]=string.pack(fmt,s.plan.id,s.skill,s.value,s.extra,s.key) end
    return table.concat(bytes)
end
local vacuum,moves=require('vacuum'),require('moves')
local function has_plan(key,plan,last_index)
    for i=1,last_index or #box do
        if box[i].key==key and box[i].plan==plan then return true end
    end
    return false
end
local function bind(saved)
    vacuum(nil);moves.bind()
    box,request,last,menu=saved,nil,nil,nil
    choice,index,notice=1,1,''
    if not box then return end
    local recovered=0
    for i,s in ipairs(box) do
        if s.key~=0 and has_plan(s.key,s.plan,i-1) then s.key=0;recovered=recovered+1 end
    end
    if recovered>0 then
        rm.log('info','Sigil: recovered duplicates='..recovered)
        rm.notify('纹章装备','同种纹章保留第一枚，其余已回收到纹章箱。')
    end
end
local function totals(key)
    local t={0,0,0,0,0,0,0,0,0,0,0,n=0}
    for _,s in ipairs(box) do
        if s.key==key then
            t.n=t.n+1;t[1]=t[1]+s.extra
            if s.skill==63 then t.wave=true
            elseif s.roll[5] then
                local id=s.roll[5];t[id]=(t[id] or 0)+1;t.moves=true
            else t[s.skill]=t[s.skill]+s.value end
        end
    end
    if t.reach then t[1]=t[1]-3 end
    return t
end
-- Stock switch axes have no guard. Admit Guard Up only on the model bound to Absorb Guard.
g.hook(0x4d0788,rm.AFTER,function(c)
    local fx=g.arg(c,3)
    if not box or (fx~=171 and fx~=334) or rm.call_result(c)~=0 then return end
    local _,e=g.hunter()
    if not e or e~=g.arg(c,2) or g.byte(e+1236)~=8 then return end
    local key=stock(e)
    if key and totals(key).guard then assert(rm.call_set_result(c,1)) end
end)
local function live(a,vt)
    local q=g.global(0x188ad90)
    return q~=0 and g.byte(q+80)==2 and g.u32(a)==g.base+vt and g.i16(a+5078)>0 and g.byte(a+5068)&4==0
end
local function equipped(a,w)
    if not box or #box==0 then return end
    local actor,e=g.hunter()
    if not e or actor~=a or g.u32(e+332)~=w or not live(a,w==13 and 0x1750450 or 0x1750d20) then return end
    local key=weapon(a,e)
    if key then return totals(key) end
end
local function triple(a)
    return g.float(a+13096)>0 and g.float(a+13100)>0 and g.float(a+13104)>0
end
-- GU clears the returning extract after applying its own heal/kinsect bonuses and
-- just before checking the three timers. Let GU choose the actual triple duration.
local returning
g.hook(0x11d3340,rm.BEFORE,function(c)
    if returning and returning==g.arg(c) then
        g.write(returning+13096,string.pack('<fff',1,1,1))
    end
end)
g.hook(0x11d3350,rm.AROUND,function(c)
    local a=g.arg(c)
    local t=equipped(a,13)
    if not t or t[7]+t[9]==0 then g.next(c);return end
    local color=g.byte(a+13136)
    if color<1 or color>7 then g.next(c);return end
    if color<=4 and triple(a) then
        -- Two returns in one tick can precede GU's full-buff flag. Don't reset the timer.
        local timers=g.read(a+13096,12)
        g.next(c)
        if t[9]>0 and triple(a) then g.write(a+13096,timers) end
        return
    end
    if color<=4 and t[7]>0 then returning=a end
    local ok,err=pcall(g.next,c)
    returning=nil;assert(ok,err)
    if t[9]>0 and g.byte(a+13136)==0 and triple(a) then
        local duration=g.float(a+13096)*1.5
        g.write(a+13096,string.pack('<fff',duration,duration,duration))
    end
end)
-- GU calls this once per resolved block (normal or GP), not once per frame of holding R.
g.hook(0x2f0670,rm.AROUND,function(c)
    if moves.block(c) then return end
    if g.next(c)~=1 then return end
    local a=g.arg(c)
    local t=equipped(a,14)
    if not t or t[6]==0 then return end
    local n,cap=g.byte(a+11138),g.byte(a+11140)
    if n<cap then g.call(0x2ad4f4,a,1) end
end)
-- Only SAED's type-67 shell, after GU fills channel 0. Change the instance's
-- collision scale and resolved phial value, never the shared hit tables.
g.hook(0x488fc0,rm.AFTER,function(c)
    local shell=g.arg(c)
    local setup,hit=g.u32(shell+4972),shell+5032
    if setup==0 or g.u32(setup+4)~=67 or g.byte(setup+17)==0 or g.byte(hit+5)~=1
        or g.u32(hit+12)~=shell or g.byte(hit+16)~=2 or g.byte(hit+110)~=0 then return end
    local mode,a=g.u32(setup+8),g.u32(setup+12)
    if mode>27 or g.u32(hit+112)~=a then return end
    local t=equipped(a,14)
    if not t then return end
    if t[10]>0 then g.write(hit+20,string.pack('<f',g.float(hit+20)*1.5)) end
    if t[11]>0 then
        local p=hit+(mode<=3 and 56 or 80)
        local damage=g.i16(p)
        if damage>0 then g.half(p,math.min(32767,damage*13//10)) end
    end
end)
-- Apply only to the local hunter at the end of GU's own rebuild, after temporary skill effects.
assert(rm.hook(g.base+0xe1fe4,rm.AFTER,2,function(c)
    if not box or #box==0 then return end
    local a,e=g.hunter()
    local h=g.arg(c)
    if not e or h~=e+4 then return end
    local key=weapon(a,e)
    if not key then return end
    local t=totals(key)
    if t.n==0 then return end
    local function add(off,n,cap)
        local v=g.i16(h+off)
        if n>0 and v<cap then g.half(h+off,math.min(cap,v+n));g.put(h+932+(off-820)*2,1) end
    end
    add(826,t[1],1600);add(828,t[4],100);add(838,t[5],2000)
    if t[8]>0 and live(a,0x1750450) and triple(a) then
        add(826,g.i16(h+826)//10,1600);add(838,g.i16(h+838)//10,2000)
    end
    for off=830,832,2 do
        local element=g.u16(h+off)
        if element>=1 and element<=9 and g.i16(h+off+4)>0 then add(off+4,element<=5 and t[2] or t[3],128) end
    end
end))
local function craft(r,waived)
    if #box>=limit then return '纹章箱已满' end
    local player=g.global(0x1897f78)
    if player==0 or g.global(0x18584b8)==0 or g.global(0x1858438)==0 then return '道具箱未准备好' end
    if g.u32(player+36)<r.cost then return '资金不足' end
    local bill={}
    if g.material_patch()~=waived then return '免素材状态已变化，请重试' end
    if waived then
        if not cfg.free then return '请先关闭免素材' end
    else
        local a,b=trade.stock(r.item)
        if a+b<r.n then return '素材不足' end
        bill[1]={r.item,r.n,a,b}
    end
    local roll=math.random(100)
    -- Persist the prize itself. Old FS04/FM04 rows need no migration or re-roll.
    if r.others and roll>50 then r=byid[r.others[roll<=75 and 1 or 2]] end
    for _,v in ipairs(r.roll) do
        if roll<=v[2] then
            local s={plan=r,roll=v,skill=v[1],value=math.random(v[3],v[4]),extra=math.random(r.low,r.high),key=0}
            if not trade.pay(bill,nil,nil,r.cost) then return '扣款失败，制作取消' end
            box[#box+1]=s;index=#box
            return '制作成功：'..(r.skill and title(s) or effect(s))
        end
    end
end
local function town()
    local scene=g.global(0x188ca48)
    if not box or scene==0 or g.u32(scene+28)~=2 then return end
    local a,e=g.hunter()
    if e then return weapon(a,e) end
end
local function change(req,key)
    if not key or req.key~=key then return '武器已切换，请重试' end
    if req.plan then return craft(req.plan,req.waived) end
    local s=box[req.index]
    if not s or s~=req.sigil then return '请选择纹章' end
    if req.erase then
        if s.key~=0 then return '请先回收' end
        table.remove(box,req.index);index=math.max(1,math.min(#box,req.index));return '已丢弃'
    end
    if s.key==0 then
        if not compatible(s.plan,s.skill,key) then return '武器类型不符' end
        if has_plan(key,s.plan) then return '同种纹章不可重复装备' end
        if totals(key).n>=3 then return '当前武器已满' end
        s.key=key
    else s.key=0 end
    return s.key==0 and '已回收' or '装备成功',true
end
local function frame()
    if not box then return end
    local a,e=g.hunter()
    local mode=e and g.u32(g.global(0x188ca48)+28)
    local key=(mode==2 or mode==5 and #box>0) and sample(e)
    local changed
    if request then
        local req=request;request=nil
        notice,changed=change(req,mode==2 and key)
        rm.log('info','Sigil: '..notice)
    end
    if not key then last=nil;vacuum(nil);moves.bind();return end
    local carrier=stock(e)
    if not changed and last and last.a==a and last.e==e and last.mode==mode and last.key==key and last.carrier==carrier then
        if last.boost~=nil then
            local boost=live(a,0x1750450) and triple(a)
            if boost~=last.boost then last.boost=boost;g.call(0x26fc24,e) end
        end
        return
    end
    local t=totals(key)
    last={a=a,e=e,mode=mode,key=key,carrier=carrier}
    vacuum(mode==5 and t.wave and key or nil,live)
    moves.bind(mode==5 and t.moves and key or nil,kind(key),t,live,weapon)
    if t[8]>0 then last.boost=live(a,0x1750450) and triple(a) end
    if changed or t.n>0 then
        g.call(0x26fc24,e)
        rm.log('info',('Sigil: scene=%d weapon=%d equipped=%d attack=%d'):format(mode,key,t.n,g.i16(e+830)))
    end
end
assert(rm.event('host.frame',frame))

-- Both native menus use GU's button font. A winged crest follows font size, HUD scale and selection.
local call,byte,u32,global=g.call,g.byte,g.u32,g.global
local crest='<COL FFD760FF><ICON OT_FIGHT></COL> '
local function icon(plan)
    if plan.kind>=0 then return '<COL F3A0FFFF><ICON OT_FIGHT></COL> ' end
    if plan.item==344 then return '<COL 79E6FFFF><ICON OT_FIGHT></COL> ' end
    return crest
end
local stride=384
local copy=assert(rm.guest_alloc(96+16*stride+84))
local rows=copy+36
local materials=copy+96+16*stride
local function text(i,s)
    assert(#s<stride and i<16)
    local p=copy+96+i*stride
    g.write(p,s..'\0');return p
end
local function help(m,s)
    local manager=global(0x1899458)
    if manager==0 then return end
    local hud=call(0x55d2b4,manager,0)
    if hud==0 or u32(hud+52)==0 then return end
    local w=call(0x65cb3c,hud,4)
    if w==0 or u32(w)~=g.base+0x1777bc0 or u32(w+36)==0 then return end
    call(0x56e808,w,9,1,text(15,s));g.write(w+84,'\xff')
    if not m.shop then g.write(m.root+864,'\1') end
end
local function page(m)
    local pick,n=choice,#(m.list or groups)
    if not m.shop then pick,n=index,math.max(1,#box) end
    local start=(pick-1)//6*6
    return start,pick-start-1,math.min(6,n-start),n
end
local function visible(m)
    if m.open then local _,row,count=page(m);return row,count end
    return m.pos-m.offset,m.shop and 5 or 6
end
local function cursor(m)
    local row,count=visible(m)
    g.write(copy,g.read(m.cur,36));call(0x54edec,copy,count,1,0)
    g.write(copy+13,string.char(row))
    return row,count
end
-- Run the real cursor update at its original call site for Relink mouse/touch hit testing.
-- Only its copy sees virtual rows. GU's help and equipment handlers keep valid indices.
local tracking
g.hook(0x54ee98,rm.AROUND,function(c)
    local m=tracking
    if not m or g.arg(c)~=m.cur then g.next(c);return end
    local old,count=cursor(m)
    local dirs=g.arg(c,1)
    assert(rm.call_set_arg(c,0,copy));g.next(c)
    local row=byte(copy+13)
    if row>=count then return end
    if m.open then
        local start,_,_,n=page(m)
        local pick=start+row+1
        if dirs&0xa0~=0 and n>6 then
            local pages=(n+5)//6
            pick=math.min(n,((start//6+(dirs&0x20~=0 and 1 or -1))%pages)*6+row+1)
        end
        if pick~=start+old+1 then m.confirm=nil;notice='' end
        if m.shop then choice=pick else index=pick end
        return
    end
    -- The box has six cells for seven choices. Scroll at the two ends.
    if not m.shop and dirs&0x50~=0 and (old==5 and row==0 or old==0 and row==5) then
        m.offset=1-m.offset;row=m.offset==1 and 5 or 0
    end
    m.pos=m.offset+row
    local real=m.shop and math.min(m.pos,3) or m.pos-(m.pos>3 and 1 or 0)
    g.write(m.cur+13,string.char(real))
end)
local function smith(root)
    return byte(root+4)==1 and byte(root+8050)==4 and g.u16(root+11540)==7 and g.u16(root+11542)==0
end
local function gear(root)
    return u32(root+60)==0 and u32(root+64)==3 and u32(root+88)==1 and u32(root+116)==5 and byte(root+350)==6 and u32(root+132)<6
end
local function hide(m)
    if not m or not m.panel then return end
    if u32(m.root+52)~=0 and call(0x65cb3c,m.root,10)==m.panel then call(0x65cbc4,m.root,10) end
    m.panel,m.material=nil,nil
end
-- Borrow GU's material renderer for one draw. Keep the vanilla smithy's rows intact.
g.hook(0x58a924,rm.AROUND,function(c)
    local p,m=g.arg(c),menu
    if not m or p~=m.panel or u32(p+76)~=m.root+11808 or not smith(m.root) then g.next(c);return end
    g.put(p+76,materials)
    local ok,err=pcall(g.next,c)
    g.put(p+76,m.root+11808);assert(ok,err)
end)
local function material(m,r,owned,need)
    local p=call(0x65cb3c,m.root,10)
    if p==0 or u32(p)~=g.base+0x176e640 or u32(p+76)~=m.root+11808 then hide(m);return end
    if m.panel==p and m.material==r.item and m.owned==owned and m.need==need then return end
    local items,strings=global(0x18583a8),global(0x18583ac)
    if items==0 or strings==0 then hide(m);return end
    local item=call(0x194228,items,r.item)
    local name=call(0xb84114,strings,2*r.item)
    if item==0 or u32(item+8)~=r.item or name==0 then hide(m);return end
    local color=call(0x560d3c,global(0x1899458),byte(item+25),1)
    g.write(materials,string.pack('<I4I4I2BBI2I2I4I4',0,color,byte(item+24),1,0,need,math.min(65535,owned),0,name)..string.rep('\0',60))
    m.material,m.owned,m.need=r.item,owned,need
    if m.panel~=p then m.panel=p;call(0x65cba0,m.root,10) end
    g.write(p+80,string.char(byte(p+80)|1))
end
-- Relink's renderer stores the 3D size then the HUD size. Centered ultrawide HUDs put L/ZL across the list.
local function smithShift()
    local gfx=global(0x2126998)
    if gfx==0 or u32(gfx)~=g.base+0x1754a58 then return 0 end
    local w,h,ui=u32(gfx+0x44bac0),u32(gfx+0x44bac4),u32(gfx+0x44bac8)
    if h==0 or w>16384 or ui<1280 then return 0 end
    local margin=math.max(0,w*720//h-ui)
    return margin>=240 and -41 or margin//10
end
local function input(m,down)
    local back,ok=down&0x4000~=0,down&0x2000~=0
    if not m.open then
        if back then return ok end
        if not ok or m.pos~=(m.shop and 4 or 3) then return false end
        if m.shop then m.shift=smithShift();choice=1 end
        m.open=true;notice='';call(0x54f260,0,6)
        rm.log('info',m.shop and 'Sigil: smithy' or 'Sigil: equipment')
    elseif back then
        if m.confirm then m.confirm=nil
        elseif m.list then hide(m);choice=m.category;m.list=nil
        else m.open=false end
        notice='';call(0x54f260,0,2)
    elseif request then return true
    elseif ok then
        if m.confirm then request=m.confirm;m.confirm=nil
        elseif m.list then m.confirm={key=m.key,plan=m.list[choice],waived=g.material_patch()}
        elseif m.shop then m.category=choice;m.list=recipes[groups[choice]];choice=1
        elseif box[index] then request={key=m.key,index=index,sigil=box[index]}
        else return true end
        notice='';call(0x54f260,0,6)
    elseif not m.shop and down&0x8000~=0 then
        if box[index] and box[index].key==0 then
            m.confirm={key=m.key,index=index,sigil=box[index],erase=true};notice=''
        end
    else return false end
    return true
end
local function controller(c,shop)
    local root=g.arg(c)
    if not (shop and smith or gear)(root) then
        if menu and menu.root==root then hide(menu);menu=nil end
        g.next(c);return
    end
    -- cUIOLeftMenu positions the highlight outside its text callback; restore the real choice before GU dispatch.
    if not shop and menu and menu.root==root then g.write(root+349,string.char(u32(root+132))) end
    local pad=global(0x188c670)
    local key=town()
    if not key or pad==0 or menu and menu.key~=key then
        local swallow=menu and (menu.open or menu.pos==(shop and 4 or 3))
        if menu and menu.root==root then hide(menu) end
        menu=nil
        if swallow then assert(rm.call_skip(c,0)) else g.next(c) end
        return
    end
    if not menu or menu.root~=root or menu.shop~=shop then
        local cur=root+(shop and 8036 or 336)
        local pos=byte(cur+13)
        if not shop and pos>=3 then pos=pos+1 end
        menu={root=root,cur=cur,shop=shop,key=key,pos=pos,offset=pos==6 and 1 or 0}
    end
    if call(0x65d9e8)~=0 then g.next(c);return end
    if input(menu,u32(pad+27644)) then assert(rm.call_skip(c,0))
    else
        tracking=menu
        local ok,err=pcall(g.next,c)
        tracking=nil;assert(ok,err)
    end
    if not shop and gear(root) then
        local row=visible(menu)
        g.write(root+349,string.char(row))
    end
end
g.hook(0x6f1ae8,rm.AROUND,function(c) controller(c,true) end)
g.hook(0x713db8,rm.AROUND,function(c) controller(c,false) end)

-- Keep the title clear of the touch stick and the third-line action clear of LS.
local gap=string.rep(' ',38)
local more=string.rep(' ',35)
local flip='<ICON KEY_RL>翻页'
local prompt='请选择想生产的纹章。'
local function recipe(m)
    local start,_,count,n=page(m)
    for i=1,count do
        local k=groups[start+i]
        local r=m.list and m.list[start+i] or recipes[k][1]
        local name=names[k] or '通用'
        if m.list then name=r.skill or (names[r.kind] and r.name) or r.name:gsub('^.+ / (.+)$','%1纹章') end
        -- GU slides the selected bar left, under the virtual L / ZL button.
        local selected=start+i==choice
        if m.confirm and selected then name='确认制作' end
        if m.shift<0 then
            name=name:gsub('纹章$',''):gsub('稀有度 ','稀有'):gsub('至天 ','至天'):gsub('确认制作','确认？')
        end
        local shift=m.shift+(selected and 10 or 0)
        name=string.rep(' ',shift)..icon(r)..name..string.rep(' ',-shift)
        g.write(rows+4+8*(i-1),string.pack('<II',1,text(i,name)))
    end
    local pages=n>6 and '    '..flip..'  '..(start//6+1)..'/'..((n+5)//6) or ''
    if not m.list then
        local k=groups[choice]
        local hint=k==17 and '   技强化可用于双刀架势' or k==16 and '   需对应的边境武器' or ''
        help(m,gap..prompt..'\r\n'..icon(recipes[k][1])..(names[k] or '通用')..'    '..#recipes[k]..' 项配方'..hint..
            '\r\n<ICON PAD_A>进入'..more..'<ICON PAD_B>返回'..pages)
        return
    end
    local r=m.list[choice]
    local waived=g.material_patch()
    local need=waived and cfg.free and 0 or r.n
    local mat='道具箱未准备好'
    if global(0x18584b8)~=0 and global(0x1858438)~=0 then
        local a,b=trade.stock(r.item)
        material(m,r,a+b,need)
        -- GU caps the native counter at 99. Keep the exact bag + box total here.
        mat=m.panel and a+b<=99 and '' or (r.item==343 and '金刚原珠' or '明王原珠')..'  持有 '..(a+b)..' / 所需 '..need
        if waived then mat=mat..(cfg.free and '  免素材' or '  请关闭免素材') end
    else hide(m) end
    local status=notice~='' and notice or (m.confirm and '确认制作 '..r.name..'？' or prompt)
    local buttons='<ICON PAD_A>'..(m.confirm and '确认' or '制作')..more..'<ICON PAD_B>'..(m.confirm and '取消' or '返回')
    if r.id==322 then buttons=buttons..'  仅技强化可用于双刀' end
    if r.others then buttons=buttons..'   同名50%  另两种各25%' end
    help(m,gap..status..'\r\n'..icon(r)..r.cost..' z    纹章箱 '..#box..'/96   '..mat..'\r\n'..buttons..pages)
end
g.hook(0x592ffc,rm.AROUND,function(c)
    local p,m=g.arg(c),menu
    if not m or not m.shop or u32(p+76)~=m.cur or u32(p+84)~=m.root+11540 or not smith(m.root) then g.next(c);return end
    cursor(m);g.write(rows,g.read(m.root+11540,60))
    if m.open then recipe(m) else
        g.write(rows+36,string.pack('<II',1,text(1,crest..'纹章制作')))
        if m.pos==4 then help(m,'\r\n'..crest..'制作后存入纹章箱，请到道具箱装卸。') end
    end
    g.put(p+76,copy);g.put(p+84,rows)
    local ok,err=pcall(g.next,c)
    g.put(p+76,m.cur);g.put(p+84,m.root+11540);assert(ok,err)
end)

local main={3,4,5,6,9,10,11,13}
local sub={0x12,0x13,0x14,0x15,0x1d,0x1e}
local messages={17,18,19,222,20,21}
local function cell(p,id,s,on,enabled,slot)
    call(0x56ea08,p,id,1,type(s)=='number' and s or text(slot,s))
    call(0x56e6fc,p,id,1,call(0x550354,enabled and 1 or 0,on and 1 or 0,0,0))
end
local function equipment(p,m)
    local start,row,count,n=page(m)
    local t=totals(m.key)
    local lines={'         '..crest..'纹章装备','         '..label(m.key)..'    '..t.n..' / 3'}
    for _,s in ipairs(box) do
        if s.key==m.key then lines[#lines+1]=icon(s.plan)..title(s)..(s.extra>0 and ' (+'..s.extra..')' or '') end
    end
    while #lines<5 do lines[#lines+1]='－ 空位 －' end
    lines[6]='攻击 +'..t[1]..'    会心 +'..t[4]..'%'
    lines[7]='属性 +'..t[2]..'    防御 +'..t[5]..(t[3]>0 and '    异常 +'..t[3] or '')
    lines[8]='纹章箱 '..#box..'/96   '..(start//6+1)..'/'..((n+5)//6)
    for i,id in ipairs(main) do cell(p,id,lines[i],false,true,i-1) end
    if u32(p+92)>8 then cell(p,0x1f,'',false,true,8) end
    for i,id in ipairs(sub) do
        local s=box[start+i]
        local name=i==1 and '暂无纹章' or ''
        if s then
            name=icon(s.plan)..title(s)..(s.extra>0 and ' (+'..s.extra..')' or '')..(s.key~=0 and ' <ICON Check>' or '')
            if m.confirm and i==row+1 then name=icon(s.plan)..'确认丢弃？' end
        end
        cell(p,id,name,i==row+1,i<=count,i+8)
    end
    local s=box[index]
    if not s then help(m,'\r\n'..crest..'尚无纹章，请先到加工店制作。\r\n<ICON PAD_B>返回');return end
    local status=s.key~=0 and '已装备 '..label(s.key) or has_plan(m.key,s.plan) and '同种已装备' or '未装备'
    local action=s.key==0 and '装备'..more..'<ICON PAD_B>返回    <ICON PAD_Y>丢弃' or '回收'..more..'<ICON PAD_B>返回'
    if s.skill==94 and s.key==0 and kind(m.key)==11 then action='装备穿龙棍架势  <ICON PAD_B>返回  <ICON PAD_Y>丢弃' end
    if m.confirm then action='确认'..more..'<ICON PAD_B>取消    丢弃后不可撤销' end
    help(m,gap..icon(s.plan)..(notice~='' and notice or s.plan.name..'   '..status)..'\r\n'..
        effect(s)..(#box>6 and '    '..flip or '')..'\r\n<ICON PAD_A>'..action)
end
g.hook(0x5c1fa4,rm.AFTER,function(c)
    local p,m=g.arg(c),menu
    if not m or m.shop or u32(p+152)~=0 or u32(p+84)~=m.root+300 or u32(p+156)~=3 or u32(p+36)==0 or u32(p+180)==0 or not gear(m.root) then return end
    local row=m.pos-m.offset
    if m.open then equipment(p,m);return end
    for i,id in ipairs(sub) do
        local pos=i-1+m.offset
        if pos==3 then cell(p,id,crest..'纹章装备',row==i-1,true,0)
        else
            local j=pos-(pos>3 and 1 or 0)
            local name=call(0x55bac0,global(0x1899220),1,22,messages[j+1])
            cell(p,id,name,row==i-1,byte(p+173+j)~=0,0)
        end
    end
    if m.pos==3 then help(m,'\r\n'..crest..'同型号武器共享 3 孔，限每种 1 枚。') end
end)
return {load=load,pack=pack,bind=bind}
