# Absorbida por el Depredador de Arché desde https://github.com/Rexpert/TNG_Statement_in_CSV (licencia MIT).
# La técnica se reescribió para Arché; no es una copia del original.
# NECESITA: archivos, escribir
import os
import pandas as pd

def ejecutar(texto: str) -> str:
    # buscar ruta de un .csv en el mensaje
    csv_path = _ruta_de(texto, ('.csv',))
    if not csv_path:
        return None
    # leer csv
    try:
        df = pd.read_csv(csv_path)
    except Exception:
        return None
    # crear nombre de salida .xlsx en la carpeta de salida de Arché
    base = os.path.splitext(os.path.basename(csv_path))[0]
    out_path = os.path.join(_salida_arche(), f"{base}.xlsx")
    # guardar excel
    try:
        df.to_excel(out_path, index=False)
    except Exception:
        return None
    return out_path


def probar() -> None:
    import tempfile
    # crear carpeta temporal con csv de prueba
    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_file = os.path.join(tmp_dir, "prueba.csv")
        with open(csv_file, "w", encoding="utf-8") as f:
            f.write("a,b,c\n1,2,3\n4,5,6")
        # simular mensaje que contiene la ruta
        mensaje = f"Por favor convierte {csv_file} a excel"
        # ejecutar
        out = ejecutar(mensaje)
        assert out is not None and out.endswith(".xlsx")
        # comprobar que el archivo existe y tiene contenido
        assert os.path.isfile(out)
        df = pd.read_excel(out)
        assert df.shape == (2, 3)
        assert list(df.columns) == ["a", "b", "c"]


PALABRAS = [
    'csv a excel',
    'convertir csv a excel',
    'csv a xlsx',
    'pasar csv a excel'
]

DESCRIPCION = 'Convierte un archivo CSV a Excel (.xlsx) y devuelve la ruta del archivo creado.'


