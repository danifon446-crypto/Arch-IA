# -*- coding: utf-8 -*-
"""Red segura: urllib solo puede abrir http:// y https://.

urllib.request.urlopen acepta tambien file:// y ftp://. Si alguna URL llega de
contenido externo (RSS, paginas, mensajes) eso permitiria leer archivos locales.
Este modulo reemplaza esos manejadores por unos que rechazan la peticion.
"""
import urllib.error
import urllib.request


class _SinFile(urllib.request.FileHandler):
    def file_open(self, req):
        raise urllib.error.URLError("esquema file:// bloqueado por Arche")


class _SinFtp(urllib.request.FTPHandler):
    def ftp_open(self, req):
        raise urllib.error.URLError("esquema ftp:// bloqueado por Arche")


_instalado = False


def instalar():
    """Idempotente: instala el abridor global una sola vez."""
    global _instalado
    if _instalado:
        return
    urllib.request.install_opener(urllib.request.build_opener(_SinFile, _SinFtp))
    _instalado = True
