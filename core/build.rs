//! Compiles Stockfish 19 and cpp/sfshim.cpp into the library, for Android only. Windows runs the
//! official exe as a process and builds nothing here. The sources come from
//! `scripts/fetch_stockfish.py` into `vendor/Stockfish/`.
//!
//! Two choices for the engines sharing one process:
//! - `-DNO_TABLEBASES` (sf_19's own switch): `Engine::search_clear`, which every `ucinewgame`
//!   runs, calls `Tablebases::init`, which rewrites process state (`TBTables`, `MaxCardinality`,
//!   `TBFile::Paths`) while other instances search. The switch turns it into an empty function.
//!   With `SyzygyPath` empty no answer changes. The cost: no tablebases, which the app never uses.
//! - Feature `shared-network` defines `SF_SHARED_NETWORK`, which turns on the patch that
//!   `fetch_stockfish.py` puts in `src/shm.h`: the instances of the process share one copy of the
//!   network (Android has no system wide shared memory in sf_19). With 4 engines at depth 15 the
//!   test phone analyzes 1.26 times faster with it, in 330 MiB less.
use std::env;
use std::path::PathBuf;

// SRCS of the sf_19 Makefile without main.cpp: cpp/sfshim.cpp drives the Engine class instead.
const SOURCES: &[&str] = &[
    "attacks.cpp",
    "benchmark.cpp",
    "bitboard.cpp",
    "evaluate.cpp",
    "misc.cpp",
    "movegen.cpp",
    "movepick.cpp",
    "position.cpp",
    "search.cpp",
    "thread.cpp",
    "timeman.cpp",
    "tt.cpp",
    "uci.cpp",
    "ucioption.cpp",
    "tune.cpp",
    "syzygy/tbprobe.cpp",
    "nnue/nnue_accumulator.cpp",
    "nnue/nnue_misc.cpp",
    "nnue/network.cpp",
    "nnue/features/half_ka_v2_hm.cpp",
    "nnue/features/full_threats.cpp",
    "nnue/features/pp_3wide.cpp",
    "engine.cpp",
    "score.cpp",
    "memory.cpp",
];

// shortcut: the code needs a CPU with dotprod (armv8.2-a+dotprod) and checks nothing at run time,
// so an older phone dies on an illegal instruction; add a build without dotprod and pick one at
// start before the app ships to phones other than the test phone.
// CXXFLAGS of `make build ARCH=armv8-dotprod COMP=ndk` in sf_19, the target the official binary
// picked on the phone in the phase 4 spike, minus -fPIE (cc builds -fPIC) and -flto=full (rustc
// runs the final link).
const FLAGS: &[&str] = &[
    "-std=c++17",
    "-Wall",
    "-Wcast-qual",
    "-fno-exceptions",
    "-stdlib=libc++",
    "-DNDEBUG",
    "-O3",
    "-funroll-loops",
    "-DIS_64BIT",
    "-DUSE_POPCNT",
    "-DUSE_NEON=8",
    "-march=armv8.2-a+dotprod",
    "-DUSE_NEON_DOTPROD",
    "-DARCH=armv8-dotprod",
    "-DNO_TABLEBASES",
    "-Xclang",
    "-mllvm",
    "-Xclang",
    "-inline-threshold=500",
];

fn main() {
    // without this line Cargo reruns the script, and rebuilds the library, at any change in the package
    println!("cargo:rerun-if-changed=build.rs");
    if env::var("CARGO_CFG_TARGET_OS").is_ok_and(|os| os == "android") {
        link_stockfish();
    }
}

/// Compiles vendor/Stockfish (sf_19, with its net) and cpp/sfshim.cpp into the library.
fn link_stockfish() {
    let arch = env::var("CARGO_CFG_TARGET_ARCH").unwrap();
    assert!(
        arch == "aarch64",
        "Stockfish is built with the aarch64 flags of ARCH=armv8-dotprod only, not for {arch}"
    );
    let src = PathBuf::from(env::var("CARGO_MANIFEST_DIR").unwrap()).join("vendor/Stockfish/src");
    assert!(
        src.join("shm.h").exists(),
        "no Stockfish sources in {}: run scripts/fetch_stockfish.py",
        src.display()
    );
    let mut build = cc::Build::new();
    build
        .cpp(true)
        .opt_level(3) // -O3 without -g in a debug build too: cc takes both from the cargo profile
        .debug(false)
        .extra_warnings(false) // no -Wextra: the Makefile's warnings are -Wall -Wcast-qual
        .include(&src) // also where the .incbin of nnue/network.cpp finds the net, as from make's cwd
        .files(SOURCES.iter().map(|file| src.join(file)))
        .file("cpp/sfshim.cpp")
        .cpp_link_stdlib("c++_static"); // no libc++_shared.so to ship next to the binary
    for flag in FLAGS {
        build.flag(flag);
    }
    if env::var_os("CARGO_FEATURE_SHARED_NETWORK").is_some() {
        build.define("SF_SHARED_NETWORK", None);
    }
    build.compile("stockfish");
    println!("cargo:rustc-link-lib=c++abi"); // libc++_static.a leaves it out
    println!("cargo:rerun-if-changed=cpp/sfshim.cpp");
    println!("cargo:rerun-if-changed=vendor/Stockfish/src");
    println!("cargo:rerun-if-env-changed=CARGO_FEATURE_SHARED_NETWORK");
}
