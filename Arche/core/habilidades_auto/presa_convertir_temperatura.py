# Escrita por el Depredador de Arché con la librería estándar: ninguna presa de internet sirvió.
# No viene de ningún repositorio.
import re

PALABRAS = ['convertir', 'temperatura', 'celsius', 'fahrenheit', 'kelvin']
DESCRIPCION = 'Convierte una temperatura entre Celsius, Fahrenheit y Kelvin.'

# Mapeo de nombres de unidades a su abreviatura estándar
_UNIDADES = {
    'c': 'C', 'celsius': 'C',
    'f': 'F', 'fahrenheit': 'F',
    'k': 'K', 'kelvin': 'K',
}

def _parse(texto: str):
    """
    Extrae el valor numérico y las unidades origen y destino.
    Acepta tanto abreviaturas (C, F, K) como nombres completos.
    """
    # Normalizamos los separadores decimales
    texto = texto.replace(',', '.')
    # Patrón flexible: número + unidad (abreviatura o palabra) + ... + a/en + unidad
    patron = (
        r'(?P<valor>[-+]?\d+(?:\.\d+)?)\s*°?\s*'
        r'(?P<origen>(?:c|f|k|celsius|fahrenheit|kelvin))\b.*?'
        r'\b(?:a|en)\b\s*'
        r'(?P<destino>(?:c|f|k|celsius|fahrenheit|kelvin))\b'
    )
    m = re.search(patron, texto, re.IGNORECASE)
    if not m:
        return None

    valor = float(m.group('valor'))
    origen = _UNIDADES.get(m.group('origen').lower())
    destino = _UNIDADES.get(m.group('destino').lower())
    if not origen or not destino:
        return None
    return valor, origen, destino

def _convertir(valor: float, origen: str, destino: str) -> float:
    """Convierte entre Celsius, Fahrenheit y Kelvin usando Kelvin como intermedio."""
    # a Kelvin
    if origen == 'C':
        k = valor + 273.15
    elif origen == 'F':
        k = (valor - 32) * 5 / 9 + 273.15
    else:  # K
        k = valor

    # de Kelvin al destino
    if destino == 'C':
        return k - 273.15
    if destino == 'F':
        return (k - 273.15) * 9 / 5 + 32
    return k  # destino K

def ejecutar(texto: str) -> str:
    datos = _parse(texto)
    if not datos:
        return None
    valor, origen, destino = datos
    resultado = _convertir(valor, origen, destino)
    unidad = {'C': '°C', 'F': '°F', 'K': 'K'}[destino]
    return f'{resultado:.2f} {unidad}'

def probar() -> None:
    assert ejecutar('Convertir 100°C a Fahrenheit') == '212.00 °F'
    assert ejecutar('¿Puedes pasar 0 kelvin a celsius?') == '-273.15 °C'
    assert ejecutar('Temperatura 32F en C') == '0.00 °C'
    assert ejecutar('Convierte 25,5 C a K') == '298.65 K'
    assert ejecutar('Hola, ¿cómo estás?') is None