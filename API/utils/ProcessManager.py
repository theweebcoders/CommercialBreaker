"""
ProcessManager - focused descendant-process cleanup without third-party modules.

GUI exits must not strand ffmpeg workers or their grandchildren.  Linux uses
/proc, Windows uses Toolhelp32 through ctypes, and other POSIX systems use the
platform's standard process table command.  Callers receive best-effort cleanup:
processes may disappear between discovery and termination, and those races are
intentionally harmless.
"""

from __future__ import annotations

import ctypes
import os
import signal
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path


def terminate_descendant_processes(parent_pid: int | None = None,
                                   grace_seconds: float = 2.0) -> list[int]:
    """Terminate every descendant leaf-first, then force surviving workers.

    Returns the PIDs that received the initial termination request. Process
    identities are rechecked where the platform exposes them so PID reuse does
    not turn exit cleanup into a signal aimed at an unrelated process.
    """
    root_pid = int(parent_pid or os.getpid())
    descendants = _descendants_leaf_first(root_pid, _parent_map())
    identities = {pid: _process_identity(pid) for pid in descendants}
    terminated = []
    for pid in descendants:
        if not _same_process(pid, identities[pid]):
            continue
        try:
            _signal_process(pid, force=False)
            terminated.append(pid)
        except (OSError, PermissionError, ProcessLookupError):
            continue

    deadline = time.monotonic() + max(0.0, float(grace_seconds))
    survivors = set(terminated)
    while survivors and time.monotonic() < deadline:
        survivors = {
            pid for pid in survivors if _same_process(pid, identities[pid])
        }
        if survivors:
            time.sleep(0.05)

    for pid in survivors:
        if not _same_process(pid, identities[pid]):
            continue
        try:
            _signal_process(pid, force=True)
        except (OSError, PermissionError, ProcessLookupError):
            continue
    return terminated


def _parent_map() -> dict[int, int]:
    if sys.platform == "win32":
        return _windows_parent_map()
    if sys.platform.startswith("linux") and Path("/proc").is_dir():
        return _linux_parent_map()
    return _posix_parent_map()


def _linux_parent_map() -> dict[int, int]:
    result = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            # /proc/<pid>/stat: field 1 is pid, field 2 is a parenthesized
            # command that may contain spaces, and field 4 after that is ppid.
            stat = (entry / "stat").read_text(encoding="utf-8", errors="replace")
            closing = stat.rfind(")")
            fields = stat[closing + 2:].split()
            result[int(entry.name)] = int(fields[1])
        except (OSError, ValueError, IndexError):
            continue
    return result


def _posix_parent_map() -> dict[int, int]:
    try:
        completed = subprocess.run(
            ["ps", "-axo", "pid=,ppid="],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    result = {}
    for line in completed.stdout.splitlines():
        fields = line.split()
        if len(fields) != 2:
            continue
        try:
            pid, ppid = map(int, fields)
        except ValueError:
            continue
        result[pid] = ppid
    return result


def _windows_parent_map() -> dict[int, int]:
    from ctypes import wintypes

    TH32CS_SNAPPROCESS = 0x00000002
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot == INVALID_HANDLE_VALUE:
        return {}
    result = {}
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(entry)
    try:
        if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            return result
        while True:
            result[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                break
    finally:
        kernel32.CloseHandle(snapshot)
    return result


def _descendants_leaf_first(root_pid: int, parent_map: dict[int, int]) -> list[int]:
    children: dict[int, list[int]] = defaultdict(list)
    for pid, ppid in parent_map.items():
        if pid != root_pid:
            children[ppid].append(pid)

    ordered = []
    seen = set()

    def visit(pid: int) -> None:
        if pid in seen:
            return
        seen.add(pid)
        for child in children.get(pid, ()):
            visit(child)
        if pid != root_pid:
            ordered.append(pid)

    visit(root_pid)
    return ordered


def _process_identity(pid: int):
    if not sys.platform.startswith("linux"):
        return None
    try:
        stat_text = Path(f"/proc/{pid}/stat").read_text(
            encoding="utf-8", errors="replace"
        )
        closing = stat_text.rfind(")")
        fields = stat_text[closing + 2:].split()
        return fields[19]  # Linux stat field 22: process start time.
    except (OSError, IndexError):
        return None


def _same_process(pid: int, identity) -> bool:
    if identity is not None:
        return _process_identity(pid) == identity
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except ProcessLookupError:
        return False


def _signal_process(pid: int, *, force: bool) -> None:
    if sys.platform == "win32":
        _terminate_windows_process(pid)
    else:
        os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)


def _terminate_windows_process(pid: int) -> None:
    from ctypes import wintypes

    PROCESS_TERMINATE = 0x0001
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.TerminateProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
    if not handle:
        raise OSError(ctypes.get_last_error(), f"Unable to open process {pid}")
    try:
        if not kernel32.TerminateProcess(handle, 0):
            raise OSError(ctypes.get_last_error(), f"Unable to terminate process {pid}")
    finally:
        kernel32.CloseHandle(handle)
