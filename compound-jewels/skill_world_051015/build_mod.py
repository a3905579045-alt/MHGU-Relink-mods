"""Build the MHGU 1.4.0 / Relink skill and decoration mod from a local dump."""

import argparse
import hashlib
from pathlib import Path
import struct
import zipfile
import zlib

import lz4.block


BUILD_ID = "FB08F1D20FD1204FE7070672777F869B"
NSO_SHA256 = "b3935415499549adaf4c0e89822831daa175cfd456a7990791c79be3997645ef"
DECO = "romfs/nativeNX/table/decoData.deco"
SKILL = "romfs/nativeNX/table/skillTypeData.skt"
RESIDENT = "romfs/nativeNX/loc/arc/resident.arc"
PATCH = f"exefs/{BUILD_ID}.ips"
SITES = ((0x0DFBF4, 10), (0x0DFE88, 8), (0x0E0038, 8), (0x0E0108, 4), (0x0E02B8, 8))
LABEL_START = 0x632308
ACTIVE_SKILL_LIMIT = 20
DECO_POINTS = (10, 15, 20)
SINGLE_DECO_POINTS = {
    (1,): {1: 10},
    (2,): {2: 10},
    (1, 2): {1: 5, 2: 10},
    (1, 3): {1: 5, 3: 10},  # Two 1-slot jewels fill the gap without changing slot costs.
    (1, 2, 3): {1: 3, 2: 6, 3: 10},
}
NO_SKILL = {0, 328, 0xFFFF}
ARC_ENTRY = struct.Struct("<64sIIII")
SOURCE_TABLES = {
    DECO: (91, b"table\\decoData", 0x0A7DB17E),
    SKILL: (96, b"table\\skillTypeData", 0x4C3942E3),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def game_text(nso):
    require(hashlib.sha256(nso).hexdigest() == NSO_SHA256, "Expected the verified MHGU 1.4.0 main NSO")
    offset, memory_offset, size = struct.unpack_from("<3I", nso, 0x10)
    packed, = struct.unpack_from("<I", nso, 0x60)
    require(nso[:4] == b"NSO0" and memory_offset == 0 and nso[0x40:0x50].hex().upper() == BUILD_ID,
            "Unexpected main NSO layout")
    text = lz4.block.decompress(nso[offset:offset + packed], uncompressed_size=size)
    require(len(text) == size and hashlib.sha256(text).digest() == nso[0xA0:0xC0], "Invalid main text")
    return text


def clamped_total(register):
    # Torso Up can put the chest byte outside signed range. Stock armor with these
    # jewels bounds it to [-25, 170], so decode it with a -32 bias before summing.
    # The modular difference from +15 retains bonuses not in the gear columns.
    base = register << 16
    return (
        0xE5903008 | base,  # ldr r3, [entry, #8]
        0xE2831602,        # add r1, r3, #0x200000
        0xE6EF1871,        # uxtb r1, r1, ror #16
        0xE2411020,        # sub r1, r1, #32
        0xE6A12073,        # sxtab r2, r1, r3
        0xE6A22473,        # sxtab r2, r2, r3, ror #8
        0xE6A22C73,        # sxtab r2, r2, r3, ror #24
        0xE6A71011,        # ssat r1, #8, r1
        0xE5C0100A | base,  # strb r1, [entry, #10]
        0xE590300C | base,  # ldr r3, [entry, #12]
        0xE6A22073,        # sxtab r2, r2, r3
        0xE6A22473,        # sxtab r2, r2, r3, ror #8
        0xE6A22873,        # sxtab r2, r2, r3, ror #16
        0xE0433C02,        # sub r3, r3, r2, lsl #24
        0xE6A21C73,        # sxtab r1, r2, r3, ror #24
        0xE6A71011,        # ssat r1, #8, r1
        0xE5C0100F | base,  # strb r1, [entry, #15]
    )


def patch_skill_pages(replace):
    # Use the sorted row index for both the effect label and the battle list.
    # The old r4 comparison (even if capped at ten) no longer gates registration.
    replace(0x0E0A18, (
        0xE1C370B4, 0x8A000004, 0xE5993188, 0xE1DB70B0, 0xE0833084, 0xE2844001, 0xE18370B1,
    ), (
        0xE3500000 | ACTIVE_SKILL_LIMIT, 0x23A07000,  # cmp r0, #20; movhs r7, #0
        0xE1C370B4, 0x2A000002,  # keep points but no unregistered effect
        0xE5993188, 0xE0833080, 0xE18370B1,  # output.active[r0] = r7
    ))

    # Preview: stop at 20 IDs, before the following weapon flags. r6 is zero here.
    replace(0x580404, (
        0xE6EF3076, 0xE2866001, 0xE0880083, 0xE19000B9, 0xE3500000, 0x1AFFFFF9, 0xE3A00000,
        0xE3A01007, 0xE3A02017, 0xE58D0000, 0xE58D0004,
    ), (
        0xE3A03000, 0xE0880083, 0xE19000B9, 0xE3500000, 0x12833001, 0x13530000 | ACTIVE_SKILL_LIMIT, 0x1AFFFFF9,
        0xE3A01007, 0xE3A02017, 0xE58D6000, 0xE58D6004,
    ))

    # Interactive status: start at index 0 or 10 (branch to 630b1c, return at 63084c).
    replace(0x63083C, (
        0xE3A00E3A, 0xE19710B0, 0xE58D4008, 0xE3510000,
    ), (
        0xE3A0A000, 0xE3580001, 0xE58D4008, 0xEA0000B3,
    ))

    # Keep sl absolute for IDs and flags. Bias only the ten layout IDs by -4 * sl.
    replace(0x630858, (
        0xE3A0A000, 0xE3A08000, 0xE1A04009, 0xE58D0010,
    ), (
        0xE3A08000, 0xE1A04009, 0xE58D0010, 0xE59F251C,  # load the layout delta from 630d88
    ))
    replace(0x630874, (0xE59F050C, 0xE08F0000), (0xE042210A, 0xE08F0002))

    # Stop at index 10 or 20. On a partial page, hide only the unused local rows.
    replace(0x630A38, (
        0xE35A0009, 0xAA000007, 0xE3590009, 0x8A000005, 0xE0870089, 0xE3A01E3A, 0xE1A0A009,
        0xE19010B1, 0xE3510000, 0x1AFFFF8D, 0xE59D800C, 0xE3590009, 0xDA000001, 0xEA00000D,
    ), (
        0xE359000A, 0x13590000 | ACTIVE_SKILL_LIMIT, 0x0A000006, 0xE0870089, 0xE3A01E3A, 0xE1A0A009, 0xE19010B1,
        0xE3510000, 0x1AFFFF8E, 0xE359000A, 0xE59D800C, 0x8249900A, 0x1A000001, 0xEA00000D,
    ))

    # Bound the status count too. Pass the full count to the label (r3) and cursor (sb).
    replace(0x630AA8, (
        0xE3A00000, 0xE3A01E3A, 0xE6EF3070, 0xE2800001, 0xE0872083, 0xE19220B1, 0xE3520000,
        0x1AFFFFF9,
    ), (
        0xE2871E3A, 0xE3A09000, 0xE0D100B2, 0xE3500000, 0x12899001, 0x13590000 | ACTIVE_SKILL_LIMIT, 0x1AFFFFFA,
        0xE1A03009,
    ))

    # 54edec(cursor, total, 1, 1) preserves selection and clamps it on a gear change.
    # Reuse the saved space for selecting a page. A preview or missing cursor always starts at 0.
    replace(0x630B04, (
        0x0A00000D, 0xE5901000, 0xE5911038, 0xE12FFF31, 0xE1A05000, 0xE59B0054, 0xE6EF1079,
        0xE3A02001, 0xE3A03000, 0xEBFC78AF, 0xE59B0054, 0xE5901000, 0xE591203C, 0xE1A01005,
        0xE12FFF32, 0xE3590001, 0xBA00007D, 0xE59B0054, 0xE3500000,
    ), (
        0x0A00008D, 0xE1A01009, 0xE3A02001, 0xE3A03001, 0xEBFC78B4, 0xEA00000D,
        0x059BA054, 0xE35A0000, 0x15DAA00D, 0xE2870E3A,  # read cursor only for an interactive list
        0xE35A000A, 0xE3A0A000,
        0x21D011B4, 0x23510001,  # check that skill 11 still exists
        0x23A0A00A, 0x22800014, 0xE1D010B0, 0xE3510000,  # sl = 10; advance by 20 bytes
        0xEAFFFF3E,
    ))

    # Keep r5 absolute for the description. Position the cursor in two local columns of five.
    replace(0x630B6C, (0xE30C0CCD,), (0xE355000A,))
    replace(0x630B80, (
        0xE34C0CCC, 0xE0810095, 0xE1A00121, 0xE0801100, 0xEE010A10, 0xE59B0024, 0xE0451001,
    ), (
        0x31A01005, 0x2245100A, 0xE3510005, 0x22411005,  # r1 = r5 % 10
        0xE2C60000, 0xEE010A10, 0xE59B0024,  # sbc r0, r6, #0 (r6 = 1, carry = column)
    ))

    # Point breakdown: index weapon flags by page * 10 + row ([sp+96]), not the local row.
    replace(0x631F28, (
        0xE59D0028, 0xE3A01000, 0xE3500000, 0x1A000004, 0xE08B0007,
    ), (
        0xE59D0060, 0xE3A0100B, 0xE3500000 | ACTIVE_SKILL_LIMIT, 0x2A000004, 0xE08B0000,
    ))


def code_patch(text):
    words = []

    def replace(offset, old, new):
        require(len(new) == len(old), f"Patch length mismatch at {offset:#x}")
        before = struct.pack(f"<{len(old)}I", *old)
        require(text[offset:offset + len(before)] == before, f"Unexpected ARM instructions at {offset:#x}")
        words.append((offset, struct.pack(f"<{len(new)}I", *new)))

    for site, register in SITES:
        # Reuse the removed negative and +25 paths to rebuild the saturated total.
        replace(site - 4, (
            0xE1D010DF | (register << 16),
            0xE3710014, 0xCA000001, 0xE280000A, 0xEA000016,
            0xE371000F, 0xCA000001, 0xE280000C, 0xEA000012,
            0xE371000A, 0xCA000001, 0xE280000E, 0xEA00000E,
            0xE3510019, 0xBA000001, 0xE2800016, 0xEA00000A,
        ), clamped_total(register))
        # mod_skill verifies that the lowest and merged top IDs match only for single-effect trees (or empty ones).
        replace(site + 0x40, (
            0xE3510014, 0xBA000001, 0xE2800014, 0xEA000006,
            0xE351000F, 0xBA000001, 0xE2800012, 0xEA000002,
            0xE351000A, 0xBAFFFFDB, 0xE2800010, 0xE1D000B0,
        ), (
            0xE1D021B0,  # ldrh r2, [r0, #0x10]
            0xE1D031B4,  # ldrh r3, [r0, #0x14]
            0xE1520003,  # cmp r2, r3
            0x03A0200A,  # moveq r2, #10
            0x13A02001,  # movne r2, #1
            0xE1510002,  # cmp r1, r2
            0xBAFFFFDE,  # blt site - 0x28 (original inactive path)
            0xE351000B,  # cmp r1, #11
            0xA2800002,  # addge r0, r0, #2
            0xE3510010,  # cmp r1, #16
            0xA2800002,  # addge r0, r0, #2
            0xE1D001B0,  # ldrh r0, [r0, #0x10] (original store follows)
        ))
    replace(LABEL_START, (
        0xE3A00019, 0xE5CD0020, 0xE3A00014, 0xE1D561B6, 0xE1CD62B2, 0xE5CD0024, 0xE1D501B4, 0xE1CD02B6,
        0xE3A0000F, 0xE5CD0028, 0xE1D501B2, 0xE1CD02BA, 0xE3A0000A, 0xE5CD002C, 0xE1D501B0, 0xE1CD02BE,
    ), (
        0xE3A00010,  # mov r0, #16
        0xE5CD0020,  # strb r0, [sp, #0x20]
        0xE5CD0024,  # strb r0, [sp, #0x24]
        0xE1D561B4,  # ldrh r6, [r5, #0x14] (same merged ID for +20 and +25)
        0xE1CD62B2,  # strh r6, [sp, #0x22]
        0xE1CD62B6,  # strh r6, [sp, #0x26]
        0xE3A0000B,  # mov r0, #11
        0xE5CD0028,  # strb r0, [sp, #0x28]
        0xE1D501B2,  # ldrh r0, [r5, #0x12]
        0xE1CD02BA,  # strh r0, [sp, #0x2a]
        0xE1D501B0,  # ldrh r0, [r5, #0x10]
        0xE1CD02BE,  # strh r0, [sp, #0x2e]
        0xE1500006,  # cmp r0, r6
        0x03A0000A,  # moveq r0, #10
        0x13A00001,  # movne r0, #1
        0xE5CD002C,  # strb r0, [sp, #0x2c]
    ))

    patch_skill_pages(replace)
    return pack_ips(words)


def pack_ips(words):
    # Relink and standard NSO IPS count the 0x100-byte NSO header in offsets.
    return b"PATCH" + b"".join(
        (offset + 0x100).to_bytes(3, "big") + struct.pack(">H", len(data)) + data
        for offset, data in sorted(words)
    ) + b"EOF"


def ips_records(ips, text_size):
    require(ips[:5] == b"PATCH", "Expected IPS")
    i, last = 5, 0
    while ips[i:i + 3] != b"EOF":
        require(i + 5 <= len(ips), "Truncated IPS")
        offset = int.from_bytes(ips[i:i + 3], "big") - 0x100
        size, = struct.unpack_from(">H", ips, i + 3)
        i += 5
        require(last <= offset < offset + size <= text_size and i + size <= len(ips),
                f"Unexpected IPS code range at {offset:#x}")
        yield offset, ips[i:i + size]
        i += size
        last = offset + size
    require(i + 3 == len(ips), "Unexpected IPS trailer")


def table_rows(data, magic, count, row_format):
    require(len(data) == 8 + count * struct.calcsize(row_format) and
            struct.unpack_from("<II", data) == (magic, count), "Unexpected resource table header or size")
    return struct.iter_unpack(row_format, data[8:])


def mod_deco(data, single_tier, two_tier):
    rows = list(table_rows(data, 0x41AA6666, 251, "<BBbBb"))
    for slot, main, points, secondary, penalty in rows:
        require(slot in (1, 2, 3) and main < 206 and secondary < 206 and
                ((main == 0 and points == penalty == secondary == 0) or (main != 0 and points > 0 and penalty <= 0)),
                "Unexpected decoration layout")
    return pack_decorations(data, score_decorations(rows, single_tier, two_tier))


def pack_decorations(data, rows):
    return data[:8] + b"".join(struct.pack("<BBbBb", *row) for row in rows)


def score_decorations(rows, single_tier, two_tier):
    slots_by_tree = {}
    special_trees = single_tier | two_tier
    for slot, main, *_ in rows:
        if main in special_trees:
            slots_by_tree.setdefault(main, set()).add(slot)

    special_points = {}
    for tree, slots in slots_by_tree.items():
        if tree in single_tier:
            layout = tuple(sorted(slots))
            require(layout in SINGLE_DECO_POINTS, f"Unsupported decoration sizes {layout} for skill tree {tree}")
            special_points[tree] = SINGLE_DECO_POINTS[layout]
        elif slots == {1, 3}:
            special_points[tree] = {1: 10, 3: 15}

    for slot, main, points, _, _ in rows:
        if main in special_points:
            points = special_points[main][slot]
        elif main:
            points = DECO_POINTS[slot - 1]
        yield slot, main, points, 0, 0


def mod_skill(data, tree_count=206, effect_count=328):
    out = bytearray(data[:8])
    single_tier = set()
    two_tier = set()
    for index, (ident, named, *tiers) in enumerate(table_rows(data, 0x42080000, tree_count, "<IB7H")):
        require(index == ident and named in (0, 1, 2) and all(v < effect_count or v in NO_SKILL for v in tiers),
                "Unexpected skill tree layout")
        one, two, three, four = tiers[3:]
        positive = {one, two, three, four} - NO_SKILL
        top = next((v for v in (four, three, two, one) if v not in NO_SKILL), 0)
        single = len(positive) == 1
        require((one in positive and two in positive and (one == top) == single) if positive else one == two == 0,
                f"Unsupported positive tier layout for skill tree {index}")
        if single:
            single_tier.add(index)
        elif len(positive) == 2:
            # Gunner and Starving repeat their first effect at +15 in the compound pack.
            require(three == four == top, f"Unsupported two-tier skill tree {index}")
            two = top
            two_tier.add(index)
        out.extend(struct.pack("<IB7H", ident, named, 0, 0, 0, one, two, top, top))
    return bytes(out), single_tier, two_tier


def archive_members(data):
    require(len(data) >= 12 and data[:6] == b"ARC\0\x11\0", "Expected GU ARC")
    count, = struct.unpack_from("<H", data, 6)
    entries = {}
    for i in range(count):
        name, kind, size, flags, offset = ARC_ENTRY.unpack_from(data, 12 + i * ARC_ENTRY.size)
        require(12 + count * ARC_ENTRY.size <= offset <= offset + size <= len(data), f"Bad ARC entry {i}")
        entries[name.rstrip(b"\0"), kind] = (flags, data[offset:offset + size])
    require(len(entries) == count, "Duplicate ARC entry")
    return entries


def partial_arc(arc, entries):
    require(12 + len(entries) * ARC_ENTRY.size <= 0x8000, "ARC directory too large")
    table = bytearray(arc[:12])
    struct.pack_into("<H", table, 6, len(entries))
    payload = bytearray()
    for (name, kind), (flags, compressed) in entries.items():
        table.extend(ARC_ENTRY.pack(name, kind, len(compressed), flags, 0x8000 + len(payload)))
        payload.extend(compressed)
    return bytes(table.ljust(0x8000, b"\0") + payload)


def patch_resident(arc, original, changed):
    # Relink merges this two-member ARC into the game's full resident.arc.
    require(arc[:8] == b"ARC\0\x11\0\xC5\0" and len(arc) >= 12 + 197 * ARC_ENTRY.size,
            "Unexpected resident.arc layout")
    entries = {}
    for path, (row, key, expected_type) in SOURCE_TABLES.items():
        name, kind, size, flags, offset = ARC_ENTRY.unpack_from(arc, 12 + row * ARC_ENTRY.size)
        require(name.rstrip(b"\0") == key and kind == expected_type and
                flags == 0x40000000 | len(original[path]) and
                offset >= 12 + 197 * ARC_ENTRY.size and offset + size <= len(arc),
                f"Unexpected resident.arc entry {row}")
        require(zlib.decompress(arc[offset:offset + size]) == original[path], f"Resident/loose table mismatch: {path}")
        entries[key, kind] = (0x40000000 | len(changed[path]), zlib.compress(changed[path]))
    return partial_arc(arc, entries)


def build(game):
    nso = (game / "exefs/main").read_bytes()
    original = {path: (game / path).read_bytes() for path in SOURCE_TABLES}
    skill, single_tier, two_tier = mod_skill(original[SKILL])
    changed = {DECO: mod_deco(original[DECO], single_tier, two_tier), SKILL: skill}
    return {
        PATCH: code_patch(game_text(nso)),
        **changed,
        RESIDENT: patch_resident((game / RESIDENT).read_bytes(), original, changed),
        "README.txt": Path(__file__).with_name("安装说明.txt").read_bytes(),
    }


def write_package(output, files):
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "x", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for name, data in files.items():
            out.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
    print(f"{output}: {len(files)} files, SHA-256 {hashlib.sha256(output.read_bytes()).hexdigest()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path, help="directory containing the original exefs and romfs")
    parser.add_argument("output", type=Path, help="new mod ZIP")
    args = parser.parse_args()
    write_package(args.output, build(args.game))


if __name__ == "__main__":
    main()
