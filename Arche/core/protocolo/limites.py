"""
limites.py
----------
Ubicacion: Arche/core/protocolo/limites.py

LÍMITES DE EJECUCIÓN Y PARADAS (prompt v4, sección 7). Un Presupuesto acompaña a cada objetivo:

  * máximo de iteraciones por subtarea (10) y de reintentos por el MISMO error (3);
  * tiempo máximo por objetivo y tope de llamadas al modelo (costo de la nube);
  * detector de bucle sin progreso: la misma salida 3 veces seguidas = bucle.

Cuando algo se acerca o se pasa, quien lo usa se detiene y avisa qué hizo, qué falló y qué necesita.
"""

import hashlib
import time

from core.protocolo import base


class Presupuesto:
    def __init__(self, **cambios):
        cfg = base.config()
        self.max_iter = int(cambios.get("max_iteraciones", cfg["max_iteraciones"]))
        self.max_reint = int(cambios.get("max_reintentos", cfg["max_reintentos"]))
        self.max_seg = float(cambios.get("max_segundos", cfg["max_segundos_tarea"]))
        self.max_llamadas = int(cambios.get("max_llamadas", cfg["max_llamadas_modelo"]))
        self.inicio = time.time()
        self.llamadas = 0
        self.iteraciones = {}          # id de subtarea -> iteraciones
        self.errores = {}              # (id de subtarea, firma del error) -> veces
        self._salidas = []

    def segundos(self):
        return time.time() - self.inicio

    def llamar_modelo(self):
        self.llamadas += 1

    def iterar(self, subtarea):
        self.iteraciones[subtarea] = self.iteraciones.get(subtarea, 0) + 1
        return self.iteraciones[subtarea]

    def error(self, subtarea, texto):
        clave = (subtarea, base.firma_error(texto))
        self.errores[clave] = self.errores.get(clave, 0) + 1
        return self.errores[clave]

    def sin_progreso(self, salida):
        """True si la misma salida ya se vio 3 veces seguidas."""
        h = hashlib.sha1(str(salida).encode("utf-8", "replace"), usedforsecurity=False).hexdigest()
        self._salidas.append(h)
        return len(self._salidas) >= 3 and len(set(self._salidas[-3:])) == 1

    def excedido(self, subtarea=None):
        """'' si todo va bien; si no, por qué hay que parar."""
        if self.segundos() > self.max_seg:
            return f"se acabó el tiempo ({int(self.max_seg)} s)"
        if self.llamadas >= self.max_llamadas:
            return f"llegué al tope de llamadas al modelo ({self.max_llamadas})"
        if subtarea is not None and self.iteraciones.get(subtarea, 0) >= self.max_iter:
            return f"llegué a {self.max_iter} iteraciones en esa subtarea"
        for (sub, _), veces in self.errores.items():
            if (subtarea is None or sub == subtarea) and veces >= self.max_reint:
                return f"el mismo error se repitió {self.max_reint} veces"
        return ""

    def cerca_del_limite(self):
        """True cuando falta poco (80 %) para el tiempo o las llamadas: hora de avisar."""
        return self.segundos() > 0.8 * self.max_seg or self.llamadas >= 0.8 * self.max_llamadas
