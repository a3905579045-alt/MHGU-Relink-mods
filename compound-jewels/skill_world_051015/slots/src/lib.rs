#![no_std]
extern crate alloc;
use core::{
    ptr::{read_unaligned, write_unaligned},
    sync::atomic::{AtomicBool, Ordering::Relaxed},
};
use mhgu_sdk::sync::Shared;
mod save;
mod ui;

const START: u16 = 6098;
const CAT: u16 = 9588;
const CUFFS: usize = 3318;
const COUNT: usize = CUFFS + 456;
static DATA: &[u8] = include_bytes!("../catalog.bin");
type Boards = [u16; 9];
static ACTIVE: Shared<Boards> = Shared::new([0; 9]);
static READY: AtomicBool = AtomicBool::new(false);

fn index(id: u16) -> Option<usize> {
    match id {
        6098..=9415 => Some((id - START) as usize),
        9588..=10043 => Some(CUFFS + (id - CAT) as usize),
        _ => None,
    }
}
fn id_for(i: usize) -> u16 {
    if i < CUFFS {
        START + i as u16
    } else {
        CAT + (i - CUFFS) as u16
    }
}
fn entry(id: u16) -> &'static [u8] {
    let i = index(id).unwrap() * 18;
    &DATA[i..i + 18]
}
fn effects(id: u16) -> impl Iterator<Item = (u8, u8)> {
    let data = entry(id);
    data[2..2 + 2 * data[1] as usize]
        .chunks_exact(2)
        .map(|v| (v[0], v[1]))
}
fn cost(board: &[u16]) -> u8 {
    board
        .iter()
        .filter(|&&id| id != 0)
        .map(|&id| entry(id)[0])
        .sum()
}
fn valid(ids: &Boards) -> bool {
    ids.iter()
        .enumerate()
        .all(|(i, &id)| id == 0 || index(id).is_some_and(|x| (x < CUFFS) == (i < 3)))
        && ids.chunks_exact(3).all(|b| cost(b) <= 3)
}

// All pointers below are borrowed for the current GU callback only.
fn read<T: Copy>(p: u32) -> T {
    unsafe { read_unaligned(p as *const T) }
}
fn write<T>(p: u32, v: T) {
    unsafe { write_unaligned(p as *mut T, v) }
}
fn base() -> u32 {
    forge::mem::text_addr()
}
fn global(off: u32) -> u32 {
    read(base() + off)
}
fn local() -> Option<(u32, u32, u32)> {
    let m = global(0x1885b58);
    let scene = global(0x188ca48);
    if m == 0 || scene == 0 || read::<u8>(m + 40028) != 0 {
        return None;
    }
    let slot = read::<u32>(scene + 48);
    if slot >= 4 {
        return None;
    }
    let actor = read::<u32>(m + 28 + slot * 4);
    let e = if actor != 0 {
        read::<u32>(actor + 5060)
    } else {
        0
    };
    Some((m + 124, m + 7004 + 1376 * slot, e))
}

#[forge::hook(offset = 0xddc00)]
unsafe fn merge(h: u32) {
    let ids = ACTIVE.with(|a| [a[0], a[1], a[2]]);
    if ids == [0; 3] || h < 4 || read::<u32>(h + 328) == 15 {
        return;
    }
    let Some((source, quest, actor)) = local() else {
        return;
    };
    if ![source, quest, actor].contains(&(h - 4)) {
        return;
    }
    let out = read::<u32>(h + 392);
    if out == 0 {
        return;
    }
    for id in ids.into_iter().filter(|&i| i != 0) {
        for (tree, pts) in effects(id) {
            for n in 0..77 {
                let row = out + 12 * n;
                let old = read::<u16>(row + 6);
                if old == 0 || old == tree as u16 {
                    write(row + 6, tree as u16);
                    // Z30 reconstructs the seven columns plus the modular residual.
                    // Three positive cuffs add at most 60. Never double them with a charm.
                    write(row + 15, read::<u8>(row + 15).wrapping_add(pts));
                    break;
                }
            }
        }
    }
}

// Same logical -> physical translation as 25957c. A remote party member's
// Palico, a Prowler or a UI preview is not one of these two records.
fn cats() -> [u32; 2] {
    let m = global(0x1885468);
    if m == 0 {
        return [0; 2];
    }
    [0, 1].map(|k| {
        let logical = read::<u8>(m + 79945 + k);
        if logical >= 84 {
            return 0;
        }
        let physical = read::<u8>(m + 79950 + logical as u32);
        if physical >= 84 {
            return 0;
        }
        let e = m + 80184 + 1376 * physical as u32;
        if read::<u8>(e + 629) != 0 { e } else { 0 }
    })
}
fn jewels(h: u32) -> [u16; 3] {
    if h > 4 && read::<u32>(h + 328) == 15 {
        if let Some(n) = cats().iter().position(|&e| e == h - 4) {
            let i = 3 + n * 3;
            return ACTIVE.with(|a| [a[i], a[i + 1], a[i + 2]]);
        }
    }
    [0; 3]
}
#[forge::hook(offset = 0xe1e08)]
unsafe fn passive(h: u32, key: u32) -> u32 {
    if h == 0 || key == 0 {
        return 0;
    }
    if original!(h, key) != 0 {
        return 1;
    }
    jewels(h)
        .into_iter()
        .any(|id| id != 0 && effects(id).any(|(k, _)| key == k as u32)) as u32
}

