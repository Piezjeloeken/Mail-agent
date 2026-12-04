"""Zoekt in gewone mailtekst naar afspraken met een datum (vaste regels, geen AI).

Voorbeelden die herkend worden:
  "De toets wiskunde is op vrijdag 11 december om 10u30."
  "Verslag indienen tegen 18/12."
  "Examen Frans: 14-01-2027 van 8u30 tot 10u."
"""

import datetime as dt
import re
from dataclasses import dataclass

from . import agenda_regels as regels

MAANDEN = {
    "januari": 1, "jan": 1, "februari": 2, "feb": 2, "febr": 2, "maart": 3, "mrt": 3, "maa": 3,
    "april": 4, "apr": 4, "mei": 5, "juni": 6, "jun": 6, "juli": 7, "jul": 7,
    "augustus": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9, "oktober": 10, "okt": 10, "oct": 10,
    "november": 11, "nov": 11, "december": 12, "dec": 12,
}
DAGEN = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag",
         "ma", "di", "wo", "do", "vr", "za", "zo"]
DAG_KORT = ["ma", "di", "wo", "do", "vr", "za", "zo"]
MAAND_KORT = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]

_MAAND_RE = "|".join(sorted(MAANDEN, key=len, reverse=True))
_DAG_RE = "|".join(sorted(DAGEN, key=len, reverse=True))

# "vrijdag 11 december 2026", "11 dec", "11de december"
DATUM_WOORD = re.compile(
    rf"(?<!\w)(?:(?:{_DAG_RE})\.?,?\s+)?(\d{{1,2}})(?:ste|de|e)?\s+({_MAAND_RE})\.?(?:\s+(\d{{4}}))?(?!\w)",
    re.I)
# "21 tot 23 december", "21-23 dec": de eerste dag van een reeks (vlak voor een DATUM_WOORD)
REEKS = re.compile(rf"(?<![\d/])(\d{{1,2}})\s*(?:tot|t/m|-|–)\s*(?=\d{{1,2}}(?:ste|de|e)?\s+(?:{_MAAND_RE})(?!\w))", re.I)
REEKS_VOOR = re.compile(r"(?<![\d/])(\d{1,2})\s*(?:tot|t/m|-|–)\s*$", re.I)
# "11/12", "11/12/2026", "11-12-26", "11.12.2026" (met punten alleen als er een jaar bij staat)
DATUM_CIJFER = re.compile(
    r"(?<![\d/.\-])(?:(?:" + _DAG_RE + r")\.?,?\s+)?"
    r"(\d{1,2})(?:([/\-])(\d{1,2})(?:\2(\d{4}|\d{2}))?|\.(\d{1,2})\.(\d{4}|\d{2}))(?![\d/\-]|\.\d)",
    re.I)
# "10u", "10u30", "10 uur", "10h30", "10:30", "10.30u"
TIJD = re.compile(
    r"(?<![\d/,.])([01]?\d|2[0-3])(?:\s*(?:u|h|uur)\s*([0-5]\d)?(?!\w)|[:.]([0-5]\d)(?:\s*(?:u|uur)(?!\w))?(?![\d/]))",
    re.I)

# Kopregels van doorgestuurde of geciteerde mails bevatten datums die we NIET willen.
KOP_BEGIN = re.compile(r"^\s*>*\s*\**(van|from|de)\s*:", re.I)
KOP_EINDE = re.compile(r"^\s*>*\s*\**(onderwerp|subject|objet)\s*:", re.I)
CITAAT_REGEL = re.compile(r"(schreef|wrote|a écrit)\s*:?\s*$", re.I)

_STOPWOORDEN = {"op", "om", "van", "tot", "de", "het", "een", "is", "gaat", "door", "voor", "tegen",
                "uiterlijk", "ten", "laatste", "en", "in", "vanaf", "gaan", "vindt", "plaats", "zal",
                "zijn", "wordt", "worden", "moet", "moeten", "ten laatste", "datum", "dag", "deze",
                "op", "tussen", "rond", "omstreeks", "u", "uur", "nu", "al", "ook"}


def _patroon(woorden):
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(w.lower()) for w in woorden) + r")(?!\w)")


_AGENDA = _patroon(regels.AGENDA_WOORDEN)
_DEADLINE = _patroon(regels.DEADLINE_WOORDEN)


@dataclass
class Afspraak:
    titel: str
    datum: dt.date
    begin: dt.time | None = None
    einde: dt.time | None = None
    deadline: bool = False
    zin: str = ""
    tot_datum: dt.date | None = None  # laatste dag bij een reeks dagen

    def leesbaar(self):
        d = f"{DAG_KORT[self.datum.weekday()]} {self.datum.day} {MAAND_KORT[self.datum.month - 1]} {self.datum.year}"
        if self.tot_datum:
            d = f"{DAG_KORT[self.datum.weekday()]} {self.datum.day} t/m " + \
                f"{DAG_KORT[self.tot_datum.weekday()]} {self.tot_datum.day} {MAAND_KORT[self.tot_datum.month - 1]} {self.tot_datum.year}"
        elif self.begin:
            d += f" {self.begin:%H:%M}"
            if self.einde:
                d += f"–{self.einde:%H:%M}"
        return d


def _jaar(dag, maand, jaar_tekst, verwijzing):
    if jaar_tekst:
        jaar = int(jaar_tekst)
        if jaar < 100:
            jaar += 2000
        return dt.date(jaar, maand, dag)
    datum = dt.date(verwijzing.year, maand, dag)
    if datum < verwijzing - dt.timedelta(days=60):  # bv. in december over "14 januari"
        datum = dt.date(verwijzing.year + 1, maand, dag)
    return datum


