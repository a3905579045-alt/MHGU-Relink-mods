"""Check the packaged data and execute its ARM patch (requires Unicorn)."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import struct
import zipfile
import zlib

import lz4.block
from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm_const

from build_mod import (ACTIVE_SKILL_LIMIT, DECO, LABEL_START, PATCH, RESIDENT, SKILL,
                       SITES, SOURCE_TABLES, archive_members, game_text, ips_records, mod_deco, table_rows)


def min_slots_to_activate(jewels):
    best = [0]
    for budget in range(1, 4):
        best.append(max((points + best[budget - slots] for slots, points in jewels if slots <= budget), default=0))
        if best[-1] >= 10:
            return budget


def check_all_sizes_fixture():
    rows = [(1, 1, 1, 0, 0), (2, 1, 3, 0, 0), (3, 1, 4, 0, 0)] + [(1, 0, 0, 0, 0)] * 248
    stock = struct.pack("<II", 0x41AA6666, len(rows)) + b"".join(struct.pack("<BBbBb", *row) for row in rows)
    edited = table_rows(mod_deco(stock, {1}, set()), 0x41AA6666, 251, "<BBbBb")
    jewels = [(slots, points) for slots, tree, points, _, _ in edited if tree == 1]
    assert jewels == [(1, 3), (2, 6), (3, 10)] and min_slots_to_activate(jewels) == 3


def check_tables(game, mod, merged):
    old = table_rows((game / SKILL).read_bytes(), 0x42080000, 206, "<IB7H")
    skills = list(table_rows(mod.read(SKILL), 0x42080000, 206, "<IB7H"))
    single_tier = set()
    two_tier = set()
    unused_effects = {0, 328, 0xFFFF}
    for original, changed in zip(old, skills, strict=True):
        tree, named, _, _, _, one, two, three, four = original
        top = next((v for v in (four, three, two, one) if v not in unused_effects), 0)
        assert changed == (tree, named, 0, 0, 0, one, two, top, top)
        if len(set(original[-4:]) - unused_effects) == 1:
            single_tier.add(tree)
        if one not in unused_effects and two not in unused_effects and one != two and two == three == four:
            two_tier.add(tree)
    assert len(single_tier) == 154 and {1, 204, 205} <= single_tier and 18 not in single_tier
    assert skills[1][-4:] == (1, 1, 1, 1) and skills[18][-4:] == (31, 30, 29, 29)

    old = list(table_rows((game / DECO).read_bytes(), 0x41AA6666, 251, "<BBbBb"))
    two_tier_slots = defaultdict(set)
    for slots, skill, *_ in old:
        if skill in two_tier:
            two_tier_slots[skill].add(slots)
    split_tier = {skill for skill, sizes in two_tier_slots.items() if sizes == {1, 3}}
    assert split_tier == {5, 35, 56, 123, 133, 136, 137}

    new = list(table_rows(mod.read(DECO), 0x41AA6666, 251, "<BBbBb"))
    active = 0
    single_jewels = defaultdict(list)
    assert not any(slots == 1 and skill and points == 4 for slots, skill, points, _, _ in new)
    for original, changed in zip(old, new, strict=True):
        slots, skill, *_ = original
        if skill in single_tier:
            points = changed[2]
            assert changed == (slots, skill, points, 0, 0)
            single_jewels[skill].append((slots, points))
        elif skill in split_tier:
            assert changed == (slots, skill, 10 if slots == 1 else 15, 0, 0)
        else:
            assert changed == ((slots, skill, (10, 15, 20)[slots - 1], 0, 0) if skill else original)
        active += bool(skill)
    counts = Counter()
    for jewels in single_jewels.values():
        layout = tuple(sorted({slots for slots, _ in jewels}))
        counts[layout] += 1
        expected, min_slots = {
            (1,): ({(1, 10)}, 1),
            (1, 2): ({(1, 5), (2, 10)}, 2),
            (1, 3): ({(1, 5), (3, 10)}, 2),
        }[layout]
        assert set(jewels) == expected and min_slots_to_activate(jewels) == min_slots
    assert active == 242 and counts == {(1,): 39, (1, 2): 25, (1, 3): 29}
    check_all_sizes_fixture()

    partial = archive_members(mod.read(RESIDENT))
    assert set(partial) == {(name, kind) for _, name, kind in SOURCE_TABLES.values()}
    for path, (_, name, kind) in SOURCE_TABLES.items():
        flags, compressed = partial[name, kind]
        table = mod.read(path)
        assert flags == 0x40000000 | len(table) and zlib.decompress(compressed) == table
    if merged:
        assert archive_members(merged.read_bytes()) == archive_members((game / RESIDENT).read_bytes()) | partial
    return skills, single_tier, new


def equipped_jewels(arm, run, equipped, base, manager, decorations, frontier):
    requested, part = base + 0x4000, base + 0x4020
    for item, (slots, t, points, *_) in enumerate(decorations, 2638):
        if frontier and item >= 3331 + len(frontier):
            assert not slots and not run(0x194230, manager, item), item
            continue
        if not t:
            continue
        # GU's equipment loader must reject insufficient space, not just draw the new label.
        arm.mem_write(requested, struct.pack("<3H", item, 0, 0))
        for free in range(4):
            arm.mem_write(part + 10, bytes(6))
            run(0x3C2D34, 0, part, requested, free)
            assert struct.unpack("<3H", arm.mem_read(part + 10, 6)) == (item if free >= slots else 0, 0, 0), (item, free)
        weapon = 4 if t in (188, 221, 222, 223) or 45 <= t <= 69 else 0
        if 57 <= t <= 64:
            weapon = 10
        if frontier and item in frontier:
            pts = frontier[item]
            if any(x in (188, 221, 222, 223) or 45 <= x <= 69 for x in pts):
                weapon = 4
            if any(57 <= x <= 64 for x in pts):
                weapon = 10
        yield item, t, points, weapon, equipped([item], weapon)


def check_pages(arm, skills, decorations, effect_rows, frontier=None, check_extra=None, check_levels=None):
    compound = len(skills) >= 224
    z30 = len(skills) > 224 or check_levels is not None
    limit = 30 if z30 else 20
    base = 0x40000000
    holder, output, hunter = base + 0x100, base + 0x800, base + 0x1000
    manager, deco, tree = base + 0x3000, base + 0x10000, base + 0x5000
    menu, cursor, effects = base + 0x7000, base + 0x7300, base + 0x7800
    end = base + 0xF000
    r0, pc = arm_const.UC_ARM_REG_R0, arm_const.UC_ARM_REG_PC

    def run(address, *args):
        for i, value in enumerate(args):
            arm.reg_write(r0 + i, value)
        arm.reg_write(arm_const.UC_ARM_REG_LR, end)
        arm.reg_write(arm_const.UC_ARM_REG_SP, end)
        arm.emu_start(address, end, count=300000)
        assert arm.reg_read(pc) == end, (hex(address), hex(arm.reg_read(pc)))
        return arm.reg_read(r0)

    def word(addr, value):
        arm.mem_write(addr, struct.pack("<I", value))

    # Use the original cursor, skill and attack code; stand in for SDK clear, sound and drawing.
    draws, colors = {}, {}

    def external(uc, address, size, data):
        obj, pane, row, value = (uc.reg_read(r0 + i) for i in range(4))
        if address == 0x13EFD7C:
            uc.mem_write(obj, bytes(pane))
        elif address in (0xB84114, 0x560E90):
            uc.reg_write(r0, pane)
        elif address in (0x56E808, 0x56EA08, 0x56FDE0):
            draws[pane, row] = value
        elif address == 0x56E6FC:
            colors[pane, row] = value
        elif address == 0x545C20:
            draws["xy"] = struct.unpack("<2f", struct.pack("<Q", uc.reg_read(arm_const.UC_ARM_REG_D0)))
        uc.reg_write(pc, uc.reg_read(arm_const.UC_ARM_REG_LR))

    for address in (0x13EFD7C, 0x55BC4C, 0x56EA08, 0x56E808, 0x56E530, 0x56E6FC, 0xB84114,
                    0x560E90, 0x56FDE0, 0x54533C, 0x545C20, 0x4EEB78):
        arm.hook_add(UC_HOOK_CODE, external, begin=address, end=address)
    arm.reg_write(arm_const.UC_ARM_REG_C1_C0_2, 0xF00000)
    arm.reg_write(arm_const.UC_ARM_REG_FPEXC, 1 << 30)
    arm.mem_map(base, 0x70000 if z30 else 0x20000)
    word(holder + 392, output)
    if z30:
        word(holder + 396, base + 0x4500)  # GU initializes the 75-entry ammunition cache.
        word(0x188CA48, base + 0x4900)
    word(hunter + 5060, holder - 4)
    word(0x1896C20, manager)
    word(0x18583A8, manager)
    word(0x1853EC0, 1)
    for field, offset, addr, count in ((316, 0x200, tree, len(skills)), (44, 0x300, deco, len(decorations)),
                                       (320, 0x400, effects, len(effect_rows))):
        word(manager + field, manager + offset)
        word(manager + offset + 100, count)
        word(manager + offset + 108, addr)
    arm.mem_write(effects, b"".join(struct.pack("<II14B2x", 0, *row) for row in effect_rows))
    arm.mem_write(tree, b"".join(struct.pack("<IIBx7H", 0, *row) for row in skills))
    arm.mem_write(deco, b"".join(struct.pack("<IBBBbb3x", 0, s, t, u, p, q) for s, t, p, u, q in decorations))
    word(menu + 84, cursor)
    word(menu + 184, holder - 4)
    arm.mem_write(menu + 88, struct.pack("<4f", 100, 200, 20, 10))
    run(0x54ED74, cursor)
    run(0x54EDEC, cursor, 10, 1, 0)

    def display(selected, interactive=1):
        draws.clear()
        colors.clear()
        run(0x6307C4, menu, holder - 4, interactive, 0)
        assert draws[22, 13] == count, (n, draws[22, 13])
        if not count:
            assert "xy" not in draws
            return
        start = selected // 10 * 10
        assert [draws.get((22, j), 0) for j in range(2, 12)] == [2 * e for e in active[start:start + 10]], (n, start)
        for j in range(start, min(start + 10, count)):
            assert colors[22, 2 + j - start] == (11 if j in disabled else 0), (n, j)
        if interactive:
            assert arm.mem_read(cursor + 13, 2) == bytes([selected, count]), (n, selected)
            assert draws[20, 1] == 2 * active[selected]
            assert draws["xy"] == (100 + 20 * (selected % 10 // 5), 200 + 10 * (selected % 5))
        else:
            assert "xy" not in draws

    # Seven three-slot parts; -1 on the charm sorts Attack Up S last, still above its threshold.
    jewels = {t: i + 2638 for i, (s, t, p, _, _) in enumerate(decorations[:251]) if s == 1 and p == 10}
    for i in range(7):
        part = holder + 20 + 44 * i
        word(part + 4, 6 if i == 6 else 7)
        word(part + 40, base + 0x2800 + i * 44)
    word(holder + 332, 100)

    def equipped(items, weapon=0, charm=0):
        word(holder - 4 + 0x4D4, weapon)
        word(holder + 20 + 6 * 44 + 16, charm)
        if len(items) == 2 and sum(decorations[i - 2638][0] for i in items) > 3:
            items = [items[0], 0, 0, items[1]]  # Use a second piece of equipment.
        for i, item in enumerate(items + [0] * (21 - len(items))):
            arm.mem_write(holder + 30 + 44 * (i // 3) + 2 * (i % 3), struct.pack("<H", item))
        run(0xDEA60, output)
        run(0xDF824, holder)
        run(0x4D0720, manager, weapon, holder - 4)
        ids = tuple(e for e in struct.unpack(f"<{limit}H", arm.mem_read(output + 928, 2 * limit)) if e)
        assert all(run(0x2864C4, hunter, e) == 1 for e in ids), (items,ids,[e for e in ids if not run(0x2864C4,hunter,e)])
        return ids

    if check_levels:
        return check_levels(arm, run, equipped, base, holder, hunter, output, manager, draws, cursor, menu)

    trees = [4, 5, 6, 17, 21, 9, 10, 13, 14, 16, 18, 19, 20, 22, 23, 24, 25, 34, 43, 89, 92]
    for n in (0, *range(10, 22), 9, 1, 0):
        count = min(n, limit)
        word(holder + 20 + 6 * 44 + 16, 0xFF0012 if n >= 11 else 0)
        for i, t in enumerate(trees):
            arm.mem_write(holder + 30 + 44 * (i // 3) + 2 * (i % 3), struct.pack("<H", jewels[t] if i < n else 0))
        run(0xDEA60, output)
        run(0xDF824, holder)
        ids = sorted((skills[t][-4] for t in trees[:n]), key=lambda e: (e == 31, e))
        active = struct.unpack(f"<{limit}H", arm.mem_read(output + 928, 2 * limit))
        assert active == tuple(ids[:limit] + [0] * max(0, limit - n)), (n, active)
        assert int.from_bytes(arm.mem_read(output + 988, 44), "little") == sum(1 << e for e in ids[:limit])
        for i, effect in enumerate(ids):
            assert run(0xE0E54, holder, i) == (effect if i < limit else 0)
            assert run(0x2864C4, hunter, effect) == (i < limit)
        run(0x4D0720, manager, 0, holder - 4)
        if not z30:
            assert arm.mem_read(output + 968, count) == bytes([1]) * count, n
        run(0xE23C8, holder, 0, 0, 0)
        attack, = struct.unpack("<H", arm.mem_read(holder + 826, 2))
        assert attack == (110 if 11 <= n <= limit else 100), (n, attack)
        if n >= 11:
            effect, t, *_, total = struct.unpack("<HH8b", arm.mem_read(output + 4 + 12 * (n - 1), 12))
            assert (effect, t, total) == (31 if compound or n <= 20 else 0, 18, 9)

        draws.clear()
        run(0x5801A8, menu)
        assert draws[7, 23] == count
        # Simulate two grey entries on the second page only, distinct from the same rows on page one.
        disabled = (10, 18) if n == 21 and not z30 else ()
        for i in disabled:
            arm.mem_write(output + 968 + i, bytes(1))
        arm.mem_write(cursor + 13, bytes([limit - 1]))
        display(max(0, count - 1))
        if n:
            display(0, interactive=0)
            for selected in range(count):
                run(0x54EE98, cursor, 0x40)
                display(selected)
            if n > 10:
                for selected in range(count - 2, 8, -1):
                    run(0x54EE98, cursor, 0x10)
                    display(selected)
        if disabled:
            for i in (0, 9, 10, 18, 19, 20):
                arm.reg_write(arm_const.UC_ARM_REG_FP, output)
                word(end + 96, i)
                arm.emu_start(0x631F28, 0x631F4C, count=12)
                assert arm.reg_read(pc) == 0x631F4C and arm.reg_read(r0 + 1) == (11 if i in (10, 18, 20) else 0)

    if compound:
        # Test the equipped jewels through the compound weapon and overlap filters.
        for items, expected in (([2638], ()), ([2638, 2638], (1,)), ([2639], (1,)),
                                ([2644], (8,)), ([2645], (7,)), ([2650], ()), ([2651], (14,)),
                                ([2667], (31,)), ([2668], (30,)), ([2669], (29,)),
                                ([2977], ()), ([2977] * 2, (269,)), ([3006], ()), ([3010], (269,)),
                                ([2797], (171,)), ([2798], (334,)), ([3303, 3308], (344,)),
                                ([3249, 3250], ()), ([3251, 2797], (329,)), ([3294, 3300], (340,))):
            if z30 and 2977 <= items[0] <= 3170:
                expected = (269,)
            assert equipped(items) == expected, items
        # An initialized empty element list and empty weapon table for the retail gear checks.
        word(0x1853F3C, 1)
        word(0x1856B18, manager)
        word(manager + 0x50, base + 0x3800)
        for item, t, points, weapon, ids in equipped_jewels(arm, run, equipped, base, manager, decorations, frontier):
            if frontier and item in frontier:
                pts = frontier[item]
                # Inspect the per-part cache, then the summed points after tier lookup.
                gear = dict(struct.iter_unpack("<Hbx", arm.mem_read(base + 0x2800, len(pts)*4)))
                rows = list(struct.iter_unpack("<HH8b", arm.mem_read(output + 4, len(pts) * 12)))
                actual = {tree_id: total for _, tree_id, *_, total in rows}
                assert actual == gear == pts, (item, actual, gear, pts)
                expected = set()
                for tree_id, score in pts.items():
                    low, mid, high, _ = skills[tree_id][-4:]
                    if low != high or score >= 10:
                        expected.add(low if score <= 10 else mid if score <= 15 else high)
                assert {r[0] for r in rows if r[0]} == expected, (item, rows, expected)
                assert set(ids) <= expected, (item, ids, expected)
                if not z30 and item in (4096, 4200, 4305, 4832, 4833):
                    assert set(ids) == expected, (item, ids, expected)
                continue
            low, mid, high, _ = skills[t][-4:]
            expected = low if points <= 10 else mid if points <= 15 else high
            if low == high and points < 10:
                expected = 0
            # Raw tier precedes weapon/Palico restrictions. Secret Arts adds two even to itself.
            effect, tree_id, *gear, total = struct.unpack("<HH8b", arm.mem_read(output + 4, 12))
            assert (effect, tree_id, gear[0], total) == (expected, t, points, points + (2 if expected == 326 else 0)), item
            if t == 205:  # Talisman Boost doubles the charm without registering a battle effect.
                assert not ids and equipped([item], charm=18 | (8 << 16)) == ((29,) if points >= 10 else (31,))
            elif item >= 2977:
                assert ids == ((expected,) if expected else ()), item
                if not expected:
                    assert equipped([item], weapon, t | ((10 - points) << 16)) == (low,), item
        if frontier:
            assert set(frontier) == set(range(3331, 3331 + len(frontier)))
            # Mix a 2+1 pair and three singles; no shadow row may displace the next socket.
            for gear in ([4096, 4565], [4565, 4750, 4847]):
                ids = equipped(gear)
                assert set(ids) == {skills[t][-4] for item in gear for t in frontier[item]}, (gear, ids)
            if z30:
                # 14 pairs and a single. Add Attack (+9) via the charm so it sorts last.
                gear = [4565,4572,4574,4593,4602,4606,4608,4663,4619,4622,4623,4646,4763,4784,2666]
                assert all(decorations[i-2638][0] == 1 for i in gear)
                word(output + 0x408, 0x12345678)
                for n in (30, 31):
                    active = equipped(gear, 0, (9 << 16) | 18 | (0x0a000900 if n == 31 else 0))
                    count = 30
                    assert len(set(active)) == count and (31 in active) == (n == 30), (n, active)
                    assert run(0xE0E54,holder,29)==active[29] and not run(0xE0E54,holder,30)
                    assert run(0x2864C4,hunter,31)==(n==30)
                    run(0xE23C8, holder, 0, 0, 0)
                    assert struct.unpack('<H',arm.mem_read(holder+826,2))[0]==(110 if n==30 else 100)
                    run(0x5801A8,menu)
                    assert draws[7,23] == 30
                    arm.mem_write(cursor+13,bytes([29]))
                    display(29)
                    for direction, sequence in ((0x40, range(30)), (0x10, range(29,-1,-1))):
                        arm.mem_write(cursor+13,bytes([29 if direction==0x40 else 0]))
                        for selected in sequence:
                            run(0x54EE98,cursor,direction)
                            display(selected)
                    for i in (0,9,10,19,20,29,30):
                        arm.reg_write(arm_const.UC_ARM_REG_FP,output)
                        word(end+96,i)
                        arm.emu_start(0x631f28,0x631f4c,count=14)
                        assert arm.reg_read(pc)==0x631f4c and arm.reg_read(r0+1)==(11 if i==30 else 0)
                    assert arm.mem_read(output+0x408,4)==bytes.fromhex('78563412')
                # Stale preview with a shorter effect table: don't read a missing label.
                word(manager + 0x400 + 100, 1)
                run(0x5801A8, menu)
                run(0x6307C4, menu, holder - 4, 1, 0)
                assert draws[20,1] == 0 and draws[22,2] == 0
                word(manager + 0x400 + 100, len(effect_rows))
                # Move a non-bitmap skill through the same boundary.
                for n in (30,31):
                    active = equipped(gear, 0, (10 << 16) | 243 | (0x0a000900 if n == 31 else 0))
                    assert len(active)==30 and run(0x2864C4,hunter,379)==(n==30)
                assert not equipped([])
                print(f'ARM: {len(frontier)} Z jewels, slot tests, 30/31, all cursors, Attack 110/100 & ID 379 passed')
                if check_extra:
                    check_extra(arm,run,equipped,base,holder,hunter,output,manager)
                return
            # Twenty-one independent trees on five pieces. Both display pages and battle bits matter.
            full = [3350, 3649, 3719, 4077, 4080]
            assert len({t for i in full for t in frontier[i]}) == 21
            active = equipped([x for i in full for x in (i, 0, 0)])
            assert len(active) == 20, active
            count, disabled = 20, ()
            for selected in (0, 10, 19):
                arm.mem_write(cursor + 13, bytes([selected]))
                display(selected)
            print(f"ARM: {len(frontier)} extra jewels, costs, pairs, tiers and 20/21 cap passed")
        assert equipped([3330], 4) == (354,) and equipped([3330]) == ()
        assert equipped([3324, 3330], 4) == (354,)
        assert equipped([3197], 4) == (355,) and equipped([3294]) == (338,)
        assert equipped([3254]) == (332,) and equipped([3309]) == (344,)
        assert [equipped([i], 4) for i in (3325, 3326, 3327)] == [(351,), (352,), (353,)]
        assert equipped([2760], 4) == (139,) and equipped([2760]) == ()
        assert equipped([2761], 4) == (350,) and equipped([2761]) == ()
        for item, weapon in ((2667, 0), (2760, 4), (2797, 0), (2804, 0), (3195, 4),
                             (3252, 0), (3292, 0), (3303, 0), (3325, 4), (3330, 4)):
            _, t, points, *_ = decorations[item - 2638]
            for total in (-10, 0, 1, 9, 10, 11, 15, 16, 25, 26):
                minimum = 10 if t == 223 else 1
                tier = -4 if total <= 10 else -3 if total <= 15 else -2
                expected = (skills[t][tier],) if total >= minimum else ()
                assert equipped([item], weapon, t | (((total - points) & 255) << 16)) == expected, (t, total)
        assert equipped([3242, 3308]) == (326, 344)  # Secret Arts adds two points before the final lookup.
        assert equipped([3245, 3325], 4, 222 | (3 << 16)) == (353,)
        count = 20
        # Check the last active slot and first excluded slot on both sides of the 44-byte bitmap.
        for weapon, group, item, effect in ((0, trees[:20], 3308, 343), (4, trees[:17] + trees[19:] + [69], 3330, 354)):
            # Leave three slots for the last jewel; supply one or two more skills via the charm.
            gear = [jewels[t] for t in group[:18]] + [item]
            charm = group[18] | (10 << 16)
            active = equipped(gear, weapon, charm)
            assert len(active) == 20 and active[-1] == effect
            arm.mem_write(cursor + 13, bytes([19]))
            display(19)
            assert len(equipped(gear, weapon, charm | (group[19] << 8) | (10 << 24))) == 20
            assert run(0x2864C4, hunter, effect) == 0
        print("ARM: 548 craftable + 14 legacy jewels with 0-3 slots free, tiers, overlap, pages/preview/flags, Attack #11-20, Bloodsuck and Snipe #20 vs #21 passed")
        return

    # A full sorted buffer must not overwrite the adjacent weapon flags or register a 21st effect.
    candidates = base + 0xA000
    arm.mem_write(candidates, b"".join(struct.pack("<HH7xb", i, i, 10) for i in range(1, 78)))
    run(0xDEA60, output)
    arm.reg_write(arm_const.UC_ARM_REG_SB, holder)
    arm.reg_write(arm_const.UC_ARM_REG_FP, candidates)
    arm.reg_write(arm_const.UC_ARM_REG_R4, 0)
    arm.ctl_flush_tb()  # The following fragments stop inside previously translated blocks.
    arm.emu_start(0xE09C4, 0xE0B1C, count=4000)
    assert arm.reg_read(pc) == 0xE0B1C and ACTIVE_SKILL_LIMIT == 20
    assert struct.unpack("<20H", arm.mem_read(output + 928, 40)) == tuple(range(1, 21))
    assert arm.mem_read(output + 968, 20) == bytes([255]) * 20
    assert int.from_bytes(arm.mem_read(output + 988, 44), "little") == (1 << 21) - 2
    print("ARM: 77 candidates, cursor paging, equipment changes, flags and preview passed; Attack 100 -> 110 at #11 through #20, 100 at #21")


def game_image(game, ips):
    nso = (game / "exefs/main").read_bytes()
    image = bytearray(game_text(nso))
    for offset, data in ips_records(ips, len(image)):
        image[offset:offset + len(data)] = data
    for i in (1, 2):
        start, dest, length = struct.unpack_from("<III", nso, 16 + i * 16)
        packed, = struct.unpack_from("<I", nso, 0x60 + i * 4)
        assert dest >= len(image)
        image.extend(bytes(dest - len(image)))
        image.extend(lz4.block.decompress(nso[start:start + packed], uncompressed_size=length))
    return bytes(image)


def check_arm(game, ips, skills, single_tier, decorations):
    arm = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    arm.ctl_set_cpu_model(arm_const.UC_CPU_ARM_MAX)
    arm.mem_map(0, 0x2147000)
    arm.mem_write(0, game_image(game, ips))
    rows = table_rows((game / "romfs/nativeNX/table/skillData.skd").read_bytes(), 0x42080000, 328, "<I14B")
    check_pages(arm, skills, decorations, list(rows))
    check_thresholds(arm, skills, single_tier)


def check_thresholds(arm, skills, single_tier):
    arm.ctl_flush_tb()  # Stop at instruction boundaries inside the blocks used by check_pages.
    tree, entry, stack, labels = 0x40000000, 0x40000020, 0x40000100, 0x40000180
    r0 = arm_const.UC_ARM_REG_R0

    cases = [((score, 0, 0, 0, 0, 0, 0), 0)
             for score in (-20, -15, -10, -1, 0, 1, 3, 4, 5, 6, 8, 9, 10, 11, 14, 15, 16, 20, 25, 26, 127)]
    cases += [((10, -10, 0, 0, 0, 0, 0), 0), ((4, 3, -2, 2, -1, 2, 5), 2),
              ((30, 30, 18, 30, 20, 0, 0), 0), ((0, 0, 170, 0, 0, 0, 0), 0),
              ((0, -6, 130, -5, -5, -8, -10), 2), ((30, 0, -25, 0, 0, 0, -5), 0),
              ((10, -1, 0, 0, 0, 0, 0), 0), ((10, -1, 0, 0, 0, 0, 0), 1)]
    for row in skills:
        ident = row[0]
        one, two, top, _ = row[-4:]
        minimum = 10 if ident in single_tier else 1
        arm.mem_write(tree, struct.pack("<IIBx7H", 0, *row))
        for site, register in SITES:
            for gear, bonus in cases:
                total = sum(gear) + bonus
                arm.mem_write(entry + 4, struct.pack("<HH8B", 0, ident, *(v & 255 for v in (*gear, total))))
                arm.reg_write(r0, tree)
                arm.reg_write(r0 + register, entry)
                end = site + 0x74
                arm.emu_start(site - 4, end, count=48)
                context = (hex(site), ident, total)
                assert arm.reg_read(arm_const.UC_ARM_REG_PC) == end, context
                skill, _, *columns, score = struct.unpack("<HH8b", arm.mem_read(entry + 4, 12))
                expected = 0 if total < minimum else one if total <= 10 else two if total <= 15 else top
                expected_columns = (*gear[:2], min(127, gear[2]), *gear[3:])
                assert arm.reg_read(r0) == skill == expected, context
                assert (score, tuple(columns)) == (min(127, total), expected_columns), context

        # Skip the UI allocator calls; run the game's own threshold deduplication on the generated rows.
        arm.reg_write(arm_const.UC_ARM_REG_SP, stack)
        arm.reg_write(arm_const.UC_ARM_REG_R5, tree)
        arm.reg_write(arm_const.UC_ARM_REG_R6, ident)
        arm.emu_start(LABEL_START, 0x632378, count=28)
        arm.reg_write(r0, labels)
        arm.emu_start(0x632398, 0x6324A8, count=220)
        expected_labels = {effect: points for points, effect in ((16, top), (11, two), (minimum, one)) if effect}
        count = arm.reg_read(arm_const.UC_ARM_REG_R10)
        assert arm.reg_read(arm_const.UC_ARM_REG_PC) == 0x6324A8 and count == len(expected_labels), ident
        observed = tuple(struct.iter_unpack("<bxH", arm.mem_read(labels, count * 4))) if count else ()
        assert observed == tuple((points, effect) for effect, points in expected_labels.items()), ident
    print(f"ARM: {len(skills) * len(SITES) * len(cases)} activation cases and all {len(skills)} detail lists passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("package", type=Path)
    parser.add_argument("--merged-arc", type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.package) as mod:
        assert len(mod.namelist()) == 5 and set(mod.namelist()) == {PATCH, DECO, SKILL, RESIDENT, "README.txt"}
        assert mod.testzip() is None
        skills, single_tier, decorations = check_tables(args.game, mod, args.merged_arc)
        print("ZIP: all 251 jewel rows, 93 single-tier and 7 split two-tier layouts, the three-size fixture, and both ARC overrides passed")
        if args.merged_arc:
            print("Relink merged ARC: only the two intended entries differ from the original")
        check_arm(args.game, mod.read(PATCH), skills, single_tier, decorations)
