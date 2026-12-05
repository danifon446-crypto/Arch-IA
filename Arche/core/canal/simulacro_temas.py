"""Temas de prueba del simulacro (fuentes y guiones INVENTADOS para probar la máquina; no son para publicar)."""

MULTI_EXT = ("Simulacro de fuente. Un multímetro es un aparato que mide voltaje, corriente y resistencia. Para medir voltaje, el selector "
             "se coloca en voltios y las puntas tocan los dos extremos del componente, en paralelo. Para medir corriente, el circuito se "
             "abre y el multímetro se conecta en serie, con la punta roja en el borne de corriente. Una batería de auto entrega doce "
             "voltios. Conectar el multímetro en paralelo para medir corriente puede provocar un cortocircuito y fundir el fusible.") * 2

TARJ_EXT = ("Simulacro de fuente. La cuota de manejo es un cobro periódico que hace el banco por mantener activa la tarjeta de crédito. "
            "La entidad debe informar el valor de la cuota antes de entregar la tarjeta. El cliente puede pedir la cancelación de la "
            "tarjeta en cualquier momento. El número de la tarjeta y el código de seguridad no deben compartirse con nadie. "
            "Algunas entidades exoneran la cuota si la tarjeta se usa un mínimo de veces al mes.") * 2

CAND_EXT = ("Simulacro de fuente. El candado en la barra de direcciones indica que la conexión con el sitio está cifrada, es decir, "
            "que nadie en el camino puede leer lo que envías. El candado no garantiza que el sitio sea honesto: los sitios fraudulentos "
            "también pueden tener candado. Para saber con quién hablas hay que mirar el dominio, la parte final de la dirección antes "
            "de la primera barra. Un dominio parecido pero con una letra distinta es una señal de estafa.") * 2

MULTI = {
    "titulo": "Simulacro multímetro", "angulo": "el error que quema el fusible",
    "alerta": {"nivel": "cuidado", "titulo": "¡CUIDADO!", "frase": "un error al medir quema el fusible"},
    "quiz": {"pregunta": "¿Cómo se conecta para medir voltaje?",
             "opciones": ["En serie con el circuito", "En paralelo con el componente", "Solo con la punta roja"], "correcta": 1,
             "explica": "En paralelo: las puntas tocan los dos extremos del componente, sin cortar el circuito."},
    "gancho": "¿Seguro que sabes usar un multímetro? Un error y quemas el fusible. Te muestro cómo se mide bien.",
    "dato": ("Un multímetro es un aparato que mide voltaje, corriente y resistencia. Para medir voltaje, el selector va en voltios y las "
             "puntas tocan los dos extremos del componente. Para medir corriente, en cambio, debes abrir el circuito y conectarlo en "
             "serie, con la punta roja en el borne de corriente. Una batería de auto, por ejemplo, entrega doce voltios."),
    "usalo": ("Toma una pila, pon el selector en voltios, toca el polo positivo con la punta roja y el negativo con la negra. "
              "Si la pantalla marca muy poco, cambia la pila."),
    "pantalla": {"gancho": "¿Sabes usar un multímetro?", "dato": "Voltaje en paralelo, corriente en serie", "usalo": "Mide una pila hoy"},
    "escenas": [
        {"sec": "gancho", "ancla": "", "tipo": "ilustracion", "objeto": "multímetro", "etiquetas": ["Pantalla", "Selector de medida", "Punta roja (+)"]},
        {"sec": "dato", "ancla": "", "tipo": "ilustracion", "objeto": "multímetro", "vista": "interior",
         "etiquetas": ["Pantalla", "Selector de medida", "Punta roja (+)", "Punta negra (COM)"]},
        {"sec": "dato", "ancla": "para medir voltaje", "tipo": "proceso",
         "items": [{"icono": "rayo", "texto": "Selector en voltios"}, {"icono": "pin", "texto": "Puntas en los dos extremos"},
                   {"icono": "pantalla", "texto": "Lee el número en pantalla"}]},
        {"sec": "dato", "ancla": "para medir corriente", "tipo": "comparar",
         "items": ["Voltaje: puntas en paralelo", "Corriente: se abre el circuito y va en serie"]},
        {"sec": "dato", "ancla": "una batería de auto", "tipo": "foto", "busqueda": "digital multimeter", "titulo": "Un multímetro midiendo"},
        {"sec": "usalo", "ancla": "", "tipo": "pasos", "items": ["Selector en voltios", "Punta roja al polo positivo", "Punta negra al negativo"]},
    ],
    "fuente_corta": "Simulacro",
    "afirmaciones": [
        {"texto": "Para medir voltaje las puntas tocan los dos extremos del componente, en paralelo", "fuente": 0,
         "cita": "las puntas tocan los dos extremos del componente, en paralelo"},
        {"texto": "Para medir corriente el multímetro se conecta en serie", "fuente": 0,
         "cita": "el circuito se abre y el multímetro se conecta en serie"}],
    "alcance": "Global", "aviso": "", "titulo_publicacion": "Cómo usar un multímetro sin quemarlo",
    "descripcion": "Simulacro.", "hashtags": ["#electronica", "#multimetro"],
}

