//! GU 1.4.0: edit in Item Box; Status only mirrors the live skill table.
use super::*;
use alloc::{ffi::CString, string::String};

fn gu(offset: u32, a: u32, b: u32, c: u32, d: u32) -> u32 {
    let call: extern "C" fn(u32, u32, u32, u32) -> u32 =
        unsafe { core::mem::transmute(base() + offset) };
    call(a, b, c, d)
}
fn own(panel: u32) -> bool {
    let scene = global(0x188ca48);
    panel != 0
        && scene != 0
        && read::<u8>(panel + 89) != 0
        && read::<u8>(panel + 76) as u32 == read::<u32>(scene + 48)
}
// 632ee8 filters the live hunter, then 631430 recomputes a preview without
// cuffs. Copy only the finished skill payload, never the vtable or equipment.
fn sync(root: u32) -> Option<u32> {
    let (source, _, _) = local()?;
    let panel = read::<u32>(root + 128);
    let owner = read::<u32>(root + 112);
    if !own(panel)
        || read::<u8>(root + 80) != read::<u8>(panel + 76)
        || owner == 0
        || read::<u32>(owner + 76) != source
        || read::<u8>(root + 88) != 0
        || read::<u8>(source + 1236) == 15
        || read::<u8>(panel + 120 + 1284) & 8 == 0
    {
        return None;
    }
    let from = read::<u32>(source + 396);
    let to = read::<u32>(panel + 120 + 396);
    if from == 0 || to == 0 || from.abs_diff(to) < 0x408 {
        return None;
    }
    unsafe { core::ptr::copy_nonoverlapping((from + 4) as *const u8, (to + 4) as *mut u8, 0x404) };
    let pages = gu(0x6314c8, panel, 0, 0, 0) + 3;
    write(root + 81, pages as u8);
    let cur = read::<u32>(root + 76);
    if cur != 0 && read::<u32>(panel + 84) == cur && read::<u8>(cur + 14) == 1 {
        let page = read::<u16>(cur + 16).min(pages as u16 - 1);
        write(cur + 16, page);
        write(cur + 18, pages as u16);
        write(cur + 20, pages as u16);
    }
    Some(pages)
}
#[forge::hook(offset = 0x632ee8)]
unsafe fn build(root: u32) -> u32 {
    let result = unsafe { original!(root) };
    if result != 0 && ACTIVE.with(|a| a[..3] != [0; 3]) {
        return sync(root).unwrap_or(result);
    }
    result
}

#[derive(PartialEq, Clone, Copy)]
enum View {
    Gear,
    Entry,
    Category,
    Cats,
    Board,
}
use View::*;

