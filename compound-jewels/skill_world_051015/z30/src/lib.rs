#![no_std]

use core::ptr::{read_unaligned, write_unaligned};
use core::sync::atomic::{AtomicU32, Ordering::Relaxed};
use mhgu_sdk::weapon::{EquippedWeapon, registry::WeaponRegistry};

// No retained pointers are dereferenced. Events and stat queries each supply a live actor.
static OWNER: AtomicU32 = AtomicU32::new(0);
static RUSH: AtomicU32 = AtomicU32::new(0);
static EVADE: AtomicU32 = AtomicU32::new(0);
static VOLTS: AtomicU32 = AtomicU32::new(0);
static THUNDER: AtomicU32 = AtomicU32::new(0);
static RIPOSTE: AtomicU32 = AtomicU32::new(0);
static LION: AtomicU32 = AtomicU32::new(0);
static CHAIN: AtomicU32 = AtomicU32::new(0);
static LOADOUT: AtomicU32 = AtomicU32::new(0);
const TIMED: u32 = 0x37;
// Relink passes GU's frame step (2 at 30 fps, 1 at 60 fps), not seconds.
const SECOND: u32 = 60 * 256;

unsafe fn read<T: Copy>(p: u32) -> T {
    unsafe { read_unaligned(p as *const T) }
}
fn reset() {
    for v in [
        &OWNER, &RUSH, &EVADE, &VOLTS, &THUNDER, &RIPOSTE, &LION, &CHAIN,
    ] {
        v.store(0, Relaxed);
    }
}
#[unsafe(no_mangle)]
pub extern "C" fn forge_onUpdate(step: f32) {
    let actor = OWNER.load(Relaxed);
    if actor == 0 {
        return;
    }
    if !hunters().contains(&actor) {
        reset();
        return;
    }
    let elapsed = (step * 256.0 + 0.5) as u32;
    for timer in [&EVADE, &THUNDER, &RIPOSTE, &CHAIN] {
        let t = timer.load(Relaxed);
        if t != 0 {
            timer.store(t.saturating_sub(elapsed), Relaxed);
        }
    }
    if CHAIN.load(Relaxed) == 0 {
        LION.store(0, Relaxed);
    }
}

// Only the compacted active list is authoritative, never the preview candidate array.
unsafe fn flags(holder: u32) -> u32 {
    let out = unsafe { read::<u32>(holder + 392) };
    if out == 0 {
        return 0;
    }
    let mut set = 0u32;
    for i in 0..30 {
        let skill = unsafe { read::<u16>(out + 928 + 2 * i) };
        if skill == 0 {
            break;
        }
        if (356..384).contains(&skill) {
            set |= 1 << (skill - 356);
        }
    }
    set
}
fn local(p: u32) -> bool {
    p != 0 && unsafe { read::<u32>(p + 5068) } & 9 == 1
}
fn loadout(e: u32, skills: u32) -> u32 {
    (skills & TIMED) | ((unsafe { read::<u8>(e + 1236) } as u32) << 8)
}
fn event(p: u32, kind: u8) {
    if !local(p) {
        return;
    }
    let e = unsafe { read::<u32>(p + 5060) };
    if e == 0 {
        return;
    }
    let skills = unsafe { flags(e + 4) };
    if skills & TIMED == 0 || unsafe { read::<i16>(p + 5078) } <= 0 {
        reset();
        return;
    }
    let gear = loadout(e, skills);
    if OWNER.load(Relaxed) != p || LOADOUT.load(Relaxed) != gear {
        reset();
        LOADOUT.store(gear, Relaxed);
        OWNER.store(p, Relaxed);
    }
    if skills & 1 != 0 && kind != 1 {
        RUSH.store((RUSH.load(Relaxed) + 1).min(6), Relaxed);
    }
    if skills & 2 != 0 && kind == 1 {
        let sec = match unsafe { read::<u8>(e + 1236) } {
            1 | 11 => 14,
            4 => 24,
            _ => 19,
        };
        EVADE.store(sec * SECOND, Relaxed);
    }
    if skills & 4 != 0 && kind != 2 && THUNDER.load(Relaxed) == 0 {
        let charge = VOLTS.load(Relaxed) + if kind == 1 { 3 } else { 1 };
        if charge >= 8 {
            THUNDER.store(20 * SECOND, Relaxed);
            VOLTS.store(0, Relaxed);
        } else {
            VOLTS.store(charge, Relaxed);
        }
    }
    if skills & 16 != 0 {
        let prev = LION.load(Relaxed);
        if (kind == 0) == (prev % 2 == 0) {
            LION.store((prev + 1).min(6), Relaxed);
        }
        CHAIN.store(6 * SECOND, Relaxed);
    }
    if skills & 32 != 0 && kind == 2 {
        RIPOSTE.store(3 * SECOND, Relaxed);
    }
}