TARJ = {
    "titulo": "Simulacro cuota de manejo", "angulo": "lo que casi nadie pregunta antes de aceptar la tarjeta",
    "alerta": {"nivel": "atencion", "titulo": "¡OJO!", "frase": "tu tarjeta puede cobrarte sin que lo notes"},
    "quiz": {"pregunta": "¿Qué es la cuota de manejo?",
             "opciones": ["Un cobro periódico por tener la tarjeta", "El interés de una compra", "Un premio por usarla"], "correcta": 0,
             "explica": "Es un cobro del banco por tener la tarjeta."},
    "gancho": "¿Sabes cuánto pagas por tener tu tarjeta? Casi nadie lo pregunta. Te muestro dónde mirarlo.",
    "dato": ("La cuota de manejo es un cobro periódico que hace el banco solo por mantener activa la tarjeta de crédito. La entidad "
             "debe informar el valor antes de entregarla. Algunas entidades la exoneran si usas la tarjeta un mínimo de veces al mes."),
    "usalo": "Hoy mismo, busca en tu extracto el valor de la cuota de manejo. Si no usas la tarjeta, llama al banco y pregunta si te la exoneran o la cancelas.",
    "pantalla": {"gancho": "¿Cuánto cuesta tu tarjeta?", "dato": "Cobro periódico por tenerla", "usalo": "Mira tu extracto hoy"},
    "escenas": [
        {"sec": "gancho", "ancla": "", "tipo": "icono", "icono": "tarjeta", "color": "ambar", "titulo": "Cuota de manejo", "efecto": "pulso"},
        {"sec": "dato", "ancla": "", "tipo": "ilustracion", "objeto": "tarjeta de crédito",
         "etiquetas": ["Chip", "Número de la tarjeta", "Fecha de vencimiento"]},
        {"sec": "dato", "ancla": "un cobro periódico", "tipo": "flujo",
         "items": [{"icono": "tarjeta", "texto": "Tu tarjeta", "via": "cobra"}, {"icono": "banco", "texto": "El banco"}]},
        {"sec": "dato", "ancla": "debe informar", "tipo": "vineta", "personaje": "Marta", "titulo": "Imagina a Marta",
         "items": [{"icono": "tarjeta", "texto": "Marta recibe su tarjeta nueva", "reaccion": "ok"},
                   {"icono": "documento", "texto": "Meses después, ve un cobro en su extracto", "reaccion": "duda"},
                   {"icono": "pregunta", "texto": "No sabía que existía la cuota", "reaccion": "alerta"}]},
        {"sec": "dato", "ancla": "exoneran", "tipo": "lista", "items": ["Usar la tarjeta un mínimo al mes", "Pedirlo al banco"]},
        {"sec": "usalo", "ancla": "llama al banco", "tipo": "pasos", "items": ["Abre tu extracto", "Busca la cuota", "Llama y pregunta"]},
    ],
    "fuente_corta": "Simulacro",
    "afirmaciones": [
        {"texto": "La cuota de manejo es un cobro periódico por mantener activa la tarjeta", "fuente": 0,
         "cita": "La cuota de manejo es un cobro periódico que hace el banco por mantener activa la tarjeta de crédito"},
        {"texto": "La entidad debe informar el valor antes de entregar la tarjeta", "fuente": 0,
         "cita": "La entidad debe informar el valor de la cuota antes de entregar la tarjeta"}],
    "alcance": "Global", "aviso": "Información general. No reemplaza a un profesional.", "titulo_publicacion": "La cuota de manejo de tu tarjeta",
    "descripcion": "Simulacro.", "hashtags": ["#dinero", "#tarjeta"],
}

