"""Verify the two independent ZIPs and their combination. Add plugins/mhgu-sdk-runtime/tests (ede5fde) to PYTHONPATH."""

import argparse
from collections import Counter
import json
from pathlib import Path
import struct
import tempfile
import zipfile

from verify_item_registry import Game, find_service

from build_compat import (CARRY, COMPOUND, DECO_CREATE, ITEM, ITEM_DIR, ITEM_FORMAT, ITEM_PATH,
                          PLUGINS, RECIPE_FORMAT, SMITHY, TABLES, source, unpack)
from build_mod import DECO, LABEL_START, PATCH, RESIDENT, SKILL, archive_members, build, game_text, ips_records, table_rows
from verify_mod import check_pages, check_thresholds, game_image


def runtime_items(table):
    # GU's item reader moves the mixing flag ahead of the ID and adds alignment padding.
    out = bytearray()
    for row in struct.iter_unpack(ITEM_FORMAT, table[8:]):
        out.extend(struct.pack("<IB3xIBBBxH9BxIIBx8H2x", 0x173ED80, row[10], *row[:10], *row[11:]))
    return bytes(out)


def replay_image(game, ips):
    # gu_replay consumes PT_LOAD headers. Supply the verified, IPS-patched NSO image in memory.
    image = game_image(game, ips)
    header = bytearray(256)
    struct.pack_into("<I", header, 28, 52)
    struct.pack_into("<HH", header, 42, 32, 1)
    struct.pack_into("<8I", header, 52, 1, 256, 0, 0, len(image), 0x2147000, 7, 4096)
    return bytes(header) + image


def replay(game, ips=b"PATCHEOF"):
    return Game(replay_image(game, ips))


def check_carry(g, table, nro, carry_ids):
    count, rows = g.get(table + 100), g.get(table + 108)
    before = bytes(g.cpu.mem_read(rows, count * 56))
    targets = carry_ids + ([16000] if count > 16000 else [])
    pouch = g.alloc(256)
    for ident in targets:
        limit = before[56 * ident + 14]
        assert limit < 99 and g.run(0x19C58C, pouch, ident) == limit, ident
    plugin = g.load(nro, 0x9800000)
    g.run(plugin["forge_onLoad"], g.alloc(72))
    g.run(plugin["forge_onInit"], 0)
    update = plugin["forge_onUpdate"]
    g.put(table + 100, 2990)  # Not fully loaded yet.
    g.run(update, 0)
    assert g.cpu.mem_read(rows, len(before)) == before
    g.put(table + 100, count)
    expected = bytearray(before)
    for ident in targets:
        expected[56 * ident + 14] = 99
    for _ in range(2):
        g.run(update, 0)
        assert g.cpu.mem_read(rows, len(before)) == expected
    if count > 16000:
        drink = rows + 56 * 16000
        g.cpu.mem_write(drink + 14, b"\x05")
        g.put(drink + 28, 0)  # A different item with the same ID must be left alone.
        g.run(update, 0)
        assert g.cpu.mem_read(drink + 14, 1) == b"\x05"
        g.put(drink + 28, 25)
        g.run(update, 0)
        assert g.cpu.mem_read(rows, len(before)) == expected
    assert all(g.run(0x19C58C, pouch, ident) == 99 for ident in targets)
    for drink in (23, 24, 16000) if count > 16000 else (23, 24):
        for qty in (5, 98, 99):
            g.cpu.mem_write(pouch + 26, struct.pack("<HH", drink, qty))
            assert g.run(0x19C58C, pouch, drink) == 99 - qty
    # Same address reused on reload, then a replacement table as on SDK registration.
    for dest in (rows, g.alloc(len(before))):
        g.put(table + 108, dest)
        g.cpu.mem_write(dest, before)
        g.run(update, 0)
        assert g.cpu.mem_read(dest, len(before)) == expected
    g.put(table + 108, rows)
    print(f"Carry99 ARM: {len(targets)} exact limits on {count} rows, pouch and table reload passed")


