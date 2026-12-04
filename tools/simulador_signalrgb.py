"""Simulador do SignalRGB para testar ghosting no Redragon K552 (firmware SMK).

Manda quadros de cor para os LEDs, no mesmo formato do plugin Redragon_K552_RGB.js,
e conta as teclas que o K552 "aperta" sozinho.

Uso:  python tools/simulador_signalrgb.py            (cada fase dura 15 s)
      python tools/simulador_signalrgb.py --seg 30   (fases mais longas)

Nao precisa instalar nada. So conta teclas do K552 enquanto esta janela esta na
frente. Nada e gravado em arquivo e nada e enviado para a internet.
"""
import argparse
import ctypes as C
import queue
import random
import threading
import time
import tkinter as tk
from ctypes import wintypes as W
from tkinter import ttk

VID, PID = 0x1209, 0x5552
ROWS, COLS = 6, 17
REPORT_ID_RGB = 8
REPORT_SIZE = ROWS * COLS * 3  # 306
TARGET_FPS = 60  # o SignalRGB tenta isso; o teclado aceita menos (mostrado na tela)

# ------------------------------------------------------------------ LEDs: cores

def pack_frame(cores):
    """cores[linha][coluna] = (r, g, b) -> bytes do report, igual ao plugin."""
    d = bytearray(REPORT_SIZE)
    for r in range(ROWS):
        for c in range(COLS):
            vr, vg, vb = cores[r][c]
            base = r * COLS * 3 + c
            d[base] = vg
            d[base + COLS] = vr
            d[base + COLS * 2] = vb
    return bytes([REPORT_ID_RGB]) + bytes(d)


def roda_de_cor(h):
    h &= 255
    if h < 85:
        return (255 - h * 3, h * 3, 0)
    if h < 170:
        h -= 85
        return (0, 255 - h * 3, h * 3)
    h -= 170
    return (h * 3, 0, 255 - h * 3)


def liso(cor):
    return lambda t, est: [[cor] * COLS for _ in range(ROWS)]


def arco_iris(t, est):
    return [[roda_de_cor(int(t * 100) + c * 15 + r * 10) for c in range(COLS)] for r in range(ROWS)]


def confete(t, est):
    """Troca a cor de 1 em cada 10 teclas por quadro (sem piscar o teclado inteiro)."""
    if 'cores' not in est:
        est['cores'] = [[roda_de_cor(random.randrange(256)) for _ in range(COLS)] for _ in range(ROWS)]
    for _ in range(ROWS * COLS // 10):
        est['cores'][random.randrange(ROWS)][random.randrange(COLS)] = roda_de_cor(random.randrange(256))
    return est['cores']


def tela_agitada(t, est):
    """Todas as teclas mudam de cor a cada quadro, como video ou jogo no SignalRGB."""
    return [[roda_de_cor(random.randrange(256)) for _ in range(COLS)] for _ in range(ROWS)]


def colunas_alternadas(t, est):
    """Colunas vizinhas acesas/apagadas no maximo, trocando 2x por segundo: e a
    maior diferenca eletrica entre colunas. Lento de proposito, para nao piscar."""
    lado = int(t * 2) & 1
    return [[(255, 255, 255) if (c + lado) & 1 else (0, 0, 0) for c in range(COLS)] for _ in range(ROWS)]


# nome, funcao de cor (None = nao manda nada)
FASES = [
    ('Sem mandar nada (comparacao)', None),
    ('LEDs apagados', liso((0, 0, 0))),
    ('Arco-iris', arco_iris),
    ('Confete', confete),
    ('Tela agitada (tudo muda)', tela_agitada),
    ('Colunas alternadas', colunas_alternadas),
    ('Branco no maximo', liso((255, 255, 255))),
]

# ----------------------------------------------------------- HID: achar e enviar


class GUID(C.Structure):
    _fields_ = [('a', C.c_ulong), ('b', C.c_ushort), ('c', C.c_ushort), ('d', C.c_ubyte * 8)]


class DevIface(C.Structure):
    _fields_ = [('cb', W.DWORD), ('guid', GUID), ('flags', W.DWORD), ('res', C.c_void_p)]


class IfaceDetail(C.Structure):
    _fields_ = [('cb', W.DWORD), ('path', C.c_wchar * 1024)]


class Attr(C.Structure):
    _fields_ = [('size', C.c_ulong), ('vid', C.c_ushort), ('pid', C.c_ushort), ('ver', C.c_ushort)]


class Caps(C.Structure):
    _fields_ = [('usage', C.c_ushort), ('page', C.c_ushort), ('inlen', C.c_ushort), ('outlen', C.c_ushort),
                ('featlen', C.c_ushort), ('res', C.c_ushort * 17), ('n', C.c_ushort * 10)]


k32 = C.WinDLL('kernel32', use_last_error=True)
hid = C.WinDLL('hid')
setup = C.WinDLL('setupapi')
u32 = C.WinDLL('user32', use_last_error=True)
winmm = C.WinDLL('winmm')

INVALID = C.c_void_p(-1).value
k32.CreateFileW.restype = C.c_void_p
k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, C.c_void_p]
k32.WriteFile.argtypes = [C.c_void_p, C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.c_void_p]
k32.CloseHandle.argtypes = [C.c_void_p]
hid.HidD_GetAttributes.argtypes = [C.c_void_p, C.POINTER(Attr)]
hid.HidD_GetPreparsedData.argtypes = [C.c_void_p, C.POINTER(C.c_void_p)]
hid.HidD_FreePreparsedData.argtypes = [C.c_void_p]
hid.HidP_GetCaps.argtypes = [C.c_void_p, C.POINTER(Caps)]
setup.SetupDiGetClassDevsW.restype = C.c_void_p
setup.SetupDiGetClassDevsW.argtypes = [C.POINTER(GUID), W.LPCWSTR, C.c_void_p, W.DWORD]
setup.SetupDiEnumDeviceInterfaces.argtypes = [C.c_void_p, C.c_void_p, C.POINTER(GUID), W.DWORD, C.POINTER(DevIface)]
setup.SetupDiGetDeviceInterfaceDetailW.argtypes = [C.c_void_p, C.POINTER(DevIface), C.c_void_p, W.DWORD, C.c_void_p, C.c_void_p]
setup.SetupDiDestroyDeviceInfoList.argtypes = [C.c_void_p]


