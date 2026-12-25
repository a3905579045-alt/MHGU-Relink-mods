-- Run with Lua 5.4 from this folder. stdin: the six GU quest fields from verify_song_tickets.py.
local base, owner, grid, quest, desc, hunter, items, row = 0x200000, 1000, 2000, 3000, 4000, 5000, 7000, 8000
local words = {[base+0x3874e0]=0xe92d4ff0, [base+0x3874e4]=0xe24dd014, [base+0x388648]=0xe3a00000,
    [owner+56]=0,[owner+92]=grid,[owner+96]=48,[base+0x188ad90]=quest,[quest+164]=desc,
    [base+0x1885b58]=1,[base+0x188ca48]=2,[base+0x18583a8]=items,[items+28]=3,
    [row+8]=16235,[row+12]=0x630600,[row+16]=16235}
local bytes = {[owner+140]='\0',[hunter+1236]='\7',[row+24]='\36'}
local callback, success, rng, drop, spins = nil, 1, 0
rm = {
    game_base=function() return base end, AFTER=2,
    hook=function(p,kind,_,fn) assert(p==base+0x3874e0 and kind==2); callback=fn; return true end,
    call_arg=function(_,i) assert(i==0); return owner end, log=function() end,
    guest_read_u32=function(p) return assert(words[p]) end,
    guest_read_bytes=function(p,n) assert(#bytes[p]==n); return bytes[p] end,
    guest_write_bytes=function(p,b) assert(p==owner+140 and b=='\1'); bytes[p]=b; return true end,
    guest_write_u32=function(p,v)
        assert(p>=grid and p<grid+192 and words[p]==0 and not drop and v%65536==16235)
        words[p],drop=v,v//65536;return true
    end,
    guest_call=function(pc,a,b,c)
        if pc==base+0x3a5ed0 then assert(a==quest and b==2 and c==1);return success end
        if pc==base+0x275a30 then assert(a==1);return hunter end
        if pc==base+0x194228 then assert(a==items and b==16235);return row end
        assert(pc==base+0x3f8344 and a==2);spins=spins+1;return rng
    end
}
local mod_ex={}
if arg[1] and not arg[1]:match('%.lua$') then
    package.path=arg[1]..'/?.lua;'..package.path
    require('tickets')
    for _,id in ipairs(require('unlocks').quests[2]) do mod_ex[id]=true end
else dofile(arg[1] or 'runtime_mods/gu-song-tickets/main.lua') end
local function test(id,category,kind,level,rank,target,slots)
    words[desc+8],bytes[desc+12],bytes[desc+27]=id,string.char(category,kind,level,rank),string.char(target)
    for j=0,47 do words[grid+4*j]=j<(slots or 16) and 0x20001 or 0 end
    drop,spins=nil,0;callback();callback()
    assert(spins==(drop and ((kind==11 and level==116 or mod_ex[id]) and 2 or 1) or 0))
    return drop
end
for w=0,19 do
    bytes[hunter+1236]=string.char(w)
    for _,r in ipairs{0,1,2,3,4,5,6,7,8,9,10,65,65535} do
        rng=r
        local ok=w~=5 and w~=15 and w<19
        assert(test(11461,0,10,14,5,1,0)==(ok and 5+r%6 or nil))
        assert(test(40116,0,11,116,5,1,47)==(ok and 15+r%11+r%6 or nil))
    end
end
assert(bytes[owner+140]=='\1')
bytes[hunter+1236]='\7';rng=0
if next(mod_ex) then
    for id in pairs(mod_ex) do
        assert(test(id,0,10,14,5,1)==15)
        rng=65;assert(test(id,0,10,14,5,1)==30);rng=0
    end
    assert(test(12010150,0,10,14,5,1)==5 and test(11000076,0,10,14,5,1)==5)
    print('PASS: custom G and EX ID classification, 15..30 tickets, no double award')
end
assert(not test(11461,0,10,14,5,1,48))
success=0;assert(not test(11461,0,10,14,5,1));success=1
words[row+8]=0;assert(not test(11461,0,10,14,5,1));words[row+8]=16235
local n,g,ex=0,0,0
for line in io.lines() do
    local id,category,kind,level,rank,target=line:match('^(%d+) (%d+) (%d+) (%d+) (%d+) (%d+)$')
    id,category,kind,level,rank,target=tonumber(id),tonumber(category),tonumber(kind),tonumber(level),tonumber(rank),tonumber(target)
    local count=test(id,category,kind,level,rank,target)
    if count then
        assert(id>=10000 and rank==5)
        if count==5 then g=g+1 else assert(count==15 and kind==11 and level==116); ex=ex+1 end
    end
    n=n+1
end
assert(n==1849 and g==405 and ex==18)
print('PASS: Lua hook, 17 weapons, duplicates, capacity, failures, missing ID, 1849 GU rows: 405 G / 18 EX')
