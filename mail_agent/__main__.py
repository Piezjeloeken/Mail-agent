"""Start de mail-agent: python -m mail_agent

Instellingen komen uit omgevingsvariabelen (in GitHub: Settings > Secrets):
  GMAIL_ADRES, GMAIL_APP_WACHTWOORD
  ICLOUD_ADRES, ICLOUD_APP_WACHTWOORD
  TELEGRAM_TOKEN, TELEGRAM_CHAT_ID
  PROEFMODUS   "ja" (standaard): niets verplaatsen, enkel melden wat er zou gebeuren
  DAGEN_TERUG  hoeveel dagen terug in de inbox kijken (standaard 7)
  OPRUIM_MAP   naam van de map voor opgeruimde mails (standaard "Opgeruimd")

Met "python -m mail_agent chat-id" toont het programma de chat-id's die je bot kent.
Met "python -m mail_agent agenda" zet het afspraken uit je schoolmail in je iCloud-agenda
(zie mail_agent/agenda.py; AGENDA_PROEFMODUS "ja" is de standaard, APPLE_ID en SCHOOL_DOMEIN optioneel).
Met "python -m mail_agent overzicht 365" bundelt het de belangrijke mails van het afgelopen jaar
(alleen lezen, er wordt niets verplaatst).
"""

import datetime as dt
import json
import os
import sys
import traceback
from pathlib import Path

from . import mailbox, sorteren, telegram

STAAT = Path(os.environ.get("STAAT_BESTAND", "state/gezien.json"))
BEWAAR_DAGEN = 60
ICOON = {sorteren.FACTUUR: "🧾 Factuur te betalen", sorteren.BELANGRIJK: "📬 Belangrijke mail"}


def _env(naam, standaard=""):
    return os.environ.get(naam, standaard).strip()


def _laad_staat():
    try:
        return json.loads(STAAT.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _bewaar_staat(staat):
    grens = (dt.date.today() - dt.timedelta(days=BEWAAR_DAGEN)).isoformat()
    for account in staat.values():
        for k in [k for k, d in account.items() if d < grens]:
            del account[k]
    STAAT.parent.mkdir(parents=True, exist_ok=True)
    STAAT.write_text(json.dumps(staat, indent=1, sort_keys=True) + "\n")


def _melding(naam, item, besluit, proef):
    m = item.mail
    stuk = m.tekst[:500] + ("…" if len(m.tekst) > 500 else "")
    kop = ICOON[besluit.soort] + f" ({naam})" + (" [proef]" if proef else "")
    return f"{kop}\nVan: {m.afzender}\nOnderwerp: {m.onderwerp}\nDatum: {item.datum}\n\n{stuk}"


def verwerk_account(naam, soort, adres, wachtwoord, token, chat_id, staat, proef, dagen, opruim_map):
    gezien = staat.setdefault(soort, {})
    vandaag = dt.date.today().isoformat()
    conn = mailbox.verbind(soort, adres, wachtwoord)
    try:
        items = mailbox.lees_inbox(conn, soort, dagen)
        op_te_ruimen, nieuw_opgeruimd, gemeld = [], [], 0
        for item in items:
            besluit = sorteren.beslis(item.mail)
            nieuw = item.sleutel not in gezien
            if besluit.soort == sorteren.OPRUIMEN:
                op_te_ruimen.append(item.uid)
                if nieuw:
                    nieuw_opgeruimd.append((item, besluit))
            elif nieuw and not item.gelezen:
                telegram.stuur(token, chat_id, _melding(naam, item, besluit, proef))
                gemeld += 1
            if nieuw:
                gezien[item.sleutel] = vandaag

        if proef:
            if nieuw_opgeruimd:
                regels = [f"🧹 {naam} [proef]: deze {len(nieuw_opgeruimd)} nieuwe mails zou ik opruimen:"]
                for item, besluit in nieuw_opgeruimd:
                    regels.append(f"• {item.mail.afzender[:60]}: {item.mail.onderwerp[:80]} ({besluit.reden})")
                telegram.stuur(token, chat_id, "\n".join(regels))
        else:
            mailbox.opruimen(conn, op_te_ruimen, opruim_map)
        print(f"{naam}: {len(items)} mails bekeken, {gemeld} gemeld, "
              f"{len(op_te_ruimen)} {'zouden opgeruimd worden' if proef else 'opgeruimd'}.")
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def main(argv):
    token = _env("TELEGRAM_TOKEN")
    if not token:
        sys.exit("TELEGRAM_TOKEN ontbreekt.")

    if argv[1:2] == ["chat-id"]:
        gevonden = telegram.chats(token)
        if not gevonden:
            print("Geen chats gevonden. Stuur je bot eerst een bericht (bv. /start) en probeer opnieuw.")
        for chat_id, naam in gevonden.items():
            print(f"chat-id {chat_id}: {naam}")
        return

    chat_id = _env("TELEGRAM_CHAT_ID")
    if not chat_id:
        sys.exit("TELEGRAM_CHAT_ID ontbreekt. Draai eerst 'python -m mail_agent chat-id'.")

    proef = _env("PROEFMODUS", "ja").lower() not in ("nee", "no", "false", "0", "uit")
    dagen = int(_env("DAGEN_TERUG", "7") or 7)
    opruim_map = _env("OPRUIM_MAP", "Opgeruimd") or "Opgeruimd"

    accounts = [
        ("Gmail", "gmail", _env("GMAIL_ADRES"), _env("GMAIL_APP_WACHTWOORD")),
        ("iCloud", "icloud", _env("ICLOUD_ADRES"), _env("ICLOUD_APP_WACHTWOORD")),
    ]
    if argv[1:2] == ["agenda"]:
        from . import agenda
        agenda_proef = _env("AGENDA_PROEFMODUS", "ja").lower() not in ("nee", "no", "false", "0", "uit")
        schoon = [(n, s, a, w.replace(" ", "")) for n, s, a, w in accounts]
        apple_id = _env("APPLE_ID") or _env("ICLOUD_ADRES")
        if agenda.main(schoon, apple_id, token, chat_id, agenda_proef, int(_env("AGENDA_DAGEN_TERUG", "14") or 14)):
            sys.exit(1)
        return

    if argv[1:2] == ["overzicht"]:
        from . import overzicht
        dagen_terug = int(argv[2]) if len(argv) > 2 and argv[2].strip() else 365
        schoon = [(n, s, a, w.replace(" ", "")) for n, s, a, w in accounts]
        if overzicht.main(schoon, token, chat_id, dagen_terug):
            sys.exit(1)
        return

    staat = _laad_staat()
    fouten = 0
    for naam, soort, adres, wachtwoord in accounts:
        if not (adres and wachtwoord):
            print(f"{naam}: niet ingesteld, overgeslagen.")
            continue
        try:
            verwerk_account(naam, soort, adres, wachtwoord.replace(" ", ""), token, chat_id,
                            staat, proef, dagen, opruim_map)
        except Exception as fout:
            fouten += 1
            traceback.print_exc()
            try:
                telegram.stuur(token, chat_id, f"⚠️ Mail-agent kon {naam} niet verwerken: "
                                               f"{type(fout).__name__}: {str(fout)[:300]}")
            except Exception:
                traceback.print_exc()
    _bewaar_staat(staat)
    if fouten:
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv)