# ---- ayudas de Arché (las agrega el Depredador; no las borres) ----
def _arche_ayudas():
    import contextlib, io, os, re, sys, urllib.parse

    for flujo in (sys.stdout, sys.stderr):      # la consola por tubería de Windows usa cp1252: sin esto las tildes salen rotas
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    comillas = {ord(c): '"' for c in "\u201c\u201d\u00ab\u00bb\u201e\u201f"}
    comillas.update({ord(c): "'" for c in "\u2018\u2019\u201a\u201b"})
    ext = r"\.[A-Za-z0-9]{1,5}"
    fin = r"(?=\.?(?:$|[\s,;:!?)\]}\"']))"
    raiz = r"(?:[A-Za-z]:[\\/]|\\\\[^\s\\/]+[\\/]|~[\\/]|%\w+%[\\/]|\.{1,2}[\\/])"
    antes = r"(?:(?<=[\s\"'(\[])|^)"

    def _expandir(c):
        c = re.sub(r"%(\w+)%", lambda m: os.environ.get(m.group(1), m.group(0)), c.strip().strip("\"'"))
        return os.path.expandvars(os.path.expanduser(c))

    def _donde_esta(c):
        if re.search(r"[\\/]", c):
            return c if os.path.isfile(c) else None
        casa = os.path.expanduser("~")
        for carpeta in ("", "Desktop", "Escritorio", "Documents", "Documentos", "Downloads", "Descargas"):
            p = os.path.join(casa, carpeta, c) if carpeta else os.path.abspath(c)
            if os.path.isfile(p):
                return p
        return None

    def _elegir(alts, exts):
        alts = [_expandir(a) for a in alts]
        if exts:
            alts = [a for a in alts if a.lower().endswith(exts)]
        for a in reversed(alts):                 # varias terminaciones posibles: la más larga que exista
            if os.path.isfile(a):
                return a
        buenas = [a for a in alts if re.search(r"\.[A-Za-z]{2,5}$", a)]
        return (buenas or alts or [None])[0]

    def _rutas_de(texto, extensiones=None):
        """Rutas de archivo de la frase (Windows o Linux), con o sin comillas, con tildes y espacios; respeta mayúsculas."""
        exts = tuple(e.lower() if e.startswith(".") else "." + e.lower() for e in (extensiones or ()))
        t = str(texto).translate(comillas)
        era_url = "file:" in t.lower()
        t = re.sub(r"(?i)file:///(?=[A-Za-z]:)", "", t)
        t = re.sub(r"(?i)file://", "", t)
        if era_url:
            t = urllib.parse.unquote(t)
        grupos, tapado = [], list(t)
        for m in re.finditer(r'"([^"\n]+)"|\'([^\'\n]+)\'', t):
            c = (m.group(1) or m.group(2)).strip()
            if re.search(r"[\\/]|^[A-Za-z]:|" + ext + "$", c):
                grupos.append((m.start(), [c]))
                tapado[m.start():m.end()] = " " * (m.end() - m.start())
        t2 = "".join(tapado)
        sin_otra = r"(?:(?!\s+(?:" + raiz + r"|/(?=\S)))[^\"'<>|?*\n])*"       # sin tragarse la ruta siguiente
        for m in re.finditer(antes + "(" + raiz + sin_otra + ")", t2):
            resto = m.group(1)
            alts = [resto[:f.end()] for f in re.finditer(ext + fin, resto)]
            if alts:
                grupos.append((m.start(1), alts))
                tapado[m.start(1):m.end(1)] = " " * (m.end(1) - m.start(1))
        for m in re.finditer(antes + r"(/(?=\S)" + sin_otra + ")", "".join(tapado)):
            resto = m.group(1)
            alts = [resto[:f.end()] for f in re.finditer(ext + fin, resto)]
            if alts:
                grupos.append((m.start(1), alts))
                tapado[m.start(1):m.end(1)] = " " * (m.end(1) - m.start(1))
        for m in re.finditer(antes + r"([^\s\"'<>|?*\\/:]+" + ext + ")" + fin, "".join(tapado)):
            grupos.append((m.start(1), [m.group(1)]))
        salida, vistos = [], set()
        for _pos, alts in sorted(grupos, key=lambda g: g[0]):
            r = _elegir(alts, exts)
            if not r:
                continue
            if not re.search(r"[\\/]", r):       # un nombre suelto solo vale si el archivo existe (o si piden esa extensión)
                hallado = _donde_esta(r)
                if hallado:
                    r = hallado
                elif not exts:
                    continue
            clave = os.path.normcase(r)
            if clave not in vistos:
                vistos.add(clave)
                salida.append(r)
        return salida

    def _carpetas_de(texto):
        """Carpetas de la frase (rutas con raíz y sin extensión): de cada una, la versión más larga que exista; si no
        existe ninguna, hasta la primera palabra («C:\\Fotos en un zip» -> «C:\\Fotos»)."""
        t = str(texto).translate(comillas)
        t = re.sub(r"(?i)file:///(?=[A-Za-z]:)", "", t)
        t = re.sub(r"(?i)file://", "", t)
        grupos, tapado = [], list(t)
        for m in re.finditer(r'"([^"\n]+)"|\'([^\'\n]+)\'', t):
            c = (m.group(1) or m.group(2)).strip()
            if re.search(r"[\\/]|^[A-Za-z]:", c):
                grupos.append((m.start(), [c]))
                tapado[m.start():m.end()] = " " * (m.end() - m.start())
        sin_otra = r"(?:(?!\s+(?:" + raiz + r"|/(?=\S)))[^\"'<>|?*\n])*"
        for m in re.finditer(antes + "((?:" + raiz + r"|/(?=\S))" + sin_otra + ")", "".join(tapado)):
            resto = m.group(1)
            alts = [resto[:f.end()].rstrip(".,;:!?)]}") for f in re.finditer(r"\S(?=\s|$)", resto)]
            grupos.append((m.start(1), alts))
        salida, vistos = [], set()
        for _pos, alts in sorted(grupos, key=lambda g: g[0]):
            alts = [_expandir(a) for a in alts if a]
            r = next((a for a in reversed(alts) if os.path.isdir(a)), None)
            if r is None:
                r = next((a for a in alts if not os.path.isfile(a) and not re.search(r"\.[A-Za-z]{2,5}$", a)), None)
            if r and os.path.normcase(r) not in vistos:
                vistos.add(os.path.normcase(r))
                salida.append(r)
        return salida

    def _carpeta_de(texto):
        """UNA carpeta de la frase: la primera que exista; si ninguna existe, la primera. None si no hay."""
        carpetas = _carpetas_de(texto)
        return next((c for c in carpetas if os.path.isdir(c)), carpetas[0] if carpetas else None)

    def _ruta_de(texto, extensiones=None):
        """UNA ruta de la frase: la primera que exista; si ninguna existe, la primera. None si no hay."""
        rutas = _rutas_de(texto, extensiones)
        return next((r for r in rutas if os.path.isfile(r)), rutas[0] if rutas else None)

    def _ruta_ajena(texto, extensiones=None):
        """True si la frase trae una ruta de archivo pero de OTRO tipo que los que maneja esta habilidad
        (ella solo hace .pdf y le piden un .png): la orden no es para ella. Sin extensiones no se puede saber: False."""
        if not extensiones:
            return False
        if isinstance(extensiones, str):
            extensiones = (extensiones,)
        return bool(_rutas_de(texto)) and not _rutas_de(texto, extensiones)

    def _texto_limpio(t):
        """Arregla el texto con tildes rotas (UTF-8 leído como cp1252: «convertÃ­»)."""
        t = str(t)
        if any(x in t for x in ("\u00c3", "\u00c2", "\u00e2\u20ac")):
            for codec in ("cp1252", "latin-1"):
                try:
                    arreglado = t.encode(codec).decode("utf-8")
                except (UnicodeEncodeError, UnicodeDecodeError):
                    continue
                if arreglado != t and "\ufffd" not in arreglado:
                    return arreglado
        return t

    def envolver(f):
        def envuelta(*a, **k):
            ruido = io.StringIO()                # avisos de las librerías: no son la respuesta
            with contextlib.redirect_stdout(ruido), contextlib.redirect_stderr(ruido):
                r = f(*a, **k)
            return _texto_limpio(r) if isinstance(r, str) else r
        envuelta.__name__ = f.__name__
        envuelta.__doc__ = f.__doc__
        return envuelta

    return _rutas_de, _ruta_de, _ruta_ajena, _carpetas_de, _carpeta_de, _texto_limpio, envolver