pub(super) struct Editor {
    root: u32,
    view: View,
    row: usize,
    target: Option<usize>,
    pick: u16,
    count: usize,
}
impl Editor {
    pub(super) const CLOSED: Self = Self {
        root: 0,
        view: Gear,
        row: 0,
        target: None,
        pick: 0,
        count: 0,
    };
    pub(super) fn scanning(&self) -> bool {
        self.view == Board
    }
    fn select(&mut self, view: View, row: usize) {
        self.view = view;
        self.row = row;
        self.target = None;
        self.pick = 0;
        self.count = 0;
    }
    fn cursor(&self) {
        let (row, hidden) = match self.view {
            Gear => return,
            Entry => (3, false),
            Board => (self.row.saturating_sub(3), self.row < 3),
            _ => (self.row, false),
        };
        write(self.root + 349, row as u8);
        gu(0x54ecc0, self.root + 336, if hidden { 2 } else { 0 }, 0, 0);
    }
}
fn begin(m: &mut Menu, board: usize) {
    m.editor.select(Board, 0);
    m.board = board;
    m.page = 0;
    m.scan = if board == 0 { 0 } else { CUFFS };
    m.seed = true;
}
fn board_rows(board: &[u16]) -> (u8, [bool; 3]) {
    let used = cost(board);
    // Keep saved positions; only the first 3 - used empty rows have a free socket.
    let mut empty = 0;
    let visible = core::array::from_fn(|i| {
        if board[i] != 0 {
            return true;
        }
        empty += 1;
        empty <= 3 - used
    });
    (used, visible)
}
fn available(s: &State) -> bool {
    s.editing && !s.load && s.slot < 3 && local().is_some()
}
#[forge::hook(offset = 0x714b20)]
unsafe fn enter(root: u32) -> u32 {
    let result = unsafe { original!(root) };
    let full =
        read::<u32>(root + 60) == 0 && read::<u32>(root + 116) == 5 && STATE.with(|s| available(s));
    MENU.with(|m| {
        m.editor = Editor {
            root: if full { root } else { 0 },
            ..Editor::CLOSED
        }
    });
    result
}
fn keys(s: &mut State, m: &mut Menu, pad: u32) -> bool {
    let root = m.editor.root;
    let down = read::<u32>(pad + 27644);
    let dirs = (read::<u32>(pad + 27700) | down) & 0xf0;
    let back = down & 0x4000 != 0;
    let ok = !back && down & 0x2000 != 0;
    let view = m.editor.view;
    let row = m.editor.row;
    if !s.error && (down & 0xe000 != 0 || dirs != 0) {
        s.message = "";
    }
    match view {
        Gear => {
            let at = read::<u32>(root + 132);
            if back || ok || !matches!((at, dirs & 0x50), (2, 0x40) | (3, 0x10)) {
                return false;
            }
            // The six real handlers keep indices 0..5. Never give GU a seventh index.
            m.editor.select(Entry, 0);
            gu(0x54f260, 0, 4, 0, 0);
        }
        Entry => {
            if back {
                // GU checks A first; only pass a plain B through to its exit handler.
                return down & 0x2000 != 0;
            }
            if ok {
                m.editor.select(Category, 0);
            } else if dirs & 0x50 != 0 {
                let at = if dirs & 0x10 != 0 { 2u32 } else { 3 };
                write(root + 349, at as u8);
                write(root + 132, at);
                m.editor.select(Gear, 0);
                gu(0x714e34, root, 1, 0, 0);
                gu(0x54f260, 0, 4, 0, 0);
            }
        }
        Category | Cats => {
            if back {
                if view == Cats {
                    m.editor.select(Category, 1);
                } else {
                    m.editor.select(Entry, 0);
                }
            } else if ok {
                if view == Cats {
                    begin(m, row + 1);
                } else if row == 0 {
                    begin(m, 0);
                } else {
                    m.editor.select(Cats, 0);
                }
            } else if dirs & 0x50 != 0 {
                m.editor.row ^= 1;
            }
        }
        Board => {
            let e = &mut m.editor;
            let start = 3 * m.board;
            let board = &s.ids[start..start + 3];
            let (used, visible) = board_rows(board);
            if back {
                if let Some(slot) = e.target.take() {
                    e.row = slot;
                    e.pick = 0;
                } else if m.board == 0 {
                    e.select(Category, 0);
                } else {
                    e.select(Cats, m.board - 1);
                }
            } else if down & 0x8000 != 0 {
                let target = e.target;
                begin(m, m.board);
                m.editor.target = target;
            } else if ok && !s.error && matches!(s.request, Request::None) {
                if row < 3 && visible[row] && e.target.is_none() {
                    if board[row] == 0 {
                        e.target = Some(row);
                        e.pick = 0;
                    } else if e.pick == board[row] {
                        s.request = Request::Remove(start + row);
                    }
                } else if row >= 3 && e.pick != 0 && used < 3 {
                    // The extended box can add earlier IDs between draw and confirm.
                    s.request = Request::Set(m.board, e.target, e.pick);
                }
            } else if dirs != 0 && (e.target.is_none() || e.count != 0) {
                let pages = e.count.div_ceil(PAGE).max(1);
                if dirs & 0xa0 != 0 {
                    m.page = (m.page + if dirs & 0x20 != 0 { 1 } else { pages - 1 }) % pages;
                }
                let first = if e.target.is_some() { 3 } else { 0 };
                let rows = 3 - first + (e.count - m.page * PAGE).min(PAGE);
                let pos = e.row.saturating_sub(first).min(rows - 1);
                let step = if dirs & 0x40 != 0 {
                    1
                } else if dirs & 0x10 != 0 {
                    rows - 1
                } else {
                    0
                };
                e.row = first + (pos + step) % rows;
                while step != 0 && e.row < 3 && !visible[e.row] {
                    e.row = (e.row + step) % rows;
                }
                e.pick = 0;
            }
        }
    }
    if back || ok {
        gu(0x54f260, 0, if back { 2 } else { 6 }, 0, 0);
    }
    m.editor.cursor();
    true
}
#[forge::hook(offset = 0xddcc0)]
unsafe fn input(root: u32) -> u32 {
    let pad = global(0x188c670);
    if read::<u32>(root + 88) == 1
        && pad != 0
        && STATE.with(|s| {
            MENU.with(|m| {
                if m.editor.root != root {
                    return false;
                }
                if available(s) {
                    return keys(s, m, pad);
                }
                // Never apply a virtual selection to the real menu if the hunter disappears.
                if m.editor.view != Gear {
                    write(root + 349, read::<u32>(root + 132) as u8);
                    gu(0x54ecc0, root + 336, 0, 0, 0);
                    m.editor = Editor::CLOSED;
                    return true;
                }
                false
            })
        })
    {
        return 1;
    }
    let result = unsafe { original!(root) };
    if result == 0 {
        MENU.with(|m| m.editor = Editor::CLOSED);
    }
    result
}

