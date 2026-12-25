//! Temporary Frontier effects for the local GU 1.4 hunter. Never write the equipment or save lists.
#![no_std]
use core::sync::atomic::{AtomicBool, AtomicU8, AtomicU32, Ordering::{Acquire, Relaxed, Release}};
use mhgu_sdk::sync::Shared;

#[allow(dead_code)]
#[rustfmt::skip]
#[path="../../../local/mhgu-mods/plugins/mhgu-sdk-runtime/src/gu.rs"]
mod gu;
use gu::gu;
mod rewards;

static FLAGS: &[u8; 65 * 16] = include_bytes!("../target/fz.bin");
static READY: AtomicBool = AtomicBool::new(false);
static MEAL_READY: AtomicBool = AtomicBool::new(false);
const FRUIT: core::ops::RangeInclusive<u32> = 16101..=16131;
const SONG: core::ops::RangeInclusive<u32> = 16201..=16234;

fn read<T: Copy>(p: u32) -> T {
    unsafe { gu::read(p, 0) }
}
fn write<T>(p: u32, v: T) {
    unsafe { gu::set(p, 0, v) }
}
fn global(p: u32) -> u32 {
    read(forge::mem::text_addr() + p)
}

#[derive(Clone, Copy, Default, PartialEq)]
struct Hunt {
    number: u32,
    actor: u32,
    equip: u32,
    output: u32,
    fruit: u32,
    song: u32,
    attack: i16,
}
static CURRENT: Shared<Option<Hunt>> = Shared::new(None);
static LAST_CUT: Shared<Option<(u32, u32, [u32; 3], u32)>> = Shared::new(None);

fn hunter() -> Option<(u32, u32, u32)> {
    let m = global(0x1885b58);
    let scene = global(0x188ca48);
    if m == 0 || scene == 0 || read::<u8>(m + 40028) != 0 {
        return None;
    }
    let slot = read::<u32>(scene + 48);
    if slot >= 4 {
        return None;
    }
    let actor = read::<u32>(m + 28 + 4 * slot);
    if actor == 0 || read::<u32>(actor + 5068) & 1 == 0 {
        return None;
    }
    let equip = read::<u32>(actor + 5060);
    if equip == 0 || read::<u32>(equip + 332) == 15 {
        return None;
    }
    let output = read::<u32>(equip + 396);
    (output != 0).then_some((actor, equip, output))
}

fn active(h: u32) -> Option<Hunt> {
    CURRENT.with(|s| *s).filter(|s| {
        s.equip + 4 == h && read::<u32>(h + 392) == s.output && read::<u32>(h + 328) != 15
    })
}

fn local_hunt(actor: u32) -> Option<Hunt> {
    CURRENT.with(|r| *r).filter(|s| {
        s.actor == actor
            && read::<u32>(actor + 5060) == s.equip
            && read::<u32>(s.equip + 396) == s.output
            && read::<u32>(actor + 5068) & 1 != 0
    })
}

// The live pouch uses rItemData, not the SDK's private item-box hooks.
fn registered(id: u32) -> bool {
    if matches!(id, 16103 | 16104 | 16212) && !MEAL_READY.load(Relaxed) {
        return false;
    }
    let mgr = global(0x18583a8);
    let table = if mgr == 0 { 0 } else { read::<u32>(mgr + 28) };
    if table == 0 || read::<u32>(table + 108) == 0 {
        return false;
    }
    let row = unsafe { gu!(0x194228, mgr, id) };
    let fruit = FRUIT.contains(&id);
    row != 0
        && read::<u32>(row + 8) == id
        && read::<u16>(row + 16) as u32 == id
        && read::<u8>(row + 14) == 5
        && read::<u16>(row + 20) == if fruit { 0x101 } else { 0 }
        && read::<u8>(row + 24) == if fruit { 8 } else { 36 }
}

