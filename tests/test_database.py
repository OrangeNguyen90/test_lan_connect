from lan_monitor.database import Database


def test_record_persists_device_and_observation(tmp_path) -> None:
    db = Database(tmp_path / "monitor.db")
    db.record("192.168.1.20", "online", 2.5)
    row = db.connection.execute("SELECT ip,state FROM devices").fetchone()
    count = db.connection.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
    db.close()
    assert row == ("192.168.1.20", "online")
    assert count == 1

def test_last_seen_survives_nonresponse_and_prune(tmp_path):
    db = Database(tmp_path / 'monitor.db')
    db.record('4.70.114.2', 'online', 1.0)
    seen = db.devices()[0][2]
    db.record('4.70.114.2', 'unresponsive')
    assert db.devices()[0][2] == seen
    assert len(db.history('4.70.114.2')) == 2
    with db.connection:
        db.connection.execute("UPDATE observations SET observed_at='2000-01-01 00:00:00'")
    db.prune()
    assert db.history('4.70.114.2') == []
    assert len(db.devices()) == 1
    db.close()