fn item(id: u16) -> &'static str {
    pair(id).0.split("  #").next().unwrap()
}
fn short(id: u16) -> String {
    item(id)
        .trim_start_matches('Z')
        .split('【')
        .next()
        .unwrap()
        .replace("纽扣", "")
        .chars()
        .take(7)
        .collect()
}

const SUB: [u32; 6] = [0x12, 0x13, 0x14, 0x15, 0x1d, 0x1e];
const MAIN: [u32; 8] = [3, 4, 5, 6, 9, 10, 11, 13];
fn cell(p: u32, group: u32, text: &str, selected: bool) {
    let value = CString::new(text).unwrap();
    gu(0x56ea08, p, group, 1, value.as_ptr() as u32);
    color(p, group, true, selected);
}
fn color(p: u32, group: u32, enabled: bool, selected: bool) {
    let value = gu(0x550354, enabled as u32, selected as u32, 0, 0);
    gu(0x56e6fc, p, group, 1, value);
}
// HUD slot 4 is cUIOKaiwaExpWindow (6431bc), not its base class (642b6c).
fn help(root: u32, text: &str) {
    let manager = global(0x1899458);
    if manager == 0 {
        return;
    }
    let hud = gu(0x55d2b4, manager, 0, 0, 0);
    if hud == 0 || read::<u32>(hud + 52) == 0 {
        return;
    }
    let window = gu(0x65cb3c, hud, 4, 0, 0);
    if window == 0 || read::<u32>(window) != base() + 0x1777bc0 || read::<u32>(window + 36) == 0 {
        return;
    }
    let value = CString::new(text).unwrap();
    gu(0x56e808, window, 9, 1, value.as_ptr() as u32); // mainmap / Mes_exp
    write(window + 84, 0xffu8);
    write(root + 864, 1u8);
}
fn gear(p: u32, e: &Editor) {
    // cUIOLeftMenu has only six child cells. Scroll around the added fourth row.
    let at = read::<u8>(e.root + 349) as usize;
    let offset = usize::from(e.view == Gear && at >= 3);
    for (i, group) in SUB.into_iter().enumerate() {
        let pos = i + offset;
        if pos == 3 {
            cell(p, group, "扩展装饰槽", i == at);
        } else {
            let j = pos - usize::from(pos > 3);
            if j != i {
                let msg = [17, 18, 19, 222, 20, 21][j];
                let value = gu(0x55bac0, global(0x1899220), 1, 22, msg);
                gu(0x56ea08, p, group, 1, value);
                color(p, group, read::<u8>(p + 173 + j as u32) != 0, i == at);
            }
        }
    }
    if e.view == Entry {
        help(
            e.root,
            "装卸猎人纽扣和随从猫珠。\r\n不占用武器和防具的插槽。",
        );
    }
}
fn choices(p: u32, s: &State, e: &Editor) {
    let status = s.message.split(" / ").next().unwrap();
    let (items, lines) = match e.view {
        Cats => (
            ["随从猫1", "随从猫2"],
            [
                "扩展装饰槽",
                "随从猫",
                "按出战顺序",
                "每只共3孔",
                "共用箱内库存",
                "上下 选择",
                "A 确定",
                "B 返回",
            ],
        ),
        _ => (
            ["猎人纽扣", "随从猫"],
            [
                "扩展装饰槽",
                "选择装配对象",
                "每组共3孔",
                status,
                "上下 选择",
                "A 确定",
                "B 返回",
                "",
            ],
        ),
    };
    for (i, g) in MAIN.into_iter().enumerate() {
        cell(p, g, lines[i], i == 0);
    }
    for (i, g) in SUB.into_iter().enumerate() {
        cell(p, g, items.get(i).copied().unwrap_or(""), i == e.row);
    }
    let text = match e.view {
        _ if !status.is_empty() => status,
        Cats => "选择出战随从的位置。更换随从时，\r\n该位置的猫珠由新随从使用。",
        _ => "纽扣计入猎人技能系统。\r\n猫珠只对出战随从生效。",
    };
    help(e.root, text);
}
fn draw(p: u32, s: &State, m: &mut Menu) {
    let e = &mut m.editor;
    let start = 3 * m.board;
    let board = &s.ids[start..start + 3];
    let (used, visible) = board_rows(board);
    let range = if m.board == 0 { 0..CUFFS } else { CUFFS..COUNT };
    let scanning = m.seed || m.scan < range.end;
    let owned = || range.clone().filter(|&i| !m.seed && m.stock[i] != 0);
    e.count = owned().count();
    // Keep the target while the SDK scans or a choice fails the socket/stock checks.
    if let Some(slot) = e.target {
        if !visible[slot] || board[slot] != 0 || s.error || (!scanning && e.count == 0) {
            e.target = None;
        }
        e.row = if e.target.is_some() && e.count != 0 {
            e.row.max(3)
        } else {
            slot
        };
    }
    let pages = e.count.div_ceil(PAGE).max(1);
    if e.row >= 3 && e.pick != 0 {
        if let Some(pos) = owned().position(|i| id_for(i) == e.pick) {
            m.page = pos / PAGE;
            e.row = 3 + pos % PAGE;
        } else {
            e.row = e.target.take().unwrap_or(0);
        }
    }
    m.page = m.page.min(pages - 1);
    e.row = e.row.min(2 + (e.count - m.page * PAGE).min(PAGE));
    if e.row < 3 && !visible[e.row] {
        e.row = visible.iter().position(|&show| show).unwrap();
    }
    let mut rows = [0; 3 + PAGE];
    rows[..3].copy_from_slice(board);
    for (id, i) in rows[3..].iter_mut().zip(owned().skip(m.page * PAGE)) {
        *id = id_for(i);
    }
    e.pick = rows[e.row];

    let title = ["猎人纽扣", "随从猫1", "随从猫2"][m.board];
    cell(p, MAIN[0], &format!("{title} {used}/3"), false);
    cell(
        p,
        MAIN[4],
        &format!("道具箱 {}/{}", m.page + 1, pages),
        e.row >= 3,
    );
    for (r, &id) in rows.iter().enumerate() {
        let group = if r < 3 { MAIN[r + 1] } else { SUB[r - 3] };
        let mut label = if id != 0 {
            short(id)
        } else if r < 3 && visible[r] {
            format!("空位 {}", r + 1)
        } else {
            String::new()
        };
        let selected = r == e.row || e.target == Some(r);
        if selected && r < 3 {
            label.insert(0, '>');
        }
        cell(p, group, &label, selected);
    }
    let status = if !s.message.is_empty() {
        s.message.split(" / ").next().unwrap()
    } else if e.row < 3 && e.pick != 0 && ACTIVE.with(|a| a[start + e.row] == 0) {
        "库存不足未生效"
    } else if m.board != 0 && s.roster[m.board - 1] == 0 {
        "随从未出战"
    } else if scanning {
        "扫描扩展箱中"
    } else {
        ""
    };
    let action = if s.error {
        "停止装卸  B 返回"
    } else if e.target.is_some() {
        if e.pick == 0 {
            "读取中  B 取消"
        } else {
            "A 装上  B 取消"
        }
    } else if e.row >= 3 && used == 3 {
        "孔位已满  B 返回"
    } else if e.row >= 3 {
        "A 装上  B 返回"
    } else if e.pick != 0 {
        "A 卸下  B 返回"
    } else if e.count == 0 && !scanning {
        "箱中无珠  B 返回"
    } else {
        "A 选珠  B 返回"
    };
    cell(p, MAIN[5], action, false);
    cell(p, MAIN[6], "左右翻页 Y刷新", false);
    cell(p, MAIN[7], status, !status.is_empty());
    if e.pick == 0 {
        help(
            e.root,
            if scanning && e.count == 0 {
                "正在读取道具箱"
            } else if e.count == 0 {
                "箱内没有可装珠子"
            } else {
                "空位按 A 到右侧选珠。\r\n再按 A 装上，按 B 取消。"
            },
        );
    } else {
        let id = e.pick;
        let desc = pair(id)
            .1
            .split("  ")
            .enumerate()
            .fold(String::new(), |mut v, (j, t)| {
                if j > 0 {
                    v.push_str(if j == 3 { "\r\n" } else { "  " });
                }
                v.push_str(t);
                v
            });
        help(
            e.root,
            &format!(
                "{}  #{id}  箱中{}\r\n{desc}",
                item(id),
                m.stock[index(id).unwrap()]
            ),
        );
    }
    e.cursor();
}
#[forge::hook(offset = 0x5c2034)]
unsafe fn render(p: u32) -> u32 {
    let result = unsafe { original!(p) };
    if read::<u32>(p + 156) != 3 || read::<u32>(p + 36) == 0 || read::<u32>(p + 180) == 0 {
        return result;
    }
    STATE.with(|s| {
        MENU.with(|m| {
            let root = m.editor.root;
            if root != 0
                && read::<u32>(p + 84) == root + 300
                && read::<u32>(root + 64) == 3
                && read::<u32>(root + 88) == 1
                && read::<u32>(root + 116) == 5
                && available(s)
            {
                if !matches!(m.editor.view, Gear | Entry) && read::<u32>(p + 92) > 8 {
                    cell(p, 0x1f, "", false);
                }
                match m.editor.view {
                    Gear | Entry => gear(p, &m.editor),
                    Board => draw(p, s, m),
                    Category | Cats => choices(p, s, &m.editor),
                }
            }
        })
    });
    result
}
pub fn install(b: u32) -> bool {
    for (off, insn) in [
        (0x632ee8, [0xe92d48f0u32, 0xe28db010]),
        (0x714b20, [0xe92d4070, 0xe1a04000]),
        (0x714254, [0xebe72699, 0xe3500000]),
        (0xddcc0, [0xe92d4010, 0xe1a04000]),
        (0x5c2034, [0xe92d4ff0, 0xe24dd00c]),
    ] {
        if read::<[u32; 2]>(b + off) != insn {
            log::error!("Slots: item box conflict at {off:x}");
            return false;
        }
    }
    forge::install_hook!(b, build);
    forge::install_hook!(b, enter);
    forge::install_hook!(b, input);
    forge::install_hook!(b, render);
    log::info!("Slots: native Item Box menu ready (Kaiwa T3)");
    true
}
