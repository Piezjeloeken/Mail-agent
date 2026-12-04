"""Beslist per mail: factuur, belangrijk of opruimen. Alleen vaste regels, geen AI."""

import re
from dataclasses import dataclass

from . import regels

FACTUUR = "factuur"        # factuur die nog betaald moet worden -> Telegram
BELANGRIJK = "belangrijk"  # echte, persoonlijke mail -> Telegram
OPRUIMEN = "opruimen"      # reclame of pushmail -> gelezen + naar "Opgeruimd"


@dataclass
class Mail:
    afzender: str            # "Naam <adres@voorbeeld.be>"
    adres: str               # "adres@voorbeeld.be" (kleine letters)
    onderwerp: str
    tekst: str               # platte tekst van de mail (eventueel ingekort)
    headers: dict            # header-naam (kleine letters) -> waarde
    gmail_categorie: str = ""  # "promotions", "social", "updates", "forums" of ""


@dataclass
class Besluit:
    soort: str
    reden: str


def _patroon(woorden):
    delen = [re.escape(w.lower()) for w in woorden]
    return re.compile(r"(?<!\w)(?:" + "|".join(delen) + r")(?!\w)") if delen else None


_FACTUUR = _patroon(regels.FACTUUR_WOORDEN)
_BETAALD = _patroon(regels.AL_BETAALD_WOORDEN)
_RECLAME = _patroon(regels.RECLAME_WOORDEN)
_BEVESTIGING = _patroon(regels.BEVESTIGING_WOORDEN)
_NIET_BETAALD = re.compile(r"(?<!\w)(nog niet betaald|niet betaald|onbetaald)(?!\w)")
# Belgische gestructureerde mededeling: +++123/4567/89012+++ of ***...***
_OGM = re.compile(r"(\+\+\+|\*\*\*)\s*\d{3}\s*/\s*\d{4}\s*/\s*\d{5}\s*(\+\+\+|\*\*\*)")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}\b")
_BEDRAG = re.compile(r"(€\s?\d|\d[\d.,]*\s?(€|eur\b|euro\b))", re.I)


def _komt_voor(lijst, adres):
    adres = adres.lower()
    for item in lijst:
        item = item.lower().strip()
        if not item:
            continue
        if item.startswith("@"):          # domein, bv. "@mijnbank.be"
            if adres.endswith(item):
                return True
        elif "@" in item:                  # volledig adres
            if adres == item:
                return True
        elif adres.endswith("@" + item) or adres.endswith("." + item):  # domein zonder @
            return True
    return False


def factuur_score(mail: Mail):
    onderwerp = mail.onderwerp.lower()
    tekst = mail.tekst.lower()
    score = 0
    redenen = []
    if _FACTUUR and _FACTUUR.search(onderwerp):
        score += 2
        redenen.append("factuurwoord in onderwerp")
    if _FACTUUR and _FACTUUR.search(tekst):
        score += 1
        redenen.append("factuurwoord in tekst")
    if _OGM.search(mail.tekst):
        score += 3
        redenen.append("gestructureerde mededeling")
    if _IBAN.search(mail.tekst):
        score += 1
        redenen.append("rekeningnummer")
    if _BEDRAG.search(mail.tekst) or _BEDRAG.search(mail.onderwerp):
        score += 1
        redenen.append("bedrag")
    # "al betaald"-woorden tellen niet als er ook "niet betaald" staat.
    zonder_niet = _NIET_BETAALD.sub(" ", onderwerp + " \n " + tekst)
    if _BETAALD and _BETAALD.search(zonder_niet):
        score -= 3
        redenen.append("lijkt al betaald of automatisch")
    return score, redenen


def is_massamail(mail: Mail):
    h = mail.headers
    redenen = []
    if mail.gmail_categorie in ("promotions", "social", "updates", "forums"):
        redenen.append(f"Gmail-categorie {mail.gmail_categorie}")
    if h.get("list-unsubscribe"):
        redenen.append("heeft uitschrijflink")
    if h.get("list-id"):
        redenen.append("mailinglijst")
    if h.get("precedence", "").strip().lower() in ("bulk", "list", "junk"):
        redenen.append("bulkmail")
    auto = h.get("auto-submitted", "").strip().lower()
    if auto and auto != "no":
        redenen.append("automatisch verstuurd")
    if any(w in mail.adres for w in regels.AUTOMATISCHE_AFZENDERS):
        redenen.append("automatisch afzenderadres")
    if _RECLAME and _RECLAME.search(mail.onderwerp.lower()):
        redenen.append("reclamewoord in onderwerp")
    return redenen


def beslis(mail: Mail) -> Besluit:
    if _komt_voor(regels.ALTIJD_BELANGRIJK, mail.adres):
        return Besluit(BELANGRIJK, "afzender staat op de lijst 'altijd belangrijk'")
    if _komt_voor(regels.ALTIJD_OPRUIMEN, mail.adres):
        return Besluit(OPRUIMEN, "afzender staat op de lijst 'altijd opruimen'")

    score, f_redenen = factuur_score(mail)
    bevestiging = _BEVESTIGING and _BEVESTIGING.search(mail.onderwerp.lower())
    if bevestiging:
        score -= 2  # bv. "Factuur van je bestelling": meestal al betaald bij het bestellen
    if score >= 3:
        return Besluit(FACTUUR, ", ".join(f_redenen))

    if bevestiging:
        return Besluit(OPRUIMEN, f"bevestiging van betaling, bestelling of levering ('{bevestiging.group(0)}')")

    m_redenen = is_massamail(mail)
    if m_redenen:
        return Besluit(OPRUIMEN, ", ".join(m_redenen))

    return Besluit(BELANGRIJK, "persoonlijke mail (geen tekenen van reclame)")
