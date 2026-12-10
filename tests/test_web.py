import json
import re
import shutil
from pathlib import Path

from dossier.web.app import crear_app

EJEMPLOS = Path(__file__).parent.parent / "ejemplos"


def test_web_basico(tmp_path):
    shutil.copytree(EJEMPLOS, tmp_path / "ej")
    c = crear_app(tmp_path / "ej").test_client()
    r = c.get("/")
    assert r.status_code == 200
    eids = [e.decode() for e in re.findall(rb'/e/([A-Za-z0-9_\-]+)"', r.data)]
    sa = next(e for e in eids if c.get(f"/e/{e}").data.count(b"G5"))
    for s in ["shows", "vehiculos", "zonas_aparcamiento", "cargas", "gastos", "corrientes_festival", "dotacion"]:
        assert c.get(f"/e/{sa}/s/{s}").status_code == 200
    assert b"Tarimas (sets)" in c.get(f"/e/{sa}/banda/G5").data
    filas = [{"dia": "2026-02-20", "concepto": "G5", "personas": "3", "tramos": "16:30-18:30 / 00:00-02:00"}]
    r = c.post(f"/e/{sa}/s/cargas", data={"datos": json.dumps(filas)}, follow_redirects=True)
    assert b"guardado (1 filas)" in r.data
    r = c.post(f"/e/{sa}/generar", follow_redirects=True)
    assert b"Dossier generado" in r.data
    r = c.post("/nuevo", data={"festival": "Rock Daki", "edicion": "2027"}, follow_redirects=True)
    assert b"ROCK DAKI 2027" in r.data