CAND = {
    "titulo": "Simulacro candado", "angulo": "lo que el candado no te dice",
    "alerta": {"nivel": "cuidado", "titulo": "¡CUIDADO!", "frase": "un candado no significa sitio seguro"},
    "quiz": {"pregunta": "¿Qué indica el candado en una página?",
             "opciones": ["Que el sitio es honesto", "Que la conexión va cifrada", "Que no tiene virus"], "correcta": 1,
             "explica": "Solo cifra la conexión."},
    "gancho": "Ese candado verde no dice lo que crees. Los estafadores también lo tienen. Te muestro qué mirar.",
    "dato": ("El candado indica que la conexión con el sitio está cifrada. Pero no garantiza que el sitio sea honesto. "
             "Para saber con quién hablas, mira el dominio, la parte final de la dirección. "
             "Un dominio parecido, pero con una letra distinta, es señal de estafa."),
    "usalo": "Antes de pagar, lee el dominio letra por letra. Si algo no coincide con la tienda de verdad, cierra la página.",
    "pantalla": {"gancho": "El candado no es garantía", "dato": "Cifrado no es honestidad", "usalo": "Lee el dominio"},
    "escenas": [
        {"sec": "gancho", "ancla": "", "tipo": "foto", "busqueda": "padlock browser address bar", "titulo": "El candado verde"},
        {"sec": "dato", "ancla": "", "tipo": "foto", "busqueda": "HTTPS padlock", "titulo": "Conexión cifrada"},
        {"sec": "dato", "ancla": "con el sitio", "tipo": "maqueta", "modelo": "navegador", "url": "https://pago.tienda-ejemplo.com/carrito", "pagina": "Tienda Ejemplo",
         "seguro": True, "foco": [{"parte": "candado", "texto": "Conexión cifrada"}, {"parte": "dominio", "texto": "Aquí está quién eres"}]},
        {"sec": "dato", "ancla": "no garantiza", "tipo": "comparar", "items": ["Candado = sitio honesto", "Candado = conexión cifrada"]},
        {"sec": "dato", "ancla": "mira el dominio", "tipo": "maqueta", "modelo": "navegador", "url": "https://pago.tienda-ejernplo.com/carrito",
         "pagina": "Tienda Ejemplo", "seguro": True, "foco": [{"parte": "dominio", "texto": "Una letra cambiada"}]},
        {"sec": "usalo", "ancla": "", "tipo": "pasos", "items": ["Toca la barra de direcciones", "Lee el dominio letra por letra", "Si no coincide, cierra"]},
    ],
    "fuente_corta": "Simulacro",
    "afirmaciones": [
        {"texto": "El candado indica que la conexión está cifrada, no que el sitio sea honesto", "fuente": 0,
         "cita": "El candado no garantiza que el sitio sea honesto"},
        {"texto": "Un dominio parecido pero con una letra distinta es señal de estafa", "fuente": 0,
         "cita": "Un dominio parecido pero con una letra distinta es una señal de estafa"}],
    "alcance": "Global", "aviso": "", "titulo_publicacion": "El candado no es lo que crees",
    "descripcion": "Simulacro.", "hashtags": ["#seguridad", "#estafas"],
}

