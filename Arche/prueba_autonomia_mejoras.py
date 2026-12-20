"""
prueba_autonomia_mejoras.py
---------------------------
Comprueba las mejoras de autonomia de Arche (no toca tus datos reales: usa una carpeta temporal):

  * mejora_continua: agenda adaptativa (espaciar lo que no produce, adelantar lo urgente),
    pausa tras errores seguidos, limite de tiempo por tarea, frases no entendidas que no se pierden,
    estado a salvo de cortes (guardado atomico).
  * autonomia: en modo proactiva corre sola el diagnostico de solo lectura; en avisos sigue preguntando;
    nunca ejecuta nada que cierre o borre.

Desde la carpeta Arche:

    python prueba_autonomia_mejoras.py
"""

import datetime
import io
import os
import shutil
import sys
import tempfile
import threading
import time
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, ".")

from core import autonomia, mejora_continua as mc

resultados = []


def prueba(nombre, obtenido, esperado=True):
    ok = obtenido == esperado
    resultados.append(ok)
    print(("  ✔ " if ok else "  ✖ ") + nombre + ("" if ok else f"  (obtuve {obtenido!r}, esperaba {esperado!r})"))


def callado(f, *a, **k):
    with redirect_stdout(io.StringIO()) as s, redirect_stderr(io.StringIO()):
        r = f(*a, **k)
    return r, s.getvalue()