fn take_song(pouch: u32) -> u32 {
    let mut song = 0;
    let quantity = |id| unsafe { gu!(0x19c21c, pouch, id) };
    for id in SONG {
        if quantity(id) == 0 {
            continue;
        }
        if song != 0 {
            log::warn!("FZ: multiple songs, none spent");
            return 0;
        }
        song = id;
    }
    if song != 0 {
        let count = quantity(song);
        if !(1..=5).contains(&count) || !registered(song) {
            log::warn!("FZ: invalid song item {song}, none spent");
            return 0;
        }
        unsafe { gu!(0x19b7fc, pouch, song, u32::MAX, 0) };
        if quantity(song) != count - 1 {
            log::warn!("FZ: song not consumed");
            return 0;
        }
        log::info!("FZ: song {song}");
    }
    song
}

fn bonus(s: Hunt, quest: u32) -> i16 {
    let song = match s.song {
        16209 => {
            let m = global(0x1885b58);
            let area = read::<u8>(s.actor + 4180);
            let company = (0..4).any(|n| {
                let other = read::<u32>(m + 28 + n * 4);
                other != 0 && other != s.actor && read::<u8>(other + 4180) == area
            });
            if company { 0 } else { 100 }
        }
        16234 => 50,
        _ => 0,
    };
    song + match s.fruit {
        16129 => 15,
        16131 => {
            let clock = global(0x2126764);
            if clock == 0 {
                return song;
            }
            let fps = read::<f32>(clock + 56) as u32;
            if !(1..=240).contains(&fps) {
                return song;
            }
            let limit = unsafe { gu!(0x3a5364, quest) };
            let elapsed = limit.saturating_sub(read::<u32>(quest + 28)) / (60 * fps);
            match elapsed {
                0..=14 => 0,
                15..=19 => 25,
                20..=24 => 50,
                25..=29 => 100,
                30..=34 => 150,
                _ => 200,
            }
        }
        _ => 0,
    }
}

fn refresh(e: u32) {
    unsafe { gu!(0x26fc24, e) };
}

fn apply(mut s: Hunt, quest: u32) {
    s.attack = bonus(s, quest);
    let old = CURRENT.with(|r| r.replace(s));
    if old != Some(s)
        && (s.song != 0
            || s.fruit != 0
            || old.is_some_and(|r| r.equip == s.equip && (r.song != 0 || r.fruit != 0)))
    {
        refresh(s.equip);
    }
}

// Verify all three live callbacks before reading either private gauge layout.
fn extreme_ls() -> Option<(u32, bool)> {
    let hit = global(0x119f578);
    let modern = hit & 0xffff == 0x5478;
    let (offsets, id, size) = if modern {
        ([0x15478, 0x152c8, 0x13030], [0x1cda4a05, 0x4ddc0e09, 0xdf06fa54, 0xf6d95eca, 0xb4ce79ca], 0x3d000)
    } else {
        ([0x8768, 0xb7ec, 0x8618], [0xd980921d, 0xa3989f49, 0x1b2b16e3, 0x96540adf, 0x2bdb79fa], 0x37000)
    };
    let base = hit.checked_sub(offsets[0])?;
    if base & 0xffff != 0 || !(0x03200000..=0x03e00000-size).contains(&base)
        && !(0xf0100000..=0xf8100000-size).contains(&base) {
        return None;
    }
    for (site, off) in [0x119f574, 0x119ed98, 0x119ee7c].into_iter().zip(offsets) {
        if global(site) != 0xe51ff004 || global(site + 4) != base + off {
            return None;
        }
    }
    let layout = if modern {
        read::<u32>(base + 0xa678) == 0x2f898 && read::<u32>(base + 0x1589c) == 0x24778
    } else {
        read::<u32>(base + 0x5a88) == 0x2f600 && read::<u32>(base + 0x8bac) == 0x2c840
    };
    (layout && read::<[u32; 5]>(base + 0x40) == id).then_some((base, modern))
}

fn try_lock(addr: u32, f: impl FnOnce() -> Option<()>) -> Option<()> {
    let lock = unsafe { AtomicU8::from_ptr(addr as *mut u8) };
    lock.compare_exchange(0, 1, Acquire, Relaxed).ok()?;
    let result = f();
    lock.store(0, Release);
    result
}

