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
        {"sec": "gancho", "ancla": "", "tipo": "cifra", "icono": "rayo", "titulo": "12 V", "detalle": "una batería de auto"},
        {"sec": "dato", "ancla": "", "tipo": "ilustracion", "objeto": "multímetro",
         "etiquetas": ["Pantalla", "Selector de medida", "Punta roja (+)", "Punta negra (COM)"]},
        {"sec": "dato", "ancla": "para medir voltaje", "tipo": "proceso",
         "items": [{"icono": "rayo", "texto": "Selector en voltios"}, {"icono": "pin", "texto": "Puntas en los dos extremos"},
                   {"icono": "pantalla", "texto": "Lee el número en pantalla"}]},
        {"sec": "dato", "ancla": "para medir corriente", "tipo": "comparar",
         "items": ["Voltaje: puntas en paralelo", "Corriente: se abre el circuito y va en serie"]},
        {"sec": "dato", "ancla": "una batería de auto", "tipo": "vineta", "personaje": "Luis", "titulo": "Imagina a Luis",
         "items": [{"icono": "bateria", "texto": "Luis revisa la batería de su carro", "reaccion": "duda"},
                   {"icono": "rayo", "texto": "Toca los polos con las puntas", "reaccion": "alerta"},
                   {"icono": "check", "texto": "La pantalla marca doce voltios", "reaccion": "ok"}]},
        {"sec": "usalo", "ancla": "", "tipo": "pasos", "items": ["Selector en voltios", "Punta roja al polo positivo", "Punta negra al negativo"]},
        {"sec": "usalo", "ancla": "si la pantalla", "tipo": "ejemplo", "personaje": "Luis", "reaccion": "alerta", "icono": "bateria",
         "texto": "Marca muy poco: hay que cambiar la pila.", "titulo": "Lectura baja = pila gastada"},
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
             "explica": "Es un cobro periódico del banco por mantener activa la tarjeta, y debe informarse antes de entregarla."},
    "gancho": "¿Sabes cuánto pagas por tener tu tarjeta? Casi nadie lo pregunta. Te muestro dónde mirarlo.",
    "dato": ("La cuota de manejo es un cobro periódico que hace el banco solo por mantener activa la tarjeta de crédito. La entidad "
             "debe informar el valor antes de entregarla. Además, algunas entidades la exoneran si usas la tarjeta un mínimo de veces "
             "al mes. Y puedes pedir la cancelación de la tarjeta en cualquier momento."),
    "usalo": ("Hoy mismo, busca en tu extracto el valor de la cuota de manejo. Si no la usas, llama al banco y pregunta si te la "
              "exoneran o cancela la tarjeta."),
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
        {"sec": "usalo", "ancla": "", "tipo": "maqueta", "modelo": "mensaje", "remitente": "Tu banco", "texto": "Cuota de manejo del mes cobrada.",
         "enlace": "", "foco": [{"parte": "texto", "texto": "Aquí ves el cobro"}]},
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
             "explica": "Solo indica que la conexión está cifrada; los sitios fraudulentos también pueden tenerlo."},
    "gancho": "Ese candado verde no dice lo que crees. Los estafadores también lo tienen. Te muestro qué mirar.",
    "dato": ("El candado indica que la conexión con el sitio está cifrada, es decir, que nadie en el camino puede leer lo que envías. "
             "Pero no garantiza que el sitio sea honesto. Para saber con quién hablas, mira el dominio: la parte final de la dirección "
             "antes de la primera barra. Un dominio parecido, pero con una letra distinta, es señal de estafa."),
    "usalo": ("Antes de pagar, toca la barra de direcciones y lee el dominio completo, letra por letra. Si algo no coincide con la "
              "tienda de verdad, cierra la página."),
    "pantalla": {"gancho": "El candado no es garantía", "dato": "Cifrado no es honestidad", "usalo": "Lee el dominio"},
    "escenas": [
        {"sec": "gancho", "ancla": "", "tipo": "icono", "icono": "candado", "color": "verde", "titulo": "Candado verde", "efecto": "pulso"},
        {"sec": "dato", "ancla": "", "tipo": "maqueta", "modelo": "navegador", "url": "https://pago.tienda-ejemplo.com/carrito", "pagina": "Tienda Ejemplo",
         "seguro": True, "foco": [{"parte": "candado", "texto": "Conexión cifrada"}, {"parte": "dominio", "texto": "Aquí está quién eres"}]},
        {"sec": "dato", "ancla": "no garantiza", "tipo": "comparar", "items": ["Candado = sitio honesto", "Candado = conexión cifrada"]},
        {"sec": "dato", "ancla": "mira el dominio", "tipo": "maqueta", "modelo": "navegador", "url": "https://pago.tienda-ejernplo.com/carrito",
         "pagina": "Tienda Ejemplo", "seguro": True, "foco": [{"parte": "dominio", "texto": "Una letra cambiada"}]},
        {"sec": "dato", "ancla": "un dominio parecido", "tipo": "vineta", "personaje": "Camila", "titulo": "Imagina a Camila",
         "items": [{"icono": "telefono", "texto": "Camila ve una oferta increíble", "reaccion": "duda"},
                   {"icono": "candado", "texto": "La página tiene candado y confía", "reaccion": "ok"},
                   {"icono": "alerta", "texto": "El dominio tenía una letra distinta", "reaccion": "alerta"}]},
        {"sec": "usalo", "ancla": "", "tipo": "pasos", "items": ["Toca la barra de direcciones", "Lee el dominio letra por letra", "Si no coincide, cierra"]},
        {"sec": "usalo", "ancla": "cierra la página", "tipo": "ejemplo", "personaje": "Camila", "reaccion": "ok", "icono": "escudo",
         "texto": "Mejor reviso el dominio antes de pagar.", "titulo": "Un minuto que te cuida"},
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

TEMAS = {"multimetro": ("Cómo funciona un multímetro", "electronica", MULTI, MULTI_EXT),
         "tarjeta": ("La cuota de manejo de la tarjeta de crédito", "dinero", TARJ, TARJ_EXT),
         "candado": ("Qué significa el candado en una página web", "seguridad", CAND, CAND_EXT)}
