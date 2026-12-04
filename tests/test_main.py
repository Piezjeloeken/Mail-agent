import importlib

from tests.test_mailbox import NepImap

hoofd = importlib.import_module("mail_agent.__main__")


def _draai(monkeypatch, proef, staat):
    conn = NepImap()
    berichten = []
    monkeypatch.setattr(hoofd.mailbox, "verbind", lambda *a: conn)
    monkeypatch.setattr(conn, "logout", lambda: None, raising=False)
    monkeypatch.setattr(hoofd.telegram, "stuur", lambda t, c, tekst: berichten.append(tekst))
    hoofd.verwerk_account("Gmail", "gmail", "a", "b", "t", "1", staat, proef, 7, "Opgeruimd")
    return conn, berichten


def test_proefmodus_verplaatst_niets(monkeypatch):
    staat = {}
    conn, berichten = _draai(monkeypatch, True, staat)
    assert not any(c[0] == "MOVE" for c in conn.calls)
    assert len(berichten) == 1 and "zou ik opruimen" in berichten[0]
    assert len(staat["gmail"]) == 2
    # tweede keer: niets nieuws, dus geen berichten
    _, berichten = _draai(monkeypatch, True, staat)
    assert berichten == []


def test_echte_modus_ruimt_op(monkeypatch):
    conn, berichten = _draai(monkeypatch, False, {})
    assert ("MOVE", "12", "Opgeruimd") in conn.calls
    assert berichten == []  # de enige persoonlijke mail was al gelezen