// 1439 keys each of four gauges by a HunterParty token. Use its resolver
// and lock order; skip a busy frame rather than touching another player's bar.
fn party_cut(base: u32, s: Hunt) -> Option<()> {
    let resolve: unsafe extern "C" fn(*mut [u32; 3], u32) = unsafe { core::mem::transmute(base + 0x26610) };
    let mut token = [0, 0, 0xff00];
    unsafe { resolve(&mut token, s.actor) };
    token[2] &= 0xffff;
    let slot = token[2] & 255;
    if slot >= 4 || token[0] != s.actor || token[2] >> 8 != 1 {
        return None;
    }
    let owner = base + 0x39ea8 + slot * 44;
    try_lock(owner + 40, || try_lock(owner + 12, || {
        if read::<u32>(owner + 16) != 1 || read::<u32>(owner) != token[0]
            || read::<u32>(owner + 4) != token[1] || read::<u16>(owner + 8) != token[2] as u16 {
            return None;
        }
        boost_cut(s, token, owner + 20, owner + 28, || true);
        Some(())
    }))
}

fn spirit(s: Hunt) {
    static WARNED: AtomicBool = AtomicBool::new(false);
    if read::<u8>(s.equip + 1236) != 7 || read::<i16>(s.actor + 5078) <= 0
        || unsafe { gu!(0x2864c4, s.actor, 592) } == 0 {
        LAST_CUT.with(Option::take);
        return;
    }
    let Some((base, modern)) = extreme_ls() else {
        LAST_CUT.with(Option::take);
        if !WARNED.swap(true, Relaxed) {
            log::warn!("FZ: Extreme LS mismatch; cut bonus disabled");
        }
        return;
    };
    if modern {
        if party_cut(base, s).is_none() {
            LAST_CUT.with(Option::take);
        }
    } else {
        let owner = unsafe { AtomicU32::from_ptr((base + 0x35018) as *mut u32) };
        boost_cut(s, [0; 3], base + 0x3500c, base + 0x35010, || owner.load(Relaxed) == s.actor);
    }
}

fn boost_cut(s: Hunt, token: [u32; 3], addr: u32, flash: u32, owned: impl Fn() -> bool) {
    static APPLIED: AtomicBool = AtomicBool::new(false);
    let cut = unsafe { AtomicU32::from_ptr(addr as *mut u32) };
    LAST_CUT.with(|last| {
        let now = cut.load(Relaxed);
        if !owned() || now > 850 {
            *last = None;
            return;
        }
        // shortcut: sample net gains per frame; use a weapon event if a release and hit ever share a frame.
        let prev = last.replace((s.actor, s.equip, token, now));
        if let Some((a, e, t, old)) = prev && (a, e, t) == (s.actor, s.equip, token) && old < now && now < 850 {
            let next = (now + (now - old)).min(850);
            if owned() && cut.compare_exchange(now, next, Relaxed, Relaxed).is_ok() {
                *last = Some((a, e, token, next));
                if next == 850 {
                    unsafe { AtomicU32::from_ptr(flash as *mut u32) }.store(60f32.to_bits(), Relaxed);
                }
                if !APPLIED.swap(true, Relaxed) {
                    log::info!("FZ: Extreme LS cut x2: {old} -> {now} -> {next}");
                }
            }
        }
    });
}

#[unsafe(no_mangle)]
pub extern "C" fn forge_onUpdate(_: f32) {
    if !READY.load(Relaxed) {
        return;
    }
    let hunt = update();
    if option_env!("MHGU_SPIRIT").is_some() {
        if let Some(s) = hunt {
            spirit(s);
        } else {
            LAST_CUT.with(Option::take);
        }
    }
}

