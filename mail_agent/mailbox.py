"""Mailboxen lezen en mails verplaatsen via IMAP (Gmail en iCloud)."""

import datetime as dt
import email
import hashlib
import html
import imaplib
import re
from email import policy
from email.utils import parseaddr

from .sorteren import Mail

SERVERS = {
    "gmail": "imap.gmail.com",
    "icloud": "imap.mail.me.com",
}
MAX_BYTES = 200_000  # we lezen per mail hooguit dit stuk, genoeg om te sorteren
GMAIL_CATEGORIEEN = ["promotions", "social", "updates", "forums"]


def verbind(soort, adres, wachtwoord):
    conn = imaplib.IMAP4_SSL(SERVERS[soort], 993, timeout=60)
    try:
        conn.login(adres, wachtwoord)
    except imaplib.IMAP4.error:
        if soort != "icloud" or "@" not in adres:
            raise
        # Apple aanvaardt soms alleen het deel voor de @.
        conn = imaplib.IMAP4_SSL(SERVERS[soort], 993, timeout=60)
        conn.login(adres.split("@")[0], wachtwoord)
    return conn


def _ok(antwoord, wat):
    typ, data = antwoord
    if typ != "OK":
        raise RuntimeError(f"IMAP-fout bij {wat}: {data}")
    return data


def _uids(data):
    return [int(x) for x in b" ".join(d for d in data if d).split()]


def _gmail_categorieen(conn, sinds):
    """Vraagt per Gmail-tabblad (Reclame, Sociaal, ...) welke mails erin zitten."""
    gevonden = {}
    for cat in GMAIL_CATEGORIEEN:
        zoek = f'"category:{cat} after:{sinds:%Y/%m/%d}"'
        try:
            data = _ok(conn.uid("SEARCH", "X-GM-RAW", zoek), "categorie")
        except Exception:
            continue
        for uid in _uids(data):
            gevonden.setdefault(uid, cat)
    return gevonden


def _tekst(bericht):
    platte, html_delen = [], []
    for deel in bericht.walk():
        if deel.is_multipart() or deel.get_content_disposition() == "attachment":
            continue
        soort = deel.get_content_type()
        if soort not in ("text/plain", "text/html"):
            continue
        try:
            inhoud = deel.get_content()
        except Exception:
            payload = deel.get_payload(decode=True) or b""
            inhoud = payload.decode(deel.get_content_charset() or "utf-8", "replace")
        (platte if soort == "text/plain" else html_delen).append(inhoud)
    if platte:
        tekst = "\n".join(platte)
    else:
        tekst = "\n".join(html_delen)
        tekst = re.sub(r"(?is)<(script|style).*?</\1>", " ", tekst)
        tekst = re.sub(r"(?s)<[^>]+>", " ", tekst)
        tekst = html.unescape(tekst)
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\n\s*\n+", "\n\n", tekst)).strip()


def _header(bericht, naam):
    try:
        waarde = bericht.get(naam)
        return str(waarde) if waarde is not None else ""
    except Exception:
        return ""


def _sleutel(bericht):
    basis = _header(bericht, "message-id").strip() or (
        _header(bericht, "date") + _header(bericht, "from") + _header(bericht, "subject"))
    return hashlib.sha256(basis.encode("utf-8", "replace")).hexdigest()[:24]


class Item:
    def __init__(self, uid, gelezen, mail, sleutel, datum):
        self.uid = uid
        self.gelezen = gelezen
        self.mail = mail
        self.sleutel = sleutel
        self.datum = datum


def archiefmappen(conn):
    """Mappen met oude mail: Gmail 'Alle berichten' (\\All) of de iCloud-map Archive."""
    typ, data = conn.list()
    mappen = []
    for regel in data or []:
        if not isinstance(regel, bytes):
            continue
        m = re.match(rb'\(([^)]*)\) "?[^"]*"? (.+)$', regel)
        if m and (b"\\All" in m.group(1) or b"\\Archive" in m.group(1)):
            mappen.append(m.group(2).decode().strip())
    return mappen


def lees_inbox(conn, soort, dagen, map_naam="INBOX", alleen_lezen=False, max_bytes=MAX_BYTES):
    """Geeft de mails van de laatste `dagen` dagen in `map_naam` terug."""
    _ok(conn.select(map_naam, readonly=alleen_lezen), f"{map_naam} openen")
    sinds = dt.date.today() - dt.timedelta(days=dagen)
    maanden = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    imap_datum = f"{sinds.day:02d}-{maanden[sinds.month - 1]}-{sinds.year}"  # IMAP wil Engelse maanden
    uids = _uids(_ok(conn.uid("SEARCH", None, "SINCE", imap_datum), "zoeken"))
    categorieen = _gmail_categorieen(conn, sinds) if soort == "gmail" else {}

    items = []
    for i in range(0, len(uids), 25):
        reeks = ",".join(str(u) for u in uids[i:i + 25])
        data = _ok(conn.uid("FETCH", reeks, f"(UID FLAGS BODY.PEEK[]<0.{max_bytes}>)"), "ophalen")
        for deel in data:
            if not isinstance(deel, tuple):
                continue
            kop, ruw = deel
            m_uid = re.search(rb"UID (\d+)", kop)
            m_flags = re.search(rb"FLAGS \(([^)]*)\)", kop)
            if not m_uid:
                continue
            uid = int(m_uid.group(1))
            gelezen = bool(m_flags and b"\\Seen" in m_flags.group(1))
            bericht = email.message_from_bytes(ruw, policy=policy.default)
            van = _header(bericht, "from")
            headers = {k.lower(): _header(bericht, k) for k in
                       ("list-unsubscribe", "list-id", "precedence", "auto-submitted")}
            mail = Mail(
                afzender=van,
                adres=parseaddr(van)[1].lower(),
                onderwerp=_header(bericht, "subject"),
                tekst=_tekst(bericht),
                headers=headers,
                gmail_categorie=categorieen.get(uid, ""),
            )
            items.append(Item(uid, gelezen, mail, _sleutel(bericht), _header(bericht, "date")))
    return items


def maak_map(conn, naam):
    typ, _ = conn.create(naam)  # geeft een fout als de map al bestaat; dat is goed
    return typ == "OK"


def opruimen(conn, uids, map_naam):
    """Markeert als gelezen en verplaatst naar `map_naam`."""
    if not uids:
        return
    maak_map(conn, map_naam)
    reeks = ",".join(str(u) for u in uids)
    _ok(conn.uid("STORE", reeks, "+FLAGS", r"(\Seen)"), "markeren als gelezen")
    if "MOVE" in conn.capabilities:
        _ok(conn.uid("MOVE", reeks, map_naam), "verplaatsen")
    else:
        _ok(conn.uid("COPY", reeks, map_naam), "kopiëren")
        _ok(conn.uid("STORE", reeks, "+FLAGS", r"(\Deleted)"), "verwijderen uit inbox")
        conn.expunge()
