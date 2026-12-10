from pathlib import Path

import ezdxf

from dossier.cad.layher import Ala, EscenarioLayher, generar_dxf
from dossier.cad.layplan import analizar, estirar


def _escenario_lcd(ruta: Path, nx=4, ny=3, vano=2070):
    doc = ezdxf.new("R2018")
    doc.units = 4
    for n in ("4001060_LCD_21", "2602000_LCD_21", "2603200g_LCD_21", "2601207_LCD_21"):
        b = doc.blocks.new(n)
        b.add_line((0, 0), (10, 0))
    msp = doc.modelspace()
    for i in range(nx + 1):
        for j in range(ny + 1):
            p = (i * vano, j * vano, 0)
            msp.add_blockref("4001060_LCD_21", p)
            msp.add_blockref("2602000_LCD_21", p)
            msp.add_blockref("2603200g_LCD_21", (p[0], p[1], 171))
            if i < nx:
                msp.add_blockref("2601207_LCD_21", (p[0], p[1], 1562))
    doc.saveas(ruta)


def test_analizar_y_estirar(tmp_path):
    src = tmp_path / "e.dxf"
    _escenario_lcd(src)
    a = analizar(src)
    assert len(a.rejilla.xs) == 5 and a.piezas["4001060"] == 20
    r, _ = estirar(src, tmp_path / "s.dxf", vanos_x=2, vanos_y=1)
    assert len(r.rejilla.xs) == 7 and len(r.rejilla.ys) == 5
    assert r.piezas["4001060"] == 7 * 5
    assert abs((r.rejilla.xs[-1] - r.rejilla.xs[0]) * r.rejilla.unidad_m - 6 * 2.07) < 0.01


def test_plano_layher_cassette_rampa(tmp_path):
    e = EscenarioLayher(ancho_m=16.56, fondo_m=12.42, altura_m=1.6, tipo_cubierta="CASSETTE", rampa=True,
                        alas=[Ala(lado="IZQUIERDA"), Ala(lado="DERECHA"), Ala(lado="TRASERA", vanos_ancho=6, vanos_fondo=1)])
    destino, mat, _ = generar_dxf(e, tmp_path / "bs.dxf")
    assert destino.exists() and mat.piezas
    textos = " ".join(t.dxf.text for t in ezdxf.readfile(destino).modelspace().query("TEXT"))
    assert "CASSETTE" in textos and "RAMPA" in textos
