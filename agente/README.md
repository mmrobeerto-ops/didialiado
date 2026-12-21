# Agente de WhatsApp · Aliado Zona Este

**Gaxi** es la asistente de IA que contesta el WhatsApp **663 148 5878** (los avisos para pasar con asesor le llegan a Jesús al 664 451 2083):

- Resuelve dudas de registro, requisitos, la promoción de 28 días y las dinámicas.
- Registra a los interesados y avisa a Jesús para que él les mande su registro oficial de DiDi. **Gaxi nunca manda la liga de registro** (DiDi pidió quitarla porque la pueden clonar); la manda solo Jesús desde su WhatsApp.
- Le dice a cada conductor **cuántos viajes lleva** y cuánto le falta para su premio, usando el reporte de Celia.
- Pasa la conversación a Jesús cuando hace falta y **se pausa sola** cuando Jesús contesta desde su celular.

Nunca pide CURP ni documentos por chat: la CURP la escribe cada conductor en el formulario oficial de DiDi.

## Cómo funciona

```
Conductor ──WhatsApp──> Meta (Cloud API) ──webhook──> este servidor ──> Claude (con herramientas)
                                                         │
                                 SQLite: interesados, viajes, pausas, seguimiento
                                                         ▲
                       Reporte de Celia (Excel) ──> POST /admin/reporte
```

## Archivos

| Archivo | Qué hace |
|---|---|
| `prompts/sistema.md` | Guion y reglas de Gaxi. **Aquí se cambian promociones, metas y premios.** |
| `app/main.py` | Servidor: webhook de WhatsApp y rutas de administración |
| `app/agente.py` | Llama a Claude y ejecuta las herramientas |
| `app/herramientas.py` | registrar_interesado, liga_enviada, registro_llenado, consultar_mis_viajes, agendar_induccion, pasar_con_asesor |
| `app/reporte.py` | Importa el Excel de DiDi (sin CURP) y cruza quién ya aparece registrado |
| `app/whatsapp.py` | Envío de mensajes y plantillas; Meta o 360dialog |
| `tests/` | Pruebas sin gastar API |

## 1. Probar en tu computadora (sin WhatsApp ni API)

```bash
pip install -r requirements.txt pytest
MOCK_LLM=1 DB_PATH=/tmp/prueba.db pytest -q
```

## 2. Conectar el número 663 148 5878 (Coexistence)

El **663 148 5878** sigue en **WhatsApp Business** en el celular y Gaxi se conecta al mismo número. Si alguien contesta
desde el celular, Gaxi se pausa 12 horas en ese chat.

1. En el celular, WhatsApp Business debe estar en la versión 2.24.17 o más nueva.
2. Crea una cuenta en **Meta Business** (business.facebook.com) a nombre del negocio.
3. Regístrate en **360dialog** (hub.360dialog.com), elige *"Conectar mi WhatsApp Business existente"* (Coexistence),
   escanea el QR con el celular del 663 148 5878 y confirma. Al final genera una **API key**.
   - Alternativa: Cloud API directo de Meta (necesitas token permanente, Phone number ID y App secret, y el registro
     integrado de Meta para Coexistence).
4. Saca una clave de API de Claude en **console.anthropic.com → API keys** y agrega saldo.
5. En el servidor:
   ```bash
   cd /opt/sitios/didialiado && git pull && bash agente/instalar-servidor.sh && bash agente/configurar-whatsapp.sh
   ```
   El script pide las claves sin mostrarlas, reinicia el agente y, con 360dialog, registra el webhook solo.
   Con Meta, copia la *URL del webhook* y el *Verify token* que imprime en la configuración de la app y suscríbete a
   **messages** y **smb_message_echoes**.
6. Al conectarse, WhatsApp Web y las computadoras ligadas a ese número se desconectan; solo queda el celular principal.

El aviso a Jesús (`ASESOR_TEL`) como texto normal solo llega si Jesús le escribió al 663 148 5878 en las últimas 24 horas
(regla de Meta). Para que llegue siempre, créala desde el panel (📨 Plantillas de WhatsApp para Gaxi → «Aviso a Jesús: pasar con asesor»), o a mano en
WhatsApp Manager como plantilla **Utilidad**, español (México), llamada `aviso_asesor`, y pon `WA_PLANTILLA_AVISO=aviso_asesor` en `.env`:

> 🔔 Pasar con asesor. Cliente: {{1}}. Motivo: {{2}}. Contesta desde la app del 663 148 5878.

De todos modos, la conversación queda en el celular del 663 148 5878 y en `/admin/pendientes`.

**Aviso de cliente nuevo.** Cada vez que alguien le escribe a Gaxi por primera vez, o vuelve a escribir después de
`HORAS_NUEVA_PLATICA` horas (12 por defecto), Gaxi le manda a Jesús (`ASESOR_TEL`):