GODOT_EXT = ("Simulacro de fuente. Godot es un motor de videojuegos gratuito y de código abierto con licencia MIT. No necesita instalador: "
             "se descarga un solo archivo y se abre. En Godot un personaje es un nodo Sprite2D dentro de una escena. Para moverlo se agrega "
             "un script de GDScript que lee las flechas del teclado con Input.get_vector y cambia la posición en cada fotograma. "
             "Con la tecla F5 se ejecuta el proyecto.") * 2

GODOT = {
    "titulo": "Simulacro Godot", "angulo": "tu personaje moviéndose en cuatro pasos, sin gastar un peso",
    "alerta": None, "quiz": None,
    "gancho": "¿Y si tu primer juego 2D se moviera hoy mismo? Lo haces en cuatro pasos, y sin pagar ni un peso.",
    "dato": ("Godot es un programa gratis y de código abierto, y no necesita instalador: un solo archivo y listo. "
             "Paso uno: crea un proyecto y ponle nombre. Paso dos: agrega un nodo Sprite2D a la escena. "
             "Paso tres: arrastra tu imagen al Sprite2D. Paso cuatro: escribe en el script las líneas que leen las flechas."),
    "usalo": ("Presiona F5 para probarlo. Si Godot pregunta por la escena principal, elige la actual. "
              "Y listo: tu personaje ya se mueve con las flechas."),
    "pantalla": {"gancho": "Tu primer juego 2D, gratis", "dato": "Cuatro pasos en Godot", "usalo": "Presiona F5"},
    "escenas": [
        {"sec": "gancho", "ancla": "", "tipo": "resultado", "modo": "juego", "completa": True, "sello": "SIN PROGRAMAR", "titulo": "Mueve a tu personaje", "ventana": "Mi juego 2D"},
        {"sec": "dato", "ancla": "", "tipo": "lista", "titulo": "Por qué Godot",
         "items": ["Gratis y sin pagar licencias", "Código abierto (licencia MIT)", "Sin instalador: un solo archivo"]},
        {"sec": "dato", "ancla": "no necesita instalador", "tipo": "navegador", "titulo": "Descárgalo aquí", "url": "godotengine.org", "sitio": "Godot", "boton": "Descargar", "lineas": ["Motor de juegos 2D y 3D", "Windows · Mac · Linux"]},
        {"sec": "dato", "ancla": "paso uno", "tipo": "ventana", "paso": 1, "de": 4, "titulo": "Crea un proyecto", "ventana": "Crear nuevo proyecto",
         "campos": [{"etiqueta": "Nombre del proyecto", "valor": "MiPrimerJuego2D"}], "opciones_titulo": "Renderizador",
         "opciones": ["Forward+", "Mobile", "Compatibilidad"], "sel": 0, "botones": ["Cancelar", "Crear y editar"]},
        {"sec": "dato", "ancla": "paso dos", "tipo": "editor", "paso": 2, "de": 4, "titulo": "Escena 2D + Sprite2D", "ventana": "Godot · Editor 2D",
         "arbol": ["Node2D", "  Sprite2D"], "sel": 1, "inspector": {"titulo": "Sprite2D", "filas": [{"prop": "Textura", "valor": "<vacío>"}]}},
        {"sec": "dato", "ancla": "paso tres", "tipo": "editor", "paso": 3, "de": 4, "titulo": "Arrastra tu imagen", "ventana": "Godot · Editor 2D",
         "arbol": ["Node2D", "  Sprite2D"], "sel": 1, "arrastrar": "personaje.png", "inspector": {"titulo": "Sprite2D", "filas": [{"prop": "Textura", "valor": "personaje.png"}]}},
        {"sec": "dato", "ancla": "paso cuatro", "tipo": "codigo", "paso": 4, "de": 4, "titulo": "Agrega el script", "archivo": "personaje.gd",
         "lineas": ["extends Sprite2D", "", "func _process(delta):", "    var dir = Input.get_vector(", '        "ui_left", "ui_right",', '        "ui_up", "ui_down")', '    position += dir * 300 * delta'],
         "resaltar": [3, 6], "nota": "Lee las flechas del teclado"},
        {"sec": "usalo", "ancla": "", "tipo": "tecla", "titulo": "Presiona F5", "tecla": "F5",
         "dialogo": {"titulo": "Escena principal", "texto": "No hay escena principal definida. ¿Usar la actual?", "boton": "Seleccionar actual"}},
        {"sec": "usalo", "ancla": "y listo", "tipo": "resultado", "modo": "movimiento", "titulo": "¡Se mueve!", "ventana": "MiPrimerJuego2D (DEBUG)",
         "leyenda": "Primer paso: hecho."},
    ],
    "fuente_corta": "Godot Docs",
    "afirmaciones": [
        {"texto": "Godot es gratuito y de código abierto con licencia MIT", "fuente": 0,
         "cita": "Godot es un motor de videojuegos gratuito y de código abierto con licencia MIT"},
        {"texto": "No necesita instalador: se descarga un solo archivo", "fuente": 0,
         "cita": "No necesita instalador: se descarga un solo archivo y se abre"}],
    "alcance": "Global", "aviso": "", "titulo_publicacion": "Tu primer juego 2D con Godot, gratis",
    "descripcion": "Simulacro.", "hashtags": ["#godot", "#gamedev"], "resumen": "",
    "continuacion": {"tema": "Cómo hacer que tu personaje salte en Godot", "falta": "Se mueve, pero aún no salta ni tiene enemigos", "palabra": "salto"},
}

