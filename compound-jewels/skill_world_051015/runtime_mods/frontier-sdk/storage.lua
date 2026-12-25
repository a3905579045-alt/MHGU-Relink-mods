-- GU 1.4 character modes, as in Frontier item/storage and save/native. Never rewrite an old SDK JSON.
local g=require('gu')
local sigils=require('sigils')
local u32,read,byte=g.u32,g.read,g.byte
local stores={{key='custom_items',n=2300,load=0x19a4ec,save=0x19a55c},{key='custom_pouch',n=32,load=0x19e0ac,save=0x19e180}}
local function stamp(buf,slot)
    assert(buf~=0 and slot<3 and u32(buf)==198 and byte(buf+4+slot)~=0,'invalid GU character header')
    local a=u32(buf+16+slot*4)
    local b=slot==2 and 5159064 or u32(buf+20+slot*4)
    assert(a>=28 and b<=5159064 and b-a>=1177000 and b-a<1179000,'unexpected GU save layout')
    return g.crc(read(buf+a,b-a))
end
local function filename(slot,i) return ('save_0/frontier-rm-%d-%d.bin'):format(slot,i) end
local function warn(err)
    rm.log('error','Frontier save: '..tostring(err))
    local why=tostring(err)
    local msg=why:find('requires the legacy SDK',1,true) and '此存档需同时启用原来的旧 SDK 和旧模组。'
        or why:find('missing legacy material',1,true) and '旧 SDK 没有恢复独立档里的工房素材，已停止转换。'
        or why:find('ambiguous legacy overflow',1,true) and '独立快照与旧箱扩展数量无法安全合并，请还原混装前的整套备份。'
        or '扩展物品存档不匹配或读写失败，请检查备份。'
    rm.notify('边境 SDK',msg..'请退出，不要保存。')
