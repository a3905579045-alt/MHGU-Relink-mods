use super::*;
use alloc::format;
use core::ffi::CStr;

fn label(id: u16) -> (&'static CStr, &'static CStr) {
    let pos = u32::from_le_bytes(entry(id)[14..18].try_into().unwrap()) as usize;
    let bytes = &DATA[18 * COUNT + pos..];
    let name = CStr::from_bytes_until_nul(bytes).unwrap();
    let desc = CStr::from_bytes_until_nul(&bytes[name.to_bytes_with_nul().len()..]).unwrap();
    (name, desc)
}
fn pair(id: u16) -> (&'static str, &'static str) {
    let (name, desc) = label(id);
    (name.to_str().unwrap(), desc.to_str().unwrap())
}
const PAGE: usize = 6;
struct Menu {
    editor: native::Editor,
    board: usize,
    page: usize,
    stock: [u16; COUNT],
    seed: bool,
    scan: usize,
}
static MENU: Shared<Menu> = Shared::new(Menu {
    editor: native::Editor::CLOSED,
    board: 0,
    page: 0,
    stock: [0; COUNT],
    seed: false,
    scan: COUNT,
});
pub fn reset() {
    MENU.with(|m| {
        m.editor = native::Editor::CLOSED;
        m.board = 0;
        m.page = 0;
        m.stock.fill(0);
        m.seed = false;
        m.scan = COUNT
    })
}
// The live 23 pages are cheap to list. The SDK can hold 100 logical pages;
// use the real quantity function in small batches, never 3774 calls in a frame.
pub fn scan(owner: u32) {
    MENU.with(|m| {
        if !m.editor.scanning() {
            return;
        }
        if m.seed {
            m.stock.fill(0);
            for i in 0..2300 {
                let [id, n] = read::<[u16; 2]>(owner + 26 + 4 * i);
                if let Some(j) = index(id) {
                    m.stock[j] = m.stock[j].saturating_add(n)
                }
            }
            m.seed = false;
        }
        let end = if m.board == 0 { CUFFS } else { COUNT };
        for _ in 0..10 {
            if m.scan >= end {
                break;
            }
            m.stock[m.scan] = quantity(owner, id_for(m.scan));
            m.scan += 1;
        }
    })
}

pub mod native;
