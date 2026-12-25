//! GU 1.4.0: guard only this pack's decoration purchases, never inventory/equipment operations.
use crate::{gu::gu, read};

// build_newtype.py freezes (product, index, cost, four material/quantity pairs) from the locked ZIP.
const RECIPES: &[u8] = include_bytes!("../target/smithy.bin");
const END: u32 = 242 + RECIPES.len() as u32 / 24;
const ALLOW_FREE: bool = option_env!("MHGU_ALLOW_FREE_CRAFT").is_some();

enum Order {
    Native,
    Blocked,
    Jewel([u32; 6]),
}

fn order(owner: u32, cursor: u32) -> Order {
    let slot = u32::from(read::<u8>(owner + cursor));
    if slot >= 8 {
        return Order::Blocked;
    }
    let row = owner + 10452 + 48 * slot;
    let product = read::<u16>(row + 2);
    if !matches!(product, 2991..=3330 | 10044..=10148) && !(matches!(END, 433 | 474) && matches!(product, 10149 | 10150)) {
        return Order::Native;
    }
    let index = u32::from(read::<u16>(row + 4));
    if !(242..END).contains(&index) || read::<u16>(row) != 0 {
        return Order::Blocked;
    }
    let mut recipe = read::<[u32; 6]>(RECIPES.as_ptr() as u32 + (index - 242) * 24);
    if read::<u32>(row + 2) != recipe[0] || read::<[u32; 5]>(row + 16) != recipe[1..] {
        return Order::Blocked;
    }
    // Only GU's material total, sufficiency/debit routines and the four smithy debit calls.
    let base = forge::mem::text_addr();
    let checksum = |off, n| unsafe {
        crc32fast::hash(core::slice::from_raw_parts((base + off) as *const u8, n))
    };
    if read::<u32>(base + 0x54fec0) != 0xe0800005
        || checksum(0x54ff2c, 0x100) != 0x90dc0b9e
        || checksum(0x6fdf1c, 0x78) != 0x1ff0eb4b
    {
        if !ALLOW_FREE {
            return Order::Blocked;
        }
        // Only waive materials on this validated order. Never call a modified debit routine.
        recipe[2..].fill(0);
    }
    Order::Jewel(recipe)
}

fn make([key, price, materials @ ..]: [u32; 6]) -> bool {
    let base = forge::mem::text_addr();
    let pouch: u32 = read(base + 0x18584b8);
    let chest: u32 = read(base + 0x1858438);
    let player: u32 = read(base + 0x1897f78);
    let product = key & 0xffff;
    if pouch == 0
        || chest == 0
        || player == 0
        || read::<u32>(player + 36) < price
        || unsafe { gu!(0x199830, chest, product) } == 0
    {
        return false;
    }
    let held = |id| unsafe { (gu!(0x19c21c, pouch, id), gu!(0x199048, chest, id)) };
    let mut stock = [(0, 0, 0, 0); 4];
    for (slot, mat) in stock.iter_mut().zip(materials) {
        let id = mat & 0xffff;
        if id == 0 {
            continue;
        }
        let qty = mat >> 16;
        let (bag, boxed) = held(id);
        if bag.saturating_add(boxed) < qty {
            return false;
        }
        *slot = (id, qty, bag, boxed);
    }
    // GU normally awards the jewel even if a subtraction was skipped. Verify before paying out.
    let mut attempted = 0;
    let mut frozen = false;
    let paid = stock.into_iter().all(|(id, qty, bag, boxed)| {
        attempted += 1;
        if id == 0 {
            return true;
        }
        unsafe { gu!(0x54ff80, id, qty) };
        let carried = bag.min(qty);
        let remaining = held(id);
        frozen = ALLOW_FREE && remaining == (bag, boxed);
        remaining == (bag - carried, boxed - (qty - carried))
    });
    let deposit = || {
        if unsafe { gu!(0x1990dc, chest, product, 1, 0) } > 1 {
            return false;
        }
        unsafe { gu!(0x523150, player, price.wrapping_neg()) };
        true
    };
    if paid && deposit() {
        return true;
    }
    // Refund only actual losses, to the same source. Never add a full recipe to a frozen stack.
    for &(id, qty, bag, boxed) in &stock[..attempted] {
        if id == 0 {
            continue;
        }
        let (a, b) = held(id);
        let n = bag.saturating_sub(a).min(qty);
        let m = boxed.saturating_sub(b).min(qty - n);
        if n != 0 {
            unsafe { gu!(0x19b7fc, pouch, id, n, 0) };
        }
        if m != 0 {
            unsafe { gu!(0x1990dc, chest, id, m, 0) };
        }
    }
    // A locked stack can follow a normal debit. Only proceed after a verified full refund.
    if frozen {
        let restored = |(id, _, bag, boxed)| id == 0 || held(id) == (bag, boxed);
        if stock.into_iter().all(restored) && deposit() {
            return true;
        }
    }
    log::warn!("JewelGuard: smithy debit or deposit failed; check stock before saving");
    false
}

#[forge::hook(offset = 0x6f5064)]
unsafe fn select(owner: u32) -> u32 {
    if read::<u8>(owner + 5) == 0
        && read::<u32>(owner + 108) & 0x6000 == 0x2000
        && matches!(order(owner, 8049), Order::Blocked)
    {
        unsafe { gu!(0x54f260, 0, 3) };
        return 0;
    }
    original!(owner)
}

#[forge::hook(offset = 0x6fdf14)]
unsafe fn confirm(owner: u32) {
    let made = match order(owner, 68) {
        Order::Native => return original!(owner),
        Order::Blocked => false,
        Order::Jewel(recipe) => make(recipe),
    };
    unsafe { gu!(0x54f260, 0, if made { 10 } else { 3 }) };
}

pub fn install(base: u32) {
    if read::<[u32; 2]>(base + confirm::OFFSET) != [0xe92d4830, 0xe5d01044]
        || read::<[u32; 2]>(base + select::OFFSET) != [0xe92d48f0, 0xe24dd010]
    {
        log::warn!("JewelGuard: smithy entry conflict, not installed");
        return;
    }
    forge::install_hook!(base, confirm);
    forge::install_hook!(base, select);
    if [confirm::OFFSET, select::OFFSET]
        .into_iter()
        .all(|p| read::<u32>(base + p) == 0xe51ff004)
    {
        log::info!("JewelGuard: smithy material checks installed");
        if ALLOW_FREE {
            log::info!("JewelGuard: free craft compatible");
        }
    } else {
        log::warn!("JewelGuard: smithy hooks not fully installed");
    }
}
