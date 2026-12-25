//! Relink / GU 1.4 + Newtype or Series Z 5.0. GU and the SDK still own both saves.
#![no_std]
extern crate alloc;
use alloc::{ffi::CString, format, vec::Vec};
use core::{ffi::CStr, ptr::read_unaligned};
use forge::fs::savedata;
use mhgu_sdk::sync::Shared;
use serde::Deserialize;

#[allow(dead_code)]
#[rustfmt::skip]
#[path="../../../local/mhgu-mods/plugins/mhgu-sdk-runtime/src/save/fs.rs"]
mod fs;
#[allow(dead_code)]
#[rustfmt::skip]
#[path="../../../local/mhgu-mods/plugins/mhgu-sdk-runtime/src/gu.rs"]
mod gu;
mod smithy;

const LIMIT: usize = 2 * 1024 * 1024;
const PAYLOAD: u32 = 5_159_064;
const UPDATE: u32 = 0x3e6434;
const HEADER: usize = 56;
static PENDING: Shared<Option<Stamp>> = Shared::new(None);
static SDK_SESSION: Shared<u32> = Shared::new(0);

fn read<T: Copy>(p: u32) -> T {
    unsafe { read_unaligned(p as *const T) }
}

// GU can succeed while SDK persist fails and leaves the old JSON.
fn sdk_saved(slot: u32) -> bool {
    let s = SDK_SESSION.with(|s| *s);
    s != 0
        && read::<u8>(s + 224) == 0
        && read::<[u32; 2]>(s) != [2, 0]
        && read::<u8>(s + 204) as u32 == slot
        && read::<u8>(s + 220) == 0
}

// The legacy Carry 99 archive, loaded last, replaces the whole item member.
// Restore only our 14 GU dummy rows, never any carry limit belonging to that mod.
#[unsafe(no_mangle)]
pub extern "C" fn forge_onUpdate(_: f32) {
    if SDK_SESSION.with(|s| *s) == 0 {
        return;
    }
    let base = forge::mem::text_addr();
    let mgr: u32 = read(base + 0x18583a8);
    if mgr == 0 {
        return;
    }
    let table: u32 = read(mgr + 28);
    if table == 0 || !(2991..=65535).contains(&read::<u32>(table + 100)) {
        return;
    }
    let rows: u32 = read(table + 108);
    let row = |id: u32| rows + 56 * id;
    if rows == 0
        || rows & 3 != 0
        || rows.checked_add(2991 * 56).is_none()
        || read::<u8>(row(2977) + 14) != 5
        || read::<u8>(row(9) + 14) != 99
    {
        return;
    }
    if !(2977..=2990).all(|id| {
        let p = row(id);
        read::<u32>(p) == base + 0x173ed80
            && read::<u32>(p + 8) == id
            && read::<[u8; 3]>(p + 12) == [0, 0, 5]
            && read::<u16>(p + 16) as u32 == id + 1
            && read::<u16>(p + 24) == 0x801
            && read::<[u32; 2]>(p + 28) == [0, 0]
    }) {
        return;
    }
    for id in 2977..=2990 {
        let p = row(id);
        unsafe {
            gu::set(p, 12, [3u8, 3, 99]);
            gu::set(p, 24, 44u8);
            gu::set(p, 28, [40u32, 400]);
        }
    }
    log::info!("JewelGuard: 14 legacy jewels restored over Carry 99");
}

struct Stamp {
    slot: u32,
    bytes: [u8; HEADER],
}

// 3E0DB8/3E0EA4: the current character, not the whole three-slot system file.
fn stamp(buffer: u32, slot: u32) -> Option<Stamp> {
    if buffer == 0 || slot >= 3 || read::<u32>(buffer) != 198 || read::<u8>(buffer + 4 + slot) == 0
    {
        return None;
    }
    let start: u32 = read(buffer + 16 + slot * 4);
    let end: u32 = if slot == 2 {
        PAYLOAD
    } else {
        read(buffer + 20 + slot * 4)
    };
    if start < 28 || end > PAYLOAD || !(1_177_000..1_179_000).contains(&end.checked_sub(start)?) {
        return None;
    }
    let role = unsafe {
        core::slice::from_raw_parts((buffer + start) as *const u8, (end - start) as usize)
    };
    let mut bytes = [0; HEADER];
    bytes[..4].copy_from_slice(b"JWL1");
    bytes[4..8].copy_from_slice(&slot.to_le_bytes());
    bytes[8..52].copy_from_slice(&role[..44]); // GU character preview incl. name, time and rank
    bytes[52..].copy_from_slice(&crc32fast::hash(role).to_le_bytes());
    Some(Stamp { slot, bytes })
}