ROBOT_EXT = ("Simulacro de fuente. Un robot bípedo con ruedas combina piernas articuladas con una rueda en cada pie. Un sensor de inclinación "
             "mide el ángulo del cuerpo muchas veces por segundo. Una red neuronal recibe esas medidas y calcula cuánta fuerza debe aplicar cada motor "
             "para mantener el equilibrio. Se entrena por refuerzo en simulación: prueba, falla y corrige hasta aprender a no caerse.") * 2

ROBOT = {
    "titulo": "Simulacro robot", "angulo": "cómo mantiene el equilibrio",
    "gancho": "Este robot nunca se cae, y nadie le programó cómo. Te muestro cómo lo aprendió.",
    "dato": ("Un robot bípedo con ruedas tiene piernas articuladas y una rueda en cada pie. Un sensor de inclinación mide el ángulo del cuerpo muchas veces "
             "por segundo. Esa medida entra a una red neuronal, que calcula cuánta fuerza debe aplicar cada motor. Aprende por refuerzo, en simulación: "
             "prueba, falla y corrige hasta no caerse."),
    "usalo": "Busca un video de un robot con ruedas empujado y mira cómo corrige el cuerpo antes de caer. Eso es la red neuronal trabajando.",
    "pantalla": {"gancho": "¿Cómo aprende a no caerse?", "dato": "Sensor, red neuronal, motores", "usalo": "Mira cómo corrige"},
    "escenas": [
        {"sec": "gancho", "ancla": "", "tipo": "ilustracion", "objeto": "robot bípedo con ruedas",
         "etiquetas": ["Ruedas", "Sensor de inclinación", "Controlador"]},
        {"sec": "dato", "ancla": "", "tipo": "ilustracion", "objeto": "robot bípedo con ruedas", "vista": "interior",
         "etiquetas": ["Sensor de inclinación", "Red neuronal", "Batería", "Motores de las piernas"]},
        {"sec": "dato", "ancla": "Esa medida entra", "tipo": "ilustracion", "objeto": "red neuronal",
         "etiquetas": ["Entrada: sensores", "Capas ocultas", "Salida: motores"]},
        {"sec": "dato", "ancla": "Aprende por refuerzo", "tipo": "proceso",
         "items": [{"icono": "engranaje", "texto": "Prueba en simulación"}, {"icono": "alerta", "texto": "Si falla, castigo"},
                   {"icono": "check", "texto": "Corrige y vuelve a intentar"}]},
        {"sec": "usalo", "ancla": "", "tipo": "pasos", "items": ["Busca un robot con ruedas", "Míralo cuando lo empujan", "Observa cómo corrige"]},
    ],
    "fuente_corta": "Simulacro",
    "afirmaciones": [
        {"texto": "Una red neuronal calcula la fuerza de cada motor para mantener el equilibrio", "fuente": 0,
         "cita": "Una red neuronal recibe esas medidas y calcula cuánta fuerza debe aplicar cada motor"},
        {"texto": "Se entrena por refuerzo en simulación", "fuente": 0, "cita": "Se entrena por refuerzo en simulación"}],
    "continuacion": {"tema": "Diferencia entre control PID y red neuronal", "falta": "Aún no vimos cómo se compara con un control clásico", "palabra": "PID"},
    "alcance": "Global", "aviso": "", "titulo_publicacion": "Cómo aprende un robot a no caerse",
    "descripcion": "Simulacro.", "hashtags": ["#robotica", "#ia"],
}