// GU inlines the eight native slots in its stat builders. Add only missing
// effects after a fresh calculation, never replace the eight saved bytes.
fn extra(h: u32) -> Option<[u8; 96]> {
    let ids = jewels(h);
    if ids == [0; 3] {
        return None;
    }
    let learned = read::<[u8; 8]>(h + 588);
    let mut add = [0u8; 96];
    for id in ids.into_iter().filter(|&i| i != 0) {
        for (k, v) in effects(id) {
            if !learned.contains(&k) {
                add[k as usize] = add[k as usize].max(v.max(1))
            }
        }
    }
    Some(add)
}
fn raise(h: u32, offset: u32, value: i16, cap: i16) {
    if value <= 0 {
        return;
    }
    let old = read::<i16>(h + offset);
    let new = old.saturating_add(value).min(cap);
    if new > old {
        write(h + offset, new);
        write(h + 932 + (offset - 820) * 2, 1u32);
    }
}
#[forge::hook(offset = 0xe1bbc)]
unsafe fn health(h: u32, actor: u32, food: u32) -> u32 {
    let old = original!(h, actor, food);
    if let Some(a) = extra(h) {
        raise(h, 820, (a[1] + a[2]) as i16, 150);
        return read::<u16>(h + 820) as u32;
    }
    old
}
// Only 0xe2070 calls this routine, after ATK/element/DEF/resistance/affinity.
// The SDK retains ownership of the outer stat hook at 0xe1fe4.
#[forge::hook(offset = 0xe5f20)]
unsafe fn stats(h: u32) -> u32 {
    let ret = original!(h);
    if let Some(a) = extra(h) {
        let atk = (a[3] + a[4]) as i16;
        raise(h, 826, atk, 1600);
        raise(h, 850, atk + a[56] as i16, 1600);
        for offset in [828, 852] {
            raise(h, offset, (a[8] + a[9]) as i16, 100)
        }
        raise(h, 838, (a[5] + a[6]) as i16, 2000);
        for i in 0..5 {
            raise(h, 840 + 2 * i, (a[7] + a[72 + i as usize]) as i16, 100)
        }
        raise(h, 856, a[10] as i16, 6);
        raise(h, 862, a[20] as i16 * 1000, 10000);
        for i in [0, 2] {
            let element = read::<u16>(h + 830 + i) as usize;
            if element != 0 && read::<i16>(h + 834 + i) > 0 {
                let value = if element <= 5 {
                    a[12] + a[[0, 69, 83, 53, 85, 84][element]]
                } else {
                    a[13]
                };
                raise(h, 834 + i, value as i16, 128);
            }
        }
    }
    ret
}

fn quantity(owner: u32, id: u16) -> u16 {
    let get: extern "C" fn(u32, u32) -> u32 = unsafe { core::mem::transmute(base() + 0x199048) };
    get(owner, id as u32).min(u16::MAX as u32) as u16
}
fn equipped(owner: u32, ids: Boards) -> Boards {
    let mut result = [0; 9];
    for (i, &id) in ids.iter().enumerate() {
        if id != 0 && ids[..i].iter().filter(|&&v| v == id).count() < quantity(owner, id) as usize {
            result[i] = id
        }
    }
    result
}

#[derive(Clone, Copy)]
enum Request {
    None,
    Remove(usize),
    Set(usize, Option<usize>, u16),
}
struct State {
    slot: u32,
    fresh: bool,
    load: bool,
    generation: u32,
    ids: Boards,
    request: Request,
    editing: bool,
    error: bool,
    message: &'static str,
    frame: u32,
    roster: [u32; 2],
}
impl State {
    const fn new(slot: u32, fresh: bool) -> Self {
        Self {
            slot,
            fresh,
            load: true,
            generation: 0,
            ids: [0; 9],
            request: Request::None,
            editing: false,
            error: false,
            message: "",
            frame: 0,
            roster: [0; 2],
        }
    }
    fn edit(&mut self, owner: u32, req: Request) {
        let mut next = self.ids;
        match req {
            Request::None => return,
            Request::Remove(i) => next[i] = 0,
            Request::Set(board, target, id) => {
                let start = board * 3;
                let Some(i) = (start..start + 3)
                    .find(|&i| next[i] == 0 && target.is_none_or(|slot| i == start + slot))
                else {
                    self.message = "孔位已满 / Full";
                    return;
                };
                next[i] = id;
                if !valid(&next) {
                    self.message = "孔位不足 / Not enough sockets";
                    return;
                }
                if next.iter().filter(|&&v| v == id).count() > quantity(owner, id) as usize {
                    self.message = "箱中数量不足 / Not enough copies";
                    return;
                }
            }
        }
        match save::store(self.slot, self.generation, next) {
            Ok(serial) => {
                self.ids = next;
                self.generation = serial;
                self.message = "已保存 / Saved";
            }
            Err(e) => {
                log::error!("Slots: {e}");
                self.message = "写入失败，未应用 / Save failed";
                self.error = true;
            }
        }
    }
}
static STATE: Shared<State> = Shared::new(State::new(3, false));