> 🟢 Gaxi está atendiendo a un cliente · Cel · nombre de WhatsApp · si es cliente nuevo, interesado o conductor ·
> el anuncio de Facebook/Instagram por el que llegó (o «Escribió directo») · lo primero que dijo.

Si Jesús quiere tomar la plática, le contesta desde la app del 663 148 5878 y Gaxi se pausa en ese chat. Se apaga con
`AVISO_NUEVO_CLIENTE=0`. Igual que el otro aviso, como texto normal solo llega si Jesús le escribió al 663 148 5878 en
las últimas 24 horas. Para que llegue siempre, créala desde el panel («Aviso a Jesús: Gaxi atiende a un cliente»); en
cuanto Meta la aprueba, Gaxi la usa sola. También se puede crear a mano como `aviso_cliente2` y poner
`WA_PLANTILLA_CLIENTE=aviso_cliente2` en `.env`:

> 🟢 Gaxi está atendiendo a un cliente. Cel: {{1}}. Detalle: {{2}}. Si quieres tomar la plática, contesta desde la app del 663 148 5878.

## 3. Publicar el servidor

Sirve cualquier servicio con Docker. En Render:

1. Sube esta carpeta a GitHub, en un repositorio privado.
2. En Render: New → Web Service → elige el repo. Detecta el `Dockerfile` solo.
3. Agrega un **Disk** montado en `/data` para que no se pierda la base de datos.
4. Copia las variables de `.env.example` en *Environment* con los valores reales.
5. La URL que te dé Render es la que va en el webhook de Meta: `https://tu-app.onrender.com/webhook`.

## 4. Uso diario (Jesús o tú)

```bash
# Subir el reporte de Celia
curl -H "x-admin-key: TU_CLAVE" -F archivo=@"Dashboard Jesus W47 TIJ.xlsx" https://TU-SERVIDOR/admin/reporte
# Ver interesados nuevos
curl -H "x-admin-key: TU_CLAVE" https://TU-SERVIDOR/admin/interesados
# Ver quién recibió la liga y aún no aparece registrado en DiDi
curl -H "x-admin-key: TU_CLAVE" https://TU-SERVIDOR/admin/seguimiento
# Mandarles recordatorio (máximo 2 por persona, cada 2 días)
curl -X POST -H "x-admin-key: TU_CLAVE" https://TU-SERVIDOR/admin/seguimiento/enviar
# Reactivar a Gaxi en un chat que tomó Jesús
curl -X POST -H "x-admin-key: TU_CLAVE" https://TU-SERVIDOR/admin/reanudar/6640000000
```

El Excel se borra del servidor en cuanto se importa, y la CURP nunca se guarda.

## Centro de mando (pestaña Seguimiento del panel)

- **🎯 Meta del mes:** primeros viajes, choferes con viajes y viajes del mes contra la meta que pongas ("Editar metas"), con la proyección al ritmo actual. El mes es el de DiDi: las semanas cuyo jueves cae en ese mes.
- **🤖 ¿A quién llamo hoy?:** lista ordenada por el dinero en juego (bono por nuevo con primer viaje y lo que dejan los viajes de quien deja de manejar, tomados del último "Cálculo Recompensa"). "Pedirle a la IA" usa Claude para leer las notas, explicar cada caso y proponer el mensaje. Nada se envía solo.
- **🚨 Alertas de la semana:** quién dejó de manejar, quién bajó a menos de la mitad, quién volvió y quién hizo su primer viaje (desde el 3.er día con datos).
- **📊 Comparativo semana contra semana:** % de choferes con viaje, viajes, viajes por chofer, nuevos, volvieron, dejaron y pago de DiDi de cada semana. Debajo, la estrategia de la semana (se arma sola con las alertas y se puede editar) y el botón "Copiar reporte para DiDi" para pegarlo en el grupo.
- **Ficha del chofer:** toca cualquier nombre para ver sus viajes por semana, contactos, mensajes con Gaxi y **notas**. Gaxi lee las notas como contexto.
- **📈 Productividad en gráficas:** viajes por semana, % de choferes con viaje, viajes por chofer contra la meta de DiDi, movimiento de choferes (nuevos, volvieron, dejaron), cuántos viajes hace cada chofer y pago de DiDi por semana. Al pasar el dedo o el mouse se ve cada dato.
- **🏆 Premios (pestaña):** la tabla de premios por etapa (con botón para copiarla al grupo de choferes) y qué tan cerca va cada chofer de su siguiente premio, con el mensaje para recordárselo.
- **💬 Respuestas (pestaña):** lo que responden los choferes y el motivo (otro trabajo, no le conviene lo que gana, otra app, sin auto, documentos, inseguridad…). Gaxi las anota sola con la herramienta `registrar_motivo` cuando alguien le dice que ya no quiere seguir (y al contestar NO al último recordatorio). Jesús las anota con **📞 Anotar respuesta** después de una llamada. Si "ya no le interesa", deja de recibir recordatorios y sale de "¿A quién llamo hoy?". El motivo más común entra en la estrategia y en el reporte para DiDi.
- **🔎 Validar leads con el chatbot de DiDi** (Recordatorios): guía de los 4 checks (foto, INE/CURP, `check 3 <placa>`, `check 4 <CURP>`), glosario de DiDi (Potential Lead, Exdriver, DFT, BGC…) y botón **🔎 Validar** por persona. Se pega lo que contestó el chatbot y el formulario se llena solo. Solo se guarda el resultado (nunca la CURP, el INE ni las fotos; si el texto trae una CURP, se borra). "Sin potencial" lo saca de recordatorios y de "¿A quién llamo hoy?". Gaxi puede preguntar la placa (opcional) para el check 3.
- **¿Quién lo manda? Jesús o Gaxi:** en Recordatorios y Premios eliges si el mensaje lo mandas tú (se abre WhatsApp) o Gaxi (lo manda desde su número, uno por uno o a todos los que les toca hoy). Si la persona escribió en las últimas 24 h, Gaxi manda el texto tal cual; si no, WhatsApp solo permite la plantilla aprobada (`WA_PLANTILLA_SEGUIMIENTO` para registro y `WA_PLANTILLA_AVANCE` para premios). Sin plantilla, a esas personas hay que escribirles desde el WhatsApp de Jesús.
- **Demo:** `didialiadotijuana.com/admin-equipo.html?demo` muestra el panel con datos ficticios (`docs/demo/datos.json`), sin clave y sin abrir WhatsApp.

