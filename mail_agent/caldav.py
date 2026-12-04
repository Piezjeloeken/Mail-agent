"""Werken met je iCloud-agenda via CalDAV (alleen standaardbibliotheek).

Inloggen gebeurt met je Apple ID en hetzelfde app-specifieke wachtwoord als voor iCloud-mail.
"""

import base64
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET

BASIS = "https://caldav.icloud.com/"
NS = {"d": "DAV:", "c": "urn:ietf:params:xml:ns:caldav"}


class AgendaFout(RuntimeError):
    pass


class GeenRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # we volgen doorverwijzingen zelf, ook voor PROPFIND en PUT


_opener = urllib.request.build_opener(GeenRedirect)


class ICloudAgenda:
    def __init__(self, gebruiker, wachtwoord):
        sleutel = base64.b64encode(f"{gebruiker}:{wachtwoord}".encode()).decode()
        self._auth = f"Basic {sleutel}"
        self._home = None

    def _vraag(self, methode, url, body=None, diepte=None, extra=None):
        headers = {"Authorization": self._auth, "User-Agent": "mail-agent"}
        if body is not None:
            headers["Content-Type"] = (extra or {}).pop("Content-Type", 'application/xml; charset="utf-8"')
        if diepte is not None:
            headers["Depth"] = str(diepte)
        headers.update(extra or {})
        data = body.encode("utf-8") if isinstance(body, str) else body
        for _ in range(5):
            verzoek = urllib.request.Request(url, data=data, headers=headers, method=methode)
            try:
                with _opener.open(verzoek, timeout=60) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as fout:
                if fout.code in (301, 302, 307, 308) and fout.headers.get("Location"):
                    url = urllib.parse.urljoin(url, fout.headers["Location"])
                    continue
                if fout.code == 401:
                    raise AgendaFout(
                        "iCloud weigert de login voor de agenda (401). Controleer het app-specifieke "
                        "wachtwoord, en voeg het geheim APPLE_ID toe als je Apple ID een ander "
                        "mailadres is dan je iCloud-mailadres.") from None
                return fout.code, fout.read()
        raise AgendaFout(f"Te veel doorverwijzingen bij {url}")

    def _propfind(self, url, eigenschappen, diepte):
        body = ('<?xml version="1.0" encoding="utf-8"?><d:propfind xmlns:d="DAV:" '
                'xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop>' + eigenschappen +
                "</d:prop></d:propfind>")
        status, antwoord = self._vraag("PROPFIND", url, body, diepte)
        if status != 207:
            raise AgendaFout(f"iCloud-agenda gaf status {status} bij {url}")
        return ET.fromstring(antwoord)

    def home(self):
        """Zoekt de map waarin al je agenda's staan."""
        if self._home:
            return self._home
        boom = self._propfind(BASIS, "<d:current-user-principal/>", 0)
        href = boom.find(".//d:current-user-principal/d:href", NS)
        if href is None:
            raise AgendaFout("Kon je iCloud-account niet vinden (geen principal).")
        principal = urllib.parse.urljoin(BASIS, href.text.strip())
        boom = self._propfind(principal, "<c:calendar-home-set/>", 0)
        href = boom.find(".//c:calendar-home-set/d:href", NS)
        if href is None:
            raise AgendaFout("Kon de map met je iCloud-agenda's niet vinden.")
        self._home = urllib.parse.urljoin(principal, href.text.strip())
        if not self._home.endswith("/"):
            self._home += "/"
        return self._home

    def agendas(self):
        """Geeft {naam: url} van alle agenda's waarin afspraken kunnen."""
        home = self.home()
        boom = self._propfind(home, "<d:displayname/><d:resourcetype/>"
                                    "<c:supported-calendar-component-set/>", 1)
        resultaat = {}
        for antwoord in boom.findall("d:response", NS):
            href = antwoord.find("d:href", NS)
            if href is None or antwoord.find(".//d:resourcetype/c:calendar", NS) is None:
                continue
            soorten = [c.get("name") for c in antwoord.findall(".//c:supported-calendar-component-set/c:comp", NS)]
            if soorten and "VEVENT" not in soorten:
                continue  # bv. een lijst met herinneringen
            naam = antwoord.find(".//d:displayname", NS)
            naam = (naam.text or "").strip() if naam is not None else ""
            resultaat[naam] = urllib.parse.urljoin(home, href.text.strip())
        return resultaat

    def zoek(self, naam):
        for bestaand, url in self.agendas().items():
            if bestaand.lower() == naam.lower():
                return url
        return None

    def maak(self, naam):
        url = self.home() + str(uuid.uuid4()).upper() + "/"
        naam_xml = naam.replace("&", "&amp;").replace("<", "&lt;")
        body = ('<?xml version="1.0" encoding="utf-8"?><c:mkcalendar xmlns:d="DAV:" '
                'xmlns:c="urn:ietf:params:xml:ns:caldav"><d:set><d:prop>'
                f"<d:displayname>{naam_xml}</d:displayname>"
                '<c:supported-calendar-component-set><c:comp name="VEVENT"/>'
                "</c:supported-calendar-component-set></d:prop></d:set></c:mkcalendar>")
        status, antwoord = self._vraag("MKCALENDAR", url, body)
        if status not in (200, 201):
            raise AgendaFout(f"Kon agenda '{naam}' niet aanmaken (status {status}): {antwoord[:200]!r}")
        return url

    def zet(self, agenda_url, bestand, ics, overschrijven=False):
        """Zet een afspraak in de agenda. Geeft False als ze er al stond."""
        extra = {"Content-Type": "text/calendar; charset=utf-8"}
        if not overschrijven:
            extra["If-None-Match"] = "*"
        status, antwoord = self._vraag("PUT", agenda_url + bestand, ics, extra=extra)
        if status == 412:
            return False
        if status not in (200, 201, 204):
            raise AgendaFout(f"Kon afspraak niet opslaan (status {status}): {antwoord[:200]!r}")
        return True

    def verwijder(self, agenda_url, bestand):
        status, _ = self._vraag("DELETE", agenda_url + bestand)
        return status in (200, 204, 404)
