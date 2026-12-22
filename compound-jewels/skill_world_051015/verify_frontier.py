"""Read the published Z tables back and exercise GU with its compound skill filter.
Use the same SDK tests on PYTHONPATH as verify_compat.py.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile

from build_compat import DECO_CREATE, PLUGINS, RECIPE_FORMAT, SMITHY, TABLES, unpack
from build_frontier import BASE, FIRST, MANIFEST, OLD, TITLE, materials, messages
from build_mod import DECO, PATCH, RESIDENT, SKILL, archive_members, table_rows
from verify_compat import replay
from verify_mod import check_pages, check_thresholds


def read(path):
    with zipfile.ZipFile(path) as z:
        assert len(z.namelist()) == len(set(z.namelist())) and not z.testzip()
        return {p: z.read(p) for p in z.namelist()}


def verify(base, package, game, inputs):
    assert hashlib.sha256(base.read_bytes()).hexdigest() == BASE
    old, new = read(base), read(package)
    assert set(new) == set(old) | {MANIFEST}
    assert new['README.txt'].decode('utf-8-sig').startswith(TITLE)
    changed = {PATCH, DECO, RESIDENT, SMITHY, 'README.txt'}
    for lang in ('chS', 'chT'):
        changed.add(messages(new, lang, 'itemData')[0])
    assert {p for p in old if old[p] != new[p]} == changed
    resident = archive_members(new[RESIDENT])
    assert all(unpack(resident, key) == new[p] for p, key in TABLES.items())
    deco = list(table_rows(new[DECO], 0x41AA6666, 3743, '<BBbBb'))
    assert new[DECO][8:8+5*OLD] == old[DECO][8:8+5*OLD]
    raw, current = (unpack(archive_members(f[SMITHY]), DECO_CREATE) for f in (old, new))
    assert current[8:len(raw)] == raw[8:]
    recipes = list(table_rows(current, 0x3F800000, 2065, RECIPE_FORMAT))
    items = json.loads(new[MANIFEST])['items']
    assert [r['id'] for r in items] == list(range(FIRST, 4848))
    assert len(set(r[0] for r in recipes)) == len(recipes)
    known = {r[0] for r in recipes[:548]}
    external = materials(inputs)
    needs_pack = set()
    skills = {}
    for j, (item, row) in enumerate(zip(items, recipes[548:], strict=True)):
        ident = item['id']
        assert row[:2] == (ident, 0)
        mats = [x for x in row[2::2] if x]
        assert len(set(mats)) == len(mats) >= 3
        for x, q in zip(row[2::2], row[3::2]):
            assert not (x or q) or (0 < q <= 99 and (0 < x < 2638 or x in known or x in external)), row
            if x in external or x in needs_pack:
                needs_pack.add(ident)
        known.add(ident)
        primary = deco[OLD+j]
        pairs = [primary]
        for offset, count in ((1517, 1234), (1517+1234, 299)):
            if j < count:
                extra = deco[OLD+offset+j]
                assert not extra[0] and extra[1]
                pairs.append(extra)
        points = {}
        for _, t, p, u, q in pairs:
            for tree, amount in ((t, p), (u, q)):
                if tree or amount:
                    assert 0 < tree < 224 and tree not in points and amount in (3, 5, 6, 10, 15, 20)
                    points[tree] = amount
        slots = primary[0]
        assert 2 <= len(points) <= slots*2 <= 6 and (ident in needs_pack) == (slots == 3)
        assert item['buy_price'] == (0, 600, 1800, 3600)[slots]
        skills[ident] = points
    assert Counter(len(p) for p in skills.values()) == {2:283, 3:486, 4:449, 5:225, 6:74}
    assert len(needs_pack) == 458 and len({tuple(p) for p in skills.values()}) == 1321
    for lang in ('chS', 'chT'):
        labels = messages(new, lang, 'skillTypeData')[3][::2]
        _, _, head, text = messages(new, lang, 'itemData')
        before = messages(old, lang, 'itemData')[3]
        assert text[:2*FIRST] == before[:2*FIRST] and text[2*4848:] == before[2*4848:]
        assert len({text[2*r[0]] for r in recipes}) == len(recipes)
        for item in items:
            i = item['id']
            title, desc = text[2*i:2*i+2]
            assert title == item['name'][lang] and title.endswith(f'【{deco[i-2638][0]}】')
            assert desc == item['description'][lang]
            assert desc.split() == [f'{labels[t]}+{v}' for t, v in skills[i].items()], (i, desc)
    print('ZIP: base preserved, 2065 recipes, inputs, 1517 slot labels and chS/chT skill lists passed')
    g = replay(game, new[PATCH])
    g.inline_hooks = g.inline_hooks | {0xDFE98, 0xE0900}
    with tempfile.TemporaryDirectory(dir=package.parent) as folder:
        path = Path(folder) / 'deathmatch.nro'
        path.write_bytes(new[PLUGINS+path.name])
        ex = g.load(path, 0x9400000, {'forge_log': lambda *_: 0})
        g.run(ex['forge_onLoad'], g.alloc(72))
        g.run(ex['forge_onInit'], 0, 0, 0, 0, count=100000000)
    trees = list(table_rows(new[SKILL], 0x42080000, 224, '<IB7H'))
    effects = list(table_rows(new['romfs/nativeNX/table/skillData.skd'], 0x42080000, 356, '<I14B'))
    check_pages(g.cpu, trees, deco, effects, skills)
    check_thresholds(g.cpu, trees, {row[0] for row in trees if len(set(row[-4:])) == 1})


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('base', type=Path)
    p.add_argument('package', type=Path)
    p.add_argument('--game', type=Path, default='local/game')
    p.add_argument('--inputs', type=Path, default='local/inputs')
    args = p.parse_args()
    verify(args.base, args.package, args.game, args.inputs)
