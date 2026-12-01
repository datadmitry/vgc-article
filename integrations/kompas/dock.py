"""Keep the companion window beside the tree in the KOMPAS window."""

import ctypes
from ctypes import wintypes
from pathlib import PureWindowsPath


def attach(root, tree_width):
    import win32gui
    import win32process

    user = ctypes.WinDLL("user32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
    ]
    user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user.GetAncestor.restype = wintypes.HWND
    user.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    candidates = {}

    def inspect(handle, _):
        if not win32gui.IsWindowVisible(handle) or win32gui.GetWindow(handle, 4):
            return
        _, pid = win32process.GetWindowThreadProcessId(handle)
        process = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not process:
            return
        try:
            path = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(path))
            if not kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
                return
        finally:
            kernel.CloseHandle(process)
        executable = PureWindowsPath(path.value).stem.casefold()
        if executable in {"kompas", "kompas3d", "kompas-3d"}:
            left, top, right, bottom = win32gui.GetWindowRect(handle)
            area = (right - left) * (bottom - top)
            if pid not in candidates or area > candidates[pid][0]:
                candidates[pid] = area, handle

    win32gui.EnumWindows(inspect, None)
    if len(candidates) != 1:
        return
    _, owner = next(iter(candidates.values()))
    root.update_idletasks()
    window = user.GetAncestor(root.winfo_id(), 2)  # GA_ROOT
    if not window:
        return
    ctypes.set_last_error(0)
    previous = user.SetWindowLongPtrW(window, -8, owner)  # GWLP_HWNDPARENT
    if not previous and ctypes.get_last_error():
        return

    last = None

    def follow():
        nonlocal last
        if not win32gui.IsWindow(owner):
            root.destroy()
            return
        if not win32gui.IsIconic(owner):
            x, y = win32gui.ClientToScreen(owner, (0, 0))
            _, _, width, height = win32gui.GetClientRect(owner)
            bounds = (x, y, width, height)
            if last is None or bounds != last:
                offset = tree_width if tree_width is not None else round(width * 0.21)
                pane_width = min(535, max(410, width // 3))
                pane_height = min(790, max(410, height - 220))
                # SetWindowPos accepts signed coordinates on a secondary display.
                win32gui.SetWindowPos(window, 0, x + max(0, offset), y + 145,
                                      pane_width, pane_height, 0x0014)  # NOACTIVATE | NOZORDER
                last = bounds
        root.after(350, follow)

    follow()
