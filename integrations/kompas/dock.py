"""Keep the companion window beside the tree in the KOMPAS window."""

import ctypes
from ctypes import wintypes
from pathlib import PureWindowsPath


def find_kompas_window():
    import win32gui
    import win32process

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
    ]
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
    return next(iter(candidates.values()))[1]


def viewport_origin(rectangles, width, height):
    # The model viewport is a wide child on the right, extending to the bottom.
    views = [(left, top, right, bottom) for left, top, right, bottom in rectangles
             if width * 0.13 <= left <= width * 0.40 and right >= width * 0.85
             and 95 <= top <= height * 0.27 and bottom >= height * 0.78]
    if not views:
        return round(width * 0.215), 170
    left, top, _, _ = max(views, key=lambda rect: (rect[1], rect[2] - rect[0]))
    return left, top


def attach(root, owner, tree_width, toolbar_height):
    import win32gui

    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user.GetAncestor.restype = wintypes.HWND
    user.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    dwm = ctypes.WinDLL("dwmapi")
    dwm.DwmGetWindowAttribute.argtypes = [
        wintypes.HWND, wintypes.DWORD, ctypes.POINTER(wintypes.RECT), wintypes.DWORD,
    ]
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
            children = []

            def inspect(child, _):
                if win32gui.IsWindowVisible(child):
                    l, t, r, b = win32gui.GetWindowRect(child)
                    children.append((l - x, t - y, r - x, b - y))

            win32gui.EnumChildWindows(owner, inspect, None)
            left, top = viewport_origin(children, width, height)
            if tree_width is not None:
                left = tree_width
            if toolbar_height is not None:
                top = toolbar_height
            bounds = (x + left, y + top, width, height)
            if last is None or bounds != last:
                pane_width = min(420, max(375, width // 4))
                pane_height = min(600, max(370, height - top - 30))
                raw_left, raw_top, _, _ = win32gui.GetWindowRect(window)
                visible = wintypes.RECT()
                if dwm.DwmGetWindowAttribute(window, 9, ctypes.byref(visible), ctypes.sizeof(visible)) == 0:
                    # Align the visible frame, excluding the invisible resize border.
                    left -= max(0, min(16, visible.left - raw_left))
                    top -= max(0, min(16, visible.top - raw_top))
                win32gui.SetWindowPos(window, 0, x + left, y + top, pane_width, pane_height,
                                      0x0014)  # NOACTIVATE | NOZORDER
                last = bounds
        root.after(350, follow)

    follow()
