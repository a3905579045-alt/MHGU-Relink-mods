-- GU 1.4.0: append to the finished reward grid, never directly to a saved inventory.
local base, ticket = rm.game_base(), 16235
local build = base + 0x3874e0
-- Only gu-levels requires this file as 'tickets'. The standalone module has no quest list.
local mod_ex = {}
if ... == 'tickets' then
    for _, id in ipairs(require('unlocks').quests[2]) do mod_ex[id] = true end
end
local function word(p) return assert(rm.guest_read_u32(p)) end
local function byte(p) return assert(rm.guest_read_bytes(p, 1)):byte() end

assert(word(build) == 0xe92d4ff0 and word(build + 4) == 0xe24dd014
    and word(base + 0x388648) == 0xe3a00000, 'GU 1.4.0 required; disable old proof rewards')

local function award(call)
    local owner = assert(rm.call_arg(call, 0))
    if owner == 0 or word(owner + 56) ~= 0 or word(owner + 96) ~= 48 then return end
    local grid, quest = word(owner + 92), word(base + 0x188ad90)
    if grid == 0 or quest == 0 or rm.guest_call(base + 0x3a5ed0, quest, 2, 1) ~= 1 then return end
    local desc = word(quest + 164)
    if desc == 0 then return end
    local id, target = word(desc + 8), byte(desc + 27)
    local category, kind, level, rank = assert(rm.guest_read_bytes(desc + 12, 4)):byte(1, 4)
    -- Village advanced quests also use rank 5. Preserve the original proof exclusions.
    if id < 10000 or rank ~= 5 or level == 0 or category == 3 or target == 5 or target == 6 or target == 11 then
        rm.log('info', 'excluded quest=' .. id)
        return
    end
    local players, scene = word(base + 0x1885b58), word(base + 0x188ca48)
    if players == 0 or scene == 0 then return end
    local hunter = assert(rm.guest_call(base + 0x275a30, players))
    if hunter == 0 then return end
    local weapon = byte(hunter + 1236)
    if weapon == 5 or weapon == 15 or weapon > 18 then return end

    local items = word(base + 0x18583a8)
    if items == 0 or word(items + 28) == 0 then return end
    local row = assert(rm.guest_call(base + 0x194228, items, ticket))
    if row == 0 or word(row + 8) ~= ticket or word(row + 12) % 0x1000000 ~= 0x630600
        or word(row + 16) % 65536 ~= ticket or byte(row + 24) ~= 36 then
        rm.log('warn', 'missing or conflicting item 16235; check item service and jewel pack')
        return
    end

    local pick, empty = 16, nil
    for i = 0, 47 do
        local slot = word(grid + 4 * i)
        if slot % 65536 == ticket then return end
        if slot == 0 then
            if i < 24 or not empty then empty = i end
        elseif i >= pick and i < 24 then
            pick = i + 1
        end
    end
    if not empty then return end
    if pick < 24 then empty = pick end
    local function roll(n) return n + assert(rm.guest_call(base + 0x3f8344, scene)) % (n + 1) end
    local count = 0
    if (kind == 11 and level == 116) or mod_ex[id] then count = roll(10) end
    count = count + roll(5)
    assert(rm.guest_write_u32(grid + 4 * empty, ticket + count * 65536))
    if byte(owner + 140) == 0 then assert(rm.guest_write_bytes(owner + 140, '\1')) end
    rm.log('info', string.format('quest=%d slot=%d ticket=%d x%d', id, empty, ticket, count))
end

assert(rm.hook(build, rm.AFTER, 0, award))
rm.log('info', 'G/EX ticket rewards ready')
