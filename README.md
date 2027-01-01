# AutoCatalog

Inventario y catálogos en PDF para bicicleterías. Se cargan los productos una sola vez y
la aplicación arma el catálogo, avisa qué quedó sin stock y hace backups sola.

Es una aplicación de escritorio para Windows que corre entera en la PC: sin servidor,
sin cuenta y sin contraseña. Por dentro es Django + SQLite en una ventana propia.

## Instalar

1. Bajar `AutoCatalog-Setup-<versión>.exe` de la
   [última versión](https://github.com/Portafolio-Cristhian-Rossi/auto-catalog/releases/latest).
2. Abrirlo. El instalador no está firmado, así que Windows puede avisar "Windows protegió
   su PC": **Más información → Ejecutar de todas formas**.

No pide permisos de administrador y trae todo lo que necesita. Para imprimir el PDF usa
Microsoft Edge o Google Chrome.

Arranca vacía. Si hay un `.zip` con productos (un backup o los datos iniciales de otra
PC), se carga en la pantalla de bienvenida.

**Actualizaciones:** la aplicación busca versiones nuevas al abrir y cada 6 horas, las
baja, comprueba su suma SHA-256 y las instala al cerrarse. Antes hace un backup; si no
puede hacerlo, no actualiza. Al desinstalar quedan `data\` y `backups\`.

## Qué hace

- **Inicio:** la bici con las partes y cuántos productos sin stock hay en cada una, los
  catálogos que quedaron viejos y el estado del backup.
- **Inventario:** todo en una pantalla, con la ficha del producto al lado de la lista. Se
  busca por nombre, código o marca y se filtra por estado, marca y parte de la bici; el
  precio y el stock se cambian en la misma lista, de a uno o varios a la vez. Cada cambio se
  guarda solo, y lo que se borra o se cambia en grupo se puede deshacer. El stock es
  sí o no, no una cantidad: es un requisito de esta realidad, donde se sabe si algo está
  o no está, pero no cuántos quedan.
- **Catálogos:** con todos los productos, con las novedades o con las partes de la bici y la
  marca que se elijan. Pueden salir con los precios del inventario, con un porcentaje de más o
  de menos, o sin precios; y con portada, índice con links y una apertura por sección, o sin
  ellos. Las páginas se ven mientras se elige. Cada catálogo guarda su diseño, sus opciones y
  los precios y el stock con los que salió: avisa cuando quedó desactualizado y sirve de punto
  de partida para otro. La lista se filtra por fecha, contenido, diseño y estado.
- **Diseño:** el nombre y el logo del negocio, los colores, la letra, la distribución de los
  recuadros, los sellos de nuevo y de sin stock, la portada y la imagen de cada sección. Se
  toca en la página lo que se quiere cambiar y se ve al momento cómo queda.
- **Estructura:** la bici del índice, con un recuadro por sección que se agrega, se saca y
  se acomoda arrastrando, sobre uno de los dibujos incluidos o uno propio; las secciones
  con sus tipos de pieza; y las marcas con su logo.
- **Pedidos por WhatsApp:** con el número cargado en el diseño, cada producto del PDF lleva
  un botón que abre WhatsApp con el pedido escrito: nombre, código, precio y fecha del
  catálogo. Cada botón es un mensaje aparte; el PDF no junta varios productos.
- **Backups:** uno por día, y antes de generar, importar, restaurar o actualizar. Cada uno
  es un `.zip` con la base, las fotos y los catálogos. Se conservan los de los últimos 2
  días, uno por día de la última semana y uno por semana del último mes.

Detalles del catálogo:

- **Productos con versiones:** variantes con distinto código y precio salen en una sola
  ficha, con una fila por versión. Se arman desde la ficha del producto, con “Agregar
  versiones”.
- **Fichas anchas:** ocupan la fila entera cuando el producto tiene 3 fotos o más, o 4
  versiones o más. Se puede forzar en cada producto.
- **NUEVO:** el sello dura `DIAS_PRODUCTO_NUEVO` días (30) desde la fecha de alta.
- **Discontinuados:** no se borran, se ocultan.

## Desarrollo

Con Python 3.14, doble clic en `iniciar.bat`: crea el entorno `.venv` la primera vez y
abre la ventana. Para trabajar desde el navegador:

```
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py runserver
.venv\Scripts\python manage.py test
```

La aplicación no tiene login porque solo atiende a la propia PC (`127.0.0.1`). No hay que
publicarla en una red.

```
escritorio/   ventana, copia única, actualizaciones y tareas al reiniciar
panel/        las pantallas propias y el marco que comparten con el admin de Django
inventario/   productos, sistemas, tipos de pieza, atributos, fotos y stock
catalogos/    generador del PDF y registro de los catálogos emitidos
respaldos/    backups automáticos, rotación y restauración
instalador/   armado del instalador (Inno Setup)
config/       configuración de Django
data/         base, fotos y clave secreta (no se versiona)
backups/      destino por defecto de los backups (no se versiona)
```

### Importar productos desde un CSV

```
.venv\Scripts\python manage.py importar_productos productos.csv --probar
.venv\Scripts\python manage.py importar_productos productos.csv
```

`--probar` valida sin guardar. Si una fila tiene un error no se importa nada y se listan
todos juntos. Se puede repetir: los productos se buscan por código y se actualizan.

El archivo va en UTF-8 o como lo guarda Excel, separado por `;` o `,`. Columnas:

| Columna | Contenido |
|---|---|
| `codigo`, `nombre` | obligatorias |
| `sistema`, `tipo_pieza` | obligatorias; tienen que existir (por ejemplo `Frenos` y `V-Brake`) |
| `marca` | se crea si no existe |
| `precio` | en dólares, `4,20` o `4.20` |
| `vinetas` | separadas por `\|` |
| `en_stock` | `si` o `no` (si falta, `si`) |
| `fecha_alta` | `AAAA-MM-DD` |
| `foto` | rutas relativas al CSV, separadas por `\|` |
| `grupo`, `version`, `grupo_vinetas` | para productos con versiones |
| `revisar`, `nota_revision` | para marcar lo dudoso |

Las fotos solo se agregan a los productos que no tienen ninguna; con
`--reemplazar-fotos` se cambian por las del CSV.

### Publicar una versión

1. Cambiar el número en `VERSION` y commitear.
2. Subir el tag: `git tag v1.2.3` y `git push origin v1.2.3`.

GitHub Actions corre las pruebas, arma el instalador, lo instala, comprueba que levante y
lo publica con su `SHA256SUMS.txt`. Las PC que ya tienen la aplicación se actualizan solas.

Para armarlo a mano hace falta [Inno Setup 6](https://jrsoftware.org/isinfo.php):

```
.venv\Scripts\python instalador\armar.py           el instalador, vacío
.venv\Scripts\python instalador\armar.py --datos   un .zip con los datos de esta PC
```

## Licencia

[AGPL-3.0](LICENSE). Los componentes de otros autores están en [CREDITOS.md](CREDITOS.md).