#[forge::hook(offset = 0x172a90)]
unsafe fn connected(hit: u32, p: u32) {
    original!(hit, p);
    event(p, 0);
}
#[forge::hook(offset = 0xde524)]
unsafe fn evaded(p: u32, id: u32) -> u32 {
    if id == 95 {
        event(p, 1);
    }
    original!(p, id)
}
#[forge::hook(offset = 0xde5c0)]
unsafe fn guarded(p: u32) {
    event(p, 2);
}

// Same four hunter slots as MHGU SDK Roster. Ignore Palicoes, fail closed without the player.
fn hunters() -> [u32; 4] {
    let mgr = unsafe { read::<u32>(forge::mem::text_addr() + 0x1885b58) };
    if mgr == 0 {
        return [0; 4];
    }
    unsafe { read::<[u32; 4]>(mgr + 28) }
}
// WPN9 reports the local selection, never an arbitrary preview or a peer's weapon.
unsafe fn local_weapon(e: u32) -> Option<EquippedWeapon> {
    let b = forge::mem::text_addr();
    unsafe {
        let mgr = read::<u32>(b + 0x1885b58);
        let scene = read::<u32>(b + 0x188ca48);
        if mgr == 0 || scene == 0 || e == 0 || read::<u8>(mgr + 40028) != 0 {
            return None;
        }
        let slot = read::<u32>(scene + 48);
        if slot >= 4 {
            return None;
        }
        let actor = read::<u32>(mgr + 28 + 4 * slot);
        if e != mgr + 124
            && e != mgr + 7004 + 1376 * slot
            && (actor == 0 || read::<u32>(actor + 5060) != e)
        {
            return None;
        }
    }
    WeaponRegistry::current()?.equipped()
}
#[forge::hook(offset = 0xde5ac)]
unsafe fn applicable(m: u32, member: u32, e: u32, id: u32) -> u32 {
    if matches!(id, 368..=378 | 380..=381) {
        if let Some(EquippedWeapon::Custom(w)) = unsafe { local_weapon(e) } {
            return matches!((id, w.get()), (380, 16) | (381, 17)) as u32;
        }
        if id >= 380 {
            return 0;
        }
    }
    original!(m, member, e, id)
}
// Only adjust the local physical channel. Never change a monster's shared hitzone row.
#[forge::hook(offset = 0x6f2ea4)]
unsafe fn adaptive(p: u32, row: u32, old: u32, weights: u32) -> u32 {
    if row == 0
        || old == 0
        || !hunters().contains(&p)
        || !local(p)
        || unsafe { read::<i16>(p + 5078) } < 100
    {
        return old;
    }
    let e = unsafe { read::<u32>(p + 5060) };
    if e == 0 {
        return old;
    }
    let high = match unsafe { flags(e + 4) } >> 26 {
        0 => return old,
        1 => false,
        _ => true,
    };
    let [cut, blunt, shot] = unsafe { read::<[u8; 3]>(row) }.map(u32::from);
    if weights == u32::MAX {
        return old.max(cut.max(blunt) * if high { 72 } else { 64 } / 100);
    }
    let a = cut * (weights & 255);
    let b = blunt * ((weights >> 8) & 255);
    let other = shot.max(if a > b { blunt } else { cut }) * if high { 81 } else { 72 };
    let base = a.max(b);
    if base == 0 || other <= base {
        return old;
    }
    // Retain GU's existing per-monster physical modifiers and damage type.
    (f32::from_bits(old) * (other as f32 / base as f32)).to_bits()
}
unsafe fn bonus(holder: u32, p: u32, affinity: bool) -> i32 {
    let mask = unsafe { flags(holder) };
    let has = |id: u32| mask & (1u32 << (id - 356)) != 0;
    let owner = p != 0 && OWNER.load(Relaxed) == p;
    let solo = p != 0 && has(379) && {
        let peers = hunters();
        peers.contains(&p)
            && peers.iter().all(|&a| {
                a == 0
                    || a == p
                    || unsafe { mhgu_sdk::hunter::area(a) != mhgu_sdk::hunter::area(p) }
            })
    };
    let live = (owner || solo)
        && local(p)
        && unsafe { read::<u32>(p + 5060) }.wrapping_add(4) == holder
        && unsafe { read::<i16>(p + 5078) } > 0;
    let mine = live && owner && loadout(holder - 4, mask) == LOADOUT.load(Relaxed);
    if owner && !mine {
        reset();
    }
    if mask == 0 {
        return 0;
    }
    if mine && unsafe { read::<u8>(p + 0x2749) } & 1 == 0 {
        RUSH.store(0, Relaxed);
    }
    let stage = if mine && has(360) {
        LION.load(Relaxed) as i32 / 2
    } else {
        0
    };
    if affinity {
        if has(359) {
            return 100;
        }
        return stage * 5
            + if has(367) {
                20
            } else if has(366) {
                10
            } else if has(365) {
                5
            } else {
                0
            };
    }
    let mut add = stage * 10;
    if has(359) || has(362) || has(363) || has(364) {
        let out = unsafe { read::<u32>(holder + 392) };
        let bits = unsafe { read::<u32>(out + 988) };
        let old = if bits & (1 << 29) != 0 {
            20
        } else if bits & (1 << 30) != 0 {
            15
        } else if bits & (1 << 31) != 0 {
            10
        } else {
            0
        };
        add += if has(359) || has(364) {
            50
        } else if has(363) {
            35
        } else {
            20
        } - old;
    }
    if mask & (0x7ff << 12) != 0 || has(380) || has(381) {
        add += 30;
    }
    if live && solo {
        add += 100;
    }
    if mine {
        if has(356) {
            add += match RUSH.load(Relaxed) {
                0 => 0,
                1..=2 => 10,
                3..=5 => 20,
                _ => 30,
            };
        }
        if has(357) && EVADE.load(Relaxed) > 0 {
            add += 100;
        }
        if has(358) && THUNDER.load(Relaxed) > 0 {
            add += 30;
        }
        if has(361) && RIPOSTE.load(Relaxed) > 0 {
            add += 24;
        }
    }
    add
}
unsafe fn finish(h: u32, p: u32, base: u32, aff: bool) {
    let extra = unsafe { bonus(h, p, aff) };
    if extra == 0 {
        return;
    }
    let (field, color, cap) = if aff {
        (828, 948, 100)
    } else {
        (826, 944, 1600)
    };
    let old = unsafe { read::<i16>(h + field) } as i32;
    let val = (old + extra).min(cap);
    unsafe {
        write_unaligned((h + field) as *mut i16, val as i16);
        write_unaligned(
            (h + color) as *mut u32,
            if val > base as i32 {
                1
            } else if val < base as i32 {
                2
            } else {
                0
            },
        );
    }
}
#[forge::hook(offset = 0xe23c8)]
unsafe fn attack(h: u32, p: u32, a: u32, b: u32) -> u32 {
    let base = original!(h, p, a, b);
    unsafe {
        finish(h, p, base, false);
    }
    base
}
#[forge::hook(offset = 0xe3ff8)]
unsafe fn affinity(h: u32, p: u32) -> u32 {
    let base = original!(h, p);
    unsafe {
        finish(h, p, base, true);
    }
    base
}
#[forge::entry]
fn start() {
    let b = forge::mem::text_addr();
    for (off, a, c) in [
        (0x172a90, 0xe92d4010, 0xe1a04001),
        (0xde524, 0xe92d4010, 0xe1a04000),
        (0xde5ac, 0xe92d4010, 0xe1a04000),
        (0xde5c0, 0xe92d4010, 0xe1a04000),
        (0x6f2ea4, 0xe92d4010, 0xe1a04000),
        (0xe23c8, 0xe92d4ff0, 0xe24dd004),
        (0xe3ff8, 0xe92d41f0, 0xed2d8b04),
    ] {
        if unsafe { read::<[u32; 2]>(b + off) } != [a, c] {
            log::error!("Z30: wrong main or overlapping plugin, stat hooks not installed");
            return;
        }
    }
    forge::install_hook!(b, connected);
    forge::install_hook!(b, evaded);
    forge::install_hook!(b, applicable);
    forge::install_hook!(b, guarded);
    forge::install_hook!(b, adaptive);
    forge::install_hook!(b, attack);
    forge::install_hook!(b, affinity);
    log::info!("Z30: hit / dodge / guard / weapon / attack / affinity ready");
}