#[derive(Deserialize)]
struct SaveHeader {
    version: u32,
    slot: u32,
    #[serde(rename = "data")]
    _data: serde::de::IgnoredAny,
}

fn checked_write(path: &CStr, data: &[u8]) -> fs::Result<()> {
    fs::write_in_place(path, data)?;
    if fs::read(path, data.len())?.as_deref() != Some(data) {
        return Err("readback failed".into());
    }
    fs::commit(&CString::new(savedata::mount_point()).unwrap())
}

fn mounted(f: impl FnOnce() -> fs::Result<()>) -> fs::Result<()> {
    if !savedata::mount() {
        return Err("mount failed".into());
    }
    let result = f();
    savedata::unmount();
    result
}

fn path(slot: u32, name: &str, ext: &str) -> CString {
    CString::new(format!("{}:/{name}-{slot}.{ext}", savedata::mount_point())).unwrap()
}

fn validate(data: &[u8], slot: u32) -> fs::Result<()> {
    let h: SaveHeader = serde_json::from_slice(data).map_err(|_| "invalid SDK JSON")?;
    if h.slot != slot || h.version != 2 {
        return Err("different SDK slot or version".into());
    }
    Ok(())
}

fn snapshot(p: Stamp) -> fs::Result<()> {
    let Some(data) = fs::read(&path(p.slot, "mhgu-sdk", "json"), LIMIT)? else {
        return Ok(());
    };
    validate(&data, p.slot)?;
    let mut record = Vec::with_capacity(HEADER + 4 + data.len());
    record.extend_from_slice(&p.bytes);
    record.extend_from_slice(&data);
    record.extend_from_slice(&crc32fast::hash(&record).to_le_bytes());
    checked_write(&path(p.slot, "mhgu-jewels", "bin"), &record)
}

fn restore(slot: u32, buffer: u32) -> fs::Result<()> {
    // Existing files (even broken ones) and interrupted rotations belong to the SDK.
    for ext in ["json", "bak", "tmp"] {
        if fs::read(&path(slot, "mhgu-sdk", ext), LIMIT)?.is_some() {
            return Ok(());
        }
    }
    let Some(record) = fs::read(&path(slot, "mhgu-jewels", "bin"), LIMIT + HEADER + 4)? else {
        return Ok(());
    };
    let p = stamp(buffer, slot).ok_or("unknown GU character")?;
    if record.len() <= HEADER + 4 || record[..HEADER] != p.bytes {
        return Err("not the same save".into());
    }
    let (body, checksum) = record.split_at(record.len() - 4);
    if crc32fast::hash(body).to_le_bytes() != checksum {
        return Err("damaged snapshot".into());
    }
    let data = &body[HEADER..];
    validate(data, slot)?;
    // Newtype decodes and validates .tmp itself before promoting it. Never replace a JSON.
    let part = path(slot, "mhgu-jewels", "part");
    checked_write(&part, data)?;
    fs::rename(&part, &path(slot, "mhgu-sdk", "tmp"))?;
    fs::commit(&CString::new(savedata::mount_point()).unwrap())?;
    log::info!("JewelGuard: matching snapshot submitted to SDK slot={slot}");
    Ok(())
}

// GU calls this at 3E25A4 only after the player confirms. The SDK reads its file
// when GU returns to its update hook. Don't touch savedata while browsing slots.
#[forge::hook(offset = 0x3e0db8)]
unsafe fn selected(manager: u32, stream: u32) -> u32 {
    let slot: u32 = read(manager + 64);
    let buffer: u32 = read(manager + 40);
    if matches!(read::<u32>(manager + 56), 1 | 4 | 5)
        && read::<u32>(manager + 60) == 14
        && slot < 3
        && buffer != 0
        && read::<u32>(stream + 12) == buffer
        && read::<u32>(stream + 20) == PAYLOAD
        && read::<u32>(stream + 8).checked_sub(buffer) == Some(read(buffer + 16 + 4 * slot))
    {
        PENDING.with(|p| *p = None);
        if let Err(err) = mounted(|| restore(slot, buffer)) {
            log::warn!("JewelGuard: skip restore: {err}");
        }
    }
    original!(manager, stream)
}

