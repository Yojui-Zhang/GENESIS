"""Process-local, unprivileged write guard for cooperative offline runner."""
import ctypes
import os
import sys

def restrict():
    assert sys.platform == "linux" and os.uname().machine == "x86_64"
    # Linux x86_64 syscall table and documented UAPI, no system config changes.
    # Probe ABI only in the ONE authorized launch, fail closed if absent.
    libc = ctypes.CDLL(None, use_errno=True)
    call = libc.syscall
    call.restype = ctypes.c_long
    abi = call(ctypes.c_long(444), ctypes.c_void_p(), ctypes.c_size_t(0), ctypes.c_uint(1))
    if abi < 1:
        raise OSError(ctypes.get_errno(), "LANDLOCK_ABI_UNAVAILABLE")
    # Rights handled: EXECUTE, WRITE_FILE and REMOVE/MAKE (bits 4..12).
    # Read accesses intentionally unhandled. With no rules, handled rights denied.
    mask = (1 << 0) | (1 << 1) | sum(1 << b for b in range(4, 13))
    if abi >= 2:
        mask |= 1 << 13  # REFER
    if abi >= 3:
        mask |= 1 << 14  # TRUNCATE
    attr = ctypes.c_uint64(mask)
    fd = call(ctypes.c_long(444), ctypes.byref(attr), ctypes.c_size_t(8), ctypes.c_uint(0))
    if fd < 0:
        raise OSError(ctypes.get_errno(), "LANDLOCK_CREATE_FAILED")
    try:
        # PR_SET_NO_NEW_PRIVS is per-process, not a host setting.
        if libc.prctl(38, ctypes.c_ulong(1), ctypes.c_ulong(0), ctypes.c_ulong(0), ctypes.c_ulong(0)) != 0:
            raise OSError(ctypes.get_errno(), "NO_NEW_PRIVS_FAILED")
        if call(ctypes.c_long(446), ctypes.c_int(fd), ctypes.c_uint(0)) != 0:
            raise OSError(ctypes.get_errno(), "LANDLOCK_RESTRICT_FAILED")
    finally:
        os.close(fd)
    # Already-open inherited trace/result FDs and pipes remain writable.
    # ABI<3 cannot deny native path truncate; known code plus audit forbids that.
    # This is NOT an adversarial sandbox and does not guard host-side outputs.
    def audit(event, args):
        if event == "open":
            _path, mode, flags = args
            if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                raise PermissionError("PATH_WRITE_FORBIDDEN")
            if mode is not None and any(c in mode for c in "wax+"):
                raise PermissionError("PATH_WRITE_FORBIDDEN")
        elif event.startswith(("socket.", "subprocess.", "os.exec", "os.posix_spawn", "os.fork")) or event in {
            "os.truncate", "os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.link",
            "os.symlink", "os.chmod", "os.chown", "os.utime", "os.system", "os.setxattr",
            "os.removexattr", "shutil.copyfile",
        }:
            raise PermissionError("OUT_OF_SCOPE_OPERATION")
    sys.addaudithook(audit)
    return {"abi": int(abi), "handled_fs_mask": mask, "truncate_right": abi >= 3,
            "preopened_writable_only": True, "python_audit": True}
