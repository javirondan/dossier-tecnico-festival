import datetime as dt

from dossier.calendario_import import fusionar_shows, importar_ics

ICS = """BEGIN:VCALENDAR
VERSION:2.0
X-WR-CALNAME:BAHIA SOUND
BEGIN:VEVENT
DTSTART;VALUE=DATE:20270717
DTEND;VALUE=DATE:20270718
SUMMARY:BS DELINQUENTES
STATUS:CONFIRMED
END:VEVENT
BEGIN:VEVENT
DTSTART:20270814T190000Z
DTEND:20270814T210000Z
SUMMARY:BS VETUSTA MORLA
DESCRIPTION:LLEGADA 09:00\\nPRUEBA 17:00-18:00
END:VEVENT
BEGIN:VEVENT
DTSTART;VALUE=DATE:20270821
SUMMARY:BS ARTISTA A + ARTISTA B
DESCRIPTION:Escenario: BEACH
END:VEVENT
BEGIN:VEVENT
DTSTART;VALUE=DATE:20260821
SUMMARY:BS ORISHAS
END:VEVENT
END:VCALENDAR
"""


def test_importar_ics_google(tmp_path):
    p = tmp_path / "bs.ics"
    p.write_text(ICS, encoding="utf-8")
    shows = importar_ics(str(p), 2027)
    assert [s.artista for s in shows] == ["DELINQUENTES", "VETUSTA MORLA", "ARTISTA A", "ARTISTA B"]
    vm = shows[1]
    assert vm.show_inicio == dt.time(21, 0) and vm.show_fin == dt.time(23, 0)  # UTC -> Madrid (verano)
    assert vm.llegada == dt.time(9, 0) and vm.prueba_inicio == dt.time(17, 0)
    assert shows[2].escenario == "BEACH"


def test_fusionar_no_pisa_lo_escrito(tmp_path):
    p = tmp_path / "bs.ics"
    p.write_text(ICS, encoding="utf-8")
    actuales = [{"artista": "VETUSTA MORLA", "dia": "2027-08-14", "notas": "a mano", "llegada": "08:00:00"},
                {"artista": "VIEJO", "dia": "2027-07-01"}]
    shows, avisos = fusionar_shows(actuales, importar_ics(str(p), 2027))
    vm = next(s for s in shows if s["artista"] == "VETUSTA MORLA")
    assert vm["notas"] == "a mano" and vm["llegada"] == "08:00:00" and vm["show_inicio"] == "21:00:00"
    assert len(shows) == 5 and any("VIEJO" in a for a in avisos)