def caminhos_hid():
    g = GUID()
    hid.HidD_GetHidGuid(C.byref(g))
    h = setup.SetupDiGetClassDevsW(C.byref(g), None, None, 0x12)
    i, out = 0, []
    while True:
        d = DevIface()
        d.cb = C.sizeof(DevIface)
        if not setup.SetupDiEnumDeviceInterfaces(h, None, C.byref(g), i, C.byref(d)):
            break
        det = IfaceDetail()
        det.cb = 8 if C.sizeof(C.c_void_p) == 8 else 6
        if setup.SetupDiGetDeviceInterfaceDetailW(h, C.byref(d), C.byref(det), C.sizeof(det), None, None):
            out.append(det.path)
        i += 1
    setup.SetupDiDestroyDeviceInfoList(h)
    return out


def achar_leds():
    """Caminho da colecao de LEDs do K552 (pagina FF00, uso 2), ou None."""
    for p in caminhos_hid():
        if 'vid_1209&pid_5552' not in p.lower():
            continue
        h = k32.CreateFileW(p, 0, 3, None, 3, 0, None)  # so consulta, sem abrir para escrita
        if h == INVALID:
            continue
        a = Attr()
        a.size = C.sizeof(Attr)
        caps, pp, ok = Caps(), C.c_void_p(), False
        if hid.HidD_GetAttributes(h, C.byref(a)) and (a.vid, a.pid) == (VID, PID):
            if hid.HidD_GetPreparsedData(h, C.byref(pp)):
                hid.HidP_GetCaps(pp, C.byref(caps))
                hid.HidD_FreePreparsedData(pp)
                ok = (caps.page, caps.usage, caps.outlen) == (0xFF00, 2, REPORT_SIZE + 1)
        k32.CloseHandle(h)
        if ok:
            return p
    return None


class Enviador(threading.Thread):
    """Manda quadros sem parar enquanto houver um padrao escolhido."""

    def __init__(self):
        super().__init__(daemon=True)
        self.padrao = None
        self.fps = 0.0
        self.quadros = 0
        self.erros = 0
        self.conectado = False

    def run(self):
        winmm.timeBeginPeriod(1)
        h, est, atual, t0, marca = None, {}, None, time.perf_counter(), time.perf_counter()
        n, procura = 0, 0.0
        while True:
            agora = time.perf_counter()
            if agora - marca >= 1:
                self.fps, n, marca = n / (agora - marca), 0, agora
            if h is None:
                if agora < procura:
                    time.sleep(0.05)
                    continue
                procura = agora + 1
                p = achar_leds()
                if p:
                    h = k32.CreateFileW(p, 0x40000000, 3, None, 3, 0, None)
                    if h == INVALID:
                        h = None
                self.conectado = h is not None
                continue
            f = self.padrao
            if f is None:
                n = 0
                # o teclado pode ter sido desligado: confere de vez em quando
                if agora >= procura:
                    procura = agora + 2
                    if achar_leds() is None:
                        k32.CloseHandle(h)
                        h = None
                        self.conectado = False
                time.sleep(0.02)
                continue
            if f is not atual:
                atual, est, t0 = f, {}, agora
            buf = pack_frame(f(agora - t0, est))
            w = W.DWORD()
            if k32.WriteFile(h, buf, len(buf), C.byref(w), None):
                self.quadros += 1
                n += 1
            else:
                self.erros += 1
                k32.CloseHandle(h)
                h = None
                self.conectado = False
                continue
            espera = 1 / TARGET_FPS - (time.perf_counter() - agora)
            if espera > 0:
                time.sleep(espera)


