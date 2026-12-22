"""Build the jewel pack or the separate Carry99 Forge plugin ZIP (cargo forge build --release in carry99/)."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import struct
import zipfile
import zlib

from build_mod import (DECO, DECO_POINTS, LABEL_START, PATCH, RESIDENT, SKILL, SOURCE_TABLES,
                       archive_members, build, game_text, ips_records, mod_skill, pack_decorations,
                       pack_ips, partial_arc, require, score_decorations, table_rows, write_package)

COMPOUND = "6fe94119509c7bb4b78967448f37963636afc684f88cb02dedd1690dfc1d334c"
CARRY = "4b65fe74df8779c159f9512cb8796f611355723b3016d813660bb66c85e768f8"
ITEM = (b"table\\itemData", 0x7C4883A8)
ITEM_PATH = "romfs/nativeNX/table/itemData.itm"
ITEM_FORMAT = "<IBBBH7B3B2IB8H"
SMITHY = "romfs/nativeNX/arc/facility/blacksmith.arc"
DECO_CREATE = (b"table\\decoCreate", 0x2229D051)
RECIPE_FORMAT = "<HHHBHBHBHB"
TABLES = {
    DECO: SOURCE_TABLES[DECO][1:],
    SKILL: SOURCE_TABLES[SKILL][1:],
    ITEM_PATH: ITEM,
    "romfs/nativeNX/table/skillData.skd": (b"table\\skillData", 0x39C8DC68),
    "romfs/nativeNX/table/itemPreData.itp": (b"table\\itemPreData", 0x5B8E6BF3),
}
PLUGINS = "romfs/nativeNX/plugins/"
ITEM_DIR = "romfs/nativeNX/table/item/"


def source(path, digest):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest, f"Unexpected input version: {path}")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        return {p.filename.split("/", 1)[1]: archive.read(p) for p in archive.infolist() if not p.is_dir()}


def unpack(entries, key):
    flags, block = entries[key]
    data = zlib.decompress(block)
    require(flags == 0x40000000 | len(data), f"Invalid ARC member size: {key}")
    return data


def patch_recipes(arc):
    # Only these (jewel, ingredient) pairs lack an item in all three monster packs.
    missing = {
        (3326, 41310): 25423, (3326, 41309): 21315,  # 霸种冥雷龙
        (3329, 41367): 33353, (3329, 41366): 33354,  # 红莲狮子
        (3330, 41368): 33356,
    }
    entries = archive_members(arc)
    raw = unpack(entries, DECO_CREATE)
    updated = bytearray(raw[:8])
    craftable = []
    for row in table_rows(raw, 0x3F800000, 548, RECIPE_FORMAT):
        craftable.append(row[0])
        recipe = list(row)
        # mDispFlag counts acquisition checks for listing, not the ingredients consumed.
        recipe[1] = 0
        for field in (2, 4, 6, 8):
            recipe[field] = missing.pop((row[0], row[field]), row[field])
        updated.extend(struct.pack(RECIPE_FORMAT, *recipe))
    require(not missing, f"Missing expected jewel recipe ingredients: {missing}")
    entries[DECO_CREATE] = (0x40000000 | len(updated), zlib.compress(updated))
    require(len(set(craftable)) == 548, "Duplicate jewel recipe")
    return partial_arc(arc, entries), craftable


def compat_patch(ips, text, world_ips):
    # Keep the compound skill engine and its NRO continuation sites together. ITM1 owns
    # the smithy/shop filters; neither table lookup should ignore its actual row count.
    records = dict(ips_records(ips, len(text)))
    for offset in (0x191BE4, 0x192540):
        require(records.pop(offset) == struct.pack("<I", 0xE1A00000) and
                struct.unpack_from("<I", text, offset)[0] == 0x912FFF1E, "Expected bxls lr guard")
    limits = {0xE30C23B9: 0xE3002BAD, 0xE30C23BA: 0xE3002BAE, 0xE30C13B9: 0xE3001BAD}
    for offset, data in list(records.items()):
        if len(data) == 4 and (word := int.from_bytes(data, "little")) in limits:
            require(struct.unpack_from("<I", text, offset)[0] == limits[word], f"Bad range at {offset:#x}")
            del records[offset]
    require(len(records) == 73 and sum(map(len, records.values())) == 1177 * 4, "Unexpected compound IPS")

    # All three shared recalculation paths should use the same tier lookup as the first pass.
    block = bytearray(records[0xE0034])
    require(struct.unpack_from("<I", block, 16)[0] == 0xEAFFFF90, "Unexpected special tier dispatch")
    struct.pack_into("<I", block, 16, 0xEAFFFF9F)  # b 0xDFEC8, after clamping the total
    records[0xE0034] = bytes(block)
    # Restore add r4, sp, #0x400 instead of overriding Guard Up, Artillery and Gouhou a second time.
    require(records.pop(0xE0360) == struct.pack("<I", 0xEA000039) and
            struct.unpack_from("<I", text, 0xE0360)[0] == 0xE28D4B01, "Unexpected final tier override")
    records[LABEL_START] = dict(ips_records(world_ips, len(text)))[LABEL_START]
    return pack_ips(records.items())


def rank_variants(deco, craftable, single, double):
    # Recipe order is upgrade order within a tree. The 14 legacy IDs are not upgrades.
    groups = {}
    for ident in craftable:
        i = ident - 2638
        require(0 <= i < len(deco) and deco[i][1], f"Missing decoration {ident}")
        groups.setdefault(deco[i][1], []).append(i)

    grades = {
        (1, 2): (5, 10), (1, 3): (3, 6, 10), (1, 5): (3, 5, 6, 8, 10),
        (2, 2): (10, 15), (2, 3): (5, 10, 15), (3, 3): DECO_POINTS,
    }
    for tree, indices in groups.items():
        if len({deco[i][0] for i in indices}) == len(indices):
            continue  # Distinct sizes already have the world jewel scores.
        tiers = 1 if tree in single else 2 if tree in double else 3
        key = tiers, len(indices)
        require(key in grades, f"Unsupported upgrade layout {key} for tree {tree}")
        # Only Deviant and True Deviant jewels keep the same cost across five ranks.
        deviant = 144 <= tree <= 179
        require(deviant == (len(indices) == 5), f"Unexpected Deviant layout: {tree}")
        for rank, (i, points) in enumerate(zip(indices, grades[key], strict=True), 1):
            slots = deco[i][0] if deviant else rank
            deco[i] = (slots, tree, points, 0, 0)


def fix_localized_text(files, deco, craftable, base):
    localized = {i: {"name": {}, "description": {}} for i in craftable if i >= 2991}
    require(len(localized) == 306, "Unexpected compound jewel count")
    for lang, message in (("chS", "1～10点发动吸血+1，11点及以上发动吸血+2。"),
                          ("chT", "1～10點發動吸血+1，11點及以上發動吸血+2。")):
        path = f"romfs/nativeNX/{lang}/arc/resident_{lang}.arc"
        entries = archive_members(files[path])
        for table, count in (("skillTypeData", 448), ("itemData", 11002)):
            key = (f"{lang}\\table\\{table}_{lang}".encode(), 0x242BB29A)
            gmd = unpack(entries, key)
            start = 40 + len(table) + 1
            require(gmd[:4] == b"GMD\0" and gmd[40:start] == table.encode() + b"\0" and
                    struct.unpack_from("<4I", gmd, 24) == (count, 0, len(gmd) - start, len(table)),
                    f"Unexpected message table: {key}")
            strings = gmd[start:].decode().split("\0")
            require(len(strings) > count and not any(strings[count:]), f"Bad GMD padding: {key}")
            if table == "skillTypeData":
                require(len(strings) == 449 and strings[432] == "吸血", "Expected Bloodsuck at tree 216")
                strings[433] = message
            else:
                ranks = {"【1】": "Ⅰ", "【2】": "Ⅱ", "【3】": "Ⅲ", "【4】": "Ⅳ", "【极】": "极" if lang == "chS" else "極"}
                for ident in craftable:
                    slots, _, points, *_ = deco[ident - 2638]
                    old = strings[2 * ident]
                    desc = strings[2 * ident + 1]
                    require(desc.count("技能") == 1, f"Unexpected jewel description {ident}: {desc}")
                    strings[2 * ident + 1] = desc.replace("技能", f"技能 +{points}")
                    suffix = f"【{slots}】"
                    if ident in localized:
                        # Keep the rank outside the brackets; only the slot cost goes inside.
                        require(old[:-3].endswith("珠") and old[-3:] in ranks, f"Unexpected jewel {ident}: {old}")
                        strings[2 * ident] = old[:-3] + ranks[old[-3:]] + suffix
                        localized[ident]["name"][lang] = strings[2 * ident]
                        localized[ident]["description"][lang] = strings[2 * ident + 1]
                    else:
                        require(old.endswith(f"【{base[ident - 2638][0]}】"), f"Wrong slot label {ident}: {old}")
                        strings[2 * ident] = old[:-3] + suffix
                require(len({strings[2 * i] for i in craftable}) == len(craftable), "Duplicate jewel name")
            body = "\0".join(strings).encode()
            updated = gmd[:32] + struct.pack("<I", len(body)) + gmd[36:start] + body
            entries[key] = (0x40000000 | len(updated), zlib.compress(updated))
        files[path] = partial_arc(files[path], entries)
    return localized


def merge_items(files, original, extended, localized):
    require(len(original) == 8 + 2991 * 44, "Unexpected retail item count")
    rows = list(table_rows(extended, 0x41AA6666, 3331, ITEM_FORMAT))
    require(all(row[0] == i for i, row in enumerate(rows)), "Item IDs do not match row indices")
    # Keep the 14 repurposed dummy rows, but do not shadow the SDK's append-only rows.
    retail = original[:8] + extended[8:len(original)]
    require(retail[:8 + 2977 * 44] == original[:8 + 2977 * 44], "Unexpected base item replacement")

    seen = set()
    for path in files:
        if not path.startswith(ITEM_DIR):
            continue
        manifest = json.loads(files[path])
        for item in manifest["items"]:
            ident = item["id"]
            require(ident not in seen and (2991 <= ident <= 3330 or ident == 16000), f"Bad SDK ID {ident}")
            seen.add(ident)
            if ident in localized:
                item.update(localized[ident])
            if ident != 16000:
                item["sell_price"], item["buy_price"] = rows[ident][15:17]
        files[path] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode()
    require(len(seen) == 341, "Incomplete ItemRegistry manifests")
    return retail


def build_compat(game, inputs):
    world = build(game)
    files = source(inputs / "复合珠子.zip", COMPOUND)
    # Douba must install its stamina hooks before the SDK; Chifu needs the SDK's guard adapters.
    files[PLUGINS + "post_chifu.nro"] = files.pop(PLUGINS + "chifu.nro")
    original = archive_members((game / RESIDENT).read_bytes())
    entries = archive_members(files[RESIDENT])
    require(set(entries) == set(TABLES.values()), "Wrong ARC layout")
    for path, key in TABLES.items():
        require((game / path).read_bytes() == unpack(original, key), f"Resident/loose mismatch: {path}")
        files[path] = unpack(entries, key)

    # Restore the seven 3-slot variants before grouping jewels by actual slot cost, not name.
    deco = list(table_rows(files[DECO], 0x41AA6666, 2863, "<BBbBb"))
    base = list(table_rows(world[DECO], 0x41AA6666, 251, "<BBbBb"))
    require(deco[123] == (2, 69, 15, 0, 0), "Expected extended Ammo Saver")
    require([i for i, row in enumerate(base) if deco[i] != row] == [9, 63, 103, 123, 224, 237, 242, 244],
            "Unexpected compound decoration changes")
    deco[:251] = base
    for slot, tree, points, secondary, penalty in deco[251:]:
        require(secondary == penalty == 0 and ((slot == tree == points == 0) or
                (slot in (1, 2) and 0 < tree < 224 and points > 0)), "Unexpected extended jewel")
    files[SKILL], single, double = mod_skill(files[SKILL], tree_count=224, effect_count=356)
    files[SMITHY], craftable = patch_recipes(files[SMITHY])
    deco = list(score_decorations(deco, single, double))
    rank_variants(deco, craftable, single, double)
    files[DECO] = pack_decorations(files[DECO], deco)
    localized = fix_localized_text(files, deco, craftable, base)
    files[ITEM_PATH] = merge_items(files, unpack(original, ITEM), files[ITEM_PATH], localized)
    for path in (DECO, SKILL, ITEM_PATH):
        entries[TABLES[path]] = (0x40000000 | len(files[path]), zlib.compress(files[path]))
    files[RESIDENT] = partial_arc(files[RESIDENT], entries)
    files[PATCH] = compat_patch(files[PATCH], game_text((game / "exefs/main").read_bytes()), world[PATCH])
    files["README.txt"] = Path(__file__).with_name("整合版说明.txt").read_bytes()
    return dict(sorted(files.items()))


def build_carry(game, inputs):
    orig = (game / ITEM_PATH).read_bytes()
    carry = archive_members(source(inputs / "道具 99.zip", CARRY)[RESIDENT])
    original = archive_members((game / RESIDENT).read_bytes())
    require(set(carry) == set(original) and unpack(original, ITEM) == orig, "Wrong ARC layout")
    target = unpack(carry, ITEM)
    delta = [i for i, (a, b) in enumerate(zip(orig, target, strict=True)) if a != b]
    require(len(delta) == 516 and all(i >= 8 and (i - 8) % 44 == 6 and target[i] == 99 for i in delta),
            "Unexpected carry changes")
    folder = Path(__file__).with_name("carry99")
    plugin = (folder / "mhgu_carry99.nro").read_bytes()
    require(plugin[16:20] == b"NRO0" and int.from_bytes(plugin[24:28], "little") == len(plugin), "Invalid Carry99 NRO")
    return {PLUGINS + "mhgu_carry99.nro": plugin,
            "README.txt": (folder / "道具99说明.txt").read_bytes()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path, help="original MHGU 1.4.0 data directory")
    parser.add_argument("inputs", type=Path, help="directory containing 复合珠子.zip or 道具 99.zip")
    parser.add_argument("output", type=Path, help="new Relink ZIP")
    parser.add_argument("--carry-only", action="store_true", help="build Carry99 instead of jewels")
    args = parser.parse_args()
    builder = build_carry if args.carry_only else build_compat
    write_package(args.output, builder(args.game, args.inputs))
