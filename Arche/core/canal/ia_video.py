"""Video con IA generativa para Arché: imágenes por difusión → movimiento por optical flow → .mp4 (con audio opcional).

OPCIONAL y desactivado por defecto: el resto del canal no lo necesita ni lo importa hasta que lo pides
(`python canal.py ia "prompt"` o `producir ... --ia`). Si falta torch/diffusers/GPU, todo vuelve a funcionar como antes.

Piezas
  1. Imágenes   : `generar_claves` (Stable Diffusion Turbo vía diffusers; local en GPU/CPU, o por la API de HuggingFace si hay token).
  2. Movimiento : `interpolar` (optical flow Farnebäck de OpenCV entre cada par de imágenes clave).
  3. Ensamblaje : `ensamblar` (ffmpeg → h264 .mp4, 24 fps) y `mezclar_audio` (audio opcional, recortado o completado para cuadrar).
  4. Principal  : `generar_video(prompt, ...)`.

Instalación (una vez):  pip install torch diffusers transformers accelerate safetensors opencv-python numpy pillow huggingface_hub
(Con 7 GB de RAM y sin GPU el modelo local es lento y justo: mejor poner un token gratuito de HuggingFace en config.IA_HF_TOKEN
 o en la variable de entorno HF_TOKEN; entonces la imagen se genera en la nube y tu PC solo hace el optical flow.)
"""
import importlib.util
import os
import shutil
import subprocess
from pathlib import Path

from . import config

FPS = 24
MODELO = getattr(config, "IA_MODELO", "stabilityai/sd-turbo")
ANCHO, ALTO = 512, 768                                   # vertical; luego se recorta/escala a 1080x1920
_PIPE = {}

VARIANTES = ["wide establishing shot", "medium shot, slightly different angle", "close-up detail", "pulled back, final view"]
ESTILO = ", clean modern technical illustration style, dark background with orange accents, highly detailed, no text, no people"


# ---- 0. Disponibilidad ---------------------------------------------------------------------------------------------
def _hay(mod):
    return importlib.util.find_spec(mod) is not None


def _token():
    return getattr(config, "IA_HF_TOKEN", "") or os.environ.get("HF_TOKEN", "") or os.environ.get("HUGGINGFACE_TOKEN", "")


def backend():
    """'gpu' | 'api' | 'cpu' | None (por qué no: `motivo()`)."""
    if not (_hay("cv2") and _hay("numpy") and shutil.which("ffmpeg")):
        return None
    if _hay("torch") and _hay("diffusers"):
        try:
            import torch
            if torch.cuda.is_available():
                return "gpu"
        except Exception:
            pass
    if _token() and _hay("huggingface_hub"):
        return "api"
    if _hay("torch") and _hay("diffusers") and getattr(config, "IA_CPU", False):
        return "cpu"                                     # descarga ~5 GB y con 7 GB de RAM va muy lento: solo si lo activas a propósito
    return None


def motivo():
    if not shutil.which("ffmpeg"):
        return "falta ffmpeg"
    if not (_hay("cv2") and _hay("numpy")):
        return "falta opencv-python/numpy: pip install opencv-python numpy"
    return ("no hay GPU ni token de HuggingFace (pon IA_HF_TOKEN en config.py para generar en la nube; el modo CPU local está apagado porque "
            "descarga 5 GB y tu PC tiene poca RAM; se activa con IA_CPU = True)")


# ---- 1. Imágenes por difusión -------------------------------------------------------------------------------------
def _pipe_local(gpu):
    if "t2i" in _PIPE:
        return _PIPE["t2i"], _PIPE["i2i"]
    import torch
    from diffusers import AutoPipelineForImage2Image, AutoPipelineForText2Image
    dtype = torch.float16 if gpu else torch.float32
    t2i = AutoPipelineForText2Image.from_pretrained(MODELO, torch_dtype=dtype, variant="fp16" if gpu else None, low_cpu_mem_usage=True)
    t2i = t2i.to("cuda" if gpu else "cpu")
    t2i.enable_attention_slicing()
    i2i = AutoPipelineForImage2Image.from_pipe(t2i)       # comparte pesos: no duplica memoria
    _PIPE["t2i"], _PIPE["i2i"] = t2i, i2i
    return t2i, i2i


MODELOS_API = ["black-forest-labs/FLUX.1-schnell", "stabilityai/stable-diffusion-xl-base-1.0", "stabilityai/stable-diffusion-3.5-large-turbo"]


