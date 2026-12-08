# Absorbida por el Depredador de Arché desde https://github.com/dezoito/markitdown-api (licencia MIT).
# La técnica se reescribió para Arché; no es una copia del original.
# NECESITA: archivos, escribir
import os
import re
import tempfile
from pathlib import Path

# conversion libraries (optional)
try:
    from pdf2docx import Converter  # pip install pdf2docx
except Exception:  # pragma: no cover
    Converter = None

try:
    from docx import Document  # pip install python-docx
except Exception:  # pragma: no cover
    Document = None

try:
    from reportlab.lib.pagesizes import LETTER
    from reportlab.pdfgen import canvas  # pip install reportlab
except Exception:  # pragma: no cover
    canvas = None

# función ficticia provista por Arché que devuelve la carpeta de salida
def _salida_arche() -> str:  # pragma: no cover
    raise NotImplementedError

PALABRAS = ["pdf", "word", "docx", "convertir", "a"]
DESCRIPCION = "Convierte archivos PDF a Word (DOCX) y viceversa sin usar subprocess."

def _pdf_a_docx(pdf_path: str, out_path: str) -> None:
    if Converter is None:
        raise RuntimeError("pdf2docx no está disponible")
    cv = Converter(pdf_path)
    cv.convert(out_path, start=0, end=None)
    cv.close()

def _docx_a_pdf(docx_path: str, out_path: str) -> None:
    if Document is None or canvas is None:
        raise RuntimeError("python-docx o reportlab no están disponibles")
    doc = Document(docx_path)
    c = canvas.Canvas(out_path, pagesize=LETTER)
    width, height = LETTER
    y = height - 40
    for para in doc.paragraphs:
        txt = para.text.strip()
        if not txt:
            continue
        # simple wrap at 80 chars
        for line in re.findall(r".{1,80}(?:\s|$)", txt):
            c.drawString(40, y, line.strip())
            y -= 14
            if y < 40:
                c.showPage()
                y = height - 40
    c.save()

def ejecutar(texto: str) -> str:
    txt = texto.lower()
    # buscar ruta entre comillas o palabra suelta terminada en .pdf/.docx/.doc
    m = re.search(r'["\']([^"\']+\.(pdf|docx|doc))["\']', txt)
    if not m:
        return "No se encontró ningún archivo válido en el mensaje."
    ruta = m.group(1)

    if not os.path.isfile(ruta):
        return f"No se encontró el archivo: {ruta}"

    salida_dir = Path(_salida_arche())
    stem = Path(ruta).stem
    ext = Path(ruta).suffix.lower()

    # dirección de la conversión basada en la extensión del archivo origen
    if ext == ".pdf" and ("word" in txt or "docx" in txt):
        out = salida_dir / f"{stem}.docx"
        _pdf_a_docx(ruta, str(out))
        return f"Archivo convertido a Word: {out}"
    if ext in (".docx", ".doc") and "pdf" in txt:
        out = salida_dir / f"{stem}.pdf"
        _docx_a_pdf(ruta, str(out))
        return f"Archivo convertido a PDF: {out}"
    return "No se pudo determinar la dirección de conversión. Usa 'pdf a word' o 'word a pdf'."

def probar() -> None:
    # carpeta temporal para todo
    tmp = tempfile.TemporaryDirectory()
    tmp_dir = Path(tmp.name)

    # crear PDF sencillo (requiere reportlab)
    pdf_path = tmp_dir / "prueba.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=LETTER)
    c.drawString(100, 750, "Hola Mundo PDF")
    c.save()

    # crear DOCX sencillo
    docx_path = tmp_dir / "prueba.docx"
    doc = Document()
    doc.add_paragraph("Hola Mundo DOCX")
    doc.save(str(docx_path))

    # simular _salida_arche()
    global _salida_arche
    _salida_arche = lambda: str(tmp_dir)

    # 1️⃣ PDF → DOCX
    r1 = ejecutar(f"convierte pdf a word '{pdf_path}'")
    out1 = Path(r1.split(": ")[1])
    assert out1.suffix == ".docx" and out1.is_file(), "Fallo PDF→DOCX"

    # 2️⃣ DOCX → PDF
    r2 = ejecutar(f"convierte word a pdf '{docx_path}'")
    out2 = Path(r2.split(": ")[1])
    assert out2.suffix == ".pdf" and out2.is_file(), "Fallo DOCX→PDF"

    # 3️⃣ Archivo inexistente
    r3 = ejecutar("convierte pdf a word 'no_existe.pdf'")
    assert "No se encontró el archivo" in r3, "No detecta archivo faltante"

    # 4️⃣ Texto sin ruta
    r4 = ejecutar("por favor conviérteme")
    assert "No se encontró ningún archivo válido" in r4, "No detecta ausencia de ruta"

    # limpieza
    for p in (pdf_path, docx_path, out1, out2):
        if p.exists():
            p.unlink()
    tmp.cleanup()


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
