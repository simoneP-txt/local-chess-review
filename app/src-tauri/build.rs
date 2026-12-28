fn main() {
    // the same program from the same code: without it the linker writes the time in it
    if std::env::var("CARGO_CFG_TARGET_ENV").is_ok_and(|env| env == "msvc") {
        println!("cargo:rustc-link-arg-bins=/Brepro");
    }
    tauri_build::build()
}
