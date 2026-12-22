//! Two alternating, checked records. Never write GU's system files or SDK JSON.
use super::{Boards, valid};
use alloc::{ffi::CString, format};
use forge::fs::savedata;
// Reuse the pinned SDK's GU 1.4 nn::fs bindings unchanged.
#[allow(dead_code)]
#[rustfmt::skip]
#[path="../../../local/mhgu-mods/plugins/mhgu-sdk-runtime/src/save/fs.rs"]
mod fs;

struct Mount;
impl Mount {
    fn open() -> fs::Result<Self> {
        savedata::mount()
            .then(|| Self)
            .ok_or_else(|| "mount".into())
    }
}
impl Drop for Mount {
    fn drop(&mut self) {
        savedata::unmount()
    }
}
fn path(slot: u32, bank: u32) -> CString {
    CString::new(format!(
        "{}:/mhgu-slots-{slot}-{bank}.bin",
        savedata::mount_point()
    ))
    .unwrap()
}
const SIZE: usize = 27;
fn record(slot: u32, serial: u32, ids: Boards) -> [u8; SIZE * 2] {
    let mut data = [0; SIZE * 2];
    data[..4].copy_from_slice(b"SLT1");
    data[4] = slot as u8;
    data[5..9].copy_from_slice(&serial.to_le_bytes());
    for (pair, id) in data[9..SIZE].chunks_exact_mut(2).zip(ids) {
        pair.copy_from_slice(&id.to_le_bytes())
    }
    for i in 0..SIZE {
        data[SIZE + i] = !data[i]
    }
    data
}
fn decode(slot: u32, bank: u32, data: &[u8]) -> Option<(u32, Boards)> {
    if data.len() != SIZE * 2 {
        return None;
    }
    let serial = u32::from_le_bytes(data[5..9].try_into().ok()?);
    let ids = core::array::from_fn(|i| u16::from_le_bytes([data[9 + i * 2], data[10 + i * 2]]));
    (serial != 0 && serial % 2 == bank && valid(&ids) && data == record(slot, serial, ids))
        .then_some((serial, ids))
}
pub fn load(slot: u32, fresh: bool) -> fs::Result<(u32, Boards)> {
    let guard = Mount::open()?;
    let mut found = None;
    let mut any = false;
    for bank in 0..2 {
        if let Some(bytes) = fs::read(&path(slot, bank), SIZE * 2)? {
            any = true;
            if let Some(pair) = decode(slot, bank, &bytes) {
                found = found.max(Some(pair))
            }
        }
    }
    if any && found.is_none() {
        return Err("invalid slot files".into());
    }
    let (serial, ids) = found.unwrap_or_default();
    drop(guard);
    if fresh && any {
        return Ok((store(slot, serial, [0; 9])?, [0; 9]));
    }
    Ok((serial, ids))
}
pub fn store(slot: u32, serial: u32, ids: Boards) -> fs::Result<u32> {
    let serial = serial.checked_add(1).ok_or("serial")?;
    let _mount = Mount::open()?;
    let p = path(slot, serial % 2);
    let bytes = record(slot, serial, ids);
    fs::write_in_place(&p, &bytes)?;
    if fs::read(&p, bytes.len())?.as_deref() != Some(&bytes) {
        return Err("readback".into());
    }
    fs::commit(&CString::new(savedata::mount_point()).unwrap())?;
    Ok(serial)
}