#[forge::hook(offset = 0x3e6434)]
unsafe fn update(manager: u32) -> u32 {
    let mode: u32 = read(manager + 56);
    let before: u32 = read(manager + 60);
    let out = original!(manager);
    let after: u32 = read(manager + 60);
    match (mode, before, after) {
        (2 | 6, 18 | 20, 21) | (3, 19, 21) | (8, 36, 37) | (10 | 11, 61, 62) => {
            let buf: u32 = read(manager + 40);
            let value = if buf != 0 {
                stamp(buf, read::<u8>(buf + 7) as u32)
            } else {
                None
            };
            PENDING.with(|p| *p = value);
        }
        (2 | 3 | 6, 21, 24) | (8, 37, 40) | (10 | 11, 62, 65) => {
            if let Some(p) = PENDING.with(Option::take)
                && (read::<u8>(manager + 108) != 0 || read::<u8>(manager + 112) != 0)
                && sdk_saved(p.slot)
                && let Err(err) = mounted(|| snapshot(p))
            {
                log::warn!("JewelGuard: skip snapshot: {err}");
            }
        }
        (2 | 3 | 6, 21, 22) | (8, 37, 38) | (10 | 11, 62, 63) | (0, _, _) => {
            PENDING.with(|p| *p = None)
        }
        _ => (),
    }
    out
}

fn sdk_session(base: u32) -> Option<u32> {
    let [jump, target] = read::<[u32; 2]>(base + UPDATE);
    // Require all three live redirects before reading any private SDK fields.
    if jump != 0xe51ff004 || read::<[u32; 2]>(base + 0x3e0db8) != [0xe92d4ff0, 0xe24ddfa1] {
        return None;
    }
    // Forge loads NROs on a 64 KiB boundary. Still check the SDK save paths and dirty writes.
    let (entry, save, qty, literal, pc, delta, slot, ok, fail, store) = match target & 0xffff {
        0xc25c => (
            0x12c25c, 0x12af80, 0x17210c, 0x12d650, 0x12c6b4, 0x9077c, 0x12c700, 0xf9ed0, 0xf9f30,
            0xe5c500dc,
        ), // Newtype
        0x3e44 => (
            0x123e44, 0x122b68, 0x166b38, 0x125268, 0x12429c, 0x8bb64, 0x1242e8, 0xf511c, 0xf5170,
            0xe5c400dc,
        ), // Series Z 5.0
        0x2e68 => (
            0x132e68, 0x131b8c, 0x17c22c, 0x13428c, 0x1332c0, 0x95400, 0x13330c, 0xff13c, 0xff190,
            0xe5c400dc,
        ), // Frontier 202612231439
        _ => return None,
    };
    let sdk = target.checked_sub(entry)?;
    (matches!(sdk, 0x03200000..0x03e00000 | 0xf0100000..0xf8100000)
        && read::<[u32; 2]>(base + 0x19a55c) == [jump, sdk + save]
        && read::<[u32; 2]>(base + 0x199048) == [jump, sdk + qty]
        && read::<u32>(sdk + literal) == delta
        && read::<u32>(sdk + slot) == 0xe5d710cc
        && read::<u32>(sdk + ok) == store
        && read::<u32>(sdk + fail) == store)
        .then_some(sdk + pc + delta)
}

#[forge::entry]
fn start() {
    let base = forge::mem::text_addr();
    smithy::install(base);
    let Some(session) = sdk_session(base) else {
        log::warn!("JewelGuard: unsupported SDK or order; protection disabled");
        return;
    };
    SDK_SESSION.with(|s| *s = session);
    forge::install_hook!(base, update);
    forge::install_hook!(base, selected);
    log::info!("JewelGuard: paired SDK snapshot enabled");
}