fn update() -> Option<Hunt> {
    let scene = global(0x188ca48);
    if scene == 0 {
        return None;
    }
    match read::<u32>(scene + 28) {
        2..=4 => {
            // Pointers from the previous scene may already be dead. Only rebuild a still-live holder.
            if let Some(s) = CURRENT.with(Option::take)
                && (s.fruit != 0 || s.song != 0)
                && let Some((_, e, out)) = hunter()
                && s.equip == e
                && s.output == out
            {
                refresh(e);
            }
            return None;
        }
        5 | 6 | 8 => (),
        _ => return None,
    }
    let quest = global(0x188ad90);
    let pouch = global(0x18584b8);
    if quest == 0 || pouch == 0 || read::<u8>(quest + 80) != 2 {
        return None;
    }
    let desc = read::<u32>(quest + 164);
    if desc == 0 {
        return None;
    }
    let number = read::<u32>(desc + 8);
    if number == 0 {
        return None;
    }
    let (actor, equip, output) = hunter()?;
    let mut s = CURRENT
        .with(|r| *r)
        .filter(|r| r.number == number)
        .unwrap_or_else(|| {
            if option_env!("MHGU_SPIRIT").is_some() {
                LAST_CUT.with(Option::take);
            }
            // Iceborne ranks can share a GU battle ID. Include tree and points before the song.
            let mut gear = [(0u16, 0i8, 0u16); 30];
            let mut n = 0;
            for row in &mut gear {
                let fx = read::<u16>(output + 928 + 2 * n);
                if fx == 0 {
                    break;
                }
                *row = (read(output + 6 + 12 * n), read(output + 15 + 12 * n), fx);
                n += 1;
            }
            log::info!("FZ: quest={number} gear={:?}", &gear[..n as usize]);
            Hunt {
                number,
                song: take_song(pouch),
                ..Hunt::default()
            }
        });
    s.actor = actor;
    s.equip = equip;
    s.output = output;
    // GU resets this rate on action changes. Do not multiply a paused or already modified rate.
    if s.song == 16201 && gathering(actor) && read::<f32>(actor + 5296) == 1.0 {
        write(actor + 5296, 1.5f32);
    }
    apply(s, quest);
    Some(s)
}

// The item wheel's native switch rejects IDs past its last DLC item. Keep both GU gates
// and select the seed action; the caller retains the actual ID for the later debit.
#[forge::hook(offset = 0x2f80f8)]
unsafe fn action(
    actor: u32,
    group: u32,
    motion: u32,
    arg: u32,
    angle: u32,
    id: u32,
    slot: u32,
    target: u32,
) -> u32 {
    if !FRUIT.contains(&id) {
        return original!(actor, group, motion, arg, angle, id, slot, target);
    }
    write(group, 255u16);
    write(motion, 255u16);
    let mut extra = 0u32;
    if local_hunt(actor).is_none()
        || !registered(id)
        || unsafe { gu!(0x28813c, actor, id) } as i32 <= 0
        // Unknown IDs skip the food restrictions in GU. Check as a Might Seed, never debit one.
        || unsafe { gu!(0x2f9238, actor, 303, (&mut extra as *mut u32) as u32) } == 0
    {
        return 0;
    }
    write(group, 1u16);
    write(
        motion,
        if unsafe { gu!(0x282f58, actor, 0, 0x4000, 0) } != 0 {
            109u16
        } else {
            85u16
        },
    );
    1
}

#[forge::hook(offset = 0x2fafc4)]
unsafe fn eaten(actor: u32) -> u32 {
    let id = read::<u16>(actor + 9504) as u32;
    if !FRUIT.contains(&id) {
        return original!(actor);
    }
    let candidate = local_hunt(actor);
    let held =
        candidate.is_some() && registered(id) && unsafe { gu!(0x28813c, actor, id) } as i32 > 0;
    let ret = original!(actor); // GU consumes the fruit here, including the existing Free Meal roll.
    if held
        && let Some(mut s) = candidate
        && hunter() == Some((s.actor, s.equip, s.output))
    {
        let quest = global(0x188ad90);
        if quest != 0 && read::<u8>(quest + 80) == 2 {
            s.fruit = id;
            apply(s, quest);
            log::info!("FZ: fruit {id}");
        }
    }
    ret
}

fn has(out: u32, fx: u32) -> bool {
    read::<u8>(out + 988 + fx / 8) & (1 << (fx % 8)) != 0
}
fn set(out: u32, fx: u32, enable: bool) {
    let p = out + 988 + fx / 8;
    let bit = 1u8 << (fx % 8);
    let value = read::<u8>(p);
    write(p, if enable { value | bit } else { value & !bit });
}

