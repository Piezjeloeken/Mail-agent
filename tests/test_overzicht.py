from mail_agent import overzicht
from tests.test_mailbox import NepImap


def test_overzicht_leest_alleen(monkeypatch, tmp_path):
    conn = NepImap()
    conn.list = lambda: ("OK", [b'(\\All) "/" "[Gmail]/All Mail"'])
    conn.logout = lambda: None
    geselecteerd = []
    conn.select = lambda naam, readonly=False: (geselecteerd.append((naam, readonly)), ("OK", [b"2"]))[1]
    berichten = []
    monkeypatch.setattr(overzicht.mailbox, "verbind", lambda *a: conn)
    monkeypatch.setattr(overzicht.telegram, "stuur", lambda t, c, tekst: berichten.append(tekst))
    csv_pad = tmp_path / "o.csv"
    fouten = overzicht.main([("Gmail", "gmail", "ik@gmail.com", "pw")], "t", "1", 365, csv_pad)
    assert fouten == 0
    assert all(ro for _, ro in geselecteerd)
    assert not any(c[0] in ("STORE", "MOVE", "COPY") for c in conn.calls)
    assert "1 belangrijk" in berichten[0] and "Hallo" in berichten[0]
    assert "Hallo" in csv_pad.read_text()