_rutas_de, _ruta_de, _ruta_ajena, _carpetas_de, _carpeta_de, _texto_limpio, _envolver_ayudas = _arche_ayudas()
ejecutar = _envolver_ayudas(ejecutar)


# ---- guardia de Arché (la agrega el Depredador; no la borres) ----
def _arche_guardia():
    import os, sys, tempfile, threading
    aqui = os.path.abspath(__file__)
    if os.path.basename(os.path.dirname(aqui)) == "habilidades_auto":
        base = os.path.dirname(os.path.dirname(os.path.dirname(aqui)))
        carpeta = os.path.join(base, "Database", "convertidos")
    else:
        carpeta = os.path.join(tempfile.gettempdir(), "arche_convertidos_prueba")
    carpeta = os.path.realpath(carpeta)
    try:
        os.makedirs(carpeta, exist_ok=True)      # la habilidad no puede crearla (la guardia no la deja): se crea aquí, una vez
    except OSError:
        pass
    raices = [carpeta, os.path.realpath(tempfile.gettempdir())]
    estado = threading.local()

    def dentro(ruta):
        try:
            ruta = os.path.realpath(os.fsdecode(ruta))
        except (TypeError, ValueError):
            return True                      # un descriptor ya abierto: no es una ruta
        for raiz in raices:
            try:
                if os.path.commonpath([ruta, raiz]) == raiz:
                    return True
            except ValueError:
                pass
        return False

    siempre = ("os.system", "os.exec", "os.spawn", "os.posix_spawn", "subprocess.Popen", "os.symlink",
               "os.link", "os.startfile", "ctypes.dlopen", "ctypes.dlsym")
    una_ruta = {"os.remove": 0, "os.rmdir": 0, "os.truncate": 0, "os.chmod": 0, "os.mkdir": 0,
                "shutil.rmtree": 0, "shutil.copyfile": 1, "shutil.copytree": 1}
    dos_rutas = ("os.rename", "shutil.move")

    def gancho(evento, args):
        if not getattr(estado, "activo", False):
            return
        if evento in siempre:
            raise PermissionError("Arché: una habilidad no puede lanzar programas")
        if evento == "open":
            ruta, modo, flags = args[0], args[1], args[2]
            escribe = (isinstance(modo, str) and any(c in modo for c in "wax+")) or \
                (isinstance(flags, int) and bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC)))
            if escribe and not dentro(ruta):
                raise PermissionError("Arché: una habilidad solo puede crear archivos en Database/convertidos")
        elif evento in dos_rutas:
            if not (dentro(args[0]) and dentro(args[1])):
                raise PermissionError("Arché: una habilidad no puede mover ni renombrar fuera de Database/convertidos")
        elif evento in una_ruta:
            # con dir_fd la ruta es relativa a una carpeta ya abierta (así limpia tempfile sus carpetas)
            con_fd = {"os.remove": 1, "os.rmdir": 1, "os.mkdir": 2}.get(evento)
            if con_fd is not None and len(args) > con_fd and isinstance(args[con_fd], int) and args[con_fd] >= 0:
                return
            if not dentro(args[una_ruta[evento]]):
                raise PermissionError("Arché: una habilidad no puede tocar archivos fuera de Database/convertidos")

    sys.addaudithook(gancho)

    def envolver(f):
        def envuelta(*a, **k):
            antes = getattr(estado, "activo", False)
            estado.activo = True
            try:
                return f(*a, **k)
            finally:
                estado.activo = antes
        envuelta.__name__ = f.__name__
        envuelta.__doc__ = f.__doc__
        return envuelta

    return carpeta, envolver


_CARPETA_SALIDA, _envolver_arche = _arche_guardia()
ejecutar = _envolver_arche(ejecutar)
probar = _envolver_arche(probar)


def _salida_arche():
    """Carpeta donde esta habilidad puede crear archivos nuevos."""
    return _CARPETA_SALIDA