AND_EXT = ("Simulacro de fuente. Una compuerta AND es un circuito lógico con dos entradas y una salida. La salida vale uno solo cuando las dos entradas valen uno. "
           "Si cualquiera de las entradas vale cero, la salida vale cero. Esto se resume en una tabla de verdad con cuatro filas: cero y cero da cero, cero y uno da cero, "
           "uno y cero da cero, uno y uno da uno. El circuito integrado 7408 contiene cuatro compuertas AND independientes en un mismo chip de catorce patas.")
AND = {
    "titulo": "Simulacro AND", "angulo": "qué es una compuerta AND y qué trae el chip 7408",
    "gancho": "¿Sabrías explicar qué es una compuerta AND? Déjame te explico, y la verás encender.",
    "dato": ("Una compuerta AND es un circuito con dos entradas y una salida. La salida se enciende solo cuando las dos entradas están encendidas. "
             "Si una de ellas está apagada, la salida se apaga. Eso se resume en una tabla de verdad: cero y cero da cero, uno y cero da cero, uno y uno da uno. "
             "El chip 7408 trae cuatro de estas compuertas en una sola pastilla de catorce patas."),
    "usalo": "Conecta dos interruptores en serie con un led y una pila. Luego prueba las cuatro combinaciones y comprueba que solo enciende cuando activas los dos.",
    "pantalla": {"gancho": "¿Qué es una compuerta AND?", "dato": "Dos entradas, una salida", "usalo": "Dos interruptores y un led"},
    "escenas": [
        {"sec": "gancho", "ancla": "", "tipo": "esquema", "escena": "dos interruptores conectados a una compuerta AND que enciende una bombilla",
         "etiquetas": ["Entrada A", "Entrada B", "Compuerta AND", "Salida"], "titulo": "Compuerta AND"},
        {"sec": "dato", "ancla": "", "tipo": "foto", "busqueda": "AND gate symbol", "titulo": "Símbolo de la AND"},
        {"sec": "dato", "ancla": "La salida se enciende", "tipo": "esquema", "escena": "una compuerta AND con dos entradas encendidas y la salida encendida",
         "etiquetas": ["Entrada A", "Entrada B", "Salida"], "titulo": "Las dos encendidas"},
        {"sec": "dato", "ancla": "tabla de verdad", "tipo": "esquema", "escena": "una tabla de verdad de la compuerta AND con columnas A, B y salida",
         "etiquetas": ["Tabla de verdad"], "titulo": "Tabla de verdad"},
        {"sec": "dato", "ancla": "El chip 7408", "tipo": "esquema", "escena": "un chip 7408 con cuatro compuertas AND dentro",
         "etiquetas": ["Chip 7408", "Cuatro compuertas"], "titulo": "El chip 7408"},
        {"sec": "usalo", "ancla": "", "tipo": "pasos", "items": ["Dos interruptores en serie", "Conéctalos a un led", "Activa los dos: enciende"]},
    ],
    "fuente_corta": "Simulacro",
    "afirmaciones": [
        {"texto": "La salida de una AND vale uno solo si las dos entradas valen uno", "fuente": 0,
         "cita": "La salida vale uno solo cuando las dos entradas valen uno"},
        {"texto": "El 7408 contiene cuatro compuertas AND", "fuente": 0,
         "cita": "El circuito integrado 7408 contiene cuatro compuertas AND independientes"}],
    "continuacion": {"tema": "Compuertas OR y NOT", "falta": "Aún no vimos las otras compuertas", "palabra": "OR"},
    "alcance": "Global", "aviso": "", "titulo_publicacion": "Qué es una compuerta AND",
    "descripcion": "Simulacro.", "hashtags": ["#electronica", "#logica"],
}

