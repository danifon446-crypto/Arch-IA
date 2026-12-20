"""
prueba_vision.py
----------------
Comprueba core/vision (los ojos de Arché) SIN mirar tu pantalla de verdad, sin Ollama
y sin tocar tus datos (todo se guarda en una carpeta temporal).

    python prueba_vision.py

Debe terminar diciendo "N/N pruebas pasaron".
"""

import os
import sys
import tempfile
import traceback

AQUI = os.path.dirname(os.path.abspath(__file__))
os.chdir(AQUI)
sys.path.insert(0, AQUI)

_TMP = tempfile.mkdtemp(prefix="arche_prueba_vision_")
import core.rutas  # noqa: E402
core.rutas.DATABASE = _TMP

from core.nucleo import comun  # noqa: E402
import core.vision as vision  # noqa: E402
from core.vision import ojos, privacidad, sugeridor  # noqa: E402
from core.vision.observador import Observador  # noqa: E402

comun.msg = lambda texto, voz=True: _dichos.append(texto)       # sin voz ni consola
comun.en_horas_de_silencio = lambda momento=None: False
_dichos = []
PRUEBAS = []


def prueba(fn):
    PRUEBAS.append(fn)
    return fn


# ------------------------------------------------------------------ privacidad

@prueba
def ignora_gestores_de_contrasenas():
    assert privacidad.debe_ignorar("KeePassXC.exe", "Base de datos") == "app protegida"
    assert privacidad.debe_ignorar("Bitwarden.exe", "Bóveda")


@prueba
def ignora_titulos_privados():
    for t in ("Iniciar sesión - Google", "Mi Banco - Inicio", "Checkout - Amazon", "Nueva pestaña - InPrivate",
              "Sign in to GitHub", "Pago con tarjeta"):
        assert privacidad.debe_ignorar("chrome.exe", t), t


@prueba
def ignora_campos_de_contrasena():
    assert privacidad.debe_ignorar("notepad.exe", "Sin título", hay_password=True) == "hay un campo de contraseña"


@prueba
def mira_ventanas_normales():
    assert privacidad.debe_ignorar("Code.exe", "main.py - Arché - Visual Studio Code") is None
    assert privacidad.debe_ignorar("EXCEL.EXE", "Presupuesto.xlsx - Excel") is None


@prueba
def apps_ciegas_extra():
    assert privacidad.debe_ignorar("WhatsApp.exe", "WhatsApp", extra_apps=["whatsapp"]) == "app protegida"


@prueba
def tapa_numeros_y_correos():
    t = privacidad.tapar("Tarjeta 4111 1111 1111 1111, correo ana@ejemplo.com, cuenta 123456789, año 2026")
    assert "4111" not in t and "ana@" not in t and "123456789" not in t
    assert "2026" in t                       # los números cortos se quedan


# ------------------------------------------------------------------ resumen y sugeridor

LECTURA = {"titulo": "Registro - Formulario", "proceso": "chrome.exe",
           "enfocado": {"tipo": "campo", "nombre": "Correo", "valor": ""},
           "elementos": [{"tipo": "campo", "nombre": "Nombre", "valor": "Daniel"},
                         {"tipo": "campo", "nombre": "Teléfono", "valor": "3001234567"},
                         {"tipo": "botón", "nombre": "Enviar", "valor": ""}],
           "hay_password": False}


@prueba
def resumen_legible():
    r = ojos.resumen(LECTURA)
    assert "Programa: chrome.exe" in r and "campo «Nombre»: Daniel" in r and "botón: Enviar" in r
    assert "Estás escribiendo en: campo «Correo» (vacío)" in r


@prueba
def resumen_con_tope():
    grande = dict(LECTURA, elementos=[{"tipo": "texto", "nombre": "x" * 100, "valor": ""}] * 200)
    assert len(ojos.resumen(grande)) <= ojos.MAX_TEXTO + 3


@prueba
def limpiar_acepta_util():
    r = sugeridor.limpiar('{"util": true, "sugerencia": "El campo Correo es obligatorio y está vacío."}')
    assert r == "El campo Correo es obligatorio y está vacío."


