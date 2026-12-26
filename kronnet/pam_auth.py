# kronnet/pam_auth.py - revisa la contraseña del usuario con pam (ctypes, sin dependencias extra)

import ctypes
import ctypes.util
import os

PAM_PROMPT_ECHO_OFF = 1
PAM_PROMPT_ECHO_ON = 2
PAM_BUF_ERR = 5

# servicios de pam que se prueban, en orden ("kronnet" lo instala install.sh)
SERVICES = ("kronnet", "system-auth", "common-auth", "login")


class PamMessage(ctypes.Structure):
    _fields_ = [("msg_style", ctypes.c_int), ("msg", ctypes.c_char_p)]


class PamResponse(ctypes.Structure):
    _fields_ = [("resp", ctypes.c_void_p), ("resp_retcode", ctypes.c_int)]


CONV_FUNC = ctypes.CFUNCTYPE(
    ctypes.c_int, ctypes.c_int,
    ctypes.POINTER(ctypes.POINTER(PamMessage)),
    ctypes.POINTER(ctypes.POINTER(PamResponse)),
    ctypes.c_void_p)


class PamConv(ctypes.Structure):
    _fields_ = [("conv", CONV_FUNC), ("appdata_ptr", ctypes.c_void_p)]


def _load():
    libpam = ctypes.CDLL(ctypes.util.find_library("pam") or "libpam.so.0")
    libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6")
    libc.calloc.restype = ctypes.c_void_p
    libc.calloc.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
    libpam.pam_start.restype = ctypes.c_int
    libpam.pam_start.argtypes = [ctypes.c_char_p, ctypes.c_char_p,
                                 ctypes.POINTER(PamConv), ctypes.POINTER(ctypes.c_void_p)]
    libpam.pam_authenticate.restype = ctypes.c_int
    libpam.pam_authenticate.argtypes = [ctypes.c_void_p, ctypes.c_int]
    libpam.pam_end.restype = ctypes.c_int
    libpam.pam_end.argtypes = [ctypes.c_void_p, ctypes.c_int]
    return libpam, libc


def pam_service(pam_dir="/etc/pam.d"):
    # nombre del servicio de pam a usar, o None si no se puede autenticar
    try:
        _load()
    except OSError:
        return None
    for name in SERVICES:
        if os.path.exists(os.path.join(pam_dir, name)):
            return name
    return None


def check_password(user, password, service):
    # True si la contraseña es la correcta. puede tardar un par de segundos si falla
    try:
        libpam, libc = _load()
    except OSError:
        return False
    pw = password.encode()

    def conv(n, msgs, resp, _data):
        arr = libc.calloc(n, ctypes.sizeof(PamResponse))
        if not arr:
            return PAM_BUF_ERR
        resp[0] = ctypes.cast(arr, ctypes.POINTER(PamResponse))
        for i in range(n):
            if msgs[i].contents.msg_style in (PAM_PROMPT_ECHO_OFF, PAM_PROMPT_ECHO_ON):
                buf = libc.calloc(len(pw) + 1, 1)
                ctypes.memmove(buf, pw, len(pw))
                resp[0][i].resp = buf  # pam libera esto con free()
                resp[0][i].resp_retcode = 0
        return 0

    conv_func = CONV_FUNC(conv)  # tiene que seguir vivo mientras pam lo usa
    pam_conv = PamConv(conv_func, None)
    handle = ctypes.c_void_p()
    rc = libpam.pam_start(service.encode(), user.encode(), ctypes.byref(pam_conv), ctypes.byref(handle))
    if rc != 0:
        return False
    rc = libpam.pam_authenticate(handle, 0)
    libpam.pam_end(handle, rc)
    return rc == 0