# dibujos que el simulador de Groq devuelve cuando Arché pide planear/armar (así la prueba recorre el camino real de aprender.py)
DIB_AND = {"piezas": [{"p": "interruptor", "x": 12, "y": 30, "s": 16, "c": "verde", "etiqueta": "Entrada A"},
                      {"p": "interruptor", "x": 12, "y": 70, "s": 16, "c": "verde", "etiqueta": "Entrada B"},
                      {"p": "compuerta", "x": 50, "y": 50, "s": 40, "c": "azul", "etiqueta": "Compuerta AND", "texto": "AND"},
                      {"p": "bombilla", "x": 88, "y": 50, "s": 20, "c": "ambar", "etiqueta": "Salida"},
                      {"p": "bateria", "x": 50, "y": 15, "s": 14, "c": "verde"}, {"p": "documento", "x": 50, "y": 88, "s": 12, "c": "gris"}],
           "enlaces": [{"de": 0, "a": 2, "c": "verde"}, {"de": 1, "a": 2, "c": "verde"}, {"de": 2, "a": 3, "c": "ambar"}]}
DIB_TABLA = {"piezas": [{"p": "tabla", "x": 50, "y": 50, "s": 70, "c": "naranja", "etiqueta": "Tabla de verdad",
                         "textos": ["A", "B", "Y", "0", "0", "0", "0", "1", "0", "1", "0", "0", "1", "1", "1"]},
                        {"p": "compuerta", "x": 50, "y": 12, "s": 18, "c": "azul", "texto": "AND"}, {"p": "interruptor", "x": 12, "y": 88, "s": 12, "c": "verde"},
                        {"p": "interruptor", "x": 30, "y": 88, "s": 12, "c": "verde"}, {"p": "bombilla", "x": 88, "y": 88, "s": 14, "c": "ambar"},
                        {"p": "flecha", "x": 60, "y": 88, "s": 14, "c": "ambar"}], "enlaces": []}
DIB_CHIP = {"piezas": [{"p": "chip", "x": 50, "y": 50, "s": 70, "c": "gris", "etiqueta": "Chip 7408", "texto": "7408"},
                       {"p": "compuerta", "x": 20, "y": 18, "s": 20, "c": "azul", "etiqueta": "Cuatro compuertas", "texto": "AND"},
                       {"p": "compuerta", "x": 80, "y": 18, "s": 20, "c": "azul", "texto": "AND"}, {"p": "compuerta", "x": 20, "y": 84, "s": 20, "c": "azul", "texto": "AND"},
                       {"p": "compuerta", "x": 80, "y": 84, "s": 20, "c": "azul", "texto": "AND"}, {"p": "bateria", "x": 50, "y": 8, "s": 10, "c": "verde"}],
            "enlaces": []}

TIPOS = {"godot": "resultado"}

TEMAS = {"and": ("Cómo funciona un chip o compuerta lógica AND 7408", "electronica", AND, AND_EXT),
         "robot": ("Cómo aprende y funciona un robot bípedo con ruedas basado en redes neuronales", "otro", ROBOT, ROBOT_EXT),
         "godot": ("Desarrollo de videojuegos 2D con Godot", "estudio", GODOT, GODOT_EXT),
         "multimetro": ("Cómo funciona un multímetro", "electronica", MULTI, MULTI_EXT),
         "tarjeta": ("La cuota de manejo de la tarjeta de crédito", "dinero", TARJ, TARJ_EXT),
         "candado": ("Qué significa el candado en una página web", "seguridad", CAND, CAND_EXT)}
