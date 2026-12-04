"""Regels die bepalen welke mails belangrijk zijn.

Pas hier lijsten aan om het sorteren bij te sturen. Alles is hoofdletter-ongevoelig.
"""

# Afzenders (volledig adres of domein, bv. "@mijnbank.be") die ALTIJD belangrijk zijn.
ALTIJD_BELANGRIJK = [
]

# Afzenders (volledig adres of domein) die ALTIJD opgeruimd mogen worden.
ALTIJD_OPRUIMEN = [
]

# Woorden die wijzen op een factuur of betalingsverzoek.
FACTUUR_WOORDEN = [
    "factuur", "facturen", "invoice", "afrekening", "onbetaald", "nog niet betaald", "betalingsherinnering",
    "herinnering", "aanmaning", "te betalen", "openstaand", "openstaande",
    "vervaldatum", "vervaldag", "betalen vóór", "betalen voor", "uiterlijk betalen",
    "betaalverzoek", "payment due", "amount due", "payment reminder",
    "overschrijving", "gestructureerde mededeling", "facture", "à payer",
]

# Woorden die zeggen dat er NIETS meer betaald moet worden.
AL_BETAALD_WOORDEN = [
    "bedankt voor je betaling", "bedankt voor uw betaling", "betaling ontvangen",
    "betaald", "reeds betaald", "payment received", "thank you for your payment",
    "domiciliëring", "domiciliering", "wordt automatisch", "automatisch afgeschreven",
    "wordt afgeschreven", "wordt gedebiteerd", "direct debit", "orderbevestiging",
    "bestelbevestiging", "ontvangstbewijs", "receipt",
]

# Afzenderadressen die wijzen op automatische of reclamemail.
AUTOMATISCHE_AFZENDERS = [
    "noreply", "no-reply", "no_reply", "donotreply", "do-not-reply", "newsletter",
    "nieuwsbrief", "marketing", "promo", "news@", "notifications@", "notification@",
    "mailer-daemon", "info@", "hello@", "hallo@", "team@", "updates@",
]

# Woorden in het onderwerp die wijzen op reclame.
RECLAME_WOORDEN = [
    "korting", "% off", "aanbieding", "promo", "actie", "sale", "solden",
    "black friday", "cyber monday", "nieuwsbrief", "newsletter", "gratis verzending",
    "alleen vandaag", "laatste kans", "exclusief voor jou", "webinar",
]