def _imagen_api(prompt):
    """Prueba los modelos que los proveedores de HuggingFace sirven por API (sd-turbo no tiene proveedor: daba StopIteration)."""
    from huggingface_hub import InferenceClient
    cli = InferenceClient(token=_token())
    errores = []
    for m in ([getattr(config, "IA_MODELO_API", "")] if getattr(config, "IA_MODELO_API", "") else []) + MODELOS_API:
        if _PIPE.get("api_ok") and m != _PIPE["api_ok"]:
            continue
        try:
            img = cli.text_to_image(prompt, model=m, width=ANCHO, height=ALTO)
            _PIPE["api_ok"] = m
            return img.convert("RGB")
        except BaseException as ex:                      # StopIteration (sin proveedor), 402 (sin cuota), 403 (token sin permiso)…
            errores.append("%s: %s" % (m.split("/")[-1], (str(ex) or type(ex).__name__)[:90]))
            if _PIPE.get("api_ok"):
                break
    raise RuntimeError("HuggingFace no generó la imagen. " + " | ".join(errores) +
                       ". Revisa que el token tenga permiso «Inference Providers» y que te queden créditos gratuitos del mes.")


def generar_claves(prompt, n=4, semilla=7, modo=None, progreso=lambda m: None):
    """n imágenes clave coherentes: la 1.ª sale del texto; las demás se derivan de la anterior (img2img) para que sean la MISMA escena."""
    modo = modo or backend()
    if modo is None:
        raise RuntimeError("IA no disponible: " + motivo())
    claves = []
    if modo == "api":
        for k in range(n):
            progreso("Imagen IA %d/%d (nube)…" % (k + 1, n))
            claves.append(_imagen_api("%s, %s%s" % (prompt, VARIANTES[k % len(VARIANTES)], ESTILO)))
        return claves
    import torch
    gpu = modo == "gpu"
    t2i, i2i = _pipe_local(gpu)
    gen = torch.Generator("cuda" if gpu else "cpu").manual_seed(int(semilla))
    for k in range(n):
        progreso("Imagen IA %d/%d (%s)…" % (k + 1, n, "GPU" if gpu else "CPU, puede tardar"))
        p = "%s, %s%s" % (prompt, VARIANTES[k % len(VARIANTES)], ESTILO)
        if k == 0:
            img = t2i(p, num_inference_steps=2, guidance_scale=0.0, width=ANCHO, height=ALTO, generator=gen).images[0]
        else:
            img = i2i(p, image=claves[-1], strength=0.55, num_inference_steps=3, guidance_scale=0.0, generator=gen).images[0]
        claves.append(img.convert("RGB"))
    return claves


