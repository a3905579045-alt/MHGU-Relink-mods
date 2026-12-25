"""Verify the free-craft release against the 12/23 base and replay the Series Z skill paths."""
import argparse, csv, hashlib, json, tempfile
from pathlib import Path
from build_jewel_levels import PACKAGE, OUTPUT, LEVEL_IPS, baseline
from build_newtype import BASE, GUARD, smithy_lines
from build_dual import (PATCH, DECO, SKILL, EFFECT, SMITHY, RESIDENT, TABLES, ITEM_DIR,
                        ITEM_PATH, DECO_CREATE, RECIPE_FORMAT, archive_members, messages, unpack)
from verify_newtype import (SDK, PLUGINS, RETIRED, Protected, bloodsuck, check_legacy99, fz, read,
                            rows, series_files, skill_checks, skills, start, upgrade, verify_fz_skills,
                            verify_returns)


def catalog(directory):
    assert list(directory.glob('*.zip')) == [directory/PACKAGE]
    old, files = baseline(), read(directory/PACKAGE)
    assert old.keys() == files.keys() and hashlib.sha256(files[PATCH]).hexdigest() == LEVEL_IPS
    assert files['README.txt'] == (directory/'安装说明.txt').read_bytes()
    notes = files['README.txt'].decode('utf-8-sig')
    assert '等级制正式版・允许免素材' in notes.splitlines()[0] and '限制免素材' not in notes
    assert '(206, 1, 592)' in notes and '二孔 +5' not in notes and '合计 10 点发动' not in notes
    assert b'JewelGuard: free craft compatible' in files[GUARD]
    assert smithy_lines(files, 433) in files[GUARD]
    changed = {PATCH, GUARD, 'README.txt', DECO, SMITHY, RESIDENT}
    sk = rows(files[SKILL], 0x42080000, '<IB7H')
    d, before = [rows(pack[DECO], 0x41aa6666, '<BBbBb') for pack in (files, old)]
    edited = set(range(2977,3255)) | set(range(3289,3331)) | set(range(10044,10151))
    assert [(i,r) for i,r in enumerate(d,2638) if r[1]==206 and not r[3]]==[(10150,(2,206,1,0,0))]
    for i,(row,prev) in enumerate(zip(d,before,strict=True),2638):
        if i not in edited:
            assert row == prev, i
            continue
        size,t,_,hi,q = prev
        rank = size if t == 222 else min(2,size) if t in (188,207,209,212,216) else 1
        assert row == (size,t,rank,hi,q), i
    tables = archive_members(files[RESIDENT])
    assert all(unpack(tables,key)==files[path] for path,key in TABLES.items())
    texts = {}
    for lang in ('chS','chT'):
        for name, allowed in [('skillTypeData',{206,207,216}), ('skillData',{328,329,343,344,592}), ('itemData',edited)]:
            path,key,_,strings = messages(files,lang,name)
            changed.add(path)
            orig = messages(old,lang,name)[3]
            diffs = {i for i,(a,b) in enumerate(zip(orig,strings,strict=True)) if a!=b}
            assert {i//2 for i in diffs}==allowed and all(strings[i] for i in diffs)
            unit = '级' if lang=='chS' else '級'
            if name=='itemData':
                texts[lang] = strings
                assert strings[2*10150].endswith('珠【2】') and f'+1{unit}（上限1）' in strings[2*10150+1]
            else:
                assert all(i%2 for i in diffs)
                assert '1'+unit in strings[2*(206 if name=='skillTypeData' else 592)+1]
    for k,v in files.items():
        if k in changed or v==old[k]:continue
        assert k.startswith(ITEM_DIR), k
        for a,b in zip(json.loads(v)['items'],json.loads(old[k])['items'],strict=True):
            i=a['id']
            if i in edited:
                for lang,lines in texts.items():
                    b['name'][lang],b['description'][lang]=lines[2*i:2*i+2]
            assert a==b,(k,i)
    shop, original = [rows(unpack(archive_members(pack[SMITHY]), DECO_CREATE), 0x3f800000, RECIPE_FORMAT)
                      for pack in (files, old)]
    craft = {r[0] for r in shop}
    dropped = {r[0] for r in original} - craft
    assert len(craft) == len(shop) == 433 and shop[:242]==original[:242]
    assert len(dropped)==41 and {i for i in dropped if d[i-2638][0]!=1}=={3197,3254,3294,3309,10149}
    assert all(any(d[i-2638][1:]==d[j-2638][1:] and d[j-2638][0]==2 for j in craft) for i in dropped)
    assert shop==[(*r[:2],*r[4:],0,0) if r[2] in dropped else r for r in original if r[0] in craft]
    assert sum(r[0] in craft and r[2] in dropped for r in original)==36
    assert all(dropped.isdisjoint(r[2::2]) for r in shop)
    with (directory/'工房与珠子.csv').open(encoding='utf-8-sig') as f:
        assert [int(r[1]) for r in list(csv.reader(f))[1:]]==[r[0] for r in shop]
    with (directory/'技能对照.csv').open(encoding='utf-8-sig') as f:
        assert [int(r[5]) for r in list(csv.reader(f))[1:]]==[e for s in sk for e in s[5:]+s[2:5] if e]
    print('Free-craft release: 251 GU jewels, recipes, IDs, costs, skill/effect tables and combat plugins preserved; 427 converted IDs including two-slot Spirit')
    return files,d,sk,rows(files[EFFECT],0x42080000,'<I14B'),shop


def verify(a):
    files,d,sk,fx,shop=catalog(a.output)
    a.series=a.jewel_levels=True
    a.mhxr='mhxr-monsters-MOD (2)'
    a.mod=a.output/PACKAGE
    nt,legacy=series_files(a,files)
    external=[i['id'] for k,p in nt.items() if k.startswith(ITEM_DIR) for i in json.loads(p.read_bytes())['items']]
    assert len(external)==len(set(external))==408
    assert set(external).isdisjoint(i['id'] for k,b in files.items() if k.startswith(ITEM_DIR) for i in json.loads(b)['items'])
    assert {m for r in shop for m in r[2::2] if m>=3331} <= set(external)
    stock=read(a.base,BASE)
    with tempfile.TemporaryDirectory() as name:
        tmp=Path(name)
        skills(a.game,files,nt,tmp,series=True)
        bloodsuck(a.game,files,nt[SDK],a.inputs/(a.mhxr+'.zip'),tmp,heal_only=True)
        sdk={SDK:nt[SDK].read_bytes()}
        g=skill_checks(a,files|sdk,d,sk,fx,shop,inherited=RETIRED,mhxr=a.mhxr,consumables=fz.IDS)
        ls=0x3480000
        start(g,nt[PLUGINS+'long_sword_extreme.nro'],ls)
        verify_fz_skills.replay(g,stock,files,a.mod,tmp,sk,d,fx,ls=ls)
        if a.inventory:
            class Series(Protected):
                def __init__(self,*args):
                    super().__init__(*args)
                    check_legacy99(self,self.attach(guard),legacy,files[ITEM_PATH])
            guard=upgrade(a.game,stock,files,nt[SDK],tmp)
            verify_returns(a,files|sdk,session=Series,inherited=RETIRED,mhxr=a.mhxr,consumables=fz.IDS)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base',type=Path,help='17:42 MHXR return fix ZIP for upgrade checks')
    parser.add_argument('newtype',type=Path,help='Series Z test set with this build in slot 24')
    parser.add_argument('--game',type=Path,default='local/game')
    parser.add_argument('--inputs',type=Path,default='local/inputs')
    parser.add_argument('--output',type=Path,default=OUTPUT)
    parser.add_argument('--inventory',action='store_true',help='Also run slow SDK save, return and crafting checks')
    verify(parser.parse_args())