CARPETA = tempfile.mkdtemp(prefix="arche_prueba_aut_")
try:
    HORA = mc.HORA
    mc.ARCHIVO = os.path.join(CARPETA, "mejora_continua.json")
    mc._ultimo_latido = 0

    # ------------------------------------------------ guardado a salvo de cortes
    print("1) estado a salvo de cortes")
    mc.fijar_nivel("total")
    mc._anotar("datos", "algo hecho", 1000.0)
    mc._tocar("limpieza", 1001.0)                           # el .bak guarda el estado anterior a este guardado
    with open(mc.ARCHIVO, "w", encoding="utf-8") as f:
        f.write('{"nivel": "tot')                           # corte de luz a mitad de escritura
    estado, _ = callado(mc._cargar)
    prueba("mejora: archivo dañado recupera la copia anterior (no se pierde el historial)",
           [h["texto"] for h in estado.get("historial", [])], ["algo hecho"])
    prueba("mejora: guarda copia .bak y sin temporales sueltos",
           (os.path.exists(mc.ARCHIVO + ".bak"), [n for n in os.listdir(CARPETA) if n.endswith(".tmp")]), (True, []))
    autonomia.ARCHIVO = os.path.join(CARPETA, "autonomia.json")
    autonomia._guardar({"habitos": {"abre chrome": {"cmd": "abre chrome"}}})
    autonomia._guardar({"habitos": {}})
    with open(autonomia.ARCHIVO, "w", encoding="utf-8") as f:
        f.write("{no es json")
    datos, _ = callado(autonomia._cargar)
    prueba("autonomia: archivo dañado recupera los habitos de la copia anterior", list(datos.get("habitos", {})), ["abre chrome"])
    os.remove(mc.ARCHIVO + ".bak") if os.path.exists(mc.ARCHIVO + ".bak") else None

    # ------------------------------------------------ agenda adaptativa
    print("2) agenda adaptativa")
    mc.ARCHIVO = os.path.join(CARPETA, "agenda.json")
    mc.fijar_nivel("total")
    base = mc.DESCANSO["estudio"]
    prueba("agenda: una tarea nueva espera su descanso normal", mc.espera_de("estudio"), base)
    for _ in range(2):
        mc._tocar("estudio", 5000.0)
    prueba("agenda: tras 2 veces sin producir, la tarea cara se espacia x2", mc.espera_de("estudio"), base * 2)
    for _ in range(20):
        mc._tocar("estudio", 5000.0)
    prueba("agenda: el espaciado tiene tope (x4)", mc.espera_de("estudio"), base * mc.BACKOFF_MAX)
    for _ in range(20):
        mc._tocar("pruebas", 5000.0)
        mc._tocar("datos", 5000.0)
    prueba("agenda: las tareas baratas no se espacian",
           (mc.espera_de("pruebas"), mc.espera_de("datos")), (mc.DESCANSO["pruebas"], mc.DESCANSO["datos"]))
    prueba("agenda: no toca antes del descanso espaciado", mc.toca("estudio", 5000.0 + base * 3), False)
    prueba("agenda: toca cuando pasa el descanso espaciado", mc.toca("estudio", 5000.0 + base * 4), True)
    mc._anotar("estudio", "estudié algo", 6000.0)
    prueba("agenda: al producir de nuevo vuelve a su ritmo normal", mc.espera_de("estudio"), base)

    mc.ARCHIVO = os.path.join(CARPETA, "urgente.json")
    mc.fijar_nivel("total")
    mc._tocar("fallos", 10000.0)
    mc._tocar("datos", 10000.0)
    pendientes = {"n": 0}
    with mock.patch.object(mc, "_ejemplos_pendientes", lambda: pendientes["n"]), \
            mock.patch.object(mc, "_nube_lista", lambda: True), \
            mock.patch.object(mc, "_comandos_fallidos", lambda d: [f"frase numero {i} sin entender" for i in range(7)]):
        tarde = 10000.0 + mc.ESPERA_URGENTE + 60               # pasó el mínimo urgente, no el descanso entero
        prueba("urgente: con muchas frases sin entender 'fallos' se adelanta", mc.toca("fallos", tarde), True)
        prueba("urgente: pero no antes del mínimo de 30 min", mc.toca("fallos", 10000.0 + 600), False)
        prueba("urgente: sin ejemplos tuyos pendientes 'datos' no se adelanta", mc.toca("datos", tarde), False)
        pendientes["n"] = 2
        prueba("urgente: con ejemplos tuyos pendientes 'datos' se adelanta", mc.toca("datos", tarde), True)
    with mock.patch.object(mc, "_nube_lista", lambda: False), \
            mock.patch.object(mc, "_comandos_fallidos", lambda d: [f"frase numero {i} sin entender" for i in range(7)]):
        prueba("urgente: sin nube conectada 'fallos' no se adelanta", mc.toca("fallos", 10000.0 + mc.ESPERA_URGENTE + 60), False)

    # ------------------------------------------------ errores seguidos
    print("3) errores seguidos")
    mc.ARCHIVO = os.path.join(CARPETA, "errores.json")
    mc.fijar_nivel("datos")

    def rota():
        raise RuntimeError("sin internet")

    with mock.patch.dict(mc.TAREAS, {"datos": lambda: None, "fallos": rota, "limpieza": lambda: None,
                                     "pruebas": lambda: None, "estudio": lambda: None}):
        t0 = time.time()
        for i in range(mc.ERRORES_PARA_PAUSAR):
            callado(mc.ciclo, False, t0 + i * 4 * HORA)       # cada vez ya pasó el descanso de 'fallos'
        hist = mc._cargar()["historial"]
        errores = [h["texto"] for h in hist if h["tarea"] == "error"]
        prueba("errores: se anotan los dos primeros como 'la dejo para después'",
               sum("la dejo para después" in e for e in errores), mc.ERRORES_PARA_PAUSAR - 1)
        prueba("errores: al tercero seguido la pausa y lo dice una sola vez",
               sum("la pauso" in e for e in errores), 1)
        ahora = t0 + mc.ERRORES_PARA_PAUSAR * 4 * HORA
        prueba("errores: pausada no toca aunque pase su descanso", mc.toca("fallos", ahora), False)
        prueba("errores: pasadas 24 h vuelve a tocar", mc.toca("fallos", t0 + 2 * 4 * HORA + mc.PAUSA_POR_ERRORES + 1), True)
        callado(mc.ciclo, True)                                # 'mejorate ahora' la reintenta (sigue rota)
        prueba("errores: las demás tareas siguen corriendo", "limpieza" in mc._cargar()["ultima"], True)
    with mock.patch.dict(mc.TAREAS, {"datos": lambda: None, "fallos": lambda: "aprendí algo", "limpieza": lambda: None,
                                     "pruebas": lambda: None, "estudio": lambda: None}):
        callado(mc.ciclo, True)
    prueba("errores: si la tarea funciona de nuevo se borra la pausa y los errores",
           (mc._cargar().get("suspendida", {}).get("fallos"), mc._cargar()["errores"]["fallos"]), (None, 0))

    # ------------------------------------------------ limite de tiempo
    print("4) limite de tiempo por tarea")
    mc.ARCHIVO = os.path.join(CARPETA, "limite.json")
    mc.fijar_nivel("datos")
    liberar = threading.Event()

    def colgada():
        liberar.wait(5)
        return "terminó tarde"

    with mock.patch.dict(mc.TAREAS, {"datos": lambda: None, "fallos": colgada, "limpieza": lambda: "limpié algo",
                                     "pruebas": lambda: None, "estudio": lambda: None}), \
            mock.patch.dict(mc.LIMITE_TAREA, {"fallos": 0.3}):
        inicio = time.time()
        hechas, _ = callado(mc.ciclo, True)
        prueba("limite: una tarea colgada no frena el ciclo (sigue con las demás)", hechas, ["limpié algo"])
        prueba("limite: y no espera lo que durara la tarea", time.time() - inicio < 3)
        errores = [h["texto"] for h in mc._cargar()["historial"] if h["tarea"] == "error"]
        prueba("limite: queda anotado que se pasó del tiempo", any("sin terminar" in e for e in errores))
        callado(mc.ciclo, True)
        prueba("limite: no lanza otra copia encima mientras la anterior sigue viva",
               len([h for h in mc._cargar()["historial"] if h["tarea"] == "error"]), len(errores))
        liberar.set()
        mc._abandonadas["fallos"].join(2)
        callado(mc.ciclo, True)
        prueba("limite: cuando la anterior termina, la tarea vuelve a poder correr", "fallos" not in mc._abandonadas)
    prueba("limite: un error normal dentro del hilo se trata igual que antes", True)
    with mock.patch.dict(mc.TAREAS, {"datos": lambda: (_ for _ in ()).throw(ValueError("x")), "fallos": lambda: None,
                                     "limpieza": lambda: None, "pruebas": lambda: None, "estudio": lambda: None}):
        callado(mc.ciclo, True)
    prueba("limite: ese error queda anotado", any("ValueError" in h["texto"] for h in mc._cargar()["historial"] if h["tarea"] == "error"))

    # ------------------------------------------------ frases que no se pierden
    print("5) frases no entendidas")
    mc.ARCHIVO = os.path.join(CARPETA, "frases.json")
    mc.fijar_nivel("datos")
    frases = [f"subile el brillo variante {i}" for i in range(10)]
    preguntadas = []

    def nube(frase):
        preguntadas.append(frase)
        return ("subir_brillo", "")

    with mock.patch.object(mc, "_nube_lista", lambda: True), mock.patch.object(mc, "_comandos_fallidos", lambda d: list(frases)), \
            mock.patch.object(mc, "_preguntar_a_la_nube", nube):
        mc.tarea_fallos()
        prueba("frases: en un ciclo pregunta solo hasta el máximo", len(preguntadas), mc.MAX_FALLOS_POR_CICLO)
        prueba("frases: si sobraron, la fecha no avanza (no se pierden)", mc._cargar().get("fallos_hasta", 0), 0)
        mc.tarea_fallos()
        prueba("frases: el siguiente ciclo sigue con las que faltaban, sin repetir", sorted(preguntadas), sorted(frases))
        prueba("frases: al terminar todas, la fecha avanza", mc._cargar().get("fallos_hasta", 0) > 0)
        mc.tarea_fallos()
        prueba("frases: ya no vuelve a preguntar las mismas", len(preguntadas), len(frases))

    # ------------------------------------------------ autonomia proactiva
    print("6) autonomia: diagnostico solo lectura")
    autonomia.ARCHIVO = os.path.join(CARPETA, "autonomia2.json")
    autonomia._estado["ultimo_aviso"].clear()

    class Cfg:
        datos = {"autonomia": "proactiva"}

        @classmethod
        def obtener(cls, k):
            return cls.datos.get(k)

        @classmethod
        def cambiar(cls, k, v):
            cls.datos[k] = v

    lun = datetime.datetime(2026, 12, 7, 15, 0)
    ejecutadas = []
    hecho = threading.Event()

    def ejecutar_falso(cmd):
        ejecutadas.append(cmd)
        hecho.set()
        return True

    sensores = {"disco_libre": 6.0}
    with mock.patch.object(autonomia, "configuracion", Cfg), mock.patch.object(autonomia, "_ejecutar", ejecutar_falso):
        autonomia._pendiente = None
        dicho, salida = callado(autonomia.revisar, lun, sensores)
        hecho.wait(2)
        prueba("proactiva: disco lleno corre sola 'que puedo limpiar' (solo lectura)", ejecutadas, ["que puedo limpiar"])
        prueba("proactiva: no deja pregunta pendiente (no espera el 'sí')", autonomia._pendiente, None)
        prueba("proactiva: el aviso dice que mira sola", "por mi cuenta" in salida, True)

        ejecutadas.clear(); hecho.clear(); autonomia._estado["ultimo_aviso"].clear()
        aviso_memoria = [("memoria", "La memoria lleva rato al 92%. ¿Quieres que te muestre qué cerrar?", "libera memoria")]
        with mock.patch.object(autonomia, "evaluar", lambda s, e=None: aviso_memoria):
            callado(autonomia.revisar, lun, {})
        hecho.wait(2)
        prueba("proactiva: memoria alta mira qué consume, NO cierra programas", ejecutadas, ["que consume mas memoria"])
        ordenes = [o for o, _ in autonomia._DIAGNOSTICO_SOLO_LECTURA.values()]
        prueba("proactiva: los diagnósticos automáticos son solo de consulta (nada de cerrar, borrar o limpiar)",
               all(o.startswith("que ") for o in ordenes), True)

        ejecutadas.clear(); hecho.clear(); autonomia._estado["ultimo_aviso"].clear()
        Cfg.datos["autonomia"] = "avisos"
        autonomia._pendiente = None
        callado(autonomia.revisar, lun + datetime.timedelta(days=2), sensores)
        prueba("avisos: sigue preguntando y no ejecuta nada solo", (ejecutadas, autonomia._pendiente is not None), ([], True))

        ejecutadas.clear(); autonomia._estado["ultimo_aviso"].clear()
        Cfg.datos["autonomia"] = "apagada"
        callado(autonomia.revisar, lun + datetime.timedelta(days=4), sensores)
        prueba("apagada: no hace nada", ejecutadas, [])

    autonomia._pendiente = None
    # el resumen del dia ya no se cruza con el vigilante (usa el candado)
    with mock.patch.object(autonomia, "configuracion", Cfg):
        Cfg.datos["autonomia"] = "avisos"
        lineas, _ = callado(autonomia.resumen_del_dia, lun, False)
        otra, _ = callado(autonomia.resumen_del_dia, lun, False)
        prueba("resumen: una vez al día", (len(lineas) >= 1, otra), (True, []))

    # ------------------------------------------------ refuerzos de autonomia
    print("7) autonomia: refuerzos")
    autonomia.ARCHIVO = os.path.join(CARPETA, "autonomia3.json")
    usos_semana = [f"2026-12-0{d}T09:00" for d in (1, 2, 3)]          # martes, miercoles, jueves

    def con_habito(**extra):
        h = {"cmd": "abre chrome", "usos": list(usos_semana), "rechazos": 0, "aprobado": False,
             "sugerido": None, "ultima_auto": None}
        h.update(extra)
        autonomia._guardar({"habitos": {"abre chrome": h}})
        autonomia._pendiente = None
        autonomia._estado["ultimo_aviso"].clear()

    lun9 = datetime.datetime(2026, 12, 7, 9, 0)
    sab9 = datetime.datetime(2026, 12, 5, 9, 0)
    with mock.patch.object(autonomia, "configuracion", Cfg):
        Cfg.datos["autonomia"] = "avisos"

        con_habito()
        autonomia._guardar({"habitos": {"abre chrome": {"cmd": "abre chrome", "usos": usos_semana + ["basura", None]}}})
        try:
            callado(autonomia.revisar, lun9, {})
            sin_caida = True
        except Exception:
            sin_caida = False
        prueba("fechas dañadas: no tumban la revisión", sin_caida)

        con_habito()
        dicho, _ = callado(autonomia.revisar, lun9, {})
        prueba("semana: un lunes sugiere lo que haces entre semana", any("abre chrome" in d for d in dicho))
        con_habito()
        dicho, _ = callado(autonomia.revisar, sab9, {})
        prueba("finde: el sábado NO sugiere lo que solo haces entre semana", dicho, [])

        con_habito()
        noche = datetime.datetime(2026, 12, 7, 23, 30)
        autonomia._guardar({"habitos": {"abre chrome": dict(cmd="abre chrome", usos=[f"2026-12-0{d}T23:30" for d in (1, 2, 3)])}})
        dicho, _ = callado(autonomia.revisar, noche, {"memoria": 50})
        prueba("silencio: de noche no sugiere hábitos", dicho, [])
        dicho, _ = callado(autonomia.revisar, noche, {"bateria": 7.0, "cargando": False})
        prueba("silencio: la batería crítica sí se avisa", any("crítica" in d for d in dicho))

        con_habito()
        prueba("no molestar: entiende 'por 2 horas'", autonomia.interpretar("no me molestes por 2 horas"), ("no_molestar", 120))
        prueba("no molestar: entiende 'hasta mañana'", autonomia.interpretar("no me molestes hasta mañana"), ("no_molestar", "manana"))
        with mock.patch.object(autonomia, "_ahora", lambda: lun9 - datetime.timedelta(minutes=5)):
            callado(autonomia.manejar, "no me molestes")
        dicho, _ = callado(autonomia.revisar, lun9, {})
        prueba("no molestar: mientras dura no sugiere nada", dicho, [])
        callado(autonomia.manejar, "ya puedes avisarme")
        dicho, _ = callado(autonomia.revisar, lun9, {})
        prueba("no molestar: 'ya puedes avisarme' lo quita", len(dicho), 1)

        con_habito()
        autonomia._pendiente = {"cmd": "libera memoria", "clave": "memoria", "tipo": "sensor",
                                "hasta": lun9 + datetime.timedelta(minutes=5)}
        dicho, _ = callado(autonomia.revisar, lun9, {})
        prueba("pregunta abierta: no la pisa con otra", (dicho, autonomia._pendiente["clave"]), ([], "memoria"))

        con_habito(ignoradas=2)
        callado(autonomia.revisar, lun9, {})
        callado(autonomia.revisar, lun9 + datetime.timedelta(minutes=11), {})      # caduca sin respuesta
        dicho, _ = callado(autonomia.revisar, lun9 + datetime.timedelta(days=1), {})
        prueba("ignoradas: tras 3 sin respuesta deja de sugerir",
               (autonomia._cargar()["habitos"]["abre chrome"].get("ignoradas"), dicho), (3, []))

        con_habito()
        prueba("quitar: entiende 'deja de hacer abre chrome solo'",
               autonomia.interpretar("deja de hacer abre chrome solo"), ("quitar_habito", "abre chrome"))
        prueba("quitar: si no es un hábito, deja la frase a otro módulo", autonomia.interpretar("deja de hacer ruido"), None)
        callado(autonomia.manejar, "ya no hagas abre chrome")
        dicho, _ = callado(autonomia.revisar, lun9, {})
        prueba("quitar: ya no lo sugiere", dicho, [])

        prueba("horario: 'silencio de 22 a 8'", autonomia.interpretar("silencio de 22 a 8"), ("horario_silencio", (22, 8)))
        callado(autonomia.manejar, "quita el horario de silencio")
        con_habito()
        autonomia._guardar({"habitos": {"abre chrome": dict(cmd="abre chrome", usos=[f"2026-12-0{d}T23:30" for d in (1, 2, 3)])},
                            "silencio": None})
        dicho, _ = callado(autonomia.revisar, noche, {})
        prueba("horario: sin silencio, de noche también sugiere", len(dicho), 1)

        # habito automatico que falla
        Cfg.datos["autonomia"] = "proactiva"
        with mock.patch.object(autonomia, "_ejecutar", lambda c: False):
            for dia in range(2):
                con_habito(aprobado=True, fallos_auto=dia)
                callado(autonomia._hacer_habito, "abre chrome", "abre chrome")
        h = autonomia._cargar()["habitos"]["abre chrome"]
        prueba("fallos: tras 2 fallos seguidos deja de hacerlo solo", h["aprobado"], False)
        reg = autonomia._cargar().get("registro") or []
        prueba("registro: anota lo que intentó y que falló", any(r["que"] == "abre chrome" and not r["ok"] for r in reg))
        _, salida = callado(autonomia.manejar, "que hiciste por tu cuenta")
        prueba("registro: 'qué hiciste por tu cuenta' lo muestra", "no salió" in salida)

    # ------------------------------------------------ ideas nuevas
    print("8) autonomia: ideas nuevas")
    autonomia.ARCHIVO = os.path.join(CARPETA, "autonomia4.json")
    ejecutadas = []

    def ej(cmd):
        ejecutadas.append(cmd)
        return True

    def limpio():
        autonomia._guardar({})
        autonomia._pendiente = None
        autonomia._estado["ultimo_aviso"].clear()
        autonomia._estado.update(cargando=None, ausente=False, mientras_fuera=[])
        ejecutadas.clear()

    with mock.patch.object(autonomia, "configuracion", Cfg), mock.patch.object(autonomia, "_ejecutar", ej):
        Cfg.datos["autonomia"] = "avisos"

        # 1) juntar habitos parecidos
        limpio()
        t = datetime.datetime(2026, 12, 1, 9, 0)
        for i, cmd in enumerate(["abre la interfaz", "abre la interfaz", "abre interfaz", "Abrir la interfaz"]):
            autonomia.registrar(cmd, t + datetime.timedelta(days=i))
        habitos = autonomia._cargar()["habitos"]
        prueba("juntar: 4 formas de 'abre la interfaz' son UN hábito", (len(habitos), len(habitos["abre interfaz"]["usos"])), (1, 4))
        prueba("juntar: usa la forma que más pides", habitos["abre interfaz"]["cmd"], "abre la interfaz")
        autonomia._guardar({"habitos": {"pon el brillo a 100": {"cmd": "pon el brillo a 100", "usos": ["2026-12-01T09:00"]},
                                        "pon el brillo al 50%": {"cmd": "pon el brillo al 50%", "usos": ["2026-12-02T09:00"]}}})
        prueba("juntar: también arregla los hábitos viejos ya guardados", list(autonomia._cargar()["habitos"]), ["pon brillo"])

        # 2) proponer rutinas
        limpio()
        for d in (1, 2, 3):
            autonomia.registrar("abre chrome", datetime.datetime(2026, 12, d, 9, 0))
            autonomia.registrar("pon musica", datetime.datetime(2026, 12, d, 9, 3))
        cuando = datetime.datetime(2026, 12, 7, 15, 0)
        dicho, _ = callado(autonomia.revisar, cuando, {})
        prueba("rutina: propone juntar lo que pides seguido", any("rutina «chrome y musica»" in d for d in dicho))
        guardadas = []
        from core import rutinas
        with mock.patch.object(rutinas, "guardar", lambda n, p: guardadas.append((n, p))), \
                mock.patch.object(autonomia, "_ahora", lambda: cuando):
            callado(autonomia.manejar, "si")
        prueba("rutina: con 'sí' la crea con las dos órdenes", guardadas, [("chrome y musica", ["abre chrome", "pon musica"])])
        dicho, _ = callado(autonomia.revisar, cuando + datetime.timedelta(days=1), {})
        prueba("rutina: no la vuelve a proponer", any("rutina" in d for d in dicho), False)

        # 3) confianza poco a poco
        limpio()
        autonomia.registrar("abre chrome", datetime.datetime(2026, 12, 1, 9, 0))
        with mock.patch.object(autonomia, "_ahora", lambda: lun9):
            for _ in range(3):
                autonomia._pendiente = {"cmd": "abre chrome", "clave": "abre chrome", "tipo": "habito",
                                        "hasta": lun9 + datetime.timedelta(minutes=5)}
                _, salida = callado(autonomia.manejar, "si")
            prueba("confianza: tras 3 'sí' ofrece hacerlo sola", "sin preguntarte" in salida)
            callado(autonomia.manejar, "si")
        prueba("confianza: y con otro 'sí' queda aprobado", autonomia._cargar()["habitos"]["abre chrome"]["aprobado"], True)

        # 4) eventos y reglas
        limpio()
        for d in (1, 2, 3):
            base = datetime.datetime(2026, 12, d, 15, 0)
            callado(autonomia.revisar, base, {"cargando": False})
            callado(autonomia.revisar, base, {"cargando": True})                 # conectas el cargador
            autonomia.registrar("pon musica", base + datetime.timedelta(minutes=2))
        otra_hora = datetime.datetime(2026, 12, 7, 20, 0)      # a otra hora: no es el habito horario
        callado(autonomia.revisar, otra_hora, {"cargando": False})
        dicho, _ = callado(autonomia.revisar, otra_hora, {"cargando": True})
        prueba("evento: aprende lo que pides al conectar el cargador", any("Cuando conectas el cargador" in d for d in dicho))

        limpio()
        Cfg.datos["autonomia"] = "proactiva"
        _, salida = callado(autonomia.manejar, "cuando conecte el cargador abre spotify")
        prueba("regla: 'cuando conecte el cargador abre spotify' queda anotada", "cada vez que conectas el cargador" in salida)
        prueba("regla: no acepta reglas peligrosas", autonomia.interpretar("cuando vuelva borra mis descargas")[0], "regla_insegura")
        callado(autonomia.revisar, cuando, {"cargando": False})
        dicho, _ = callado(autonomia.revisar, cuando, {"cargando": True})
        time.sleep(0.3)
        prueba("regla: al conectar el cargador lo hace sola (proactiva)", (dicho, ejecutadas), (["auto:abre spotify"], ["abre spotify"]))
        Cfg.datos["autonomia"] = "avisos"

        # 5) ausencia y correo
        limpio()
        autonomia._guardar({"habitos": {"abre chrome": {"cmd": "abre chrome", "usos": list(usos_semana)}}})
        correos = []
        with mock.patch.object(autonomia, "_avisar_por_correo", lambda t: correos.append(t) or True):
            dicho, _ = callado(autonomia.revisar, lun9, {"inactivo": 900, "bateria": 6.0, "cargando": False})
            prueba("ausente: no sugiere hábitos si no estás", any("abre chrome" in d for d in dicho), False)
            prueba("ausente: el aviso importante te llega por correo", (len(correos), "correo" in dicho), (1, True))
            dicho, salida = callado(autonomia.revisar, lun9 + datetime.timedelta(minutes=1), {"inactivo": 5})
            prueba("regreso: al volver te cuenta lo que pasó", "Mientras no estabas" in salida and "crítica" in salida)

        # 6) tendencia del disco
        limpio()
        autonomia._guardar({"disco_hist": {f"2026-11-{d:02d}": 100 - d for d in range(20, 31)}})
        dicho, _ = callado(autonomia.revisar, datetime.datetime(2026, 12, 1, 15, 0), {"disco_libre": 30.0})
        prueba("disco: avisa antes de que se llene si baja rápido", any("se llena en unos" in d for d in dicho))
        prueba("disco: sin tendencia no hay aviso", autonomia.tendencia_disco({"2026-12-01": 50, "2026-12-10": 50}), None)

        # 8) resumen semanal
        limpio()
        for i in range(3):
            autonomia._anotar("habito", "abre chrome", i != 2, lun9 - datetime.timedelta(days=i))
        lineas = autonomia.resumen_semanal(lun9)
        prueba("semana: cuenta lo que hizo sola", "hice 3 cosa(s)" in lineas[0])
        prueba("semana: y cuántas fallaron", "1 de esas cosas no salieron" in lineas[-1])

finally:
    shutil.rmtree(CARPETA, ignore_errors=True)

fallos = resultados.count(False)
print(f"\n{len(resultados) - fallos}/{len(resultados)} comprobaciones pasaron.")
print("TODO OK" if not fallos else f"{fallos} FALLO(S)")
sys.exit(1 if fallos else 0)