def check_standalone(game, original, nro, carry_ids):
    g = replay(game)
    retail = runtime_items(original)
    mgr, table, rows = g.alloc(256), g.alloc(128), g.alloc(len(retail))
    g.put(0x18583A8, mgr)
    g.put(mgr + 28, table)
    g.put(table + 100, 2991)
    g.put(table + 108, rows)
    g.cpu.mem_write(rows, retail)
    check_carry(g, table, nro, carry_ids)


def load_smithy(g, owner, arc, count):
    raw = unpack(archive_members(arc), DECO_CREATE)
    recipes = list(table_rows(raw, 0x3F800000, count, RECIPE_FORMAT))
    # GU stores the four item IDs before the four quantities in cDecoCreateData.
    table, rows = g.alloc(112), g.alloc(20 * len(recipes))
    g.put(owner + 7960, table)
    g.put(table + 100, len(recipes))
    g.put(table + 108, rows)
    for i, r in enumerate(recipes):
        g.cpu.mem_write(rows + 20 * i, struct.pack("<I6H4B", 0x17671E8, *r[:2], *r[2::2], *r[3::2]))
    return recipes


def check_smithy(g, owner, arc, count=548):
    recipes = load_smithy(g, owner, arc, count)
    g.put(0x18584B8, g.alloc(256))  # Empty pouch, empty box, enough money.
    g.put(g.get(0x1897F78) + 36, 9999999)
    g.run(0x6F2DB0, owner)
    order = [g.half(owner + 204 + i * 6) for i in range(g.half(owner + 98))]
    assert (order if count != 548 else sorted(order)) == list(range(len(recipes)))
    for _ in range(0, len(order), 8):
        g.run(0x6FAD14, owner)
    assert g.cpu.mem_read(owner + 207, 6 * len(order))[::6] == b"\x08" * len(order)

    # Check an external recipe, one material short vs. exactly enough.
    target = 3308 if any(row[0]==3308 for row in recipes) else 3326
    index = next(i for i, n in enumerate(order) if recipes[n][0] == target)
    ingredients = list(recipes[order[index]][2:])
    qty = next(j for j in (1,3,5,7) if ingredients[j-1]>=3331 and ingredients[j]>=2)
    for missing, status in ((1, 8), (0, 0)):
        stock = ingredients.copy(); stock[qty] -= missing
        g.cpu.mem_write(g.get(0x1858438) + 26, struct.pack("<8H", *stock))
        g.run(0x6F2DB0, owner)
        g.put(owner + 104, index // 8 * 8)
        g.run(0x6FAD14, owner)
        assert g.cpu.mem_read(owner + 207 + index * 6, 1)[0] == status
    print(f"Smithy ARM: {len(recipes)} visible and blocked without materials; one short vs. exact stock passed")


def check_sdk(game, package_dir, files, expected_items, carry_ids, nro, monster_ids=(), retired=(), extra=(), recipe_count=None, consumables=()):
    g = replay(game, files[PATCH])
    # Replay the compound weapon filter as well as SDK item hooks, not just the IPS fallback.
    g.inline_hooks = g.inline_hooks | {
        0xDFE98, 0xE0900, 0x19355C, 0x19222C, 0x1943D4, 0x194408, 0x19443C, 0x194460,
        0x19A55C, 0x19A4EC, 0x19E180, 0x19E0AC, 0x199AE4, 0xB84114,
    }
    scene, mgr, table, empty, gmd = (g.alloc(n) for n in (256, 9600, 128, 128, 32))
    g.put(0x188CA48, scene)
    g.cpu.mem_write(scene + 165, b"\x08")
    g.put(0x1858438, g.alloc(30000))
    entries = {}
    for path, raw in files.items():
        if path.startswith(ITEM_DIR):
            g.files["app:/" + path.removeprefix("romfs/")] = raw
            for item in json.loads(raw)["items"]:
                assert item["id"] not in entries
                entries[item["id"]] = item
    assert set(entries) == (set(range(2991, 3331)) - set(retired)) | {16000} | set(monster_ids) | set(extra) | set(consumables)

    # Only pass the monster packs' item manifests to the in-memory guest filesystem.
    with tempfile.TemporaryDirectory(dir=package_dir) as tmp:
        for name, address in (("deathmatch.nro", 0x9400000), ("mhgu-sdk.nro", 0x9000000)):
            path = Path(tmp) / name
            path.write_bytes(files[PLUGINS + name])
            ex = g.load(path, address, {"forge_log": lambda *_: 0} if name == "deathmatch.nro" else None)
            g.run(ex["forge_onLoad"], g.alloc(72))
            g.run(ex["forge_onInit"], 0, 0, 0, 0, count=100000000)
    assert {0xDFE98, 0xE0900, 0x6F3E04, 0x6F9114, 0x6FA514, 0x6FA800, 0x6FBA38, 0x6FCF18,
            0x6FD03C, 0x6FD0F4, 0x6FD1B0, 0x7054F4, 0x709478, 0x72F2BC, 0x72F8A0, 0x72FA38, 0x72FBF8} <= g.hooks.keys()
    registered = g.get(find_service(g, b"mhgu::ItemRegistry", b"ITM1") + 8)
    retail = runtime_items(files[ITEM_PATH])
    orig = g.alloc(len(retail) + 8)
    g.cpu.mem_write(orig, struct.pack("<II", 56, 2991) + retail)
    g.put(table + 100, 2991)
    g.put(table + 108, orig + 8)
    g.put(0x18583A8, mgr)
    g.stub(0x152960, lambda _, key, *_rest: {56790: table, 56791: empty}.get(key, gmd))
    g.stub(0x1937C4, lambda *_: 0)
    g.stub(0x1938C4, lambda *_: 0)
    g.run(0x19355C, mgr, count=20000000)
    rows = g.get(table + 108)
    assert g.get(table + 100) == max(entries) + 1 and g.cpu.mem_read(rows, len(retail)) == retail
    expected = runtime_items(expected_items)
    for i in range(2991, 3331):
        if i in retired:
            assert not g.run(registered, i)
        else:
            assert g.cpu.mem_read(rows + i * 56, 56) == expected[i * 56:i * 56 + 56], i
    for ident, item in entries.items():
        assert g.run(registered, ident) == 1
        row = g.run(0x194228, mgr, ident)
        assert row == rows + 56 * ident and g.get(row + 8) == ident
        assert g.cpu.mem_read(row + 14, 1)[0] == item["max_carry"] == (5 if ident == 16000 or ident in consumables else 99)
    for code, lang in ((7, "chT"), (8, "chS")):
        g.cpu.mem_write(scene + 165, bytes([code]))
        for ident, item in entries.items():
            for offset, field in enumerate(("name", "description")):
                assert g.string(g.run(0xB84114, gmd, 2 * ident + offset)) == item[field][lang], (ident, lang, field)
    assert g.run(0x194228, mgr, max(entries) + 1) == 0
    if not monster_ids:
        assert g.run(0x194228, mgr, 50106) == 0
        if nro:
            check_carry(g, table, nro, carry_ids)
    owner = g.alloc(13200)
    for ident in (100, 2991, 3255, 3330, 16000, 3331, 41366, 50106, 65535, *extra, *monster_ids, *consumables):
        visible = ident == 100 or ident in entries
        assert g.run(registered, ident) == (ident in entries)
        g.run(0x6F3E00, 0, ident, 2989, until=0x6F3E10 if visible else 0x6F4628)
        price = max(1, g.get(rows + 56 * ident + 32)) if visible else 0
        assert g.run(0x72FA18, owner, ident, 0, 0) == price, ident
    if monster_ids or retired:
        check_smithy(g, owner, files[SMITHY], recipe_count or (404 + len(extra) if retired else 548))
    print(f"SDK ARM: ITM1, {len(entries)} registrations and chS/chT texts, pouch limits, smithy/shop gates passed")
    return g


def monster_items(inputs, files, mhxr="mhxr-monsters"):
    monsters = {}
    for pack in ("2-frontier-monsters", "6-mh4u-monsters", "mhxr-monsters"):
        archive = mhxr if pack == "mhxr-monsters" else pack
        with zipfile.ZipFile(inputs / (archive + ".zip")) as z:
            for name in z.namelist():
                if name.startswith(pack + "/" + ITEM_DIR) and name.endswith(".json"):
                    path = name.split("/", 1)[1]
                    assert path not in files and path not in monsters
                    monsters[path] = z.read(name)
    monster_ids = {item["id"] for raw in monsters.values() for item in json.loads(raw)["items"]}
    return monsters, monster_ids


def verify(game, inputs, package, separate):
    world = build(game)
    compound = source(inputs / "复合珠子.zip", COMPOUND)
    carry = unpack(archive_members(source(inputs / "道具 99.zip", CARRY)[RESIDENT]), ITEM)
    with zipfile.ZipFile(package) as z:
        assert len(z.namelist()) == len(set(z.namelist())) and z.testzip() is None
        files = {name: z.read(name) for name in z.namelist()}
    with zipfile.ZipFile(separate) as z:
        assert sorted(z.namelist()) == ["README.txt", PLUGINS + "mhgu_carry99.nro"] and z.testzip() is None
        assert set(files) & set(z.namelist()) == {"README.txt"}
        plugin = z.read(PLUGINS + "mhgu_carry99.nro")
    compound[PLUGINS + "post_chifu.nro"] = compound.pop(PLUGINS + "chifu.nro")
    plugins = [Path(p).name for p in files if p.startswith(PLUGINS)]
    assert len(plugins) == 13 and plugins == sorted(plugins)
    assert plugins.index("douba.nro") < plugins.index("mhgu-sdk.nro") < plugins.index("post_chifu.nro")
    assert set(files) == set(compound) | set(TABLES) | {"README.txt"}
    jewel = list(table_rows(files[DECO], 0x41AA6666, 2863, "<BBbBb"))
    craftable = {i: row for i, row in enumerate(jewel, 2638) if row[1] and not 2977 <= i <= 2990}
    assert Counter(row[0] for row in craftable.values()) == {1: 265, 2: 201, 3: 82}
    by_tree = {}
    for slots, tree, points, *_ in craftable.values():
        if not 144 <= tree <= 179:
            by_tree.setdefault(tree, []).append((points, slots))
    layouts = Counter(tuple(s for _, s in sorted(rows)) for rows in by_tree.values())
    assert layouts == {(1,): 46, (1, 2): 57, (1, 3): 38, (1, 2, 3): 44}, layouts
    localized = {i: {"name": {}, "description": {}} for i in craftable if i >= 2991}
    assert Counter(craftable[i][0] for i in localized) == {1: 122, 2: 142, 3: 42}
    rank_by_id = {}
    languages = {f"romfs/nativeNX/{lang}/arc/resident_{lang}.arc": lang for lang in ("chS", "chT")}
    for path in compound:
        if path in languages:
            lang = languages[path]
            key = (f"{lang}\\table\\skillTypeData_{lang}".encode(), 0x242BB29A)
            item_key = (f"{lang}\\table\\itemData_{lang}".encode(), 0x242BB29A)
            old, new = (archive_members(src[path]) for src in (compound, files))
            assert new == old | {key: new[key], item_key: new[item_key]}
            a, b = unpack(old, key), unpack(new, key)
            assert b[:32] == a[:32] and b[36:54] == a[36:54] and struct.unpack_from("<I", b, 32)[0] == len(b) - 54
            texts = a[54:].decode().split("\0")
            texts[433] = "1～10点发动吸血+1，11点及以上发动吸血+2。" if lang == "chS" else "1～10點發動吸血+1，11點及以上發動吸血+2。"
            assert b[54:].decode().split("\0") == texts
            a, b = unpack(old, item_key), unpack(new, item_key)
            assert b[:32] == a[:32] and b[36:49] == a[36:49] and struct.unpack_from("<I", b, 32)[0] == len(b) - 49
            texts = a[49:].decode().split("\0")
            ranks = dict(zip("1234极", "ⅠⅡⅢⅣ极" if lang == "chS" else "ⅠⅡⅢⅣ極"))
            for ident, (slots, _, points, *_) in craftable.items():
                index = 2 * ident
                texts[index + 1] = texts[index + 1].replace("技能", f"技能 +{points}")
                if ident in localized:
                    stem, rank = texts[index].rstrip("】").rsplit("【", 1)
                    grade = "1234极".index(rank)
                    assert rank_by_id.setdefault(ident, grade) == grade
                    texts[index] = f"{stem}{ranks[rank]}【{slots}】"
                    localized[ident]["name"][lang] = texts[index]
                    localized[ident]["description"][lang] = texts[index + 1]
                else:
                    texts[index] = texts[index].rsplit("【", 1)[0] + f"【{slots}】"
                assert texts[index].endswith(f"【{slots}】") and f" +{points}" in texts[index + 1]
            assert b[49:].decode().split("\0") == texts
            assert len({texts[2 * i] for i in craftable}) == 548
        elif path not in (PATCH, RESIDENT, SMITHY) and not path.startswith(ITEM_DIR):
            assert files[path] == compound[path], path
        if path.endswith(".arc"):
            assert archive_members(files[path]).keys() <= archive_members((game / path).read_bytes()).keys(), path
    length = len(game_text((game / "exefs/main").read_bytes()))
    before, after = (dict(ips_records(src[PATCH], length)) for src in (compound, files))
    assert len(after) == 72 and sum(map(len, after.values())) == 1176 * 4
    assert {k for k in after if after[k] != before[k]} == {0xE0034, LABEL_START}
    assert after[LABEL_START] == dict(ips_records(world[PATCH], length))[LABEL_START]
    assert after[0xE0034] == before[0xE0034][:16] + bytes.fromhex("9fffffea") + before[0xE0034][20:]
    assert before.keys() - after.keys() == {0xE0360, 0x191BE4, 0x192540, 0x6F3DF8, 0x6F90F4, 0x6FA504, 0x6FA7EC,
        0x6FBA28, 0x6FD020, 0x6FD0E0, 0x6FD19C, 0x7054E8, 0x72F2B0, 0x72F890, 0x72FA24, 0x72FBF4}
    old, new = (archive_members(src[RESIDENT]) for src in (compound, files))
    assert set(old) == set(new) == set(TABLES.values())
    for path, key in TABLES.items():
        assert unpack(new, key) == files[path]
        if key != ITEM and path not in (DECO, SKILL):
            assert old[key] == new[key]
    orig = unpack(archive_members((game / RESIDENT).read_bytes()), ITEM)
    extended = unpack(old, ITEM)
    rows = list(table_rows(extended, 0x41AA6666, 3331, ITEM_FORMAT))
    for path in compound:
        if path.startswith(ITEM_DIR):
            manifest = json.loads(compound[path])
            for item in manifest["items"]:
                ident = item["id"]
                if ident != 16000:
                    item["sell_price"], item["buy_price"] = rows[ident][15:17]
                if ident in localized:
                    item.update(localized[ident])
            assert json.loads(files[path]) == manifest, path
    assert unpack(new, ITEM) == orig[:8 + 2977 * 44] + extended[8 + 2977 * 44:len(orig)]
    carry_ids = [i for i in range(2991) if orig[14 + 44 * i] != carry[14 + 44 * i]]
    assert len(carry_ids) == sum(a != b for a, b in zip(carry, orig, strict=True)) == 516
    expected = list(table_rows(world[DECO], 0x41AA6666, 251, "<BBbBb"))
    expected[122:124] = [(1, 69, 10, 0, 0), (2, 69, 15, 0, 0)]
    expected[159:161] = [(1, 86, 10, 0, 0), (2, 86, 15, 0, 0)]
    # Thirteen pairs originally shared a slot cost. Verify both IDs, independent of recipe order.
    for low, high, variants in ((5, 10, (2650, 2652, 2830, 2848, 2864, 2872)),
                               (10, 15, (2644, 2664, 2673, 2675, 2677, 2679, 2681))):
        for ident in variants:
            i = ident - 2638
            t = expected[i][1]
            assert expected[i:i+2] == [(1, t, 10, 0, 0)] * 2
            expected[i:i+2] = [(1, t, low, 0, 0), (2, t, high, 0, 0)]
    assert jewel[:251] == expected
    prior = list(table_rows(unpack(old, TABLES[DECO]), 0x41AA6666, 2863, "<BBbBb"))
    assert sum(bool(t) for _, t, *_ in prior[251:]) == 320
    reduced = {2977, 2980, 2982, 2983, 2985, 2988, 2989}
    for i, (s, t, _, u, q) in enumerate(prior[251:], 251):
        if not t:
            assert jewel[i] == prior[i] == (0, 0, 0, 0, 0)
            continue
        ident = i + 2638
        if ident < 2991:
            points = 5 if ident in reduced else 10
        elif 144 <= t <= 179:
            points = (3, 5, 6, 8, 10)[rank_by_id[ident]]
        elif t in (188, 209, 212, 216):
            points = (5, 10, 15)[rank_by_id[ident]]
        elif t == 222:
            points = (10, 15, 20)[rank_by_id[ident]]
        else:
            points = (3, 6, 10)[rank_by_id[ident]]
        if ident >= 2991 and not 144 <= t <= 179:
            s = rank_by_id[ident] + 1
        assert jewel[i] == (s, t, points, u, q), ident
    trees = list(table_rows(files[SKILL], 0x42080000, 224, "<IB7H"))
    original_trees = list(table_rows(unpack(old, TABLES[SKILL]), 0x42080000, 224, "<IB7H"))
    for tree, low, high in ((188, 310, 355), (212, 337, 338)):
        assert original_trees[tree][-4:] == (low, low, high, high)
        original_trees[tree] = (*original_trees[tree][:-3], high, high, high)
    assert trees == original_trees
    stock = list(table_rows(world[SKILL], 0x42080000, 206, "<IB7H"))
    assert [i for i, row in enumerate(stock) if row != trees[i]] == [69, 86, 90, 188]
    assert not any(any(row[2:5]) for row in trees)
    assert not any((s == 1 and pts == 4) or u or q for s, _, pts, u, q in jewel)
    effects = list(table_rows(files["romfs/nativeNX/table/skillData.skd"], 0x42080000, 356, "<I14B"))
    monsters, monster_ids = monster_items(inputs, files)
    old, new = (archive_members(src[SMITHY]) for src in (compound, files))
    assert old.keys() == new.keys() == {DECO_CREATE}
    prior, recipes = (list(table_rows(unpack(arc, DECO_CREATE), 0x3F800000, 548, RECIPE_FORMAT)) for arc in (old, new))
    assert all(r[1] == 0 for r in recipes)
    assert [b for a, b in zip(prior, recipes, strict=True) if (a[0], 0, *a[2:]) != b] == [
        (3326, 0, 3325, 1, 25423, 2, 21315, 1, 0, 0),
        (3329, 0, 3328, 1, 33353, 2, 33354, 1, 0, 0),
        (3330, 0, 3329, 1, 33356, 1, 966, 1, 0, 0),
    ]
    missing = {i for row in prior for i in row[2::2] if i > 3330} - monster_ids
    assert missing == {41309, 41310, 41366, 41367, 41368}
    external = {i for row in recipes for i in row[2::2] if i > 3330}
    assert external <= monster_ids and len(external) == 41 and sum(max(r[2::2]) > 3330 for r in recipes) == 21
    assert all(str(i).encode() in files["README.txt"] for i in external)
    assert {r[0] for r in recipes} == set(craftable)
    assert len({(t, p) for _, t, p, *_ in craftable.values()}) == 548
    print("ZIP: 185 ascending slot layouts, 180 unchanged Deviant costs, 548 unique skill/point pairs, chS/chT labels, 548 recipes passed")
    assert all(carry[14 + 44 * i] == 99 for i in carry_ids)
    with tempfile.TemporaryDirectory(dir=separate.parent) as tmp:
        nro = Path(tmp) / "mhgu_carry99.nro"
        nro.write_bytes(plugin)
        check_standalone(game, orig, nro, carry_ids)
        arm = check_sdk(game, package.parent, files, extended, carry_ids, nro).cpu
        check_sdk(game, package.parent, files | monsters, extended, carry_ids, nro, monster_ids)
    check_pages(arm, trees, jewel, effects)
    check_thresholds(arm, trees, {row[0] for row in trees if len(set(row[-4:])) == 1})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("inputs", type=Path, help="directory with the original jewel, carry and three monster ZIPs")
    parser.add_argument("package", type=Path)
    parser.add_argument("separate", type=Path, help="standalone Carry99 ZIP")
    args = parser.parse_args()
    verify(args.game, args.inputs, args.package, args.separate)
