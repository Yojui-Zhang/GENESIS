"""One scoped offline check, or a project-free boundary preflight."""
import ctypes
import errno
import os
import resource
import socket
import sys
import time

def boundary():
    assert len(os.sched_getaffinity(0)) == 1
    assert resource.getrlimit(resource.RLIMIT_AS) == (536870912,)*2
    assert resource.getrlimit(resource.RLIMIT_CORE) == (0,)*2
    assert resource.getrlimit(resource.RLIMIT_NPROC) == (0,)*2
    assert resource.getrlimit(resource.RLIMIT_FSIZE) == (524288,)*2
    libc = ctypes.CDLL(None, use_errno=True)
    assert libc.prctl(4, 0, 0, 0, 0) == 0  # PR_SET_DUMPABLE
    assert libc.prctl(3, 0, 0, 0, 0) == 0  # PR_GET_DUMPABLE
    sec = ctypes.CDLL('libseccomp.so.2')
    sec.seccomp_init.argtypes = [ctypes.c_uint32]
    sec.seccomp_init.restype = ctypes.c_void_p
    sec.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    sec.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                    ctypes.c_int, ctypes.c_uint]
    sec.seccomp_load.argtypes = [ctypes.c_void_p]
    sec.seccomp_release.argtypes = [ctypes.c_void_p]
    sec.seccomp_release.restype = None
    ctx = sec.seccomp_init(0x7fff0000)  # SCMP_ACT_ALLOW
    assert ctx
    try:
        for name in (b'socket', b'socketpair', b'fork', b'vfork', b'clone',
                     b'clone3', b'execve', b'execveat', b'io_uring_setup'):
            nr = sec.seccomp_syscall_resolve_name(name)
            assert nr >= 0 and sec.seccomp_rule_add(ctx, 0x00050000 | errno.EPERM, nr, 0) == 0
        assert sec.seccomp_load(ctx) == 0
    finally:
        sec.seccomp_release(ctx)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM):
            raise AssertionError('socket unexpectedly permitted')
    except PermissionError as exc:
        assert exc.errno == errno.EPERM
    assert os.statvfs('/src').f_flag & os.ST_RDONLY
    assert not os.path.exists('/workspace/scratch')
    print('BOUNDARY: one CPU; AS 512MiB; FSIZE 512KiB; NPROC 0; no dump; socket denied; source RO', flush=True)

if __name__ == '__main__':
    start = time.monotonic()
    boundary()
    if sys.argv[1:] == ['--preflight']:
        print('PREFLIGHT ONLY; no project imports', flush=True)
        sys.exit(0)
    assert not sys.argv[1:]
    sys.path.insert(0, '/src')
    import unittest
    from genesis_lite import color
    from genesis_lite.world import render
    assert render.srgb_to_linear is color.srgb_to_linear
    assert render.linear_to_srgb is color.linear_to_srgb
    assert 'torch' not in sys.modules
    suite = unittest.defaultTestLoader.discover(
        '/src/research/i1_cloud_integration_review', pattern='test_passive_range.py')
    assert suite.countTestCases() == 4
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    assert 'torch' not in sys.modules
    print('peak_rss_kib=', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          'elapsed_s=', time.monotonic()-start, flush=True)
    sys.exit(0 if result.wasSuccessful() and result.testsRun == 4 and not result.skipped else 1)
