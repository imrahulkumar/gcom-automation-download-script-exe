"""Store the CP PLUS password in the current Windows user's Credential Manager."""

import ctypes
import os
import sys
from ctypes import wintypes
from urllib.parse import urlsplit


CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2
ERROR_NOT_FOUND = 1168


class WindowsCredential(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_byte)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


def _target() -> str:
    url = os.getenv("CPPLUS_URL", "https://192.168.29.142/#/")
    host = urlsplit(url).netloc or "192.168.29.142"
    return f"CPPLUS-DVR/{host}"


def _api():
    advapi32 = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
    advapi32.CredWriteW.argtypes = [ctypes.POINTER(WindowsCredential), wintypes.DWORD]
    advapi32.CredWriteW.restype = wintypes.BOOL
    advapi32.CredReadW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.POINTER(WindowsCredential)),
    ]
    advapi32.CredReadW.restype = wintypes.BOOL
    advapi32.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    advapi32.CredDeleteW.restype = wintypes.BOOL
    advapi32.CredFree.argtypes = [ctypes.c_void_p]
    advapi32.CredFree.restype = None
    return advapi32


def save_password(password: str) -> None:
    if sys.platform != "win32":
        raise RuntimeError("Saving the password requires Windows Credential Manager.")
    blob = password.encode("utf-16-le")
    blob_buffer = ctypes.create_string_buffer(blob)
    credential = WindowsCredential()
    credential.Type = CRED_TYPE_GENERIC
    credential.TargetName = _target()
    credential.Comment = "CP PLUS DVR login for the local automation script"
    credential.CredentialBlobSize = len(blob)
    credential.CredentialBlob = ctypes.cast(blob_buffer, ctypes.POINTER(ctypes.c_byte))
    credential.Persist = CRED_PERSIST_LOCAL_MACHINE
    credential.UserName = os.getenv("CPPLUS_USERNAME", "admin")
    if not _api().CredWriteW(ctypes.byref(credential), 0):
        raise ctypes.WinError(ctypes.get_last_error())


def load_saved_password() -> str | None:
    if sys.platform != "win32":
        return None
    advapi32 = _api()
    credential_pointer = ctypes.POINTER(WindowsCredential)()
    found = advapi32.CredReadW(_target(), CRED_TYPE_GENERIC, 0, ctypes.byref(credential_pointer))
    if not found:
        error = ctypes.get_last_error()
        if error == ERROR_NOT_FOUND:
            return None
        raise ctypes.WinError(error)
    try:
        credential = credential_pointer.contents
        blob = ctypes.string_at(credential.CredentialBlob, credential.CredentialBlobSize)
        return blob.decode("utf-16-le")
    finally:
        advapi32.CredFree(credential_pointer)


def delete_saved_password() -> bool:
    if sys.platform != "win32":
        raise RuntimeError("Removing the saved password requires Windows Credential Manager.")
    advapi32 = _api()
    if advapi32.CredDeleteW(_target(), CRED_TYPE_GENERIC, 0):
        return True
    error = ctypes.get_last_error()
    if error == ERROR_NOT_FOUND:
        return False
    raise ctypes.WinError(error)