# ------------------------------------------------- Teclas do K552 (raw input)

LRESULT = C.c_ssize_t
PROC = C.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
u32.DefWindowProcW.restype = LRESULT
u32.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
u32.CreateWindowExW.restype = W.HWND
u32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD] + [C.c_int] * 4 + [W.HWND, W.HANDLE, W.HANDLE, C.c_void_p]
u32.GetRawInputData.argtypes = [C.c_void_p, W.UINT, C.c_void_p, C.POINTER(W.UINT), W.UINT]
u32.GetRawInputDeviceInfoW.argtypes = [W.HANDLE, W.UINT, C.c_void_p, C.POINTER(W.UINT)]
u32.GetForegroundWindow.restype = W.HWND
u32.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
u32.GetKeyNameTextW.argtypes = [C.c_long, W.LPWSTR, C.c_int]


class WC(C.Structure):
    _fields_ = [('style', W.UINT), ('proc', PROC), ('a', C.c_int), ('b', C.c_int), ('inst', W.HINSTANCE), ('icon', W.HANDLE),
                ('cur', W.HANDLE), ('bg', W.HANDLE), ('menu', W.LPCWSTR), ('name', W.LPCWSTR)]


class RID(C.Structure):
    _fields_ = [('page', W.USHORT), ('usage', W.USHORT), ('flags', W.DWORD), ('hwnd', W.HWND)]


class HDR(C.Structure):
    _fields_ = [('type', W.DWORD), ('size', W.DWORD), ('dev', W.HANDLE), ('wp', W.WPARAM)]


def janela_na_frente():
    pid = W.DWORD()
    u32.GetWindowThreadProcessId(u32.GetForegroundWindow(), C.byref(pid))
    return pid.value == k32.GetCurrentProcessId()


class Teclas(threading.Thread):
    """Poe (vkey, nome) na fila a cada tecla do K552 apertada (sem repeticao automatica)."""

    def __init__(self):
        super().__init__(daemon=True)
        self.fila = queue.Queue()
        self.baixas = set()
        self.nomes = {}

    def eh_k552(self, dev):
        if dev not in self.nomes:
            n = W.UINT(0)
            u32.GetRawInputDeviceInfoW(dev, 0x20000007, None, C.byref(n))
            b = C.create_unicode_buffer(n.value + 1)
            u32.GetRawInputDeviceInfoW(dev, 0x20000007, b, C.byref(n))
            self.nomes[dev] = 'VID_1209&PID_5552' in b.value.upper()
        return self.nomes[dev]

    def proc(self, hw, msg, wp, lp):
        if msg == 0xFF:
            n = W.UINT(0)
            u32.GetRawInputData(lp, 0x10000003, None, C.byref(n), C.sizeof(HDR))
            b = C.create_string_buffer(max(n.value, 64))
            u32.GetRawInputData(lp, 0x10000003, b, C.byref(n), C.sizeof(HDR))
            h = HDR.from_buffer(b)
            if h.type == 1 and self.eh_k552(h.dev):
                k = C.cast(C.byref(b, C.sizeof(HDR)), C.POINTER(W.USHORT))
                self.tecla(k[0], k[1], k[3])
        return u32.DefWindowProcW(hw, msg, wp, lp)

    def tecla(self, scan, flags, vkey):
        ident = (scan, flags & 6)
        if flags & 1:
            self.baixas.discard(ident)
        elif ident not in self.baixas:
            self.baixas.add(ident)
            if janela_na_frente():  # fora desta janela as teclas sao ignoradas
                t = C.create_unicode_buffer(40)
                u32.GetKeyNameTextW((scan << 16) | ((flags & 2) << 23), t, 40)
                self.fila.put((vkey, t.value or 'tecla %d' % vkey))

    def run(self):
        self._cb = PROC(self.proc)
        wc = WC()
        wc.proc = self._cb
        wc.name = 'simsignalrgb'
        u32.RegisterClassW(C.byref(wc))
        hw = u32.CreateWindowExW(0, 'simsignalrgb', 'x', 0, 0, 0, 0, 0, None, None, None, None)
        r = RID(1, 6, 0x100, hw)
        u32.RegisterRawInputDevices(C.byref(r), 1, C.sizeof(RID))
        m = W.MSG()
        while u32.GetMessageW(C.byref(m), None, 0, 0) > 0:
            u32.DispatchMessageW(C.byref(m))


# ---------------------------------------------------------------------- Janela

