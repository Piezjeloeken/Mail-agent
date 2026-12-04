from mail_agent.sorteren import BELANGRIJK, FACTUUR, OPRUIMEN, Mail, beslis


def mail(onderwerp="", tekst="", van="Jan Peeters <jan@telenet.be>", headers=None, cat=""):
    from email.utils import parseaddr
    return Mail(afzender=van, adres=parseaddr(van)[1].lower(), onderwerp=onderwerp,
                tekst=tekst, headers=headers or {}, gmail_categorie=cat)


def test_persoonlijke_mail_is_belangrijk():
    assert beslis(mail("Etentje zaterdag?", "Hey, heb je zin om zaterdag te komen eten?")).soort == BELANGRIJK


def test_factuur_met_gestructureerde_mededeling():
    m = mail("Uw factuur 2026-118", "Gelieve €45,20 te betalen op BE68 5390 0754 7034 met "
             "mededeling +++090/9337/55493+++ vóór 15/12.",
             van="Proximus <noreply@proximus.be>", headers={"list-unsubscribe": "<x>"}, cat="updates")
    assert beslis(m).soort == FACTUUR


def test_betalingsherinnering_ook_als_massamail():
    m = mail("Betalingsherinnering", "Uw factuur van €80 is nog niet betaald.",
             van="Luminus <no-reply@luminus.be>", headers={"list-unsubscribe": "<x>"})
    assert beslis(m).soort == FACTUUR


def test_domiciliering_is_geen_te_betalen_factuur():
    m = mail("Je factuur van december", "Het bedrag van €32,00 wordt via domiciliëring afgeschreven.",
             van="Telenet <noreply@telenet.be>", headers={"list-unsubscribe": "<x>"})
    assert beslis(m).soort == OPRUIMEN


def test_reclame_wordt_opgeruimd():
    m = mail("Black Friday: 50% korting!", "Shop nu", van="Shop <news@shop.be>",
             headers={"list-unsubscribe": "<mailto:x>"}, cat="promotions")
    assert beslis(m).soort == OPRUIMEN


def test_pushmail_wordt_opgeruimd():
    m = mail("Iemand heeft je foto leuk gevonden", "Bekijk het in de app",
             van="Instagram <no-reply@mail.instagram.com>", cat="social")
    assert beslis(m).soort == OPRUIMEN


def test_transactie_is_geen_reclamewoord_actie():
    m = mail("Vraag over de transactie", "Kan je even bellen?")
    assert beslis(m).soort == BELANGRIJK


def test_altijd_belangrijk_lijst(monkeypatch):
    from mail_agent import regels
    monkeypatch.setattr(regels, "ALTIJD_BELANGRIJK", ["@school.be"])
    m = mail("Nieuwsbrief", "info", van="School <info@school.be>", headers={"list-unsubscribe": "<x>"})
    assert beslis(m).soort == BELANGRIJK


def test_bestelbevestiging_wordt_opgeruimd():
    m = mail("Bedankt voor je bestelling #12345", "Totaal €59,99. Betaald met Bancontact.",
             van="Coolblue <service@coolblue.be>")
    assert beslis(m).soort == OPRUIMEN


def test_leveringsbevestiging_wordt_opgeruimd():
    assert beslis(mail("Je pakket is onderweg", "Track & trace: ...", van="bpost <info@bpost.be>")).soort == OPRUIMEN


def test_betaalbevestiging_wordt_opgeruimd():
    m = mail("Betaalbevestiging", "We ontvingen je betaling van €12,00 op BE68 5390 0754 7034.",
             van="Mollie <receipts@mollie.com>")
    assert beslis(m).soort == OPRUIMEN


def test_factuur_bij_bestelling_al_betaald_wordt_opgeruimd():
    m = mail("Factuur bij je bestelling 4471", "Bedrag: €23,50", van="Bol <factuur@bol.com>")
    assert beslis(m).soort == OPRUIMEN


def test_echte_herinnering_blijft_factuur_ook_met_ordernummer():
    m = mail("Betalingsherinnering ordernummer 881", "Nog niet betaald: €80 op BE68 5390 0754 7034, "
             "mededeling +++090/9337/55493+++", van="Webshop <boekhouding@webshop.be>")
    assert beslis(m).soort == FACTUUR
