//! Series Z: roll once in cMonNyanDataResult, exchange tickets in GU's buy menu.
use crate::{FRUIT, SONG, global, gu::gu, read, registered, write};

fn draw(manager: u32, n: u32) -> u32 {
    // Use the expedition's seeded generator, rejecting the short final bucket.
    loop {
        let roll = unsafe { gu!(0x1c8b00, manager) };
        if roll < u32::MAX - u32::MAX % n {
            return roll % n;
        }
    }
}

#[forge::hook(offset = 0x1ab030)]
unsafe fn monnyan(result: u32) -> u32 {
    let ret = original!(result);
    let manager = global(0x185a270);
    let slots = read::<u32>(result + 360);
    if manager == 0 || read::<u8>(manager + 184 + 8) != 2
        || slots == 0 || read::<u32>(result + 364) != 48
    {
        return ret;
    }
    // Native table: 48 (u16 id, u16 count) pairs, displayed as 8 x 6. Never replace loot.
    let mut empty = [0; 2];
    let mut found = 0;
    for i in 0..48 {
        let p = slots + 4 * i;
        let row = read::<u32>(p);
        if FRUIT.contains(&(row & 0xffff)) {
            return ret;
        }
        if row == 0 && found < 2 {
            empty[found] = p;
            found += 1;
        }
    }
    if found == 0 {
        return ret;
    }
    // Exclude disabled meal effects without giving the next fruit extra weight.
    let mut pool = [0u16; 31];
    let mut len = 0;
    for id in FRUIT {
        if registered(id) {
            pool[len] = id as u16;
            len += 1;
        }
    }
    if len == 0 {
        return ret;
    }
    let count = 1 + usize::from(draw(manager, 100) < 3);
    for &slot in &empty[..found.min(count)] {
        let id = pool[draw(manager, len as u32) as usize];
        write(slot, u32::from(id) | (1 << 16));
        log::info!("FZ: MonNyan fruit {id}");
    }
    ret
}

const TICKETS: bool = option_env!("MHGU_TICKETS").is_some();
const TICKET: u32 = 16235;
const PROOFS: core::ops::Range<u32> = 3255..3289;
const NEED_PROOFS: u32 = 4;
const BLOCKED: u32 = 0x20;

fn offered(id: u32) -> bool {
    SONG.contains(&id) || (TICKETS && PROOFS.contains(&id))
}

fn valid_currency(id: u32) -> bool {
    let mgr = global(0x18583a8);
    if mgr == 0 || read::<u32>(mgr + 28) == 0 {
        return false;
    }
    let row = unsafe { gu!(0x194228, mgr, id) };
    let (sort, rarity) = if id == TICKET { (id, 6) } else { (id + 1, if id < 3272 { 5 } else { 8 }) };
    row != 0 && read::<u32>(row + 8) == id && read::<u8>(row + 12) == 0
        && read::<u16>(row + 16) as u32 == sort && read::<u8>(row + 13) == rarity
        && read::<u8>(row + 14) == 99
}

