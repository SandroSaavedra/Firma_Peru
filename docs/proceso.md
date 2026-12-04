# Proceso de firma de un expediente

Un expediente largo (por ejemplo, unas 600 hojas) lo firman dos profesionales con **Firma Perú**. El primero firma cada hoja y la aplicación divide el expediente en partes de 75 hojas. El segundo firma esas mismas partes sin volver a dividirlas: si recibe 9 partes, entrega 9 partes. Cada hoja termina con dos firmas digitales válidas.

## Resumen

| Paso | Quién | Recibe | Entrega |
| --- | --- | --- | --- |
| 1 | Primer profesional | `expediente.pdf` (unas 600 hojas, sin firmas) | Carpeta `expediente_firmado` con `expediente_parte01de09_firmado.pdf` … `expediente_parte09de09_firmado.pdf` |
| 2 | Primer profesional | Esa carpeta | Un archivo comprimido con las partes, para el segundo profesional |
| 3 | Segundo profesional | El comprimido | Las mismas 9 partes, ahora `…_firmado_firmado.pdf` |
| 4 | Cualquiera | Las partes finales | Comprobación de las firmas |

## 1. Primer profesional: firmar y dividir

1. Abra **Firma Perú** y agregue el expediente (**Agregar PDFs**, `Ctrl+O`, o arrastrándolo a la ventana).
2. Elija el **Tipo de firma** y el **Motivo** (por ejemplo, «Soy el autor del documento»).
3. Pulse **Firmar documento** (`Ctrl+Enter`) y escriba el PIN del DNIe una sola vez.
4. La aplicación firma **cada hoja** con su propia firma digital. Si el expediente tiene más de 75 hojas, lo divide en partes de 75 hojas (la última puede tener menos).
5. Las partes quedan en la carpeta `expediente_firmado`, junto al original:

   ```text
   expediente_firmado/
     expediente_parte01de09_firmado.pdf   hojas 1 a 75
     expediente_parte02de09_firmado.pdf   hojas 76 a 150
     …
     expediente_parte09de09_firmado.pdf   hojas 601 en adelante
   ```

6. Comprima la carpeta y envíela al segundo profesional.

> **Solo este paso divide el expediente.** Dividir un PDF que ya tiene firmas invalidaría esas firmas.

## 2. Segundo profesional: firmar las partes

1. Descomprima el archivo recibido.
2. En **Firma Perú**, pulse **Agregar PDFs** (`Ctrl+O`) y seleccione **todas las partes a la vez** (o arrástrelas juntas a la ventana). Aparecen en **Documentos (9)**, con la marca «ya firmado».
3. Elija el **Motivo** (por ejemplo, «En señal de conformidad»). Si algunas hojas necesitan otro motivo, vea [Motivos distintos en algunas hojas](#motivos-distintos-en-algunas-hojas).
4. Pulse **Firmar 9 documentos** y escriba el PIN **una sola vez** para todo el lote. Las partes se firman una tras otra.
5. Cada parte firmada queda junto a la suya, con `_firmado` agregado al nombre:

   ```text
   expediente_parte01de09_firmado_firmado.pdf
   …
   expediente_parte09de09_firmado_firmado.pdf
   ```

También se puede firmar parte por parte, pero no es necesario: con todas las partes en la lista, el PIN se escribe una vez.

| Si recibe | Entrega |
| --- | --- |
| 9 partes | 9 partes (`…_firmado_firmado.pdf`) |
| 1 documento de 75 hojas o menos | 1 documento |
| 1 documento **ya firmado** de más de 75 hojas | Nada: la aplicación lo rechaza antes de pedir el PIN, porque dividirlo invalidaría las firmas. Pida al primer profesional las partes. |

Con el tipo **Visto bueno**, el sufijo es `_vb` en lugar de `_firmado`.

### Motivos distintos en algunas hojas

Cada hoja tiene su propia firma, así que cada hoja puede llevar su propio motivo.

1. Elija el motivo general y pulse **Aplicar a todas las páginas**.
2. Elija el otro motivo, escriba las hojas en **Páginas** (por ejemplo, `5-10, 15`) y pulse **Aplicar motivo**.

> **Importante:** hoy **Páginas** usa la numeración de la **parte a la vista** (1 a 75), no la del expediente completo. La hoja 300 del expediente es la hoja 75 de la parte 4.

## 3. Comprobar las firmas

Abra cualquier parte final en **Adobe Acrobat Reader** (u otro programa que valide firmas PAdES). Cada hoja muestra **dos firmas válidas**: la del primer profesional y la del segundo. La segunda firma no altera la primera.

## Lista de control

- [ ] El primer profesional firmó el expediente completo y envió **todas** las partes.
- [ ] El segundo profesional firmó **todas** las partes recibidas (mismo número de partes al final).
- [ ] Los archivos finales terminan en `_firmado_firmado.pdf` (o `_vb` según el tipo).
- [ ] Una parte abierta en Acrobat Reader muestra dos firmas válidas por hoja.

## Si algo falla

Abra **ⓘ → Abrir registro** y envíe el archivo `firmador.log` a soporte. El registro nunca contiene el PIN.