# ---- 2. Interpolación por optical flow ----------------------------------------------------------------------------
def interpolar(a, b, n):
    """n fotogramas INTERMEDIOS entre las imágenes PIL a y b (movimiento real: cada píxel se desplaza según el flujo óptico)."""
    import cv2
    import numpy as np
    A, B = np.asarray(a.convert("RGB")), np.asarray(b.convert("RGB").resize(a.size))
    ga, gb = cv2.cvtColor(A, cv2.COLOR_RGB2GRAY), cv2.cvtColor(B, cv2.COLOR_RGB2GRAY)
    kw = dict(pyr_scale=0.5, levels=4, winsize=21, iterations=3, poly_n=7, poly_sigma=1.5, flags=0)
    f_ab = cv2.calcOpticalFlowFarneback(ga, gb, None, **kw)
    f_ba = cv2.calcOpticalFlowFarneback(gb, ga, None, **kw)
    h, w = ga.shape
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    salida = []
    for i in range(1, n + 1):
        t = i / (n + 1.0)
        # un píxel en el instante t vino de A (desplazado hacia atrás por el flujo) y va hacia B (hacia delante)
        wa = cv2.remap(A, gx + t * f_ba[..., 0], gy + t * f_ba[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        wb = cv2.remap(B, gx + (1 - t) * f_ab[..., 0], gy + (1 - t) * f_ab[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        salida.append(((1 - t) * wa + t * wb).astype(np.uint8))
    return salida


def fotogramas(claves, segundos, fps=FPS):
    """Lista de arrays RGB (mínimo segundos*fps) que recorren todas las claves en orden."""
    import numpy as np
    total = max(int(round(segundos * fps)), 1)
    tramos = max(len(claves) - 1, 1)
    por = max(total // tramos, 2)
    out = []
    for k in range(tramos):
        a, b = claves[k], claves[min(k + 1, len(claves) - 1)]
        out.append(np.asarray(a.convert("RGB")))
        out.extend(interpolar(a, b, por - 1))
    out.append(np.asarray(claves[-1].convert("RGB")))
    while len(out) < total:                              # por redondeo: se repite el final
        out.append(out[-1])
    return out


# ---- 3. Ensamblaje (+ audio opcional) ------------------------------------------------------------------------------
def ensamblar(frames, ruta, fps=FPS, ancho=1080, alto=1920):
    """Escribe los fotogramas (arrays RGB) como .mp4 h264 vertical, rellenando el formato sin deformar (recorte centrado)."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (frames[0].shape[1], frames[0].shape[0]),
           "-r", str(fps), "-i", "-", "-vf", "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d" % (ancho, alto, ancho, alto),
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(ruta)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fr in frames:
        p.stdin.write(fr.tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg no pudo crear " + str(ruta))
    return ruta


def _duracion(ruta):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ruta)], capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def mezclar_audio(video, audio, salida):
    """Une un audio al video: si el audio es más largo, el último fotograma se congela; si es más corto, el video se recorta a su largo."""
    dv, da = _duracion(video), _duracion(audio)
    filtro = ["-vf", "tpad=stop_mode=clone:stop_duration=%.2f" % (da - dv)] if da > dv + 0.05 else []
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(audio)] + filtro + [
        "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(salida)]
    if subprocess.run(cmd).returncode != 0:
        raise RuntimeError("ffmpeg no pudo mezclar el audio")
    return Path(salida)


# ---- 4. Principal ----------------------------------------------------------------------------------------------------
def generar_video(prompt, salida="ia_video.mp4", segundos=6.0, claves=4, audio=None, semilla=7, progreso=print):
    """Texto → imágenes IA → optical flow → .mp4 (≥5 s a 24 fps). Devuelve la ruta; lanza RuntimeError con el motivo si no se puede."""
    segundos = max(float(segundos), 5.0)
    modo = backend()
    if modo is None:
        raise RuntimeError("IA no disponible: " + motivo())
    progreso("Modo: %s" % {"gpu": "GPU local", "api": "API de HuggingFace", "cpu": "CPU local (lento)"}[modo])
    imgs = generar_claves(prompt, max(int(claves), 2), semilla, modo, progreso)
    progreso("Interpolando con optical flow…")
    frames = fotogramas(imgs, segundos)
    salida = Path(salida)
    if audio:
        tmp = salida.with_name(salida.stem + "_mudo.mp4")
        ensamblar(frames, tmp)
        progreso("Mezclando audio…")
        mezclar_audio(tmp, audio, salida)
        tmp.unlink(missing_ok=True)
    else:
        progreso("Ensamblando el .mp4…")
        ensamblar(frames, salida)
    progreso("Listo: %s (%.1f s)" % (salida, len(frames) / FPS))
    return salida


def clip_para_escena(prompt, carpeta, segundos=4.0, semilla=7, progreso=lambda m: None):
    """Para `producir --ia`: deja una carpeta de PNG (24 fps) que la escena de tipo «ia» reproduce. Devuelve la carpeta o None si no se puede."""
    if backend() is None:
        progreso("IA no disponible (%s): se queda la foto o el dibujo." % motivo())
        return None
    try:
        from PIL import Image
        imgs = generar_claves(prompt, 3, semilla, None, progreso)
        fr = fotogramas(imgs, segundos)
        carpeta = Path(carpeta)
        carpeta.mkdir(parents=True, exist_ok=True)
        for i, a in enumerate(fr):
            Image.fromarray(a).save(carpeta / ("f%04d.jpg" % i), quality=90)
        return carpeta
    except Exception as ex:
        progreso("La IA falló (%s): se queda la foto o el dibujo." % str(ex)[:120])
        return None


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Texto → video con IA (difusión + optical flow)")
    ap.add_argument("prompt")
    ap.add_argument("--salida", default="ia_video.mp4")
    ap.add_argument("--segundos", type=float, default=6.0)
    ap.add_argument("--claves", type=int, default=4)
    ap.add_argument("--audio")
    a = ap.parse_args()
    generar_video(a.prompt, a.salida, a.segundos, a.claves, a.audio)