@prueba
def limpiar_rechaza_inutil():
    assert sugeridor.limpiar('{"util": false, "sugerencia": ""}') is None
    assert sugeridor.limpiar("no sé") is None
    assert sugeridor.limpiar('{"util": true, "sugerencia": "ok"}') is None                     # muy corta
    assert sugeridor.limpiar('{"util": true, "sugerencia": "Veo que estás usando Chrome ahora."}') is None
    assert sugeridor.limpiar('{"util": true, "sugerencia": "Escribe tu contraseña en el campo de abajo."}') is None


@prueba
def limpiar_no_repite():
    previa = "El campo Correo es obligatorio y está vacío."
    assert sugeridor.limpiar('{"util": true, "sugerencia": "El campo Correo es obligatorio y esta vacio."}',
                             recientes=[previa]) is None


@prueba
def sugerir_tapa_antes_de_pensar():
    visto = {}
    original = sugeridor._preguntar
    sugeridor._preguntar = lambda prompt, sistema, imagen=None, modelo_vision=None: (
        visto.update(prompt=prompt) or '{"util": true, "sugerencia": "Te falta escribir el correo para registrarte."}')
    try:
        r = sugeridor.sugerir(LECTURA)
    finally:
        sugeridor._preguntar = original
    assert r == "Te falta escribir el correo para registrarte."
    assert "3001234567" not in visto["prompt"]


# ------------------------------------------------------------------ observador

class Falso:
    """Pantalla, reloj y modelo de mentira para el observador."""

    def __init__(self, **cfg):
        self.t = 1000.0
        self.v = {"hwnd": 1, "titulo": "Registro - Formulario", "pid": 999999, "proceso": "chrome.exe",
                  "rect": (0, 0, 800, 600)}
        self.lectura = dict(LECTURA)
        self.respuesta = "Te falta el correo."
        self.llamadas = 0
        self.anuncios = []
        self.cfg = {**vision.CONFIG_DEFECTO, "activo": True, **cfg}
        self.obs = Observador(lambda: self.cfg, lambda texto, lectura: self.anuncios.append(texto),
                              ventana=lambda: self.v, leer=lambda v: self.lectura, capturar=lambda v: b"png",
                              sugerir=self._sugerir, reloj=lambda: self.t)
        self.obs.propios = set()

    def _sugerir(self, lectura, imagen=None, modelo_vision=None, recientes=()):
        self.llamadas += 1
        return self.respuesta

    def pasar(self, segundos):
        self.t += segundos
        return self.obs.paso()


@prueba
def espera_antes_de_pensar():
    f = Falso()
    assert f.pasar(0) is None            # ventana nueva
    assert f.pasar(3) is None            # muy pronto
    assert f.llamadas == 0
    assert f.pasar(6) == "Te falta el correo."
    assert f.anuncios == ["Te falta el correo."]


@prueba
def piensa_una_vez_por_ventana():
    f = Falso()
    f.pasar(0), f.pasar(10)
    f.pasar(10), f.pasar(10)
    assert f.llamadas == 1


@prueba
def apagado_no_mira():
    f = Falso(activo=False)
    f.pasar(0), f.pasar(20)
    assert f.llamadas == 0


@prueba
def pausa_no_mira():
    f = Falso()
    f.obs.pausar(60)
    f.pasar(0), f.pasar(20)
    assert f.llamadas == 0
    f.pasar(60), f.pasar(10)
    assert f.llamadas == 1


@prueba
def no_mira_ventanas_privadas():
    f = Falso()
    f.v["titulo"] = "Iniciar sesión - Mi Banco"
    f.pasar(0), f.pasar(20)
    assert f.llamadas == 0 and "privada" in f.obs.motivo


@prueba
def no_mira_con_contrasena_en_pantalla():
    f = Falso()
    f.lectura = dict(LECTURA, hay_password=True)
    f.pasar(0), f.pasar(20)
    assert f.llamadas == 0 and "contraseña" in f.obs.motivo


@prueba
def no_mira_ventanas_de_arche():
    f = Falso()
    f.obs.propios = {999999}
    f.pasar(0), f.pasar(20)
    assert f.llamadas == 0


