"""Schoolagenda: zet afspraken uit je (doorgestuurde) schoolmail in je iCloud-agenda.

Start met: python -m mail_agent agenda

Werkwijze:
1. Zoekt in Gmail en iCloud-mail naar mails waarin het domein van je school voorkomt.
2. Agenda-uitnodigingen (.ics, bv. Teams-afspraken) worden letterlijk overgenomen.
3. In gewone tekst zoekt het naar een datum met een woord als "toets", "examen" of "deadline".
4. In proefmodus (standaard) komt er niets in je agenda: je krijgt via Telegram wat er zou bijkomen.
"""

import datetime as dt
import email
import hashlib
import json
import os
import re
from email import policy
from email.utils import parsedate_to_datetime
from pathlib import Path

from . import agenda_regels, caldav, datums, ics, mailbox, telegram

STAAT = Path(os.environ.get("AGENDA_STAAT_BESTAND", "state/agenda.json"))
BEWAAR_DAGEN = 120
MAX_BYTES = 2_000_000  # uitnodigingen kunnen in een bijlage zitten, dus we lezen meer dan bij sorteren


def domeinen():
    extra = [d for d in os.environ.get("SCHOOL_DOMEIN", "").replace(";", ",").split(",")]
    alles = [d.strip().lower().lstrip("@") for d in agenda_regels.SCHOOL_DOMEINEN + extra]
    return [d for d in alles if d]


def is_schoolmail(bericht_tekst, domeinen_):
    laag = bericht_tekst.lower()
    return any(re.search(r"[@.]" + re.escape(d) + r"(?![\w.-])", laag) for d in domeinen_)


def _kalenderdelen(bericht):
    for deel in bericht.walk():
        naam = (deel.get_filename() or "").lower()
        if deel.get_content_type() in ("text/calendar", "application/ics") or naam.endswith(".ics"):
            data = deel.get_payload(decode=True) or b""
            yield data.decode(deel.get_content_charset() or "utf-8", "replace")


def lees_schoolmails(conn, soort, dagen, domeinen_):
    """Geeft (sleutel, onderwerp, tekst, maildatum, [ics-teksten], afzender) van recente schoolmails."""
    if soort == "gmail":
        mappen = mailbox.archiefmappen(conn) or ["INBOX"]  # "Alle berichten" bevat ook de inbox
    else:
        mappen = ["INBOX"] + [m for m in mailbox.archiefmappen(conn) if m.strip('"') != "INBOX"]
    sinds = dt.date.today() - dt.timedelta(days=dagen)
    maanden = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    imap_datum = f"{sinds.day:02d}-{maanden[sinds.month - 1]}-{sinds.year}"
    gevonden, gezien = [], set()
    for map_naam in mappen:
        mailbox._ok(conn.select(map_naam, readonly=True), f"{map_naam} openen")
        uids = set()
        for domein in domeinen_:
            data = mailbox._ok(conn.uid("SEARCH", None, "SINCE", imap_datum, "TEXT", f'"{domein}"'), "zoeken")
            uids.update(mailbox._uids(data))
        uids = sorted(uids)
        for i in range(0, len(uids), 10):
            reeks = ",".join(str(u) for u in uids[i:i + 10])
            data = mailbox._ok(conn.uid("FETCH", reeks, f"(UID BODY.PEEK[]<0.{MAX_BYTES}>)"), "ophalen")
            for deel in data:
                if not isinstance(deel, tuple):
                    continue
                bericht = email.message_from_bytes(deel[1], policy=policy.default)
                sleutel = mailbox._sleutel(bericht)
                if sleutel in gezien:
                    continue
                gezien.add(sleutel)
                koppen = " ".join(mailbox._header(bericht, k) for k in ("from", "to", "cc", "reply-to"))
                tekst = mailbox._tekst(bericht)
                if not is_schoolmail(koppen + "\n" + tekst, domeinen_):
                    continue
                try:
                    maildatum = parsedate_to_datetime(mailbox._header(bericht, "date")).date()
                except (TypeError, ValueError):
                    maildatum = dt.date.today()
                gevonden.append((sleutel, mailbox._header(bericht, "subject"), tekst, maildatum,
                                 list(_kalenderdelen(bericht)), mailbox._header(bericht, "from")))
    return gevonden