#[forge::hook(offset = 0xddc10)]
unsafe fn selected(manager: u32, mode: u32, before: u32) {
    let after = read::<u32>(manager + 60);
    let fresh = match (mode, before, after) {
        (0, 6, 9) if read::<u8>(manager + 108) == 1 => true,
        (1 | 4 | 5, 14, 17) => false,
        _ => return,
    };
    let slot = read::<u32>(manager + 64);
    STATE.with(|s| *s = State::new(slot, fresh));
    ACTIVE.with(|a| *a = [0; 9]);
    ui::reset();
}

fn calculate(e: u32, offset: u32) {
    let calc: extern "C" fn(u32) -> u32 = unsafe { core::mem::transmute(base() + offset) };
    calc(e);
}
fn refresh_hunter(e: u32) {
    if e != 0 && read::<u32>(e + 396) != 0 {
        calculate(e, 0x26fc24);
    }
}

#[unsafe(no_mangle)]
pub extern "C" fn forge_onUpdate(_: f32) {
    if !READY.load(Relaxed) {
        return;
    }
    let scene = global(0x188ca48);
    let owner = global(0x1858438);
    let hub = scene != 0
        && matches!(read::<u32>(scene + 28), 2..=4)
        && read::<u8>(scene + 76) <= 7
        && owner != 0
        && global(0x18583a8) != 0;
    let mut recompute = 0;
    let mut previous = [0; 2];
    STATE.with(|s| {
        let req = core::mem::replace(&mut s.request, Request::None);
        let entering = !s.editing;
        s.editing = hub && s.slot < 3;
        if !s.editing {
            if !entering {
                ui::reset();
            }
            return;
        }
        if s.load {
            s.load = false;
            match save::load(s.slot, s.fresh) {
                Ok((serial, ids)) => {
                    s.ids = ids;
                    s.generation = serial
                }
                Err(e) => {
                    log::error!("Slots: {e}");
                    s.message = "配置读取失败 / Bad save";
                    s.error = true;
                    return;
                }
            }
        }
        let editing = !matches!(req, Request::None) && !s.error;
        if editing {
            s.edit(owner, req)
        }
        let next_cats = cats();
        s.frame = s.frame.wrapping_add(1);
        if entering || editing || s.frame % 15 == 0 || s.roster != next_cats {
            let next = equipped(owner, s.ids);
            let old = ACTIVE.with(|a| core::mem::replace(a, next));
            if s.roster != next_cats && old[3..] != [0; 6] {
                previous = s.roster;
                recompute |= 6;
            }
            for i in 0..3 {
                let b = i * 3..i * 3 + 3;
                if old[b.clone()] != next[b.clone()]
                    || (entering || i > 0 && s.roster[i - 1] != next_cats[i - 1])
                        && next[b] != [0; 3]
                {
                    recompute |= 1 << i
                }
            }
            s.roster = next_cats;
        }
        ui::scan(owner);
    });
    if recompute & 1 != 0 {
        if let Some((source, _, actor)) = local() {
            refresh_hunter(source);
            if actor != source {
                refresh_hunter(actor)
            }
        }
    }
    if recompute & 6 != 0 {
        // GU 25f6a4 refreshes active cats even without a hunter skill table.
        let current = cats();
        for (i, e) in current.into_iter().enumerate() {
            if recompute & (2 << i) != 0 && e != 0 && read::<u32>(e + 332) == 15 {
                calculate(e, 0x26fc24);
            }
        }
        // Rebuild retired cats without an actor, from the live roster only.
        let m = global(0x1885468);
        if m != 0 && previous != [0; 2] {
            for k in 0..84 {
                let e = m + 80184 + 1376 * k;
                if previous.contains(&e)
                    && !current.contains(&e)
                    && read::<u8>(e + 629) != 0
                    && read::<u32>(e + 332) == 15
                {
                    calculate(e, 0x26fcac);
                }
            }
        }
    }
}

#[forge::entry]
fn start() {
    let b = base();
    for (off, insn) in [
        (0xddc00, [0xe92d4010u32, 0xe1a04000]),
        (0xddc10, [0xe92d4010, 0xe1a04000]),
        (0xe1e08, [0xe1a02000, 0xe3510000]),
        (0xe1bbc, [0xe92d4830, 0xe1a04000]),
        (0xe5f20, [0xe92d4070, 0xe24dd018]),
    ] {
        if read::<[u32; 2]>(b + off) != insn {
            log::error!("Slots: wrong build or conflict at {off:x}");
            return;
        }
    }
    if !ui::native::install(b) {
        return;
    }
    forge::install_hook!(b, merge);
    forge::install_hook!(b, selected);
    forge::install_hook!(b, passive);
    forge::install_hook!(b, health);
    forge::install_hook!(b, stats);
    READY.store(true, Relaxed);
    log::info!("Slots: cuffs and two Palico boards ready (no save redirection)");
}