// GU rebuilds the bitmap from equipment first. Do not insert temporary rows into the 30 slots.
#[forge::hook(offset = 0xdf824)]
unsafe fn skills(h: u32, weapon: u32, equip: u32) -> u32 {
    // The 30-slot patch routes the weapon filter here too (4D0720: r0=0, r2=cEquip).
    let ret = original!(h, weapon, equip);
    if let Some(s) = active(if h == 0 { equip + 4 } else { h }) {
        let out = s.output;
        for id in [s.song, s.fruit] {
            let index = match id {
                16101..=16131 => id - 16101,
                16201..=16234 => 31 + id - 16201,
                _ => continue,
            };
            let row = read::<[u16; 8]>(FLAGS.as_ptr() as u32 + 16 * index);
            for key in row {
                let fx = key as u32;
                if fx == 0 {
                    break;
                }
                if (fx == 84 && has(out, 83))
                    || (fx == 253 && (has(out, 251) || has(out, 252)))
                    || (fx == 224 && has(out, 221))
                    || (fx == 236 && has(out, 235))
                {
                    continue;
                }
                if matches!(fx, 7 | 10 | 12 | 61 | 64 | 67 | 70 | 73)
                    || matches!(fx, 156 | 163 | 168 | 213 | 221 | 227 | 251 | 258)
                {
                    set(out, fx + 1, false);
                }
                if fx == 251 {
                    set(out, 253, false);
                }
                if matches!(fx, 338 | 344) {
                    set(out, fx - 1, false);
                }
                set(out, fx, true);
            }
        }
    }
    ret
}

// Use GU's own recovery timer and +10% meal branch, without editing the meal or loadout.
#[forge::hook(offset = 0x2864d4)]
unsafe fn meal(actor: u32, id: u32) -> u32 {
    let ret = original!(actor, id);
    if matches!(id, 13 | 28)
        && let Some(s) = local_hunt(actor)
        && ((id == 28 && s.fruit == 16104)
            || (id == 13 && (s.fruit == 16103 || s.song == 16212) && !has(s.output, 235)))
    {
        return 1;
    }
    ret
}

fn gathering(actor: u32) -> bool {
    read::<u16>(actor + 9478) == 1
        && matches!(read::<u16>(actor + 9482), 77 | 78 | 81..=84 | 209..=214)
}

#[forge::hook(offset = 0x2f4ee0)]
unsafe fn steady(actor: u32) -> u32 {
    let ret = original!(actor);
    if local_hunt(actor).is_some_and(|s| s.song == 16208)
        && (gathering(actor)
            || (read::<u16>(actor + 9478) == 1
                && matches!(read::<u16>(actor + 9482), 85..=87 | 90 | 109 | 110 | 312)))
    {
        return 1;
    }
    ret
}

// Rewards query the village holder rather than the battle copy. No temporary flag is stored there.
#[forge::hook(offset = 0xe0da0)]
unsafe fn query(h: u32, fx: u32) -> u32 {
    if matches!(fx, 251 | 253 | 258)
        && h == global(0x1885b58) + 128
        && CURRENT.with(|s| {
            s.is_some_and(|r| match fx {
                251 => r.song == 16215,
                253 => r.song == 16214,
                _ => r.fruit == 16110,
            })
        })
    {
        return 1;
    }
    original!(h, fx)
}

fn add(h: u32, offset: u32, n: i16, cap: i16) {
    let old = read::<i16>(h + offset);
    let new = old.saturating_add(n).min(cap);
    if new > old {
        write(h + offset, new);
        write(h + 932 + (offset - 820) * 2, 1u32);
    }
}

// Hunter affinity is calculated last, after GU has rebuilt raw, defense and resistances.
#[forge::hook(offset = 0xe3ff8)]
unsafe fn stats(h: u32, actor: u32) -> u32 {
    let ret = original!(h, actor);
    if let Some(s) = active(h) {
        add(h, 826, s.attack, 1600);
        if s.song == 16218 {
            add(h, 828, 100, 100);
        }
        match s.fruit {
            16102 => add(h, 838, 120, 2000),
            16128 => add(h, 838, 90, 2000),
            16130 => add(h, 838, 50, 2000),
            16106 => {
                for i in 0..5 {
                    add(h, 840 + i * 2, 20, 100)
                }
            }
            16111 => add(h, 840, 30, 100),
            16112 => add(h, 842, 30, 100),
            16113 => add(h, 848, 30, 100),
            16116 => add(h, 844, 30, 100),
            16117 => add(h, 846, 30, 100),
            _ => (),
        }
    }
    ret
}