fn exchange(owner: u32, item: u32, commit: bool) -> u32 {
    let pouch = global(0x18584b8);
    let chest = global(0x1858438);
    let mode = read::<u16>(owner + 132) as u32;
    let song = SONG.contains(&item);
    if pouch == 0 || chest == 0 || !matches!(mode, 0 | 2) || !offered(item)
        || (song && !registered(item)) || (!song && !valid_currency(item))
        || unsafe { gu!(0x54fe48, item, mode) } as i32 <= 0
    {
        return BLOCKED;
    }
    let held = |id| unsafe { (gu!(0x19c21c, pouch, id), gu!(0x199048, chest, id)) };
    // Plan one color in full before touching either inventory.
    let mut bill = [(0, 0, 0, 0); 4];
    let mut used = 0;
    let price = if song { 1 } else if item < 3272 { 3 } else { 6 };
    'colors: for (ids, mut due) in [(TICKET..TICKET + 1, price), (3272..3289, 2), (3255..3272, 4)] {
        if ids.start == TICKET && !TICKETS { continue; }
        if ids.start != TICKET && !song { break; }
        for id in ids {
            let (bag, boxed) = held(id);
            let qty = bag.saturating_add(boxed).min(due);
            if qty == 0 {
                continue;
            }
            if !valid_currency(id) {
                return BLOCKED;
            }
            bill[used] = (id, qty, bag, boxed);
            used += 1;
            due -= qty;
            if due == 0 {
                break 'colors;
            }
        }
        used = 0;
    }
    if used == 0 {
        return NEED_PROOFS;
    }
    if !commit {
        return 0;
    }
    // Use the actual inventories, not smithy material checks or its free-craft switch.
    let paid = bill[..used].iter().all(|&(id, qty, bag, boxed)| {
        let carried = bag.min(qty);
        if carried != 0 {
            unsafe { gu!(0x19b7fc, pouch, id, carried.wrapping_neg(), 0) };
        }
        if qty > carried {
            unsafe { gu!(0x1995b4, chest, id, qty - carried) };
        }
        held(id) == (bag - carried, boxed - (qty - carried))
    });
    if paid {
        let (bag, boxed) = held(item);
        if mode == 0 {
            unsafe { gu!(0x19b7fc, pouch, item, 1, 0) };
        } else {
            unsafe { gu!(0x1990dc, chest, item, 1, 0) };
        }
        if held(item) == (bag + u32::from(mode == 0), boxed + u32::from(mode == 2)) {
            if song { log::info!("FZ: exchanged song {item}"); }
            else { log::info!("FZ: exchanged proof {item}"); }
            return 0;
        }
    }
    for &(id, qty, bag, boxed) in &bill[..used] {
        let (a, b) = held(id);
        let n = bag.saturating_sub(a).min(qty);
        let m = boxed.saturating_sub(b).min(qty - n);
        if n != 0 {
            unsafe { gu!(0x19b7fc, pouch, id, n, 0) };
        }
        if m != 0 {
            // Refund via the reward path, even if shop deposits are blocked.
            let mut left = m;
            unsafe { gu!(0x19945c, chest, id, m, 0, (&mut left as *mut u32) as u32) };
        }
        if held(id) != (bag, boxed) {
            log::warn!("FZ: proof refund failed {id}; do not save");
        }
    }
    BLOCKED
}

#[forge::hook(offset = 0x72fa18)]
unsafe fn price(owner: u32, id: u32, rate: u32, flags: u32) -> u32 {
    if offered(id) { 0 } else { original!(owner, id, rate, flags) }
}

#[forge::hook(offset = 0x72fb04)]
unsafe fn gate(owner: u32, id: u32, qty: u32) -> u32 {
    if !offered(id) {
        return original!(owner, id, qty);
    }
    if qty == 1 { exchange(owner, id, false) } else { BLOCKED }
}

#[forge::hook(offset = 0x72f67c)]
unsafe fn refresh(owner: u32) -> u32 {
    let ret = original!(owner);
    let slot = read::<u8>(owner + 73) as u32;
    let row = owner + 1200 + 12 * slot;
    if slot < 8 && read::<u16>(row + 2) as u32 == NEED_PROOFS
        && offered(read::<u16>(row + 4) as u32)
    {
        let sys = global(0x188ca48);
        let msg = if sys != 0 && read::<u8>(sys + 165) == 7 {
            c"請選擇要購買的道具。\r\n<COL FF0000FF>（票數不足）</COL>"
        } else {
            c"请选择要购买的道具。\r\n<COL FF0000FF>（票数不足）</COL>"
        };
        // CommonMsg 14 is %s. Leave the shared ItemShop messages for ordinary items intact.
        unsafe { gu!(0x65e5bc, 4, 0, 1, 14, 0, 1, msg.as_ptr() as u32) };
    }
    ret
}