## Buscar a una persona

- **En el panel:** el buscador de arriba encuentra por nombre o parte del nombre (sin importar acentos ni mayúsculas: «chacon», «joaq chac») o por celular. Busca en conductores, interesados y en el último reporte de DiDi (registros en proceso). Al tocar un resultado se abre su ficha.
- **Por WhatsApp:** si Jesús le escribe a Gaxi desde su número (`ASESOR_TEL`) «busca Chacón», «¿hay algún Joaquín Chacón?» o «info 6641234567», Gaxi le contesta con lo que hay: estatus, qué le falta, último viaje, nota, respuesta y validación. A cualquier otro número no le da datos de nadie.

## Bonos de la alianza (pestaña Bonos del panel)

El programa de 12 semanas que DiDi le paga a Zona Este (`app/bonos.py`):

- Cada reporte que se sube guarda el resumen oficial de su semana (hoja General: DFT, % con al menos 1 viaje, viajes por conductor y total). El más nuevo de cada semana reemplaza al anterior.
- La primera vez el panel pregunta qué semana del programa es la del reporte más reciente (por ejemplo «Semana 11») y de ahí saca las demás.
- **Te falta**: DFT, choferes con viaje y viajes que faltan para el 100% de cada indicador, por día que queda, y cuántos puntos suma cada uno al total.
- **Bonos**: mes 1 por los DFT de cada semana, mes 2 por los DFT acumulados (S5 a S8) y mes 3 por el promedio de retención y productividad (S9 a S12), con lo que tienen que promediar las semanas que faltan.
- ✎ en cada semana para capturar lo que diga la hoja de DiDi (semanas viejas o si algo no cuadra): lo capturado a mano manda.

## Muro "Nuestro equipo" (fotos de los choferes)

En la página, la sección **Nuestro equipo** muestra a los choferes que ya manejan con nosotros: foto, nombre con inicial
(ej. "Jorge C."), su comentario y los viajes de su última semana según el reporte de DiDi.

1. El chofer pone su celular, sube su foto y escribe un comentario. Solo se aceptan celulares que aparecen en el reporte de DiDi.
2. La foto se recorta a 600×600 y se le borran los datos ocultos (ubicación GPS, etc.).
3. Queda **pendiente** hasta que la apruebas en el panel: `https://didialiadotijuana.com/admin-equipo.html` (pide `ADMIN_KEY`).
4. En el mismo panel se sube el Excel semanal de DiDi para actualizar choferes y viajes.

Nunca se publica el teléfono ni la CURP. Si el chofer vuelve a mandar foto, regresa a revisión y la anterior se borra.

## Perfil del chofer ("Mi cuenta")

Los choferes que vienen en el reporte de DiDi entran en `https://didialiadotijuana.com/#cuenta` con su celular y un
**PIN de 6 dígitos**. Ven sus viajes de cada semana, los del mes, cuánto les falta para su siguiente meta, sus horas
conectado y **el avance del grupo** (ranking de la semana con nombre + inicial, viajes del equipo y su lugar).

