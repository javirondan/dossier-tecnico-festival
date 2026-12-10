# Dossier técnico de festival

Lee los riders de las bandas (PDF, Word, Excel, imágenes de stage plot) y genera el dossier técnico
del festival con el formato de las hojas de producción: horarios, técnica por artista, tarimas,
consolas y técnicos, SFX, corrientes, vehículos, cargas, gastos y sugerencias de mejora.

## Instalación (Mac)

```bash
git clone https://github.com/javirondan/dossier-tecnico-festival.git
cd dossier-tecnico-festival
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
```

Para leer riders hace falta acceso a la API de Claude, en tu propio Mac (no lo compartas con nadie):

```bash
ant auth login        # o bien: export ANTHROPIC_API_KEY=...
```

## Interfaz web (lo más cómodo)

```bash
source .venv/bin/activate
dossier web "/Users/<tu usuario>/Documents/Eventos"
```

Se abre el navegador con tus eventos (cada uno es una carpeta con su `evento.yaml`). Desde ahí:

- **Nuevo evento** y **Datos y estética**: colores sacados del cartel, logo, tarimas disponibles, tarifa de cargas.
- Tablas editables de **shows y horarios**, **vehículos y matrículas** (con zona de aparcamiento), **zonas**,
  **cargas**, **gastos**, **corrientes del proveedor** y **dotación**.
- **Importar** calendario de conciertos, dotación del proveedor (PDF) y vehículos de empresas locales
  (descarga la plantilla, se la mandas y subes la que te devuelvan).
- **Bandas**: botón para leer sus riders con Claude, ver técnicos y consolas, y editar tarimas por sets,
  SFX y vehículos del rider.
- **Generar** dossier, Excel y calendario y descargarlos. Las sugerencias salen en el resumen.

La web solo funciona en tu Mac (127.0.0.1); no se publica en internet.

## Uso por línea de comandos

1. Crea la carpeta de la edición con un `evento.yaml` (copia `ejemplos/san-antonio-2026/evento.yaml`).
   Ahí van los shows con sus horarios y la carpeta de riders de cada banda, la dotación, las tomas
   eléctricas del proveedor, los vehículos, las cargas y los gastos.
2. Dotación del proveedor técnico desde su rider (saca también sus tomas eléctricas):
   `dossier importar-dotacion "CARNAVAL DE CADIZ 2026.PDF" --proveedor TJL`
3. Estética de la edición a partir del cartel o un post de redes:
   `dossier tema "ARTE/cartel.png" --logo "ARTE/logo.png"` y pega el resultado en `evento.yaml`.
4. Leer los riders de todas las bandas (crea `fichas/*.json`, uno por banda):
   `dossier extraer-evento evento.yaml`
5. Generar el dossier: `dossier generar evento.yaml` → `salida/Dossier ... .xlsx` y `.html`
   (el HTML se abre en el navegador y se guarda como PDF con Imprimir).

Calendario: `dossier importar-calendario "CALENDARIO BAHÍA SOUND 2025.xlsx" --riders "CONCIERTOS/ESCENARIO PPAL"`
Google Calendar: `dossier sincronizar-calendario evento.yaml "<dirección secreta iCal>"` (añade los shows sin pisar lo escrito y crea fichas vacías para los artistas nuevos)
convierte el calendario de conciertos en la lista de shows (con su carpeta de riders). `dossier generar`
crea además un `.ics` con llegadas, pruebas, shows y cargas para importar en Google Calendar; cada evento
tiene un identificador fijo, así que al volver a importarlo se actualiza en lugar de duplicarse.

Vehículos de empresas locales: `dossier plantilla-vehiculos vehiculos.xlsx --empresa "X" --evento evento.yaml`,
se envía a la empresa y, cuando vuelve rellena, `dossier importar-vehiculos vehiculos.xlsx`.

## Qué sale

| Hoja / sección | Contenido |
|---|---|
| SUGERENCIAS | Conflictos, riesgos, pendientes, ahorros y mejoras detectados |
| HORARIOS | Pruebas y shows por día, con avisos de solapes y cambios cortos |
| TECNICA | Una fila por artista, como la hoja TECNICA de San Antonio |
| CONSOLAS Y TECNICOS | Por día: quién trae consola FOH/MON/luces, mangueras y técnicos propios |
| TARIMAS | Sets por banda con uso, medidas, altura y nº de tarimas; máximo en cambios, patas por altura y estiba |
| NECESIDADES | Lo que pide cada banda al festival frente a la dotación (posibles extras) |
| SFX | Efectos y pirotecnia por banda, con documentación a pedir |
| CORRIENTES | Tomas del proveedor técnico y de cada banda por día y posición (kVA orientativos) |
| VEHICULOS | Vehículos por día con matrícula, zona de aparcamiento y acreditación |
| Calendario .ics | Llegadas, pruebas, shows y turnos de carga por evento |
| CARGAS / GASTOS | Previsión y real de cargadores, gastos por día y categoría |
| Una hoja por banda | Checklist técnico tipo BS CHECKLIST con input list |

Los kVA y cualquier cálculo de cargas son estimaciones orientativas: la validación es del instalador
eléctrico, del ingeniero o del fabricante.

## Desarrollo

`pip install -e .[dev] && pytest`

## Planos CAD (DXF)

Todo lo estructural es **orientativo**: el plano y el despiece definitivos los valida Layher / el montador / un ingeniero.

| Comando | Qué hace |
|---|---|
| `python -m dossier plano-layher --config escenario.yaml -o plano.dxf` | Escenario Layher en 2D (planta, alzado, cubierta Keder o Cassette esquemática, rampa, alas, trasera) con material orientativo. Con `evento.yaml --artista G5` coloca los sets de tarimas de la banda. `--bloques tu.dxf --mapa LAYHER_MONTANTE=TuBloque` usa tus bloques. |
| `python -m dossier cad-analizar escenario_layplan.dxf --csv despiece.csv` | Lee un escenario 3D de LayPLAN: rejilla, alturas y despiece por referencia Layher. |
| `python -m dossier cad-estirar origen.dxf destino.dxf --vanos-x 2 --vanos-y 1` | Añade vanos a un escenario LayPLAN repitiendo los vanos centrales, con tus mismos bloques 3D. |
| `python -m dossier cad-pdf escenario.dxf escenario.pdf --titulo "BAHIA SOUND 2027"` | PDF con vista 3D alámbrica, planta, alzados y despiece de un escenario LayPLAN. |
| `python -m dossier cad-biblioteca origen.dxf biblioteca.dxf --extra rampa escalera` | Copia tus bloques Layher a un DXF limpio. |
| `python -m dossier disposicion implantacion.dxf evento.yaml salida.dxf --zona "BACKSTAGE=358,640"` | Añade al plano de implantación capas del año con aparcamientos (y vehículos por zona), acometidas y leyenda. No toca lo que ya hay. |

Ejemplo: `ejemplos/bahia-sound-2027/escenario-layher.yaml` (16,56 x 12,42, alas 4,14 x 4,14, trasera 12,42 x 2,07, cubierta Cassette y rampa, según el dossier técnico 2026).
