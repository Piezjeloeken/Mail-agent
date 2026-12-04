# Mail-agent

Sorteert 4 keer per dag de inbox van Gmail en iCloud:

- **Factuur die nog betaald moet worden** → bericht via Telegram (🧾)
- **Persoonlijke, echte mail** → bericht via Telegram (📬)
- **Reclame en pushmails** → als gelezen gemarkeerd en verplaatst naar de map **Opgeruimd** (niet definitief verwijderd)

Het sorteren gebeurt met vaste regels, zonder AI en zonder kosten. De regels staan in
[`mail_agent/regels.py`](mail_agent/regels.py): daar kan je afzenders toevoegen die altijd
belangrijk zijn of altijd opgeruimd mogen worden.

## Proefmodus

Standaard staat de proefmodus aan: het programma verplaatst niets, maar stuurt via Telegram
welke mails het zou opruimen. Als dat klopt, zet je in GitHub onder
*Settings → Secrets and variables → Actions → Variables* een variabele `PROEFMODUS` met waarde `nee`.

## Geheimen (Settings → Secrets and variables → Actions → Secrets)

| Naam | Inhoud |
|---|---|
| `GMAIL_ADRES` | je Gmail-adres |
| `GMAIL_APP_WACHTWOORD` | het app-wachtwoord van 16 letters |
| `ICLOUD_ADRES` | je iCloud-mailadres |
| `ICLOUD_APP_WACHTWOORD` | het app-specifieke wachtwoord van Apple |
| `TELEGRAM_TOKEN` | de token van BotFather |
| `TELEGRAM_CHAT_ID` | jouw chat-id (zie hieronder) |

**Chat-id vinden:** stuur je bot `/start` in Telegram, ga dan naar het tabblad *Actions*, kies
*Telegram chat-id zoeken* en klik *Run workflow*. In het verslag van die run staat je chat-id.

## Hoe werkt het

- `.github/workflows/mail-agent.yml` draait om 8u, 12u, 17u en 21u (Belgische wintertijd).
- Het programma kijkt naar mails van de laatste 7 dagen in de inbox.
- Van elke mail onthoudt het een onherkenbare code in `state/gezien.json`, zodat je geen
  dubbele meldingen krijgt. Mails die je al gelezen had, worden niet meer gemeld.
- Lukt iets niet (bv. een verlopen wachtwoord), dan krijg je een ⚠️-bericht in Telegram.

Lokaal testen: `pip install pytest && python -m pytest -q`