#[forge::hook(offset = 0x72e294)]
unsafe fn buy(owner: u32) -> u32 {
    // Only replace Yes in the final confirmation. GU otherwise ignores a failed deposit.
    let id = read::<u16>(owner + 166) as u32;
    if read::<u8>(owner + 5) != 4 || !offered(id) || read::<u8>(owner + 136) != 0
        || read::<u32>(global(0x188c670) + 27644) & 0x6000 != 0x2000
    {
        return original!(owner);
    }
    let slot = read::<u8>(owner + 73) as u32;
    let ok = slot < 8 && read::<u16>(owner + 1204 + slot * 12) as u32 == id
        && read::<u16>(owner + 1662) == 1 && exchange(owner, id, true) == 0;
    write(owner + 1660, 0u8);
    write(owner + 1672, 0u32);
    write(owner + 160, 1u32);
    write(owner + 5, 1u8);
    unsafe {
        gu!(0x65cbc4, owner, 4);
        gu!(0x54ecc0, owner + 60, 0);
        gu!(0x72f67c, owner);
        gu!(0x72f13c, owner);
        gu!(0x54f260, 0, if ok { 10 } else { 3 });
    }
    0
}

#[forge::hook(offset = 0x72ef60)]
unsafe fn list(owner: u32) -> u32 {
    let ret = original!(owner);
    let table = read::<u32>(owner + 152);
    let first = read::<u16>(owner + 80) as u32;
    if ret != 1 || table == 0 || read::<u32>(table + 100) != 73 || !(8..=73).contains(&first)
        || read::<u8>(owner + 74) != 8 || !matches!(read::<u16>(owner + 132), 0 | 2)
    {
        return ret;
    }
    let mut n = first;
    for id in SONG {
        if registered(id) {
            write(owner + 174 + 2 * n, id as u16);
            write(owner + 686 + 2 * n, (73 + id - 16201) as u16);
            n += 1;
        }
    }
    if TICKETS && valid_currency(TICKET) {
        for id in PROOFS {
            if valid_currency(id) {
                write(owner + 174 + 2 * n, id as u16);
                write(owner + 686 + 2 * n, (107 + id - PROOFS.start) as u16);
                n += 1;
            }
        }
    }
    unsafe { gu!(0x54ee34, owner + 60, n, 3) };
    ret
}

pub fn install(base: u32) {
    let installed = |off| read::<u32>(base + off) == 0xe51ff004;
    let native = read::<[u32; 2]>(base + monnyan::OFFSET) == [0xe92d4ff0, 0xe24dd024];
    if native {
        forge::install_hook!(base, monnyan);
    }
    if native && installed(monnyan::OFFSET) {
        log::info!("FZ: MonNyan ready");
    } else {
        log::warn!("FZ: MonNyan disabled");
    }
    let hooks = [
        (buy::OFFSET, [0xe92d4bf0, 0xe24dd028]),
        (price::OFFSET, [0xe92d41f0, 0xe1a06001]),
        (gate::OFFSET, [0xe92d4bf0, 0xe1a06000]),
        (refresh::OFFSET, [0xe92d4ff0, 0xe24dd01c]),
        (list::OFFSET, [0xe92d4ff0, 0xe24dd004]),
    ];
    if hooks.iter().all(|&(off, head)| read::<[u32; 2]>(base + off) == head) {
        forge::install_hook!(base, buy);
        forge::install_hook!(base, gate);
        forge::install_hook!(base, price);
        forge::install_hook!(base, refresh);
        // No static shop rows: if the exchange cannot start, GU cannot sell tickets for zenny.
        if installed(buy::OFFSET) && installed(gate::OFFSET) && installed(price::OFFSET) && installed(refresh::OFFSET) {
            forge::install_hook!(base, list);
            if installed(list::OFFSET) {
                if TICKETS { log::info!("FZ: ticket shop 16235"); }
                log::info!("FZ: proof exchange ready");
                return;
            }
        }
    }
    log::warn!("FZ: proof exchange disabled");
}