def _bestand(sleutel):
    return hashlib.sha256(sleutel.encode()).hexdigest()[:32] + ".ics"


def afspraken_uit_mail(sleutel, onderwerp, tekst, maildatum, ics_delen, afzender, vandaag=None):
    """Geeft een lijst items: dict met sleutel, versie, bestand, tekst (leesbaar), ics, annuleren."""
    vandaag = vandaag or dt.date.today()
    items = []
    for deel in ics_delen:
        for u in ics.lees_uitnodigingen(deel):
            if u.datum and u.datum < vandaag and not u.geannuleerd and "RRULE" not in u.ics:
                continue
            leesbaar = f"{u.begin} – {u.titel}" + (f" ({u.plaats})" if u.plaats else "")
            items.append({"sleutel": "uid:" + u.uid, "versie": u.versie, "bestand": _bestand("uid:" + u.uid),
                          "tekst": leesbaar, "ics": u.ics, "annuleren": u.geannuleerd})
    if items:
        return items  # bij een uitnodiging staat de afspraak al juist in de bijlage
    for a in datums.zoek_afspraken(onderwerp, tekst, maildatum, vandaag):
        s = f"tekst:{sleutel}:{a.datum}:{a.begin}"
        uid = hashlib.sha256(s.encode()).hexdigest()[:32] + "@mail-agent"
        omschrijving = f"{a.zin}\n\nUit de mail: {onderwerp}\nVan: {afzender}"
        items.append({"sleutel": s, "versie": "1", "bestand": _bestand(s), "tekst": f"{a.leesbaar()} – {a.titel}",
                      "ics": ics.maak_event(uid, a, omschrijving), "annuleren": False})
    return items


