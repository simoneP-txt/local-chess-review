//! Stockfish 19 compiled into the library (cpp/sfshim.cpp, built by build.rs), on Android.
use std::ffi::{CString, c_char, c_int, c_void};

use crate::pool::OLD_CPU;
use crate::uci::EngineIo;

unsafe extern "C" {
    fn sf_new() -> *mut c_void;
    fn sf_send(handle: *mut c_void, line: *const c_char);
    fn sf_read_line(handle: *mut c_void, buf: *mut c_char, cap: c_int) -> c_int;
    fn sf_free(handle: *mut c_void);
}

/// One linked Stockfish engine; the engines of a process search at the same time.
pub struct LinkedIo {
    handle: *mut c_void,
    buf: Vec<u8>,
}

// The shim locks its own queue and every command runs on the caller's thread, so a handle may
// move to another thread; it is never used from two at once (`&mut self`).
unsafe impl Send for LinkedIo {}

impl LinkedIo {
    pub fn new() -> Result<LinkedIo, String> {
        // before the first call into Stockfish, which build.rs compiles for these processors only
        if !std::arch::is_aarch64_feature_detected!("dotprod") {
            return Err(OLD_CPU.to_string());
        }
        // SAFETY: sf_new takes no argument and returns a new handle or null.
        let handle = unsafe { sf_new() };
        if handle.is_null() {
            return Err("the linked engine did not start".to_string());
        }
        Ok(LinkedIo {
            handle,
            buf: vec![0; 64 * 1024],
        })
    }
}

impl EngineIo for LinkedIo {
    fn send(&mut self, line: &str) -> Result<(), String> {
        let line = CString::new(line).map_err(|e| e.to_string())?;
        // SAFETY: the handle is live until drop, the string ends in NUL.
        unsafe { sf_send(self.handle, line.as_ptr()) };
        Ok(())
    }

    fn read_line(&mut self) -> Result<String, String> {
        // SAFETY: the handle is live until drop, the shim writes at most `cap` bytes into buf.
        let n = unsafe {
            sf_read_line(
                self.handle,
                self.buf.as_mut_ptr().cast(),
                self.buf.len() as c_int,
            )
        };
        match usize::try_from(n) {
            Err(_) => Err("the engine exited".to_string()),
            Ok(n) if n > self.buf.len() => Err(format!(
                "an engine line of {n} bytes did not fit the buffer"
            )),
            Ok(n) => Ok(String::from_utf8_lossy(&self.buf[..n]).into_owned()),
        }
    }
}

impl Drop for LinkedIo {
    fn drop(&mut self) {
        // SAFETY: the handle came from sf_new and is freed once.
        unsafe { sf_free(self.handle) }
    }
}