def _datums(zin, verwijzing):
    """Geeft (datum, begin, einde van de datumtekst, laatste dag of None) per datum in de zin."""
    gevonden = []
    for m in DATUM_WOORD.finditer(zin):
        try:
            d = _jaar(int(m.group(1)), MAANDEN[m.group(2).lower().rstrip(".")], m.group(3), verwijzing)
        except ValueError:
            continue
        r = REEKS_VOOR.search(zin[:m.start()])
        if r:
            try:
                eerste = d.replace(day=int(r.group(1)))
            except ValueError:
                eerste = None
            if eerste and eerste < d:
                gevonden.append((eerste, r.start(), m.end(), d))
                continue
        gevonden.append((d, m.start(), m.end(), None))
    for m in DATUM_CIJFER.finditer(zin):
        if any(s <= m.start() < e for _, s, e, _ in gevonden):
            continue
        dag = int(m.group(1))
        maand = int(m.group(3) or m.group(5))
        jaar = m.group(4) or m.group(6)
        try:
            d = _jaar(dag, maand, jaar, verwijzing)
        except ValueError:
            continue
        gevonden.append((d, m.start(), m.end(), None))
    return sorted(gevonden, key=lambda x: x[1])


def _tijden(stuk):
    tijden = []
    for m in TIJD.finditer(stuk):
        minuten = m.group(2) or m.group(3) or "0"
        tijden.append(dt.time(int(m.group(1)), int(minuten)))
        if len(tijden) == 2:
            break
    return tijden


_BIJ_DATUM = r"(?:op|om|van|tot|t/m|tegen|uiterlijk|ten laatste|vanaf|voor|vóór|rond|omstreeks|en|tussen|-|–)"


def _titel(zin, onderwerp, deadline):
    tekst = REEKS.sub(" § ", zin)
    tekst = DATUM_WOORD.sub(" § ", tekst)
    tekst = DATUM_CIJFER.sub(" § ", tekst)
    tekst = TIJD.sub(" § ", tekst)
    for _ in range(3):
        tekst = re.sub(rf"(?<!\w){_BIJ_DATUM}\s*§|§\s*{_BIJ_DATUM}(?!\w)", " § ", tekst, flags=re.I)
    tekst = re.sub(r"\bgaat\s+door\b|\bvindt\s+plaats\b", " ", tekst.replace("§", " "), flags=re.I)
    tekst = re.sub(r"[\s:;,.!?()\-–—]+", " ", tekst).strip()
    woorden = tekst.split()
    while woorden and woorden[-1].lower() in _STOPWOORDEN:
        woorden.pop()
    while woorden and woorden[0].lower() in _STOPWOORDEN:
        woorden.pop(0)
    titel = " ".join(woorden)
    if len(titel) < 4 or len(titel) > 80 or not _AGENDA.search(titel.lower()):
        titel = onderwerp.strip() or titel or "Schoolafspraak"
        titel = re.sub(r"^\s*((fw|fwd|tr|re|antw|wg|doorst)\s*:\s*)+", "", titel, flags=re.I)[:80]
    if deadline and "deadline" not in titel.lower():
        titel = "Deadline: " + titel
    return titel[:1].upper() + titel[1:]


def _zinnen(tekst):
    regels_, in_kop = [], False
    for regel in tekst.splitlines():
        if KOP_BEGIN.match(regel):
            in_kop = True
        if in_kop:
            if KOP_EINDE.match(regel) or not regel.strip():
                in_kop = False
            continue
        if CITAAT_REGEL.search(regel):
            continue
        regels_.append(regel.lstrip("> ").strip())
    # Een "zin" eindigt op een punt gevolgd door een spatie en hoofdletter, of op een nieuwe regel.
    for regel in regels_:
        for zin in re.split(r"(?<=[.!?])\s+(?=[A-Z])", regel):
            if zin.strip():
                yield zin.strip()


def zoek_afspraken(onderwerp, tekst, maildatum, vandaag=None):
    """Zoekt afspraken in een mail. Datums in het verleden worden overgeslagen."""
    vandaag = vandaag or dt.date.today()
    onderwerp_telt = bool(_AGENDA.search(onderwerp.lower()))
    resultaat, gezien = [], set()
    for zin in [onderwerp] + list(_zinnen(tekst)):
        if len(zin) > 400:
            continue
        laag = zin.lower()
        if not (_AGENDA.search(laag) or onderwerp_telt):
            continue
        datums = _datums(zin, maildatum)
        for i, (datum, begin, einde, tot_datum) in enumerate(datums):
            if (tot_datum or datum) < vandaag or datum > vandaag + dt.timedelta(days=400):
                continue
            tot = datums[i + 1][1] if i + 1 < len(datums) else len(zin)
            tijden = [] if tot_datum else _tijden(zin[einde:tot][:60])
            voor = zin[max(0, begin - 30):begin].lower()
            is_deadline = bool(re.search(r"(tegen|uiterlijk|ten laatste|voor|vóór|deadline)\W*(\w+\W+)?$", voor)) or (
                len(datums) == 1 and not tijden and bool(_DEADLINE.search(laag)))
            afspraak = Afspraak(
                titel=_titel(zin, onderwerp, is_deadline),
                datum=datum,
                begin=tijden[0] if tijden else None,
                einde=tijden[1] if len(tijden) > 1 and tijden[1] > tijden[0] else None,
                deadline=is_deadline,
                zin=zin[:300],
                tot_datum=tot_datum,
            )
            sleutel = (afspraak.datum, afspraak.begin)
            if sleutel in gezien:
                continue
            gezien.add(sleutel)
            resultaat.append(afspraak)
    return resultaat