def laad_staat():
    try:
        staat = json.loads(STAAT.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        staat = {}
    for k in ("proef", "echt"):
        staat.setdefault(k, {})
    return staat


def bewaar_staat(staat):
    grens = (dt.date.today() - dt.timedelta(days=BEWAAR_DAGEN)).isoformat()
    for k in ("proef", "echt"):
        staat[k] = {s: v for s, v in staat[k].items() if v.get("datum", "") >= grens}
    STAAT.parent.mkdir(parents=True, exist_ok=True)
    STAAT.write_text(json.dumps(staat, indent=1, sort_keys=True) + "\n")


def verwerk(items, staat, proef, agenda, agenda_url):
    """Beslist per item wat er moet gebeuren. Geeft lijsten (toegevoegd, gewijzigd, geschrapt) terug."""
    vandaag = dt.date.today().isoformat()
    boek = staat["proef" if proef else "echt"]
    toegevoegd, gewijzigd, geschrapt = [], [], []
    for item in items:
        vorig = boek.get(item["sleutel"])
        if item["annuleren"]:
            if vorig and not vorig.get("geschrapt"):
                if not proef:
                    agenda.verwijder(agenda_url, item["bestand"])
                boek[item["sleutel"]] = {**vorig, "geschrapt": True, "datum": vandaag}
                geschrapt.append(item["tekst"])
            continue
        if vorig and vorig.get("versie") == item["versie"] and not vorig.get("geschrapt"):
            continue
        if not proef:
            agenda.zet(agenda_url, item["bestand"], item["ics"], overschrijven=bool(vorig))
        boek[item["sleutel"]] = {"versie": item["versie"], "datum": vandaag}
        (gewijzigd if vorig else toegevoegd).append(item["tekst"])
    return toegevoegd, gewijzigd, geschrapt


def bericht(toegevoegd, gewijzigd, geschrapt, proef, naam):
    if not (toegevoegd or gewijzigd or geschrapt):
        return ""
    if proef:
        regels = [f"📅 Schoolagenda [proef]: dit zou ik in je agenda '{naam}' zetten:"]
    else:
        regels = [f"📅 Schoolagenda: bijgewerkt in je agenda '{naam}':"]
    regels += [f"➕ {t}" for t in toegevoegd]
    regels += [f"✏️ gewijzigd: {t}" for t in gewijzigd]
    regels += [f"❌ geschrapt: {t}" for t in geschrapt]
    return "\n".join(regels)


def main(accounts, apple_id, token, chat_id, proef, dagen):
    """accounts: lijst (naam, soort, adres, wachtwoord). Geeft het aantal fouten terug."""
    domeinen_ = domeinen()
    if not domeinen_:
        print("Schoolagenda: nog geen schooldomein ingesteld (SCHOOL_DOMEIN), overgeslagen.")
        return 0
    staat = laad_staat()
    naam = agenda_regels.AGENDA_NAAM
    icloud_wachtwoord = next((w for n, s, a, w in accounts if s == "icloud"), "")
    agenda = caldav.ICloudAgenda(apple_id, icloud_wachtwoord)
    fouten = 0

    # Eerst de verbinding met de agenda nakijken, zodat een fout snel opvalt.
    try:
        agenda_url = agenda.zoek(naam)
        if not agenda_url and not proef:
            agenda_url = agenda.maak(naam)
            telegram.stuur(token, chat_id, f"📅 Nieuwe agenda '{naam}' aangemaakt in iCloud.")
        if not staat.get("verbinding_gemeld"):
            uitleg = ("bestaat al" if agenda_url else
                      "bestaat nog niet; die maak ik aan zodra de proefmodus uit staat")
            telegram.stuur(token, chat_id, f"📅 Schoolagenda: verbinding met je iCloud-agenda werkt. "
                                           f"Agenda '{naam}' {uitleg}.")
            staat["verbinding_gemeld"] = True
    except Exception as fout:
        telegram.stuur(token, chat_id, f"⚠️ Schoolagenda kan niet bij je iCloud-agenda: {str(fout)[:300]}")
        bewaar_staat(staat)
        return 1

    items, gezien = [], set()
    for naam_acc, soort, adres, wachtwoord in accounts:
        if not (adres and wachtwoord):
            continue
        try:
            conn = mailbox.verbind(soort, adres, wachtwoord)
            try:
                mails = lees_schoolmails(conn, soort, dagen, domeinen_)
            finally:
                try:
                    conn.logout()
                except Exception:
                    pass
        except Exception as fout:
            fouten += 1
            telegram.stuur(token, chat_id, f"⚠️ Schoolagenda kon {naam_acc} niet lezen: "
                                           f"{type(fout).__name__}: {str(fout)[:300]}")
            continue
        print(f"Schoolagenda: {len(mails)} schoolmails gevonden in {naam_acc}.")
        for mail in mails:
            for item in afspraken_uit_mail(*mail):
                if item["sleutel"] in gezien:
                    continue
                gezien.add(item["sleutel"])
                items.append(item)

    try:
        resultaat = verwerk(items, staat, proef, agenda, agenda_url)
    except Exception as fout:
        fouten += 1
        telegram.stuur(token, chat_id, f"⚠️ Schoolagenda kon je agenda niet bijwerken: {str(fout)[:300]}")
        resultaat = ([], [], [])
    tekst = bericht(*resultaat, proef, naam)
    if tekst:
        telegram.stuur(token, chat_id, tekst)
    print(f"Schoolagenda: {len(resultaat[0])} nieuw, {len(resultaat[1])} gewijzigd, {len(resultaat[2])} geschrapt"
          + (" (proef)" if proef else ""))
    bewaar_staat(staat)
    return fouten