- Los PIN se crean en el panel (pestaña **Cuentas de choferes**) y se mandan con el botón de WhatsApp. Solo se muestran
  una vez; si alguien lo pierde, se le crea uno nuevo (el anterior deja de funcionar).
- El PIN se guarda cifrado. Tras 5 intentos fallidos el celular se bloquea 15 minutos.
- Los datos se actualizan cada vez que se sube el reporte semanal. Una semana cuenta para el mes de su día central.
- **Top 3 de la semana** (sección Gran premio): los 3 con más viajes del último reporte, con nombre + inicial. Cada chofer
  puede quitarse desde Mi cuenta, y el admin puede ocultar a cualquiera en la pestaña Cuentas de choferes.

### Instalar en el servidor (Ubuntu + nginx, junto a la página)

```bash
cd /opt/sitios/didialiado && git pull
bash agente/instalar-servidor.sh
```

El script crea el entorno de Python, el `.env` con una clave nueva (la muestra al final), el servicio `agente-zona-este`
y agrega a nginx las rutas `/api/` y `/admin/`. Se puede volver a correr para actualizar; no borra datos.
Datos y fotos quedan en `/var/lib/zona-este/`.

## 5. Plantilla de recordatorio (Meta)

**Lo más fácil: desde el panel.** En *Recordatorios → 📨 Plantillas de WhatsApp para Gaxi* pega una vez el ID de la cuenta de
WhatsApp Business (WABA ID; con 360dialog no hace falta) y toca **Crear en Meta**. Se crean `recordatorio_registro_ze3` y
`avance_premio_ze2`; cuando Meta las aprueba, Gaxi las usa sola sin tocar `.env`. El token de Meta necesita el permiso
`whatsapp_business_management`. Si prefieres hacerlo a mano:

WhatsApp solo permite escribir primero a alguien que no te ha escrito en 24 horas usando una **plantilla aprobada**. Crea en WhatsApp Manager una plantilla de tipo *Utility*, idioma español (México), por ejemplo:

> Hola {{1}}, soy Gaxi de Aliado Zona Este. ¿Pudiste llenar tu registro oficial de DiDi? Aquí está la liga: {{2}}. Si tienes dudas, responde este mensaje y te ayudamos.

Cuando la aprueben, pon su nombre en `WA_PLANTILLA_SEGUIMIENTO`.

### Avisos de avance (Gaxi motiva a los choferes al subir el reporte)
Plantilla **Marketing**, español (México), llamada `avance_premio`:

> ¡Hola {{1}}! 🚗 Llevas {{2}}. Te faltan {{3}} para {{4}}. ¡Tú puedes! 💪 Pregúntale a Gaxi por tu avance cuando quieras. Si no quieres estos avisos, responde BAJA.

Ejemplos de variables (cambian según la etapa del chofer, contada desde su alta con nosotros):
- Etapa 1, primeros 30 días: `Luis`, `50 viajes desde tu alta`, `70 viajes en 10 días`, `tu premio de Bienvenida (lavado general, corte de pelo o recarga de celular de $150)`.
- Etapa 2: `Ana`, `500 viajes este mes`, `250 viajes`, `la Meta Oro de tu Etapa 2 · Intermedios (fundas de asientos, tapetes de uso rudo o vale de gasolina de $400)`.
- Etapa 3: `Pedro`, `200 viajes este mes`, `250 viajes`, `cumplir el mes 1 de 3 de tu premio Lealtad (lavado o servicio con descuento en un negocio aliado)`.

Las metas y premios de cada etapa están en `app/herramientas.py` (`METAS`, `PREMIOS`); sus costos para el presupuesto, en `app/presupuesto.py` (`COSTOS`).
Cuando la aprueben, pon `WA_PLANTILLA_AVANCE=avance_premio` en `.env`. Al subir el reporte se manda sola a cada chofer
con viajes, máximo una vez por semana (`AVANCE_AUTO=0` lo apaga y queda solo el botón del panel). Quien responde BAJA
deja de recibirlos; con ALTA AVISOS vuelve.

## Costos aproximados

- **Claude:** pocos centavos de dólar por conversación. Se paga en console.anthropic.com.
- **WhatsApp:** contestar a quien escribe primero cuesta poco o nada dentro de la ventana de 24 h; las plantillas de recordatorio se pagan por mensaje, según la tarifa de Meta para México.
- **Servidor:** Render desde unos 7 USD al mes, más el disco.

## Pendientes

- Probar con un **reporte de otra semana** para validar la suma mensual.
- Conectar el panel web de Chuy a estas rutas, en lugar de usar `curl`.
- Notas de voz: hoy Gaxi pide que escriban; se puede agregar transcripción.