end
-- The legacy grid maps 100 logical pages onto 23 visible banks. Extra RM stacks use virtual indices.
local function capacity(store,shared) return shared and store==stores[1] and 10000 or store.n end
return function(valid,acquired,owned,split)
    local selecting,active,pending,history,live,changed
    local function add(list,store,idx,id,n,shared)
        local cap=shared and store==stores[1] and 9999 or 99
        assert(idx>=0 and idx<capacity(store,shared) and not list[idx] and n>0 and n<=cap,'invalid stack in sidecar')
        assert((shared and owned or valid)[id],'unregistered item '..id);list[idx]=id|(n<<16)
    end
    -- Read only canonical v2 numeric stack records. No legacy weapon or equipment state is imported.
    local function imported(slot)
        local path=('save_0/mhgu-sdk-%d.json'):format(slot)
        local saved={{},{}}
        -- With an active legacy SDK its serializer already restored the character. Never import a second copy.
        if split or not rm.save_exists(path) then return saved end
        local s=assert(rm.save_read(path,2097152)):gsub('%s','')
        assert(s:match('^%{"version":2,"slot":'..slot..',"data":%{.*%}%}$'),'unsupported SDK save')
        local skipped=0
        for k,store in ipairs(stores) do
            local key='"'..store.key..'":'
            if s:find(key,1,true) then
                local items=assert(s:match(key..'%[(.-)%]'),'invalid SDK inventory')
                local pos,seen=1,{}
                while pos<=#items do
                    local idx,id,n,last=items:match('^%{"slot":(%d+),"item_id":(%d+),"count":(%d+)%}()',pos)
                    assert(last and (last>#items or last<#items and items:sub(last,last)==','),'invalid SDK stack')
                    idx,id,n=tonumber(idx),tonumber(id),tonumber(n)
                    assert(idx<store.n and id>=2991 and id<65535 and n>0 and n<=99,'invalid SDK item')
                    local key=idx*65536+id
                    assert(not seen[key],'duplicate SDK stack');seen[key]=true
                    if valid[id] then add(saved[k],store,idx,id,n) else skipped=skipped+1 end
                    pos=last+1
                end
            end
        end
        rm.log('info',('Frontier: imported v2 items only, slot=%d left in legacy JSON=%d'):format(slot,skipped))
        return saved
    end
    local function decode(s)
        assert(#s>=19 and g.crc(s:sub(1,-5))==string.unpack('<I4',s,-4),'corrupt RM snapshot')
        local tag,slot,seq,hash,pos=string.unpack('<c4BI4I4',s)
        local v4=tag=='FM04' or tag=='FS04'
        local shared=tag=='FM03' or tag=='FM04'
        assert((tag=='FS02' or shared or v4) and slot<3 and seq>0)
        local saved={{},{}}
        for k,store in ipairs(stores) do
            local n;n,pos=string.unpack('<I2',s,pos);assert(n<=capacity(store,shared))
            for _=1,n do
                local idx,id,q;idx,id,q,pos=string.unpack('<I2I2I2',s,pos)
                add(saved[k],store,idx,id,q,shared)
            end
        end
        if v4 then saved.sigils,pos=sigils.load(s,pos) end
        assert(pos==#s-3)
        return {slot=slot,seq=seq,hash=hash,saved=saved,shared=shared}
    end
    local function separate(saved)
        -- Don't discard standalone smithy materials that the other serializer hasn't restored.
        for k,items in ipairs(saved) do
            local totals={}
            for i,stack in pairs(items) do
                local id=stack&65535
                if not owned[id] then
                    totals[id]=(totals[id] or 0)+(stack>>16);items[i]=nil
                end
            end
            for id,n in pairs(totals) do
                local have=k==1 and g.call(0x199048,g.global(0x1858438),id) or g.call(0x19c21c,g.global(0x18584b8),id)
                assert(have>=n,'missing legacy material '..id..' during standalone migration')
            end
        end
        -- FS02 knew only the 99-unit base, never the extra quantity merged by legacy paging.
        local box=g.global(0x1858438)
        local data=read(box+26,stores[1].n*4)
        for pos=1,#data,4 do
            local id,n=string.unpack('<I2I2',data,pos)
            assert(not owned[id] or n<=99,'ambiguous legacy overflow '..id)
        end
    end
    local function select_slot(slot,hash,new)
        live=nil
        assert(slot<3 and rm.save_tx_status()==-1)
        assert(rm.save_tx_recover())
        history={}
        for i=0,2 do
            local file=filename(slot,i)
            if rm.save_exists(file) then
                local entry=decode(assert(rm.save_read(file,65536)))
                assert(entry.slot==slot);entry.index=i;history[#history+1]=entry
            end
        end
        assert(#history<=2,'incomplete snapshot rotation')
        table.sort(history,function(a,b) return a.seq>b.seq end)
        if new then live={{},{}}
        elseif #history==0 then live=imported(slot)
        else
            for _,v in ipairs(history) do
                if v.hash==hash then
                    assert(not v.shared or split,'split snapshot requires the legacy SDK')
                    if split and not v.shared then separate(v.saved) end
                    live=v.saved
                    break
                end
            end
            assert(live,'no matching RM snapshot')
        end
        active=slot;changed={}
        rm.log('info',('Frontier: slot=%d snapshot=%s'):format(slot,hash or 'new'))
        return split and not new and #history==0
    end
    local function commit(p)
        -- Keep the previous snapshot until a new, distinct filename is committed. Windows rename cannot overwrite.
        local seq=history[1] and history[1].seq+1 or 1
        local free={[0]=true,true,true}
        for _,v in ipairs(history) do free[v.index]=nil end
        local i=assert(next(free))
        local file=filename(active,i)
        local bytes=string.pack('<c4BI4I4',split and 'FM04' or 'FS04',active,seq,p.hash)
        for k=1,2 do
            local rows={}
            for j=0,capacity(stores[k],split)-1 do
                local stack=p.saved[k][j]
                if stack then rows[#rows+1]=string.pack('<I2I4',j,stack) end
            end
            bytes=bytes..string.pack('<I2',#rows)..table.concat(rows)
        end
        bytes=bytes..p.sigils
        assert(#bytes+4<=65536)
        bytes=bytes..string.pack('<I4',g.crc(bytes))
        local entry=decode(bytes);entry.index=i
        assert(rm.save_tx_begin())
        local ok,err=pcall(function()
            assert(rm.save_tx_write(file,bytes))
            if history[2] then assert(rm.save_tx_delete(filename(active,history[2].index))) end
            assert(rm.save_tx_commit())
        end)
        if not ok then rm.save_tx_discard();error(err) end
        assert(rm.save_read(file,65536)==bytes,'snapshot readback failed')
        history={entry,history[1]};live=p.saved
        rm.log('info',('Frontier: saved slot=%d seq=%d stamp=%d'):format(active,seq,p.hash))
    end
    local function put_extra(box,items)
        for index,stack in pairs(items) do
            if index>=stores[1].n then
                local id,n=stack&65535,stack>>16
                local before=g.call(0x199048,box,id)
                assert(g.call(0x1990dc,box,id,n,0)<=1 and g.call(0x199048,box,id)==before+n,'cannot return virtual stack '..id)
            end
        end
    end
    local function restore(k,owner,adopt)
        if not active or not split and not next(live[k]) then return end
        assert(owner and owner~=0,'missing inventory')
        local first,size=owner+26,stores[k].n
        local data=read(first,size*4)
        local previous={}
        if split then
            for i=0,size-1 do
                local stack=string.unpack('<I4',data,i*4+1)
                if owned[stack&65535] then previous[i]=stack end
            end
            if adopt then live[k]=previous;return end
        end
        local function empty(i) return previous[i] or string.unpack('<I4',data,4*i+1)==0 end
        local places,j={},0
        for i=0,size-1 do
            local stack=live[k][i]
            if stack then
                local dst=i
                if not empty(i) then
                    while j<size and (live[k][j] or not empty(j)) do j=j+1 end
                    assert(j<size,'no empty slot for SDK item');dst,j=j,j+1
                end
                places[dst]=stack
            end
        end
        for idx in pairs(previous) do if not places[idx] then g.put(first+idx*4,0) end end
        for idx,stack in pairs(places) do
            g.put(first+idx*4,stack)
            if split then g.call(0x1943d4,g.global(0x18583a8),stack&65535) else acquired[stack&65535]=true end
        end
        if split and k==1 then put_extra(owner,live[k]) else live[k]=places end
    end
    local function take_extra(box,items)
        -- With visible stacks masked, the normal GU count/debit sees only nonresident pages.
        local i=stores[1].n
        for id in pairs(owned) do
            local n=g.call(0x199048,box,id)
            if n>0 then
                assert(n<=(10000-i)*9999,'invalid virtual stock')
                g.call(0x1995b4,box,id,n)
                local left=g.call(0x199048,box,id)
                n=n-left
                while n>0 do
                    local q=math.min(9999,n)
                    items[i]=id|(q<<16);n=n-q;i=i+1
                end
                assert(left==0,'virtual stock frozen')
            end
        end
    end
    for k,store in ipairs(stores) do
        g.hook(store.load,rm.AFTER,function(c)
            if selecting then selecting[k]=g.arg(c) else restore(k,g.arg(c)) end
        end)
        g.hook(store.save,rm.AROUND,function(c)
            if not rm.mod_loaded('gu-levels') or split and not active then g.next(c);return end
            local owner=g.arg(c)
            local first=owner+26
            local data=read(first,store.n*4)
            local removed={}
            for idx=0,store.n-1 do
                local stack=string.unpack('<I4',data,idx*4+1)
                local id=stack&65535
                if split and owned[id] or not split and id>=2991 then removed[idx]=stack end
            end
            -- Never let a 16-bit mod ID get truncated into an unrelated 12-bit GU item.
            for idx in pairs(removed) do g.put(first+idx*4,0) end
            local ok,err=pcall(function()
                if split and k==1 then take_extra(owner,removed) end
                g.next(c)
                if active then changed[k]=removed end
            end)
            for idx,stack in pairs(removed) do if idx<store.n then g.put(first+idx*4,stack) end end
            if split and k==1 then
                local restored,reason=pcall(put_extra,owner,removed)
                if not restored then warn(reason) end
            end
            if not ok then active=nil;sigils.bind(nil);warn(err);error(err) end
        end)
    end
    local function update(c,advance)
        local p=g.arg(c)
        local mode,step,slot=u32(p+56),u32(p+60),u32(p+64)
        local load=(mode==1 or mode==4 or mode==5) and step==14
        local new=mode==0 and step<=6
        local hash
        if load or new then
            sigils.bind(nil)
            active,live,pending,selecting=nil,nil,nil,{}
            if load then hash=stamp(u32(p+40),slot) end
        end
        advance(c)
        local after=u32(p+60)
        if load or new then
            local owners=selecting;selecting=nil
            if load and after==17 or new and step==6 and after==9 and byte(p+108)==1 then
                local adopt=select_slot(u32(p+64),hash,new)
                for k=1,2 do restore(k,owners[k],adopt) end
                sigils.bind(live.sigils or {})
            end
        elseif active then
            if ((mode==2 or mode==6) and (step==18 or step==20) or mode==3 and step==19) and after==21
                or mode==8 and step==36 and after==37 or (mode==10 or mode==11) and step==61 and after==62 then
                local buf=u32(p+40)
                assert(buf~=0 and byte(buf+7)==active,'wrong character')
                pending={hash=stamp(buf,active),sigils=sigils.pack(),saved={changed[1] or live[1],changed[2] or live[2]}};changed={}
            elseif pending and (step==21 or step==37 or step==62) and step~=after then
                local snapshot=pending;pending=nil
                if after==step+3 and (byte(p+108)~=0 or byte(p+112)~=0) then commit(snapshot) end
            end
        end
    end
    g.hook(0x3e6434,rm.AROUND,function(c)
        if not rm.mod_loaded('gu-levels') then g.next(c);return end
        local advanced=false
        local ok,err=pcall(update,c,function() advanced=true;g.next(c) end)
        if not ok then
            sigils.bind(nil)
            active,live,pending,selecting=nil,nil,nil,nil
            warn(err)
            if not advanced then g.next(c) end
        end
    end)
end