class App:
    def __init__(self, seg):
        self.seg = seg
        self.env, self.tec = Enviador(), Teclas()
        self.fase = None
        self.permitidas = set()
        self.root = r = tk.Tk()
        r.title('Simulador SignalRGB - teste de ghosting do K552')
        self.status = tk.StringVar()
        self.instr = tk.StringVar(value='Feche o SignalRGB. Escolha um teste.')
        ttk.Label(r, textvariable=self.status, padding=8).pack(anchor='w')
        bar = ttk.Frame(r, padding=8)
        bar.pack(anchor='w')
        # takefocus=0: a barra de espaco ou Enter do teclado nao aciona os botoes
        for txt, cmd in (('Teste 1: nao tocar no teclado', lambda: self.comecar('')),
                         ('Teste 2: so A S D e J K L', lambda: self.comecar('ASDJKL')),
                         ('Parar', self.parar)):
            ttk.Button(bar, text=txt, command=cmd, takefocus=0).pack(side='left', padx=4)
        ttk.Label(r, textvariable=self.instr, padding=8, font=('Segoe UI', 12, 'bold'), wraplength=760).pack(anchor='w')
        cols = ('teste', 'fase', 'fant', 'quais', 'certas', 'fps', 'obs')
        self.tab = ttk.Treeview(r, columns=cols, show='headings', height=12, takefocus=0)
        for c, t, w in zip(cols, ('Teste', 'LEDs', 'Fantasmas', 'Quais teclas', 'Teclas certas', 'Quadros/s', 'Aviso'),
                           (60, 190, 80, 200, 90, 80, 160)):
            self.tab.heading(c, text=t)
            self.tab.column(c, width=w)
        self.tab.pack(padx=8, pady=8, fill='both', expand=True)
        self.env.start()
        self.tec.start()
        self.teste = ''
        self.tique()

    def comecar(self, permitidas):
        if not self.env.conectado:
            self.instr.set('K552 nao encontrado. Ligue o teclado no USB e espere 10 segundos.')
            return
        self.permitidas = {ord(c) for c in permitidas}
        self.teste = '2' if permitidas else '1'
        self.root.focus_force()
        self.nova_fase(0)

    def nova_fase(self, i):
        while not self.tec.fila.empty():
            self.tec.fila.get()
        self.tec.baixas.clear()
        self.fase = i
        self.fant, self.certas, self.foco, self.caiu, self.err0 = {}, 0, False, False, self.env.erros
        self.q0, self.t_fase = self.env.quadros, time.perf_counter()
        self.fim = time.monotonic() + self.seg
        self.env.padrao = FASES[i][1]

    def fechar_fase(self, parou=False):
        nome, f = FASES[self.fase]
        dt = max(time.perf_counter() - self.t_fase, 0.001)
        fps = '-' if f is None else '%.0f' % ((self.env.quadros - self.q0) / dt)
        obs = [m for c, m in ((self.foco, 'janela perdeu o foco'), (self.caiu, 'teclado desconectou'),
                              (self.env.erros > self.err0, 'erro ao enviar'), (parou, 'interrompido')) if c]
        quais = ', '.join('%s x%d' % kv for kv in sorted(self.fant.items(), key=lambda x: -x[1]))
        self.tab.insert('', 'end', values=(self.teste, nome, sum(self.fant.values()), quais, self.certas, fps, '; '.join(obs)))

    def parar(self):
        if self.fase is not None:
            self.fechar_fase(parou=True)
        self.fase, self.env.padrao = None, None
        self.instr.set('Parado.')

    def tique(self):
        self.status.set('K552: %s   |   %s' % ('conectado' if self.env.conectado else 'NAO encontrado',
                        '%.0f quadros/s' % self.env.fps if self.env.padrao else 'sem enviar cores'))
        if self.fase is not None:
            while not self.tec.fila.empty():
                vk, nome = self.tec.fila.get()
                if vk in self.permitidas:
                    self.certas += 1
                else:
                    self.fant[nome] = self.fant.get(nome, 0) + 1
            self.foco |= not janela_na_frente()
            self.caiu |= not self.env.conectado
            resta = self.fim - time.monotonic()
            o_que = ('segure A S D e aperte J, K e L varias vezes' if self.permitidas else 'NAO toque no teclado')
            self.instr.set('Fase %d de %d - %s: %s. %d s' % (self.fase + 1, len(FASES), FASES[self.fase][0], o_que, max(resta, 0)))
            if resta <= 0:
                self.fechar_fase()
                if self.fase + 1 < len(FASES):
                    self.nova_fase(self.fase + 1)
                else:
                    self.fase, self.env.padrao = None, None
                    self.instr.set('Teste %s terminado. Fantasmas = teclas que apareceram sem voce apertar.' % self.teste)
        self.root.after(100, self.tique)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--seg', type=int, default=15, help='segundos por fase')
    App(ap.parse_args().seg).root.mainloop()
