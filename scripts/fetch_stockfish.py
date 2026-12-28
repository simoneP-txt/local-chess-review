"""
Downloads Stockfish 19, the engine of the app.

  python scripts/fetch_stockfish.py windows   the official program, as engine/stockfish.exe
  python scripts/fetch_stockfish.py android   the sources and the network, in core/vendor/Stockfish/: the tree that
                                              core/build.rs compiles (see "Android build" in DEVELOPMENT.md)

Every file is checked against the SHA-256 written below and a file with another hash is refused.
The tree is built in core/vendor/Stockfish.tmp and renamed at the end, so an interrupted run keeps
the old tree. The downloaded files stay in core/vendor/ and are reused while their hash matches.

One patch is applied to src/shm.h (SHM_EDITS, feature `shared-network`): see below. It does nothing
unless build.rs defines SF_SHARED_NETWORK. A new Stockfish version needs the patch checked again.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
import tarfile
import zipfile
from pathlib import Path

import requests

ARCHIVE_URL = "https://github.com/official-stockfish/Stockfish/archive/refs/tags/sf_19.tar.gz"
ARCHIVE_FILE = "sf_19.tar.gz"
ARCHIVE_SHA256 = "519b653d0d1ffb96531d982ccbe5c6a19425e8388e0e3c2f70f34b424ab32d76"
# The name of a network is the start of its SHA-256.
NET_NAME = "nn-1a298aa575a0.nnue"
NET_URL = f"https://tests.stockfishchess.org/api/nn/{NET_NAME}"
NET_SHA256 = "1a298aa575a085434d29027978dc36867fe9c5bcea9376654b7a8eba1e52dfc2"

EXE_ZIP_FILE = "stockfish-windows-x86-64-universal.zip"
EXE_ZIP_URL = f"https://github.com/official-stockfish/Stockfish/releases/download/sf_19/{EXE_ZIP_FILE}"
EXE_ZIP_SHA256 = "3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7"
EXE_MEMBER = "stockfish/stockfish-windows-x86-64-universal.exe"

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "core" / "vendor"

# shm.h of sf_19 before and after SHM_EDITS.
SHM_SHA256_BEFORE = "f0c660b640602b35f9fb324fb799cc37448e03c30b678200ce88f565d23a10d5"
SHM_SHA256_AFTER = "59664c7f3622e1f2895bf91887ddd405b3874b4c8770508c99fab081f4c15304"

# Shared network. Android has no system wide shared memory in sf_19, so
# each Engine builds its own copy of the 98 MB network. With SF_SHARED_NETWORK the dummy backend
# of shm.h is replaced by a registry of the process, shm_name -> weak_ptr to one read only copy,
# the way the system wide memory of the other platforms shares it between processes. The last
# Engine that drops the copy frees it. Without the macro the compiled code is that of sf_19.
SHM_EDITS = [
    (
        "#include <memory>\n#include <new>\n",
        "#include <map>\n#include <memory>\n#include <mutex>\n#include <new>\n",
    ),
    (
        "#else\n\n// For systems that don't have shared memory, or support is troublesome.\n",
        """\
#elif defined(SF_SHARED_NETWORK)

// Patch of scripts/fetch_stockfish.py. Process state, as the system wide memory of the other
// platforms is machine state: the Engines of the process share one read only copy per name.
template<typename T>
class SharedMemoryBackend {
   public:
    SharedMemoryBackend() = default;

    SharedMemoryBackend(const std::string& shm_name, const T& value) {
        Registry&                   reg = registry();
        std::lock_guard<std::mutex> lock(reg.mutex);
        std::weak_ptr<T>&           slot = reg.copies[shm_name];
        copy                             = slot.lock();
        if (!copy)
        {
            copy = make_unique_large_page<T>(value);
            slot = copy;
        }
    }

    void* get() const { return copy.get(); }

    bool is_valid() const { return copy != nullptr; }

    SystemWideSharedConstantAllocationStatus get_status() const {
        return is_valid() ? SystemWideSharedConstantAllocationStatus::SharedMemory
                          : SystemWideSharedConstantAllocationStatus::NoAllocation;
    }

