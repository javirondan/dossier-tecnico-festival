import datetime as dt
from pathlib import Path

from dossier import calculos
from dossier.cli import cargar_fichas
from dossier.dotacion import corrientes_desde_dotacion, parsear_dotacion
from dossier.evento import cargar_evento
from dossier.modelos import Tarima

EJEMPLO = Path(__file__).parent.parent / "ejemplos" / "san-antonio-2026" / "evento.yaml"


def test_modulos_tarima():
    assert calculos.modulos_tarima(Tarima(uso="bat", ancho_m=2, fondo_m=2, alto_cm=40)) == 2
    assert calculos.modulos_tarima(Tarima(uso="g", ancho_m=3, fondo_m=2, alto_cm=40)) == 3
    assert calculos.modulos_tarima(Tarima(uso="x", ancho_m=2.44, fondo_m=2.44)) == 6  # riser 8'x8'
    assert calculos.texto_tarima(Tarima(uso="b", ancho_m=3, fondo_m=2, alto_cm=40)) == "3x2x40"


def test_cargas_como_la_hoja_de_javi():
    ev = cargar_evento(EJEMPLO)
    r = {x.carga.concepto: x for x in calculos.resumir_cargas(ev)}
    assert r["G5"].coste == 162          # 3 personas x 4 h x 13,5 €
    assert r["PASTORA SOLER"].coste == 864


def test_tarimas_y_alturas():
    ev = cargar_evento(EJEMPLO)
    planes = {p.dia: p for p in calculos.plan_tarimas(ev, cargar_fichas(EJEMPLO))}
    g5 = planes[dt.date(2026, 2, 20)]
    assert g5.por_banda["G5"] == 6
    assert g5.por_altura == {"20 cm": 2, "40 cm": 4}


def test_madrugada_cuenta_en_la_noche():
    assert calculos.minutos(dt.time(0, 20)) > calculos.minutos(dt.time(22, 0))


def test_dotacion_y_tomas():
    items = parsear_dotacion("ILUMINACION\n• 8ud Martin Era800\nNECESIDADES TECNICAS\n• 4ud TOMAS TRIFASICA DE 63A")
    assert items[0].cantidad == 8 and items[0].categoria == "ILUMINACION"
    tomas = corrientes_desde_dotacion(items, "TJL")
    assert tomas[0].cantidad == 4 and "63A" in tomas[0].tipo


def test_kva():
    assert calculos.kva_toma("63A TRIFÁSICA") == 43.6
    assert calculos.kva_toma("POWERLOCK 400A") == 277.1


def test_generar(tmp_path):
    from dossier.salidas.excel import generar_excel
    from dossier.salidas.html import generar_html

    ev, fichas = cargar_evento(EJEMPLO), cargar_fichas(EJEMPLO)
    assert generar_excel(ev, fichas, tmp_path / "d.xlsx").exists()
    html = generar_html(ev, fichas, tmp_path / "d.html", base=EJEMPLO.parent).read_text()
    assert "Tarimas: sets" in html and "Vehículos" in html and "SFX" in html


def test_calendario(tmp_path):
    from dossier.salidas.calendario import generar_ics

    ev, fichas = cargar_evento(EJEMPLO), cargar_fichas(EJEMPLO)
    ics = generar_ics(ev, fichas, tmp_path / "c.ics").read_text()
    assert "SUMMARY:SHOW G5" in ics
    assert "DTEND;TZID=Europe/Madrid:20260222T000000" in ics  # Lori Meyers acaba a las 00:00 del día siguiente


def test_separar_artistas():
    from dossier.calendario_import import separar_artistas

    assert separar_artistas("BAHÍA SOUND DAY / VIVA SUECIA + SILOÉ + BESMAYA") == ["VIVA SUECIA", "SILOÉ", "BESMAYA"]
    assert separar_artistas("POOL PARTY") == []
    assert separar_artistas("FIESTA PURETA: MALAMANERA + TATO + RESIDENTE") == ["MALAMANERA", "TATO"]


def test_sleeper_bus_corriente():
    from dossier.modelos import FichaBanda, VehiculoRider

    ev = cargar_evento(EJEMPLO)
    fichas = cargar_fichas(EJEMPLO)
    fichas["VERA FAUNA"] = FichaBanda(artista="VERA FAUNA", vehiculos=[
        VehiculoRider(tipo="NIGHTLINER", necesita_corriente=True, corriente_tipo="32A trifásica CEE")])
    lineas = calculos.cuadro_corrientes(ev, fichas, dt.date(2026, 2, 21))
    assert any(l.quien == "VERA FAUNA" and l.ubicacion == "PARKING" and l.kva == 22.2 for l in lineas)
    assert calculos.sleeper_buses(ev, fichas)[0]["corriente"] == "32A trifásica CEE"


def test_cambio_por_escenario_bahia_sound():
    """Los cambios se miden dentro de cada escenario: el DJ del Beach no cuenta para el principal."""
    from pathlib import Path
    from dossier.cli import cargar_fichas
    from dossier.evento import cargar_evento
    from dossier.calculos import sugerencias
    r = Path(__file__).parent.parent / "ejemplos/bahia-sound-2026/evento.yaml"
    sug = sugerencias(cargar_evento(r), cargar_fichas(r))
    assert not any(s.tipo == "CONFLICTO" and "min de cambio" in s.texto for s in sug)
    assert any("PIROTECNIA" in s.texto.upper() or "pirotecnia" in s.texto for s in sug)
