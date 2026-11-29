from datetime import date

from fastapi.testclient import TestClient

from nutriliser.api import create_app
from nutriliser.edge.agent import EdgeAgent
from nutriliser.models import ApplicationRecord


def test_edge_offline_buffer_and_sync(ws, tmp_path):
    agent = EdgeAgent(str(tmp_path / "edge.db"), ws.engine, ws.parcels, capacity=5)
    for i in range(8):
        agent.log_telemetry("P-001", {"i": i})
    rec = ApplicationRecord(parcel_id="P-001", season=2027, applied_on=date(2027, 2, 10), fertiliser="slurry",
                            fertiliser_class="liquid_organic", quantity=20, unit="m3", n_kg_ha=70)
    local = agent.log_application(rec)
    assert local[0].outcome.value == "block"                     # checked offline with the cached pack
    assert agent.pending() == 5                                  # ring buffer kept capacity, record retained
    calls = []
    offline_after = 2
    def publish(topic, body):
        calls.append(topic)
        return len(calls) <= offline_after                        # connection drops after two messages
    assert agent.sync(publish) == 2 and agent.pending() == 3       # nothing lost
    assert agent.sync(lambda t, b: True) == 3 and agent.pending() == 0


def test_api_consent_and_records():
    c = TestClient(create_app())
    assert c.get("/parcels/P-001/plan", headers={"X-Requester": "advisor:A1"}).status_code == 403
    r = c.post("/shares", headers={"X-Requester": "farmer:H1"}, json={
        "id": "g1", "grantor": "farmer:H1", "recipient": "advisor:A1", "purpose": "advice",
        "expires_at": "2099-01-01T00:00:00Z", "scope": {"resource_types": ["plan", "records"]}})
    assert r.status_code == 200 and r.json()["odrl"]["assignee"] == "advisor:A1"
    plan = c.get("/parcels/P-001/plan", headers={"X-Requester": "advisor:A1"}).json()
    assert plan["basis"] == "external recommendation" and plan["season_checks"][0]["outcome"] == "obligation"
    rec = c.post("/records", headers={"X-Requester": "farmer:H1"}, json={
        "parcel_id": "P-001", "season": 2027, "applied_on": "2027-03-15", "fertiliser": "CAN 27%",
        "fertiliser_class": "mineral_n", "quantity": 200, "unit": "kg", "n_kg_ha": 54})
    assert rec.json()["checks"][0]["outcome"] == "pass"
    assert c.get("/ledger/verify").json()["intact"]
    c.delete("/shares/g1", headers={"X-Requester": "farmer:H1"})
    assert c.get("/parcels/P-001/records", headers={"X-Requester": "advisor:A1"}).status_code == 403