    std::optional<std::string> get_error_message() const {
        return is_valid() ? std::nullopt : std::optional<std::string>("No shared copy");
    }

   private:
    struct Registry {
        std::mutex                           mutex;
        std::map<std::string, std::weak_ptr<T>> copies;
    };

    static Registry& registry() {
        static Registry reg;
        return reg;
    }

    std::shared_ptr<T> copy;
};

#else

// For systems that don't have shared memory, or support is troublesome.
""",
    ),
]


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def download_file(url: str, dest: Path) -> None:
    with requests.get(url, stream=True, timeout=300) as resp:
        resp.raise_for_status()
        with dest.open("wb") as f:
            for chunk in resp.iter_content(1 << 20):
                f.write(chunk)


def get_file(vendor: Path, name: str, url: str, expected: str, download) -> Path:
    """vendor/name, downloaded if absent or of another hash, and kept only with the right hash."""
    path = vendor / name
    if path.exists() and sha256(path) == expected:
        return path
    part = path.with_name(name + ".part")
    try:
        download(url, part)
        if sha256(part) != expected:
            raise ValueError(f"{url}: SHA-256 differs from the one in fetch_stockfish.py")
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)
    return path


def extract(archive: Path, dest: Path) -> None:
    """The files of the archive without its top folder; a member outside dest is an error."""
    with tarfile.open(archive) as tar:
        for member in tar.getmembers():
            _, _, rest = member.name.partition("/")
            if not rest:
                continue
            member.name = rest
            tar.extract(member, dest, filter="data")


def patch_shm(path: Path) -> None:
    if sha256(path) != SHM_SHA256_BEFORE:
        raise ValueError(f"{path}: not the shm.h of sf_19")
    text = path.read_bytes().decode()
    for old, new in SHM_EDITS:
        if text.count(old) != 1:
            raise ValueError(f"{path}: patch anchor must match exactly once: {old[:40]!r}")
        text = text.replace(old, new)
    path.write_bytes(text.encode())
    if sha256(path) != SHM_SHA256_AFTER:
        raise ValueError(f"{path}: SHA-256 differs after the patch")


def fetch(vendor: Path = VENDOR, download=download_file) -> Path:
    vendor.mkdir(parents=True, exist_ok=True)
    archive = get_file(vendor, ARCHIVE_FILE, ARCHIVE_URL, ARCHIVE_SHA256, download)
    net = get_file(vendor, NET_NAME, NET_URL, NET_SHA256, download)
    tree, tmp, old = vendor / "Stockfish", vendor / "Stockfish.tmp", vendor / "Stockfish.old"
    for leftover in (tmp, old):
        shutil.rmtree(leftover, ignore_errors=True)
    try:
        extract(archive, tmp)
        shutil.copyfile(net, tmp / "src" / NET_NAME)  # where the incbin of nnue/network.cpp looks
        patch_shm(tmp / "src" / "shm.h")
        if tree.exists():
            os.replace(tree, old)
        os.replace(tmp, tree)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if old.exists() and not tree.exists():
            os.replace(old, tree)  # the swap failed half way: the old tree comes back
    shutil.rmtree(old, ignore_errors=True)
    return tree


def fetch_exe(vendor: Path = VENDOR, engine: Path = ROOT / "engine", download=download_file) -> Path:
    for folder in (vendor, engine):
        folder.mkdir(parents=True, exist_ok=True)
    archive = get_file(vendor, EXE_ZIP_FILE, EXE_ZIP_URL, EXE_ZIP_SHA256, download)
    exe = engine / "stockfish.exe"
    with zipfile.ZipFile(archive) as z:
        exe.write_bytes(z.read(EXE_MEMBER))
    return exe


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("system", choices=["windows", "android"])
    try:
        print(f"Ready: {fetch_exe() if parser.parse_args().system == 'windows' else fetch()}")
    except (OSError, ValueError, requests.RequestException, tarfile.TarError, zipfile.BadZipFile) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