@prueba
def respeta_apps_silenciadas():
    f = Falso(apps_silenciadas=["chrome"])
    f.pasar(0), f.pasar(20)
    assert f.llamadas == 0 and "silenciaste" in f.obs.motivo


@prueba
def espera_entre_sugerencias_del_mismo_programa():
    f = Falso()
    f.pasar(0), f.pasar(10)
    f.v = dict(f.v, titulo="Otra página")
    f.pasar(1), f.pasar(10)
    assert f.llamadas == 1 and "hace poco" in f.obs.motivo
    f.v = dict(f.v, titulo="Tercera página")
    f.pasar(400), f.pasar(10)
    assert f.llamadas == 2


@prueba
def maximo_por_hora():
    f = Falso(max_por_hora=2, espera_por_app=0)
    for i in range(4):
        f.v = dict(f.v, titulo=f"Página {i}")
        f.pasar(1), f.pasar(10)
    assert len(f.anuncios) == 2 and "máximo" in f.obs.motivo


@prueba
def descarta_si_cambiaste_de_ventana():
    f = Falso()
    f.pasar(0), f.pasar(5)

    def sugerir_y_cambiar(*a, **k):
        f.v = dict(f.v, titulo="Otra cosa")
        return "Sugerencia vieja"
    f.obs._sugerir = sugerir_y_cambiar
    assert f.pasar(5) is None and f.anuncios == []


@prueba
def imagen_solo_si_se_pide():
    vistas = []
    f = Falso()
    f.obs._sugerir = lambda lectura, imagen=None, **k: vistas.append(imagen) or None
    f.pasar(0), f.pasar(10)
    f2 = Falso(usar_imagen=True)
    f2.obs._sugerir = lambda lectura, imagen=None, **k: vistas.append(imagen) or None
    f2.pasar(0), f2.pasar(10)
    assert vistas == [None, b"png"]


# ------------------------------------------------------------------ órdenes

@prueba
def ordenes_de_configuracion():
    vision._estado["ultima"] = {"texto": "algo útil", "app": "excel", "cuando": 0}
    assert vision.manejar("No me sugieras eso")
    assert "excel" in vision.config()["apps_silenciadas"]
    assert vision.manejar("vuelve a sugerirme en Excel")
    assert "excel" not in vision.config()["apps_silenciadas"]
    assert vision.manejar("no mires WhatsApp.exe")
    assert "whatsapp" in vision.config()["apps_ciegas"]
    assert vision.manejar("ojos con imagen") and vision.config()["usar_imagen"] is True
    assert vision.manejar("ojos sin imagen") and vision.config()["usar_imagen"] is False
    assert vision.manejar("estado de los ojos")
    assert "Ojos apagados" in _dichos[-1]


@prueba
def no_roba_otras_ordenes():
    for frase in ("abre chrome", "qué hora es", "mira el clima", "estado del núcleo", "no me gusta", ""):
        assert not vision.manejar(frase), frase


@prueba
def no_mires_mi_pantalla_apaga():
    vision.fijar("activo", True)
    original = vision._encender
    try:
        assert vision.manejar("no mires mi pantalla")
    finally:
        vision._encender = original
    assert vision.config()["activo"] is False
    assert "mi pantalla" not in vision.config()["apps_ciegas"]


@prueba
def anuncio_no_sale_del_pc():
    salidas = []
    comun.registrar_salida(salidas.append)       # p. ej. Telegram
    os.environ["ARCHE_FONDO"] = "1"              # sin notificación de Windows en la prueba
    try:
        vision._anunciar("Prueba de sugerencia local.", LECTURA)
    finally:
        os.environ.pop("ARCHE_FONDO", None)
        comun._salidas_extra.remove(salidas.append)
    assert salidas == []
    assert vision._estado["ultima"]["app"] == "chrome"


def main():
    pasaron = 0
    for fn in PRUEBAS:
        try:
            fn()
            pasaron += 1
            print(f"  ok   {fn.__name__}")
        except Exception:
            print(f"  FALLA {fn.__name__}")
            traceback.print_exc()
    print(f"\n{pasaron}/{len(PRUEBAS)} pruebas pasaron")
    sys.exit(0 if pasaron == len(PRUEBAS) else 1)


if __name__ == "__main__":
    main()