// The Iceborne patch removed GU's negative hunger branch. Add one normal timer step,
// never duplicate heat penalties or override immunity, a paused timer or a reset.
#[forge::hook(offset = 0x2a59e0)]
unsafe fn hunger(actor: u32) -> u32 {
    let before = read::<f32>(actor + 5096);
    let ret = original!(actor);
    if let Some(s) = local_hunt(actor)
        && s.fruit == 16107
        && ![221, 271, 289].iter().any(|&fx| has(s.output, fx))
    {
        let after = read::<f32>(actor + 5096);
        if after > 0.0 && after < before {
            write(actor + 5096, (after - read::<f32>(actor + 28)).max(0.0));
        }
    }
    ret
}

#[forge::entry]
fn start() {
    let base = forge::mem::text_addr();
    let entry = [
        (action::OFFSET, [0xe92d47f0u32, 0xe24dd008]),
        (eaten::OFFSET, [0xe92d41f0, 0xed2d8b02]),
        (skills::OFFSET, [0xe92d4ff0, 0xe24dd02c]),
        (query::OFFSET, [0xe5900188, 0xe3500000]),
        (stats::OFFSET, [0xe92d41f0, 0xed2d8b04]),
        (hunger::OFFSET, [0xe92d4070, 0xed2d8b04]),
        (steady::OFFSET, [0xe92d4070, 0xe1a04000]),
    ];
    // GU 1.4: the water runtime wraps meal, MHXR wraps stats and steady.
    let chain = |off, [head, target]: [u32; 2]| {
        let tail = match off {
            stats::OFFSET => [0xe1a05001, 0xe3a01001],
            steady::OFFSET => [0xe3020749, 0xe1a06004],
            meal::OFFSET => [0xeaffa64b, 0xe30123c4],
            _ => return false,
        };
        if head == 0xe51ff004
            && target & 3 == 0
            && matches!(target, 0x03200000..0x03e00000 | 0xf0100000..0xf8100000)
            && tail == read::<[u32; 2]>(base + off + 8)
        {
            log::info!("FZ: chaining main+{off:x} -> {target:08x}");
            return true;
        }
        false
    };
    let installed = |off, prev| {
        let now = read::<[u32; 2]>(base + off);
        now[0] == 0xe51ff004 && now != prev
    };
    let before = entry.map(|(off, _)| read::<[u32; 2]>(base + off));
    for ((off, insn), [head, target]) in entry.into_iter().zip(before) {
        if [head, target] != insn && !chain(off, [head, target]) {
            log::warn!("FZ: incompatible main+{off:x}: {head:08x} {target:08x}; disabled");
            return;
        }
    }
    forge::install_hook!(base, skills);
    forge::install_hook!(base, stats);
    forge::install_hook!(base, query);
    forge::install_hook!(base, hunger);
    forge::install_hook!(base, steady);
    forge::install_hook!(base, eaten);
    forge::install_hook!(base, action);
    if !entry
        .into_iter()
        .zip(before)
        .all(|((off, _), prev)| installed(off, prev))
    {
        log::warn!("FZ: incomplete hooks; fruit and song disabled");
        return;
    }
    // A meal-only conflict must not disable unrelated items or spend the three affected ones.
    let prev = read::<[u32; 2]>(base + meal::OFFSET);
    if prev == [0xe30123c4, 0xe7900002] || chain(meal::OFFSET, prev) {
        forge::install_hook!(base, meal);
        MEAL_READY.store(installed(meal::OFFSET, prev), Relaxed);
    }
    if !MEAL_READY.load(Relaxed) {
        log::warn!("FZ: meal hook unavailable; 16103, 16104, 16212 disabled");
    }
    READY.store(true, Relaxed);
    if option_env!("MHGU_SPIRIT").is_some() {
        rewards::install(base);
    }
    log::info!("FZ: fruit and song ready");
}
