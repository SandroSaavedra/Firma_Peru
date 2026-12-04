# Manual de usuario – Firma Perú

**Aplicación de escritorio para firmar digitalmente documentos PDF con el DNI electrónico (DNIe)**

| Dato | Valor |
| --- | --- |
| Versión de la aplicación | 1.4.0 |
| Edición del manual | 2.5 |
| Fecha | 4 de diciembre de 2026 |
| Actualiza | Edición 2.4 de este manual |

---

## Inicio rápido

1. Instale los componentes del DNIe necesarios para este equipo y después Firma Perú; conecte el lector con el DNIe ([instalación](#3-descarga-e-instalación)).
2. Abra el PDF con **Agregar PDFs** y compruebe que el panel indique **DNIe listo para firmar**.
3. Revise el tipo de sello y su posición en las páginas; use **Aplicar a todas las páginas** si deben compartirla.
4. Pulse **Firmar documento**, escriba el PIN cuando se solicite y espere a que termine el proceso.
5. Abra el archivo generado y revise que las páginas y los sellos correspondan al documento esperado.

> **Si va a agregar una segunda firma**, siga primero el [procedimiento para el segundo profesional](#11-segunda-firma-firma-del-segundo-profesional). Si el PDF original supera las 75 páginas, necesitará las partes firmadas por el primer profesional.

---

## Contenido

1. [Presentación y alcance](#1-presentación-y-alcance)
2. [Requisitos previos](#2-requisitos-previos)
3. [Descarga e instalación](#3-descarga-e-instalación)
4. [Conocer la interfaz](#4-conocer-la-interfaz)
5. [Abrir y revisar documentos PDF](#5-abrir-y-revisar-documentos-pdf)
6. [Configurar el sello de firma](#6-configurar-el-sello-de-firma)
7. [Conectar y detectar el DNIe](#7-conectar-y-detectar-el-dnie)
8. [Firmar un documento](#8-firmar-un-documento)
9. [Documentos de más de 75 páginas: firma en partes](#9-documentos-de-más-de-75-páginas-firma-en-partes)
10. [Firmar varios documentos (cola)](#10-firmar-varios-documentos-cola)
11. [Segunda firma: firma del segundo profesional](#11-segunda-firma-firma-del-segundo-profesional)
12. [Problemas frecuentes](#12-problemas-frecuentes)
13. [Registro de diagnóstico](#13-registro-de-diagnóstico)
14. [Buenas prácticas](#14-buenas-prácticas)
15. [Referencia](#15-referencia)

---

## 1. Presentación y alcance

Firma Perú es una aplicación de escritorio para Windows que:

- abre documentos PDF;
- coloca un sello visible de firma o de visto bueno;
- firma digitalmente **cada página** del documento con el certificado del DNIe;

Puede abrir y firmar PDF sin conexión a internet porque el visor va incluido.

Este manual cubre la versión **1.4.0**. Abarca desde la instalación hasta la firma del primer y del segundo profesional, y la comprobación del resultado.

> **Cambios importantes respecto al manual v1.0**
>
> - Todas las páginas se firman siempre con su propia firma digital. Las opciones «Todas las páginas» y «Solo la página de firma» aparecen con candado.
> - Por lo general, el PIN se escribe **una sola vez**, en un cuadro de la propia aplicación, y ya no en la ventana de Windows. Hay una excepción: algunas tarjetas exigen el PIN en cada página (ver el [apartado 8](#8-firmar-un-documento)).
> - Un documento sin firmas de más de 75 páginas se firma dividido en partes ([apartado 9](#9-documentos-de-más-de-75-páginas-firma-en-partes)).
> - Hay una forma recomendada de firmar como segundo profesional: **de un archivo a la vez** ([apartado 11](#11-segunda-firma-firma-del-segundo-profesional)).

---

## 2. Requisitos previos

- Windows 10 u 11 de 64 bits.
- Runtime WebView2 de Microsoft instalado.
- Un lector de tarjetas inteligentes compatible.
- Para la instalación descrita en este manual, los dos componentes suministrados para el DNIe: `RENIEC-DNIe` e `idplug-classic-4.6.1-Peru-es-64bits` (IDPlug, controlador para DNIe V3 en Windows de 64 bits). Otros modelos de DNIe pueden requerir controladores distintos.
- Un DNIe con el certificado de firma vigente y su PIN de firma digital.
- El instalador `FirmaPeru-Setup-1.4.0.exe`.
- Los documentos PDF en su versión definitiva.

> **Importante:** Firma Perú se instala sin permisos de administrador. La instalación de los componentes del DNIe puede requerirlos, según la configuración del equipo. Que el lector, los controladores y el certificado funcionen depende de cada equipo.

---

## 3. Descarga e instalación

### 3.1 Preparar los componentes del DNIe

Para **este equipo y los instaladores suministrados**, instale ambos componentes antes de Firma Perú:

1. Compruebe que el equipo usa Windows de 64 bits y que dispone de los instaladores `RENIEC-DNIe` e `idplug-classic-4.6.1-Peru-es-64bits` entregados para su DNIe.
2. Ejecute el instalador **RENIEC-DNIe** y siga sus indicaciones hasta terminar.
3. Ejecute **idplug-classic-4.6.1-Peru-es-64bits** y complete la instalación de IDPlug.
4. Si cualquiera de los instaladores solicita reiniciar Windows, hágalo antes de abrir Firma Perú.

La numeración `4.6.1` identifica el paquete suministrado para esta instalación; **no significa que sea la versión necesaria para todos los DNIe**. Para comprobar qué controlador corresponde a su versión de tarjeta, consulte la [página oficial del DNI electrónico de RENIEC](https://identidad.reniec.gob.pe/dni-electronico), que distingue los controladores para DNIe V1/V2 y V3. No instale un controlador de otra versión solo por coincidir el nombre.

### 3.2 Instalar Firma Perú

1. **Descargar el instalador.** Abra la página de publicaciones del proyecto: <https://github.com/SandroSaavedra/Firma_Peru/releases>. En la versión 1.4.0, dentro de **Assets**, descargue `FirmaPeru-Setup-1.4.0.exe`. No descargue los archivos de código fuente.
2. **Ejecutar el archivo.** Haga doble clic en el archivo descargado.
3. **Aviso de seguridad de Windows.** El instalador no está firmado digitalmente. Por eso Windows SmartScreen puede mostrar «Windows protegió su PC». Antes de continuar, confirme que descargó el archivo de la publicación oficial indicada y siga las políticas de seguridad de su organización. Si el origen es confiable y está autorizado a instalarlo, pulse **Más información** y luego **Ejecutar de todas formas**.
4. **Configurar tareas adicionales.** Si lo desea, marque **Crear un acceso directo en el escritorio**. Luego pulse **Siguiente**.
5. **Instalar.** Revise el resumen y pulse **Instalar**. No cierre la ventana mientras dure la instalación.
6. **Finalizar.** Deje marcada **Ejecutar Firma Perú** si quiere abrirla de inmediato. Luego pulse **Finalizar**.

Qué hace el instalador:

- Instala la aplicación solo para el usuario actual, en `%LOCALAPPDATA%\Programs\Firma Peru`. No muestra el aviso de Control de cuentas de usuario (UAC).
- Crea un acceso en el menú Inicio. Si marcó la opción, crea otro en el escritorio.
- Conserva la configuración y las imágenes guardadas en `%APPDATA%\FirmadorDNIe`.

**Instalación silenciosa** (para el área de soporte):

```powershell
.\FirmaPeru-Setup-1.4.0.exe /VERYSILENT /SUPPRESSMSGBOXES
```

**Desinstalar:** vaya a **Configuración > Aplicaciones > Aplicaciones instaladas > Firma Perú > Desinstalar**. La configuración en `%APPDATA%\FirmadorDNIe` se conserva.

---

## 4. Conocer la interfaz

La pantalla principal tiene estas áreas:

Las figuras de este manual son capturas de la aplicación en funcionamiento. Los PDF mostrados son ejemplos ficticios; las áreas con datos del certificado se excluyeron de las capturas.

| Área | Para qué sirve |
| --- | --- |
| Pestaña **Firmar** | Preparar el PDF y comenzar la firma. |
| Botón **Agregar PDFs** | Abrir uno o varios PDF. También se puede usar `Ctrl+O` o arrastrar los archivos a la ventana. |
| Lista **Documentos (N)** | Muestra los documentos cargados con su número de páginas, la marca «ya firmado» si ya tienen firmas y su estado. |
| Visor | Muestra las miniaturas, la página a la vista, el zoom y la vista previa del sello. |
| Panel de configuración | Tipo de firma, motivo, lugar, posición del sello y destino. |
| Estado del DNIe | Indica si la tarjeta y el certificado están listos para firmar. |
| Botón **ⓘ** | Muestra la versión instalada y la ruta del registro de diagnóstico. |

La figura 1 muestra la pantalla antes de agregar un documento.

![Pantalla inicial de Firma Perú con el botón Abrir PDF](images/manual/01-inicio.png)

*Figura 1. Pantalla inicial y acceso para abrir un PDF.*

Atajos de teclado:

| Atajo | Acción |
| --- | --- |
| `Ctrl+O` | Agregar PDFs |
| `Ctrl+Enter` | Firmar |
| `Ctrl+W` | Cerrar el documento a la vista |
| Flechas del teclado | Mover el sello |

---

## 5. Abrir y revisar documentos PDF

1. **Cargar el archivo.** Use **Agregar PDFs** o `Ctrl+O`. También puede arrastrar el PDF a la ventana.
2. **Esperar la lectura.** El documento aparece en la lista **Documentos** con una barra de carga. Un PDF grande, de varios cientos de páginas, puede tardar en abrir.
3. **Revisar el documento.** Use las miniaturas, la navegación, el zoom y el campo de número de página para decidir dónde irá el sello. Para acercar o alejar, también puede mantener `Ctrl` y girar la rueda del ratón sobre el documento.

En la figura 2 se ve un PDF ficticio abierto, con su lista de páginas y controles de navegación.

![PDF de ejemplo abierto con miniaturas y controles de navegación](images/manual/02-documento.png)

*Figura 2. Documento de ejemplo cargado en el visor.*

Comportamiento de la lista:

- Un archivo agregado dos veces se ignora.
- Un archivo que no es un PDF válido queda con estado **Error** y no se firma.
- El botón **×** junto a un documento lo quita de la lista. La papelera vacía la lista completa.

---

## 6. Configurar el sello de firma

### 6.1 Tipo de sello y motivo

| Tipo | Tamaño | Aspecto | Motivos disponibles |
| --- | --- | --- | --- |
| **Firma** | 160 × 40 pt | Logo a la izquierda y datos a la derecha | «Soy el autor del documento» (predeterminado), «En señal de conformidad» |
| **Visto bueno** | 140 × 110 pt | Imagen de visto bueno arriba y datos debajo | «Doy V° B°» |

- **Motivo:** elíjalo en la lista. Queda registrado en la firma digital. Con **Firma real en cada página**, cambiar el motivo afecta solo a la página a la vista.
  - **Motivo para varias páginas:** escriba las páginas en el campo **Páginas** (por ejemplo `10-20, 25`) y pulse **Aplicar motivo** (o `Enter`). El motivo elegido en la lista se aplica a todas esas páginas del documento a la vista; las demás conservan el suyo y la posición del sello no cambia. Si el texto no es válido o una página no existe, aparece un aviso y no se cambia nada.
  - **Partes de un expediente** (`…_parteNNdeMM…`): **Páginas** usa las hojas del expediente completo (por ejemplo, `300-310`) y el motivo se aplica en todas las partes de la lista que las contienen. Bajo el campo se indica qué hojas cubre la parte a la vista. Si una hoja pertenece a una parte que no está en la lista, no se cambia nada. El proceso completo está en `docs/proceso.md`.
- **Lugar** (opcional): queda registrado en la firma, pero no se muestra en el sello.
- **Logo:** es fijo (el emblema institucional) y no se puede cambiar.
- **Imagen de visto bueno:** solo existe para el tipo **Visto bueno**. Se elige con **Elegir imagen…** y se quita con **Quitar imagen**. El fondo blanco de la imagen se vuelve transparente.

### 6.2 Páginas firmadas

**Sello visible en** viene marcado en **Firma real en cada página**, el único modo disponible. Cada página recibe su propia firma digital y su sello, igual que un visado folio por folio en papel. Las otras dos opciones aparecen con candado.

La figura 3 muestra el modo disponible y las opciones de firma.

![Panel de opciones con Firma real en cada página y Campo de firma en](images/manual/03-opciones.png)

*Figura 3. Opciones de firma y selección de la página.*

### 6.3 Posición del sello

- **Mover el sello:** arrástrelo sobre la vista previa o use las flechas del teclado. El tamaño es fijo. Si el sello no cabe en la posición elegida, se desplaza hasta quedar dentro de la página.
- **Alcance de cada cambio:** lo que mueva se aplica solo a la página que está a la vista. En las miniaturas, un punto junto al número marca las páginas con posición propia.
- **Aplicar a todas las páginas:** usa la posición de la página a la vista en todo el documento.
- **Aplicar a todos los documentos:** copia esa posición a todos los documentos de la lista y la deja como predeterminada.
- **Páginas horizontales o rotadas:** en una página que se ve horizontal, como un A3 apaisado, el sello va en vertical en el margen derecho. La vista previa lo muestra tal como quedará.

Los botones para aplicar la posición se muestran en la figura 4.

![Controles para aplicar la posición del sello y elegir el destino](images/manual/04-posicion.png)

*Figura 4. Alcance de la posición del sello y destino de guardado.*

### 6.4 Dónde se guarda

- Sin cambiar nada, el resultado se guarda junto al original como `<nombre>_firmado.pdf`. Con visto bueno, el sufijo es `_vb`.
- Con **Elegir dónde guardar** (para un documento) o **Guardar todos en una carpeta** (para varios) puede elegir otro destino.
- Ningún archivo existente se sobrescribe. Si el nombre ya existe, se agrega `(2)`, `(3)` y así sucesivamente.

> **Comprobación:** antes de firmar, revise que el sello no tape títulos, tablas, firmas existentes ni el sello de otro firmante.

---

## 7. Conectar y detectar el DNIe

El panel del DNIe indica si hay lector, tarjeta y certificado disponibles. Solo se puede firmar cuando muestra **DNIe listo para firmar**.

1. Conecte el lector e inserte el DNIe.
2. Compruebe que el software del DNIe de RENIEC está instalado.
3. Pulse el icono de actualizar, junto al indicador del DNIe.
4. Confirme que aparece **DNIe listo para firmar** con los datos del certificado.

---

## 8. Firmar un documento

1. **Confirmar la preparación.** Revise tres cosas: el PDF correcto abierto, el sello bien ubicado y **DNIe listo para firmar**.
2. **Iniciar la firma.** Pulse **Firmar documento** o `Ctrl+Enter`.
3. **Ingresar el PIN.** Escriba el PIN de firma en el cuadro de la aplicación. Se pide **una sola vez** por documento. En un lote se pide una sola vez para todos los documentos.
4. **Esperar.** Se muestra «Firmando página X de N». Cada página es una firma completa en la tarjeta, así que un documento largo tarda varios minutos.
5. **Confirmar el resultado.** Se muestra la ruta del PDF firmado y los botones **Abrir PDF firmado** y **Mostrar en carpeta**.

Sobre el PIN:

- **El PIN nunca se guarda.** Solo está en memoria durante la firma y después se borra. No se escribe en el registro ni en la configuración.
- **PIN incorrecto o bloqueado:** la firma se detiene de inmediato, sin reintentar, para no bloquear el DNIe.
- **PIN rechazado a mitad de la firma:** a veces el DNIe rechaza el PIN después de haberlo aceptado en las páginas anteriores. En ese caso la aplicación reintenta esa página **una sola vez** y, si funciona, la firma continúa. Nunca reintenta con el PIN bloqueado ni dos veces seguidas sin una página firmada entre medio. Si el reintento también falla, la firma se detiene, el documento no se guarda y el mensaje indica en cuántas firmas el DNIe ya había aceptado el PIN. No repita la firma de inmediato: retire y vuelva a insertar el DNIe; si se repite, firme el expediente en partes.
- **Tarjetas que exigen el PIN en cada página:** algunas tarjetas no aceptan el PIN que entrega la aplicación. Ocurre con algunos DNIe de versiones anteriores y con el DNIe 3.0 cuando falta el módulo de IDEMIA. En esos casos la aplicación avisa que el DNIe pide el PIN en cada página, y Windows muestra su propio cuadro **en cada página**: escriba el PIN y pulse **Aceptar** cada vez. **Si cancela uno de esos cuadros, o si se agota el tiempo, la firma de ese documento se cancela y no se guarda nada.** Por esto se recomienda firmar de un archivo a la vez (ver el [apartado 11](#11-segunda-firma-firma-del-segundo-profesional)).

Sobre la cancelación:

- **Cancelar** detiene la firma antes de la página siguiente y **no guarda** ese documento.
- El archivo `_firmado.pdf` solo se escribe cuando todas sus páginas quedaron firmadas. Nunca queda un archivo a medio firmar.

---

## 9. Documentos de más de 75 páginas: firma en partes

La división evita generar un único archivo con cientos de firmas, que algunos lectores de PDF pueden tardar mucho en abrir o mostrar correctamente.

Por eso, si un documento **sin firmas** tiene más de 75 páginas, la aplicación hace lo siguiente:

1. Lo divide en partes de hasta **75 páginas consecutivas**.
2. Firma cada página de cada parte con el mismo PIN.
3. Guarda las partes en una carpeta con el nombre del documento:

   ```text
   expediente_firmado\
     expediente_parte01de08_firmado.pdf
     expediente_parte02de08_firmado.pdf
     ...
   ```

Detalles de la firma en partes:

- Mientras firma se ve «Parte X de Y · Firmando página A de B». Al terminar, **Abrir carpeta** muestra las partes en el Explorador.
- Si la carpeta ya existe, se crea `expediente_firmado (2)`.
- Si se cancela o algo falla, no queda ninguna carpeta ni parte a medias.
- Los marcadores y los campos de formulario del original pueden no pasar a las partes.
- Un documento de 75 páginas o menos se firma en un solo archivo.
- **Entregue al segundo profesional las partes, no el PDF original.** Un PDF que ya tiene firmas y más de 75 páginas no se puede dividir sin invalidar esas firmas (ver el [apartado 11](#11-segunda-firma-firma-del-segundo-profesional)).

---

## 10. Firmar varios documentos (cola)

1. Agregue varios PDF con **Agregar PDFs**, usando selección múltiple, o arrástrelos juntos a la ventana. Aparecen en **Documentos (N)** con su estado: **Pendiente**, **Firmando**, **Firmado**, **Error** u **Omitido**.
2. El tipo, el motivo y el lugar valen para todos. La posición del sello es propia de cada documento y de cada página; en la lista aparece «posición propia».
3. Pulse **Firmar N documentos**. El PIN se pide una vez para todo el lote y los documentos se firman uno tras otro.
4. Al final se muestra un resumen de firmados, con error y omitidos, junto con **Abrir carpeta** y **Firmar más documentos**. Este último quita de la lista los ya firmados.

La figura 5 muestra dos documentos ficticios pendientes en la cola; no se realizó ninguna firma para crear esta captura.

![Dos PDF de ejemplo pendientes en la lista Documentos](images/manual/05-cola.png)

*Figura 5. Cola con dos documentos antes de firmar.*

Qué pasa si algo se interrumpe:

- **Cancelar** detiene la firma antes de la siguiente página: el documento en curso no se guarda y los documentos que faltan no se procesan.
- **Se cancela el cuadro del PIN o se agota el tiempo:** el lote se detiene. El documento en curso **no se guarda** y los que faltan quedan **Pendiente**.
- **PIN incorrecto o bloqueado:** el lote se detiene de inmediato. Si el DNIe rechaza el PIN después de haberlo aceptado, la página se reintenta una sola vez, como en el [apartado 8](#8-firmar-un-documento); si el reintento falla, el lote se detiene.
- **Otro error:** ese documento queda con **Error** y se sigue con el siguiente.

> **Atención:** el lote funciona bien cuando la tarjeta acepta el PIN de la aplicación (una sola vez). Si la tarjeta pide el PIN en cada página, el lote encadena cientos de cuadros de PIN de Windows. Esto pasa muchas veces en la segunda firma. En ese caso, firme de un archivo a la vez, como se explica en el apartado siguiente.

---

## 11. Segunda firma: firma del segundo profesional

El segundo profesional firma los PDF que ya firmó el primero. En los documentos compatibles con esta versión, la nueva firma se agrega como una revisión posterior sin reemplazar el archivo recibido. Hay excepciones para documentos antiguos o certificados, indicadas en el [apartado 11.4](#114-casos-que-no-se-pueden-firmar).

### 11.1 Recomendación: agregar y firmar de un archivo a la vez

> **Para la segunda firma, agregue y firme los archivos de uno en uno: agregue un archivo, fírmelo, compruebe el resultado y recién entonces agregue el siguiente.**
>
> No cargue los 8 o 10 archivos juntos para firmarlos en un solo lote.

**Por qué.** En las pruebas de campo con el segundo profesional pasó lo siguiente:

| Forma de trabajo | Resultado observado |
| --- | --- |
| Los 10 archivos agregados y firmados juntos en un lote | Muchas páginas no se firmaron. El lote se detuvo y los documentos quedaron sin firmar. |
| Cada archivo agregado y firmado por separado | Todos se firmaron correctamente. |

**La causa**, según el registro de diagnóstico: la tarjeta del segundo firmante no aceptó el PIN de la aplicación. Por eso Windows pidió el PIN en **cada página**.

- Un lote de 8 partes de 75 páginas significa unas **600 ventanas de PIN** seguidas.
- Cada firma tardó entre 3 y 15 segundos, y algunas más de 50.
- Bastó un cuadro cancelado o un tiempo agotado (código `0x8010006E`) para que el lote se detuviera con «0 firmados, 8 pendientes». Además, el documento en curso no se guardó.

Firmando de a uno, cada archivo se termina y se guarda antes de empezar el siguiente. Si algo se interrumpe, solo se repite ese archivo y no se pierde el trabajo de los demás.

> **Nota técnica:** en pruebas con una tarjeta simulada que acepta el PIN de la aplicación, agregar los archivos de a uno o todos juntos produjo el mismo resultado, con firmas válidas. Agregar los archivos de a uno no rompe nada. La recomendación responde al comportamiento de las tarjetas reales que piden el PIN en cada página.

### 11.2 Paso a paso

1. **Recibir los archivos del primer profesional.** Si el documento tenía más de 75 páginas, debe recibir **las partes**: `..._parte01de08_firmado.pdf`, `..._parte02de08_firmado.pdf`, etc.
2. **Agregar un solo archivo.** Pulse **Agregar PDFs** y seleccione **un único archivo**.
3. **Verificar el archivo.** En la lista debe aparecer «ya firmado» y el número de páginas debe ser **75 o menos**.
4. **Ubicar el sello.** Muévalo a una zona libre que **no tape el sello del primer profesional**. Recuerde que en cada página hay un sello del primer firmante. Luego pulse **Aplicar a todas las páginas**.
5. **Firmar.** Pulse **Firmar documento** y escriba el PIN.
   - Si Windows pide el PIN en cada página, escríbalo y pulse **Aceptar** en cada cuadro.
   - No cancele ninguno y no deje el equipo desatendido mientras firma.
6. **Comprobar el resultado.** Espere el mensaje de documento firmado. Abra el PDF generado y revise que estén los sellos de ambos profesionales en las páginas previstas.
7. **Cerrar el documento.** Pulse **×** o `Ctrl+W`.
8. **Pasar al siguiente archivo.** Repita desde el paso 2 hasta firmar todos.

### 11.3 Nombre de los archivos de la segunda firma

| Archivo recibido | Archivo que genera la segunda firma |
| --- | --- |
| `informe_firmado.pdf` | `informe_firmado_firmado.pdf` |
| `expediente_parte01de08_firmado.pdf` | `expediente_parte01de08_firmado_firmado.pdf` (en la misma carpeta) |

El archivo recibido no se modifica: la segunda firma siempre genera un archivo nuevo.

### 11.4 Casos que no se pueden firmar

| Caso | Qué hace la aplicación | Qué hacer |
| --- | --- | --- |
| PDF ya firmado con **más de 75 páginas** | Si lo abre solo, avisa antes de pedir el PIN: «Este PDF ya tiene firmas y más de 75 hojas: no se puede dividir sin invalidarlas. Pida al primer firmante el expediente dividido en partes.». En un lote, ese documento queda con **Error** después de pedir el PIN. | Pida al primer profesional las partes de 75 páginas y fírmelas de a una. |
| Documento firmado **«en todas las páginas» con una versión anterior** de la aplicación | Agregar una firma puede afectar la firma anterior. | No le agregue firmas. El primer profesional debe volver a firmar el PDF original con la versión 1.4.0. |
| Documento **certificado** que no permite cambios | No lo firma. | Consulte con quien certificó el documento. Si la certificación permite cambios, el sello va solo en el campo de la nueva firma. |

---

## 12. Problemas frecuentes

| Situación | Acción recomendada |
| --- | --- |
| «Windows protegió su PC» al instalar | Compruebe que descargó el instalador de la publicación oficial y siga las políticas de su organización. Solo si confía en el archivo y está autorizado, pulse **Más información** y luego **Ejecutar de todas formas**. |
| «DNIe no disponible» | Revise la conexión del lector, la inserción del DNIe, los controladores y el software de RENIEC. Luego pulse actualizar. |
| Windows pide el PIN en cada página | Escriba el PIN en cada cuadro sin cancelar. Firme **de un archivo a la vez** ([apartado 11](#11-segunda-firma-firma-del-segundo-profesional)). Con el DNIe 3.0, instale el controlador de RENIEC con el módulo de IDEMIA. |
| En la segunda firma, un lote de varios archivos deja páginas o documentos sin firmar | Vuelva a firmarlos **de un archivo a la vez**. Los documentos que quedaron como **Pendiente** no se guardaron firmados. |
| Lote detenido con «Se canceló el ingreso del PIN» | Se canceló un cuadro de PIN o se agotó el tiempo (código `0x8010006E`). El documento en curso no se guardó. Fírmelo de nuevo por separado. |
| La firma se detiene por PIN incorrecto o bloqueado | Verifique el PIN. Si el DNIe está bloqueado, acuda a RENIEC. La aplicación no reintenta para no bloquear la tarjeta. |
| «El DNIe rechazó el PIN después de aceptarlo en N firmas» | El PIN era correcto, pero el DNIe lo rechazó a mitad del documento. Si el mensaje dice que el reintento también falló, no repita la firma de inmediato: retire y vuelva a insertar el DNIe. Si se repite, firme el expediente en partes y envíe el registro de diagnóstico a soporte. |
| «Este PDF ya tiene firmas y más de 75 hojas…» | Pida al primer profesional el expediente dividido en partes. |
| No aparece la ventana del PIN de Windows | Revise otras ventanas abiertas y la barra de tareas. |
| El documento tarda en abrir | Espere a que termine la carga. Los PDF de cientos de páginas tardan más. |
| El sello queda en un lugar incorrecto o tapa otro sello | Revise la página, mueva el sello y use **Aplicar a todas las páginas** antes de firmar. |
| No encuentra el archivo generado | Use **Mostrar en carpeta** o **Abrir carpeta**, o revise el destino elegido. |
| Algo falla y necesita soporte | Envíe el archivo `firmador.log` ([apartado 13](#13-registro-de-diagnóstico)). |

---

## 13. Registro de diagnóstico

La aplicación guarda un registro en:

```text
%LOCALAPPDATA%\FirmadorDNIe\registros\firmador.log
```

- Anota cada paso de la firma: el documento abierto, dónde se guarda, el certificado usado, los pedidos de PIN, el código que devuelve la tarjeta y los errores.
- **No contiene el PIN** ni el contenido de los documentos.
- **Puede contener nombres y rutas de archivos, datos del certificado y detalles de errores.** Compártalo solo con el personal de soporte autorizado.
- Para abrir la carpeta, use **Abrir registro de diagnóstico** (debajo del botón de firma) o **Abrir registro** en un mensaje de error. El botón **ⓘ** también muestra la ruta.
- Al reportar un problema, envíe el archivo `firmador.log` e indique la hora aproximada en que ocurrió.

---

## 14. Buenas prácticas

- Firme solo documentos en su versión definitiva y revise que sea el documento correcto.
- Compruebe que aparece **DNIe listo para firmar** antes de empezar.
- **Segundo profesional:** agregue y firme **de un archivo a la vez**, y revise cada PDF generado antes de seguir con el próximo.
- No tape títulos, tablas, firmas ni el sello del otro profesional.
- No cancele los cuadros de PIN durante una firma y no deje el equipo desatendido mientras firma.
- Entregue al segundo profesional las **partes** de los documentos largos, nunca el original de más de 75 páginas ya firmado.
- Conserve los PDF firmados y compruebe que puede abrirlos y leerlos.
- No comparta el PIN. Escríbalo solo en el cuadro de la aplicación o en el cuadro de Seguridad de Windows.

---

## 15. Referencia

- **Descarga:** <https://github.com/SandroSaavedra/Firma_Peru/releases> (`FirmaPeru-Setup-1.4.0.exe`).
- **Versión instalada:** se consulta con el botón **ⓘ** de la aplicación.
- **Configuración del usuario:** `%APPDATA%\FirmadorDNIe`.
- **Registro de diagnóstico:** `%LOCALAPPDATA%\FirmadorDNIe\registros\firmador.log`.
- **Alcance del documento:** describe el uso de la aplicación. No es una auditoría de seguridad, de compatibilidad ni una certificación.
