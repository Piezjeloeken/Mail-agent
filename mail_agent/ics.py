"""Agenda-uitnodigingen (.ics) lezen en agenda-items maken in iCalendar-formaat."""

import datetime as dt
import hashlib
import re
from dataclasses import dataclass, field

PRODID = "-//mail-agent//schoolagenda//NL"

# Tijdzone van België, zodat iCloud de uren juist toont (ook bij zomer- en wintertijd).
BRUSSEL = """BEGIN:VTIMEZONE
TZID:Europe/Brussels
BEGIN:DAYLIGHT
TZOFFSETFROM:+0100
TZOFFSETTO:+0200
TZNAME:CEST
DTSTART:19700329T020000
RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU
END:DAYLIGHT
BEGIN:STANDARD
TZOFFSETFROM:+0200
TZOFFSETTO:+0100
TZNAME:CET
DTSTART:19701025T030000
RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU
END:STANDARD
END:VTIMEZONE"""

# Regels uit een uitnodiging die we niet overnemen: anders denkt iCloud dat het een
# uitnodiging is waarop jij moet antwoorden, of stuurt het zelf mails rond.
WEGLATEN = ("ORGANIZER", "ATTENDEE", "METHOD", "X-MS-OLK-", "X-MICROSOFT-CDO-OWNERAPPTID")


def ontvouw(tekst):
    return re.sub(r"\r?\n[ \t]", "", tekst).replace("\r\n", "\n").replace("\r", "\n")


def vouw(regel):
    """Lange regels opsplitsen op 74 bytes, zoals de standaard vraagt."""
    data = regel.encode("utf-8")
    if len(data) <= 74:
        return regel
    delen, huidig = [], b""
    for teken in regel:
        b = teken.encode("utf-8")
        if len(huidig) + len(b) > (74 if not delen else 73):
            delen.append(huidig.decode("utf-8"))
            huidig = b""
        huidig += b
    delen.append(huidig.decode("utf-8"))
    return "\r\n ".join(delen)


def escape(tekst):
    return (tekst.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def _unescape(tekst):
    return re.sub(r"\\([\\;,nN])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), tekst)


def _blokken(regels, naam):
    """Geeft elk BEGIN:naam ... END:naam-blok terug als lijst regels."""
    blokken, huidig, diepte = [], None, 0
    for regel in regels:
        if regel.upper() == f"BEGIN:{naam}":
            if huidig is None:
                huidig, diepte = [], 0
            diepte += 1
        if huidig is not None:
            huidig.append(regel)
            if regel.upper() == f"END:{naam}":
                diepte -= 1
                if diepte == 0:
                    blokken.append(huidig)
                    huidig = None
    return blokken


def _eigenschap(blok, naam):
    """Geeft (parameters, waarde) van de eerste eigenschap `naam` op het hoogste niveau."""
    diepte = 0
    for regel in blok[1:-1]:
        if regel.upper().startswith("BEGIN:"):
            diepte += 1
        elif regel.upper().startswith("END:"):
            diepte -= 1
        elif diepte == 0:
            kop, _, waarde = regel.partition(":")
            delen = kop.split(";")
            if delen[0].upper() == naam:
                return ";".join(delen[1:]), waarde
    return "", ""


@dataclass
class Uitnodiging:
    uid: str
    titel: str
    begin: str          # leesbaar
    datum: dt.date | None
    plaats: str
    geannuleerd: bool
    ics: str = field(repr=False, default="")
    versie: str = ""    # verandert als de afspraak gewijzigd wordt


def _leesbaar(params, waarde):
    m = re.match(r"(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2}))?", waarde)
    if not m:
        return waarde, None
    datum = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    from .datums import DAG_KORT, MAAND_KORT
    tekst = f"{DAG_KORT[datum.weekday()]} {datum.day} {MAAND_KORT[datum.month - 1]} {datum.year}"
    if m.group(4):
        tekst += f" {m.group(4)}:{m.group(5)}"
        if waarde.endswith("Z"):
            tekst += " (UTC)"
    return tekst, datum


def lees_uitnodigingen(ics_tekst):
    """Leest een .ics-bestand uit een mail en geeft de afspraken erin terug."""
    regels = [r for r in ontvouw(ics_tekst).split("\n") if r.strip()]
    kalender = (_blokken(regels, "VCALENDAR") or [regels])[0]
    methode = _eigenschap(kalender, "METHOD")[1].strip().upper() if kalender[0].upper() == "BEGIN:VCALENDAR" else ""
    tijdzones = _blokken(kalender, "VTIMEZONE")
    resultaat = []
    for event in _blokken(kalender, "VEVENT"):
        uid = _eigenschap(event, "UID")[1].strip()
        if not uid:
            continue
        status = _eigenschap(event, "STATUS")[1].strip().upper()
        begin_tekst, datum = _leesbaar(*_eigenschap(event, "DTSTART"))
        schoon = [r for r in event if not r.upper().startswith(WEGLATEN)]
        nodig = [tz for tz in tijdzones if any(
            _eigenschap(tz, "TZID")[1] in r for r in event if r.upper().startswith(("DTSTART", "DTEND")))]
        delen = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN"]
        for blok in nodig + [schoon]:
            delen.extend(blok)
        delen.append("END:VCALENDAR")
        versie = hashlib.sha256("|".join(
            _eigenschap(event, k)[1] for k in ("DTSTART", "DTEND", "SUMMARY", "LOCATION", "RRULE")
        ).encode()).hexdigest()[:12]
        resultaat.append(Uitnodiging(
            uid=uid,
            titel=_unescape(_eigenschap(event, "SUMMARY")[1]).strip() or "(zonder titel)",
            begin=begin_tekst,
            datum=datum,
            plaats=_unescape(_eigenschap(event, "LOCATION")[1]).strip(),
            geannuleerd=methode == "CANCEL" or status == "CANCELLED",
            ics="\r\n".join(vouw(r) for r in delen) + "\r\n",
            versie=versie,
        ))
    return resultaat


def maak_event(uid, afspraak, omschrijving):
    """Maakt een iCalendar-tekst voor een afspraak gevonden in gewone mailtekst."""
    nu = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    delen = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN"]
    if afspraak.begin:
        delen.extend(BRUSSEL.split("\n"))
    delen += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{nu}", f"CREATED:{nu}",
              f"SUMMARY:{escape(afspraak.titel)}", f"DESCRIPTION:{escape(omschrijving)}"]
    if afspraak.begin:
        begin = dt.datetime.combine(afspraak.datum, afspraak.begin)
        einde = (dt.datetime.combine(afspraak.datum, afspraak.einde) if afspraak.einde
                 else begin + dt.timedelta(hours=1))
        delen += [f"DTSTART;TZID=Europe/Brussels:{begin:%Y%m%dT%H%M%S}",
                  f"DTEND;TZID=Europe/Brussels:{einde:%Y%m%dT%H%M%S}"]
    else:
        laatste = afspraak.tot_datum or afspraak.datum
        delen += [f"DTSTART;VALUE=DATE:{afspraak.datum:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{laatste + dt.timedelta(days=1):%Y%m%d}",
                  "TRANSP:TRANSPARENT"]
    delen += ["END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(vouw(r) for r in delen) + "\r\n"
