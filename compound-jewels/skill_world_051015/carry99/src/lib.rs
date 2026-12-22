#![no_std]

use core::ptr::{read_volatile, write_volatile};
use core::sync::atomic::{AtomicU32, Ordering::Relaxed};

const ITEM_MANAGER: u32 = 0x18583A8;
const ITEM_VTABLE: u32 = 0x173ED80;
static MANAGER_SLOT: AtomicU32 = AtomicU32::new(0);
static LAST_ROWS: AtomicU32 = AtomicU32::new(0);

// Exactly the 516 retail IDs changed in the user's archive, not every item below 99.
#[rustfmt::skip]
const ITEMS: &[(u16, u16)] = &[
    (1,54), (56,69), (71,84), (86,92), (94,97), (103,129), (131,131),
    (208,217), (246,269), (271,283), (292,298), (303,307), (309,310), (322,322),
    (353,372), (375,375), (383,386), (432,433), (445,448), (471,473), (571,571),
    (1715,1735), (2053,2086), (2088,2095), (2097,2104), (2116,2136),
    (2502,2629), (2637,2637), (2900,2976),
];

unsafe fn word(p: u32) -> u32 {
    unsafe { read_volatile(p as *const u32) }
}

#[forge::entry]
fn start() {
    let base = forge::mem::text_addr();
    // Verify GU 1.4's item table lookup and row stride before following its pointers.
    let checks = [
        (0x194228, 0xe590001c),
        (0x19422c, 0xeafff8bf),
        (0x192548, 0xe0611181),
        (0x19254c, 0xe0800181),
    ];
    if checks
        .iter()
        .all(|&(off, val)| unsafe { word(base + off) == val })
    {
        MANAGER_SLOT.store(base + ITEM_MANAGER, Relaxed);
    } else {
        log::warn!("[Carry99] Unsupported main; disabled");
    }
}

// Run on the game thread. ITM1 can replace the live table when it registers more items.
#[unsafe(no_mangle)]
pub extern "C" fn forge_onUpdate(_dt: f32) {
    let slot = MANAGER_SLOT.load(Relaxed);
    if slot == 0 {
        return;
    }
    unsafe {
        let manager = word(slot);
        if manager < 0x10000 || manager & 3 != 0 {
            return;
        }
        let table = word(manager + 28);
        if table < 0x10000 || table & 3 != 0 {
            return;
        }
        let count = word(table + 100);
        let rows = word(table + 108);
        if !(2991..=65535).contains(&count)
            || rows < 0x10000
            || rows & 3 != 0
            || rows.checked_add(count * 56).is_none()
        {
            return;
        }
        let row = |id: u32| rows + id * 56;
        let limit = |id| (row(id) + 14) as *mut u8;
        let valid =
            |id| word(row(id)) == slot - ITEM_MANAGER + ITEM_VTABLE && word(row(id) + 8) == id;
        if rows != LAST_ROWS.load(Relaxed) || read_volatile(limit(9)) != 99 {
            if !valid(2990) {
                return;
            }
            for &(lo, hi) in ITEMS {
                if !(lo..=hi).all(|i| valid(i.into())) {
                    return;
                }
            }
            for &(lo, hi) in ITEMS {
                for i in lo..=hi {
                    write_volatile(limit(i.into()), 99);
                }
            }
            LAST_ROWS.store(rows, Relaxed);
            log::info!("[Carry99] Applied 516 retail limits");
        }
        // ITM1 can populate the drink later. Leave placeholders or unrelated ID 16000 alone.
        if count > 16000 && read_volatile(limit(16000)) == 5 && valid(16000) {
            let drink = row(16000);
            if word(drink + 16) == 16000 && word(drink + 24) == 0x0616 && word(drink + 28) == 25 {
                write_volatile(limit(16000), 99);
            }
        }
    }
}
