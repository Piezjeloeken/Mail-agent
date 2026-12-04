import datetime as dt
from email.message import EmailMessage

from mail_agent import agenda, datums, ics

VANDAAG = dt.date(2026, 12, 4)


def _zoek(tekst, onderwerp="Info"):
    return datums.zoek_afspraken(onderwerp, tekst, VANDAAG, VANDAAG)


def test_toets_met_dag_maand_en_uur():
    [a] = _zoek("Beste leerlingen,\nDe toets wiskunde is op vrijdag 11 december om 10u30.\nGroetjes")
    assert a.datum == dt.date(2026, 12, 11)
    assert a.begin == dt.time(10, 30) and a.einde is None
    assert a.titel == "Toets wiskunde"
    assert not a.deadline


def test_deadline_met_cijfers():
    [a] = _zoek("Vergeet niet je verslag in te dienen tegen 18/12.")
    assert a.datum == dt.date(2026, 12, 18) and a.begin is None
    assert a.deadline and a.titel.startswith("Deadline:")


def test_jaarwissel_en_tijdsvak():
    [a] = _zoek("Examen Frans: 14-01 van 8u30 tot 10u.")
    assert a.datum == dt.date(2027, 1, 14)
    assert (a.begin, a.einde) == (dt.time(8, 30), dt.time(10, 0))


def test_onderwerp_telt_als_context():
    afspraken = _zoek("Wiskunde: maandag 14 december 8u30\nNederlands: dinsdag 15 december 10u",
                      onderwerp="Examenrooster")
    assert [a.datum.day for a in afspraken] == [14, 15]


def test_negeert_verleden_doorstuurkop_en_tekst_zonder_agendawoord():
    tekst = ("Van: Leraar <x@school.be>\nVerzonden: donderdag 3 december 2026 10:12\n"
             "Onderwerp: toets\n\nWe gaan op 20 december naar de cinema.\n"
             "De toets van 1 december is verbeterd.")
    assert _zoek(tekst) == []


def test_tijd_wordt_niet_als_datum_gelezen():
    [a] = _zoek("Toets op 16/12 om 10.30")
    assert a.datum == dt.date(2026, 12, 16) and a.begin == dt.time(10, 30)


UITNODIGING = """BEGIN:VCALENDAR
METHOD:REQUEST
VERSION:2.0
BEGIN:VTIMEZONE
TZID:Romance Standard Time
BEGIN:STANDARD
DTSTART:16010101T030000
TZOFFSETFROM:+0200
TZOFFSETTO:+0100
END:STANDARD
END:VTIMEZONE
BEGIN:VEVENT
ORGANIZER;CN=Leraar:mailto:leraar@school.be
ATTENDEE;ROLE=REQ-PARTICIPANT;RSVP=TRUE;CN=Lars:mailto:lars@school
 .be
SUMMARY:Inhaalles chemie
DTSTART;TZID=Romance Standard Time:20261210T140000
DTEND;TZID=Romance Standard Time:20261210T150000
UID:abc-123
LOCATION:Lokaal 2.04
END:VEVENT
END:VCALENDAR
"""


def test_uitnodiging_overnemen_zonder_deelnemers():
    [u] = ics.lees_uitnodigingen(UITNODIGING)
    assert u.uid == "abc-123" and u.titel == "Inhaalles chemie" and u.plaats == "Lokaal 2.04"
    assert u.begin == "do 10 dec 2026 14:00" and not u.geannuleerd
    assert "ATTENDEE" not in u.ics and "ORGANIZER" not in u.ics and "METHOD" not in u.ics
    assert "TZID:Romance Standard Time" in u.ics and "BEGIN:VEVENT" in u.ics
    [g] = ics.lees_uitnodigingen(UITNODIGING.replace("METHOD:REQUEST", "METHOD:CANCEL"))
    assert g.geannuleerd


def test_maak_event_heeft_tijdzone_en_vouwt_lange_regels():
    a = datums.Afspraak("Toets", dt.date(2026, 12, 11), dt.time(10, 30))
    tekst = ics.maak_event("x@y", a, "lang " * 40)
    assert "DTSTART;TZID=Europe/Brussels:20261211T103000" in tekst
    assert "DTEND;TZID=Europe/Brussels:20261211T113000" in tekst
    assert all(len(r.encode()) <= 75 for r in tekst.split("\r\n"))
    heel = ics.maak_event("x@y", datums.Afspraak("Deadline", dt.date(2026, 12, 18)), "")
    assert "DTSTART;VALUE=DATE:20261218" in heel and "DTEND;VALUE=DATE:20261219" in heel


def test_schoolmail_herkennen():
    assert agenda.is_schoolmail("Van: x@student.mijnschool.be", ["mijnschool.be"])
    assert not agenda.is_schoolmail("Van: x@mijnschool.be.nep.com", ["mijnschool.be"])


class NepAgenda:
    def __init__(self):
        self.gezet, self.weg = [], []

    def zet(self, url, bestand, tekst, overschrijven=False):
        self.gezet.append((bestand, overschrijven))
        return True

    def verwijder(self, url, bestand):
        self.weg.append(bestand)


def _mail_met_uitnodiging(methode="REQUEST"):
    m = EmailMessage()
    m.set_content("Zie uitnodiging")
    m.add_attachment(UITNODIGING.replace("METHOD:REQUEST", f"METHOD:{methode}").encode(),
                     maintype="text", subtype="calendar", filename="invite.ics")
    return list(agenda._kalenderdelen(m))


def test_proef_en_echt_en_annuleren():
    staat = {"proef": {}, "echt": {}}
    items = agenda.afspraken_uit_mail("k1", "FW: inhaalles", "", VANDAAG, _mail_met_uitnodiging(), "x",
                                      vandaag=VANDAAG)
    nep = NepAgenda()
    nieuw, _, _ = agenda.verwerk(items, staat, True, nep, "u/")
    assert len(nieuw) == 1 and nep.gezet == []  # proef: niets in de agenda
    assert agenda.verwerk(items, staat, True, nep, "u/") == ([], [], [])  # niet dubbel melden
    nieuw, _, _ = agenda.verwerk(items, staat, False, nep, "u/")
    assert len(nieuw) == 1 and nep.gezet == [(items[0]["bestand"], False)]
    weg = agenda.afspraken_uit_mail("k2", "Geannuleerd", "", VANDAAG, _mail_met_uitnodiging("CANCEL"), "x",
                                    vandaag=VANDAAG)
    _, _, geschrapt = agenda.verwerk(weg, staat, False, nep, "u/")
    assert len(geschrapt) == 1 and nep.weg == [items[0]["bestand"]]
    assert "proef" in agenda.bericht(["a"], [], [], True, "School")


def test_tekstafspraak_wordt_item():
    [item] = agenda.afspraken_uit_mail("k", "Toets", "De toets is op 11/12 om 9u.", VANDAAG, [], "Leraar",
                                       vandaag=VANDAAG)
    assert item["tekst"] == "vr 11 dec 2026 09:00 – Toets"
    assert "SUMMARY:Toets" in item["ics"]


def test_reeks_van_dagen_wordt_een_meerdaagse_afspraak():
    [a] = _zoek("De examens lopen van 14-22 januari.")
    assert (a.datum, a.tot_datum) == (dt.date(2027, 1, 14), dt.date(2027, 1, 22))
    assert "DTEND;VALUE=DATE:20270123" in ics.maak_event("x", a, "")
