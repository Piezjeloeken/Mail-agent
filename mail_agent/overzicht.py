"""Eenmalige zoektocht: belangrijke mails van de afgelopen periode bundelen.

Leest alleen (mappen worden alleen-lezen geopend): er wordt niets gemarkeerd,
verplaatst of verwijderd, en de gewone 'al gezien'-lijst blijft onaangeroerd.

Start: python -m mail_agent overzicht [dagen]   (standaard 365)
Schrijft ook overzicht.csv weg.
"""

import csv
import email.utils
from collections import defaultdict

from . import mailbox, sorteren, telegram

MAX_BYTES = 30_000  # minder dan bij het gewone sorteren, zodat een heel jaar snel gaat


def _datum(item):
    try:
        return email.utils.parsedate_to_datetime(item.datum)
    except Exception:
        return None


def verzamel(soort, adres, wachtwoord, dagen):
    conn = mailbox.verbind(soort, adres, wachtwoord)
    eigen = adres.lower()
    try:
        mappen = ["INBOX"] + [m for m in mailbox.archiefmappen(conn) if m.strip('"') != "INBOX"]
        gevonden, gezien, totaal = [], set(), 0
        for map_naam in mappen:
            for item in mailbox.lees_inbox(conn, soort, dagen, map_naam, alleen_lezen=True,
                                           max_bytes=MAX_BYTES):
                if item.sleutel in gezien:
                    continue  # Gmail toont dezelfde mail in INBOX en Alle berichten
                gezien.add(item.sleutel)
                if item.mail.adres == eigen:
                    continue  # zelf verstuurd
                totaal += 1
                besluit = sorteren.beslis(item.mail)
                if besluit.soort != sorteren.OPRUIMEN:
                    gevonden.append((item, besluit))
        return gevonden, totaal
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def bericht(naam, gevonden, totaal, dagen):
    facturen = [g for g in gevonden if g[1].soort == sorteren.FACTUUR]
    regels = [f"🔎 {naam}: {totaal} mails van de laatste {dagen} dagen bekeken. "
              f"{len(gevonden)} belangrijk, waarvan {len(facturen)} mogelijke facturen.",
              "Er is niets verplaatst of verwijderd."]
    per_maand = defaultdict(list)
    for item, besluit in sorted(gevonden, key=lambda g: (_datum(g[0]) is None, _datum(g[0])),
                                reverse=True):
        d = _datum(item)
        per_maand[d.strftime("%Y-%m") if d else "onbekende datum"].append((d, item, besluit))
    for maand, lijst in per_maand.items():
        regels.append(f"\n— {maand} —")
        for d, item, besluit in lijst:
            icoon = "🧾" if besluit.soort == sorteren.FACTUUR else "📬"
            dag = d.strftime("%d/%m") if d else "?"
            naam_afz = email.utils.parseaddr(item.mail.afzender)[0] or item.mail.adres
            regels.append(f"{icoon} {dag} {naam_afz[:30]}: {item.mail.onderwerp[:70]}")
    return "\n".join(regels)


def schrijf_csv(pad, rijen):
    with open(pad, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["account", "datum", "soort", "afzender", "onderwerp", "reden"])
        for naam, item, besluit in rijen:
            d = _datum(item)
            w.writerow([naam, d.isoformat() if d else item.datum, besluit.soort,
                        item.mail.afzender, item.mail.onderwerp, besluit.reden])


def main(accounts, token, chat_id, dagen, csv_pad="overzicht.csv"):
    alle_rijen, fouten = [], 0
    for naam, soort, adres, wachtwoord in accounts:
        if not (adres and wachtwoord):
            continue
        try:
            gevonden, totaal = verzamel(soort, adres, wachtwoord, dagen)
        except Exception as fout:
            fouten += 1
            telegram.stuur(token, chat_id, f"⚠️ Zoektocht in {naam} mislukt: "
                                           f"{type(fout).__name__}: {str(fout)[:300]}")
            continue
        print(f"{naam}: {totaal} mails bekeken, {len(gevonden)} belangrijk.")
        telegram.stuur(token, chat_id, bericht(naam, gevonden, totaal, dagen))
        alle_rijen += [(naam, i, b) for i, b in gevonden]
    schrijf_csv(csv_pad, alle_rijen)
    return fouten
