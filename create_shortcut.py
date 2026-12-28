"""Create SmartHomeAI.lnk beside the launcher. Never modify the Desktop or registry."""

import ctypes as ct
import os
from pathlib import Path
import sys
from uuid import UUID

from branding import APP_ID, APP_NAME, ICON, ROOT


def guid(value):
    return (ct.c_byte * 16).from_buffer_copy(UUID(value).bytes_le)


def create_shortcut(exe=None,folder=None):
    if sys.platform != "win32":
        raise SystemExit("This shortcut requires Windows.")
    # Shell link COM interfaces, with HRESULT failure checking.
    ole = ct.OleDLL("ole32")
    ptr = ct.c_void_p
    text = ct.c_wchar_p
    integer = ct.c_int
    link, store, file = ptr(), ptr(), ptr()
    target = exe or next((p for p in (ROOT / ".venv-smart/Scripts/pythonw.exe",
                              ROOT / ".venv/Scripts/pythonw.exe",
                              Path(sys.executable).with_name("pythonw.exe")) if p.is_file()), None)
    if not target or not ICON.is_file():
        raise SystemExit("Run run_windows.cmd once and check assets/icons/app_icon.ico.")
    path = folder / "SmartHome AI.lnk" if exe else ROOT / (APP_NAME + ".lnk")

    def method(obj, slot, *types):
        table = ct.cast(obj, ct.POINTER(ct.POINTER(ptr))).contents
        prototype = ct.WINFUNCTYPE(ct.HRESULT, ptr, *types)
        return prototype(table[slot])

    ole.CoInitialize(None)
    try:
        # CLSID_ShellLink and IID_IShellLinkW
        ole.CoCreateInstance(guid("00021401-0000-0000-C000-000000000046"), None, 1,
                             guid("000214F9-0000-0000-C000-000000000046"), ct.byref(link))
        method(link, 20, text)(link, str(target))  # SetPath
        method(link, 9, text)(link, str(exe.parent if exe else ROOT))  # SetWorkingDirectory
        if not exe:
            method(link, 11, text)(link, '-B "' + str(ROOT / "SmartHomeAI.pyw") + '"')
        method(link, 7, text)(link, APP_NAME)  # SetDescription
        method(link, 17, text, integer)(link, str(exe or ICON), 0)

        # IPropertyStore, PKEY_AppUserModel_ID and PROPVARIANT (VT_LPWSTR).
        query = method(link, 0, ptr, ptr)
        query(link, guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), ct.byref(store))
        key = ct.create_string_buffer(UUID("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3").bytes_le
                                      + (5).to_bytes(4, "little"))
        value = ct.create_string_buffer(24)
        ct.c_ushort.from_buffer(value).value = 31
        app_id = ct.create_unicode_buffer(APP_ID)
        ptr.from_buffer(value, 8).value = ct.addressof(app_id)
        method(store, 6, ptr, ptr)(store, key, value)
        method(store, 7)(store)
        # IPersistFile.Save
        query(link, guid("0000010B-0000-0000-C000-000000000046"), ct.byref(file))
        method(file, 6, text, integer)(file, os.fspath(path), 1)
    finally:
        for obj in (file, store, link):
            if obj:
                table = ct.cast(obj, ct.POINTER(ct.POINTER(ptr))).contents
                ct.WINFUNCTYPE(ct.c_ulong, ptr)(table[2])(obj)
        ole.CoUninitialize()
    return path


if __name__ == "__main__":
    if len(sys.argv)>1:
        path = Path(sys.argv[1]).resolve(strict=True)
        for folder in sys.argv[2:]:
            print(create_shortcut(path,Path(folder)))
    else:
        print(create_shortcut())
