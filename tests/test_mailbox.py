from email.message import EmailMessage

from mail_agent import mailbox


def _ruw(van, onderwerp, tekst, **headers):
    m = EmailMessage()
    m["From"] = van
    m["Subject"] = onderwerp
    m["Message-ID"] = f"<{onderwerp.replace(' ', '')}@x>"
    m["Date"] = "Thu, 03 Dec 2026 10:00:00 +0100"
    for k, v in headers.items():
        m[k.replace("_", "-")] = v
    m.set_content(tekst)
    m.add_alternative(f"<p>{tekst}</p>", subtype="html")
    return m.as_bytes()


class NepImap:
    capabilities = ("IMAP4REV1", "MOVE")

    def __init__(self):
        self.mails = {
            11: (b"\\Seen", _ruw("Jan <jan@x.be>", "Hallo", "Hoi daar")),
            12: (b"", _ruw("Shop <news@shop.be>", "Korting", "Koop nu", List_Unsubscribe="<mailto:u@x>")),
        }
        self.calls = []

    def select(self, naam, readonly=False):
        return "OK", [b"2"]

    def create(self, naam):
        self.calls.append(("CREATE", naam))
        return "OK", [b""]

    def uid(self, cmd, *args):
        self.calls.append((cmd,) + args)
        if cmd == "SEARCH":
            if args[0] == "X-GM-RAW":
                return "OK", [b"12" if "promotions" in args[1] else b""]
            return "OK", [b"11 12"]
        if cmd == "FETCH":
            data = []
            for u in args[0].split(","):
                flags, ruw = self.mails[int(u)]
                data.append((b"1 (UID %d FLAGS (%s) BODY[]<0> {%d}" % (int(u), flags, len(ruw)), ruw))
                data.append(b")")
            return "OK", data
        return "OK", [b""]


def test_lees_inbox_en_opruimen():
    conn = NepImap()
    items = mailbox.lees_inbox(conn, "gmail", 7)
    assert [i.uid for i in items] == [11, 12]
    assert items[0].gelezen and not items[1].gelezen
    assert items[0].mail.adres == "jan@x.be"
    assert items[0].mail.tekst == "Hoi daar"
    assert items[1].mail.gmail_categorie == "promotions"
    assert items[1].mail.headers["list-unsubscribe"]

    mailbox.opruimen(conn, [12], "Opgeruimd")
    assert ("STORE", "12", "+FLAGS", r"(\Seen)") in conn.calls
    assert ("MOVE", "12", "Opgeruimd") in conn.calls


def test_archiefmappen():
    class C:
        def list(self):
            return "OK", [b'(\\HasNoChildren) "/" "INBOX"',
                          b'(\\All \\HasNoChildren) "/" "[Gmail]/All Mail"',
                          b'(\\HasNoChildren \\Archive) "/" "Archive"']
    assert mailbox.archiefmappen(C()) == ['"[Gmail]/All Mail"', '"Archive"']
