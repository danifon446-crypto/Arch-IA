"""
observador.py
-------------
Ubicacion: Arche/core/vision/observador.py

El hilo que mira tu pantalla de a ratos y decide CUÁNDO vale la pena pensar en una sugerencia:

  * solo mira la ventana que tienes delante, y solo cuando llevas un rato en ella (no a cada cambio);
  * cada ventana (programa + título) se piensa una vez; si vuelves a ella más tarde, otra vez;
  * respeta la espera por programa, el máximo por hora, las horas de silencio y las apps silenciadas;
  * no mira las ventanas de Arché ni las de privacidad.py.

Ctrl+Alt+A pausa o reanuda los ojos en cualquier momento.
"""

import ctypes
import threading
import time
from ctypes import wintypes

from core.nucleo import comun
from core.vision import ojos, privacidad, sugeridor


class Observador:
    def __init__(self, cfg, anunciar, ventana=ojos.ventana_activa, leer=ojos.leer,
                 capturar=ojos.capturar, sugerir=sugeridor.sugerir, reloj=time.time):
        self.cfg = cfg                 # función que devuelve la config actual (dict)
        self.anunciar = anunciar       # anunciar(texto, lectura)
        self._ventana, self._leer, self._capturar, self._sugerir = ventana, leer, capturar, sugerir
        self._reloj = reloj
        self._parar = threading.Event()
        self._hilo = None
        self.pausado_hasta = 0.0
        self.firma = None              # (programa, título) de la ventana actual
        self.desde = 0.0               # desde cuándo estás en ella
        self.pensada = False
        self.ultima_por_app = {}       # programa -> hora de la última sugerencia
        self.vistas = {}               # firma -> hora en que se pensó (para no repetir enseguida)
        self.sugerencias = []          # horas de las sugerencias (para el máximo por hora)
        self.recientes = []            # textos de las últimas sugerencias (para no repetir)
        self.propios = ojos.pids_propios()
        self.motivo = ""               # por qué no se miró la última vez (para «estado de los ojos»)

    # --- control ------------------------------------------------------
    def iniciar(self):
        if self._hilo and self._hilo.is_alive():
            return
        self._parar.clear()
        self._hilo = threading.Thread(target=self._bucle, name="arche-ojos", daemon=True)
        self._hilo.start()

    def detener(self):
        self._parar.set()

    def vivo(self):
        return bool(self._hilo and self._hilo.is_alive())

    def pausar(self, segundos):
        self.pausado_hasta = self._reloj() + segundos

    def reanudar(self):
        self.pausado_hasta = 0.0

    def pausado(self):
        return self._reloj() < self.pausado_hasta

    # --- el bucle -----------------------------------------------------
    def _bucle(self):
        while not self._parar.is_set():
            try:
                self.paso()
            except Exception as e:          # noqa: BLE001 — los ojos nunca tumban a Arché
                self.motivo = f"error: {type(e).__name__}"
            self._parar.wait(max(1.0, float(self.cfg().get("intervalo", 4))))

    def paso(self):
        """Una mirada. Devuelve la sugerencia anunciada (texto) o None."""
        cfg = self.cfg()
        ahora = self._reloj()
        if not cfg.get("activo") or self.pausado():
            return None
        if comun.en_horas_de_silencio():
            self.motivo = "horas de silencio"
            return None
        v = self._ventana()
        if not v or v.get("pid") in self.propios or not v.get("titulo"):
            return None
        firma = (privacidad.nombre_app(v.get("proceso")), v.get("titulo"))
        if firma != self.firma:
            self.firma, self.desde, self.pensada = firma, ahora, False
            return None
        if self.pensada or ahora - self.desde < float(cfg.get("permanencia", 8)):
            return None
        self.pensada = True
        if ahora - self.vistas.get(firma, -1e9) < float(cfg.get("repensar", 1800)):
            return None

        app = firma[0]
        motivo = privacidad.debe_ignorar(v.get("proceso"), v.get("titulo"), extra_apps=cfg.get("apps_ciegas", []))
        if not motivo and app in cfg.get("apps_silenciadas", []):
            motivo = "silenciaste ese programa"
        if not motivo and ahora - self.ultima_por_app.get(app, -1e9) < float(cfg.get("espera_por_app", 300)):
            motivo = "ya te sugerí algo en ese programa hace poco"
        self.sugerencias = [t for t in self.sugerencias if ahora - t < 3600]
        if not motivo and len(self.sugerencias) >= int(cfg.get("max_por_hora", 6)):
            motivo = "llegué al máximo de sugerencias por hora"
        if motivo:
            self.motivo = motivo
            return None

        lectura = self._leer(v)
        if not lectura:
            self.motivo = "no pude leer esa ventana"
            return None
        motivo = privacidad.debe_ignorar(v.get("proceso"), v.get("titulo"), lectura.get("hay_password"),
                                         cfg.get("apps_ciegas", []))
        if motivo:
            self.motivo = motivo
            return None
        self.vistas[firma] = ahora
        imagen = self._capturar(v) if cfg.get("usar_imagen") else None
        texto = self._sugerir(lectura, imagen=imagen, modelo_vision=cfg.get("modelo_vision"),
                              recientes=self.recientes)
        # si cambiaste de ventana mientras pensaba, la sugerencia ya no sirve
        actual = self._ventana()
        if not texto or not actual or (privacidad.nombre_app(actual.get("proceso")), actual.get("titulo")) != firma:
            self.motivo = "nada útil que sugerir" if not texto else "cambiaste de ventana mientras pensaba"
            return None
        self.motivo = "sugerí algo"
        self.ultima_por_app[app] = ahora
        self.sugerencias.append(ahora)
        self.recientes = (self.recientes + [texto])[-15:]
        self.anunciar(texto, lectura)
        return texto


# ------------------------------------------------------------------
# Tecla rápida Ctrl+Alt+A: pausa / reanuda
# ------------------------------------------------------------------

class TeclaPausa:
    MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000
    WM_HOTKEY, WM_QUIT = 0x0312, 0x0012
    ID = 0xA7C1

    def __init__(self, al_pulsar):
        self.al_pulsar = al_pulsar
        self._hilo = None
        self._id_hilo = None
        self.registrada = False

    def iniciar(self):
        if self._hilo and self._hilo.is_alive():
            return
        listo = threading.Event()
        self._hilo = threading.Thread(target=self._bucle, args=(listo,), name="arche-ojos-tecla", daemon=True)
        self._hilo.start()
        listo.wait(2)

    def _bucle(self, listo):
        try:
            u = ctypes.windll.user32
            self._id_hilo = ctypes.windll.kernel32.GetCurrentThreadId()
            self.registrada = bool(u.RegisterHotKey(None, self.ID, self.MOD_CONTROL | self.MOD_ALT | self.MOD_NOREPEAT,
                                                    ord("A")))
        except Exception:
            self.registrada = False
        listo.set()
        if not self.registrada:
            return
        msg = wintypes.MSG()
        try:
            while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == self.WM_HOTKEY and msg.wParam == self.ID:
                    try:
                        self.al_pulsar()
                    except Exception:
                        pass
        finally:
            u.UnregisterHotKey(None, self.ID)
            self.registrada = False

    def detener(self):
        if self._id_hilo and self.registrada:
            try:
                ctypes.windll.user32.PostThreadMessageW(self._id_hilo, self.WM_QUIT, 0, 0)
            except Exception:
                pass
