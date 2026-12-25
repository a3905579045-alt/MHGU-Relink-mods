local g,config=require('gu'),require('rules')
local call,global,u32=g.call,g.global,g.u32
local function stock(id)
    return call(0x19c21c,global(0x18584b8),id),call(0x199048,global(0x1858438),id)
end
local function deposit(id,mode)
    local a,b=stock(id)
    if mode==0 then call(0x19b7fc,global(0x18584b8),id,1,0) else call(0x1990dc,global(0x1858438),id,1,0) end
    local x,y=stock(id)
    return mode==0 and x==a+1 and y==b or mode==2 and x==a and y==b+1
end
-- Recheck actual bag and chest after every debit. Never substitute smithy totals for currency.
local function pay(bill,item,mode,price)
    local pouch,chest=global(0x18584b8),global(0x1858438)
    -- The failure may also block GU's refund routine. Snapshot the two slot arrays on confirmation only.
    local bag,box=g.read(pouch+26,128),g.read(chest+26,9200)
    -- A failed deposit must not debit a virtual page outside the 23 visible banks.
    local prior
    if item then prior=select(2,stock(item)) end
    local player=global(0x1897f78)
    local money=price and u32(player+36)
    if price and money<price then return false end
    local ok,paid=pcall(function()
        if item and not deposit(item,mode) then return false end
        for _,line in ipairs(bill) do
            local id,n,a,b=table.unpack(line)
            local frombag=math.min(a,n)
            if price then call(0x54ff80,id,n)
            else
                if frombag>0 then call(0x19b7fc,pouch,id,-frombag,0) end
                if n>frombag then call(0x1995b4,chest,id,n-frombag) end
            end
            local x,y=stock(id)
            if x~=a-frombag or y~=b-(n-frombag) then
                if price and config.free and x==a and y==b then return 'frozen' end
                return false
            end
        end
        if price then
            call(0x523150,player,-price)
            if u32(player+36)~=money-price then return false end
        end
        return true
    end)
    if ok and paid==true then return true end
    if price and u32(player+36)~=money then g.put(player+36,money) end
    g.write(pouch+26,bag);g.write(chest+26,box)
    assert(g.read(pouch+26,128)==bag and g.read(chest+26,9200)==box,'inventory rollback failed')
    local function reconcile(id,want)
        local diff=call(0x199048,chest,id)-want
        if diff>0 then call(0x1995b4,chest,id,diff)
        elseif diff<0 then call(0x1990dc,chest,id,-diff,0) end
        if call(0x199048,chest,id)~=want then
            rm.notify('工房','道具箱回退失败，请退出，不要保存。');error('virtual rollback failed: '..id)
        end
    end
    if item then reconcile(item,prior) end
    for _,line in ipairs(bill) do reconcile(line[1],line[4]) end
    if ok and paid=='frozen' then
        for _,line in ipairs(bill) do
            local a,b=stock(line[1])
            if a~=line[3] or b~=line[4] then return false end
        end
        return pay({},item,mode,price)
    end
    if not ok then rm.log('error','FZ: trade rolled back: '..tostring(paid)) end
    return false
end
return {stock=stock,pay=pay}
