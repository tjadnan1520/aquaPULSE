def items(client):
    return {i["dma_id"]: i for i in client.get("/api/queue").json()["items"]}


def test_baseline_ranking_and_health(client):
    queue = client.get("/api/queue").json()["items"]
    assert queue[0]["dma_id"] == "DMA-GUL-014"
    assert queue[1]["dma_id"] == "DMA-MDP-007"
    assert all(i["assignment"]["auto_dispatch"] is False for i in queue)
    assert client.get("/health").json()["status"] == "ok"


def test_invalid_rows_are_rejected_with_reasons(client):
    rejected = [r for r in client.get("/api/ingest/rejections").json() if r["source"] == "invalid_ingest.csv"]
    assert len(rejected) == 6
    assert all(r["reason"] for r in rejected)


def test_ground_truth_never_reaches_the_api(client):
    assert "ground_truth" not in client.get("/api/dmas/DMA-GUL-014").text


def test_scenario_a_billing_artifact(client):
    client.post("/api/scenarios/a")
    item = items(client)["DMA-JTR-002"]
    assert "billing_artifact" in item["patterns"]
    assert item["recommended_action"] == "meter_audit"
    assert item["review_required"]


def test_scenario_b_report_flood_is_verification_first(client):
    client.post("/api/scenarios/b")
    item = items(client)["DMA-DHN-003"]
    evidence = item["roles"]["reports"]["evidence"]
    assert evidence["raw_reports"] == 10
    assert evidence["unique_reports"] < evidence["raw_reports"]
    assert item["recommended_action"] == "field_verification"
    assert item["confidence"] < 0.6 and item["review_required"]
    assert item["rank"] > 2


def test_scenario_c_stale_feed_degrades_safely(client):
    before = client.get("/api/dmas/DMA-GUL-014").json()["series"][-1]
    client.post("/api/scenarios/c")
    current = items(client)
    for dma in ("DMA-GUL-014", "DMA-MDP-007"):
        assert current[dma]["confidence"] <= 0.5
        assert current[dma]["review_required"]
        assert current[dma]["caveat"]
    after = client.get("/api/dmas/DMA-GUL-014").json()["series"][-1]
    assert after["ts"] == before["ts"]
    assert after["night_flow_kl_h"] == before["night_flow_kl_h"]
    assert "stale" in after["data_quality_flags"]
    assert client.get("/health").json()["status"] == "degraded"


def test_scenario_d_two_causes(client):
    client.post("/api/scenarios/d")
    patterns = items(client)["DMA-MDP-007"]["patterns"]
    assert "demand_surge" in patterns
    assert "night_flow_and_loss_rise" in patterns


def test_scenario_e_closes_case_and_reranks(client):
    case = client.post("/api/cases", json={"dma_id": "DMA-GUL-014", "owner": "crew_lead_night"}).json()
    client.post("/api/scenarios/e")
    closed = client.get("/api/cases").json()[0]
    assert closed["id"] == case["id"] and closed["status"] == "resolved"
    assert closed["owner"] == "crew_lead_night"
    last = client.get(f"/api/cases/{case['id']}/audit").json()[-1]
    assert last["details"]["resolution_code"] == "leak_repaired"
    assert last["details"]["closed_at"] and last["details"]["notes"]
    assert items(client)["DMA-GUL-014"]["rank"] > 1


def test_case_workflow_rules(client):
    case = client.post("/api/cases", json={"dma_id": "DMA-MDP-007", "owner": "zone_engineer"}).json()
    url = f"/api/cases/{case['id']}/transition"
    assert client.post(url, json={"to_status": "resolved", "actor": "op"}).status_code == 409
    for status in ("acknowledged", "in_progress", "escalated", "assigned"):
        assert client.post(url, json={"to_status": status, "actor": "op"}).status_code == 200
    assert client.post("/api/cases", json={"dma_id": "DMA-MDP-007", "owner": "x2"}).status_code == 409
    assert len(client.get(f"/api/cases/{case['id']}/audit").json()) == 5


def test_one_role_down_and_fallback(client):
    client.post("/api/admin/roles/hydraulic", json={"enabled": False})
    item = items(client)["DMA-GUL-014"]
    assert not item["roles"]["hydraulic"]["available"] and item["review_required"]
    assert any("Gap" in c for c in item["conflicts"])
    client.post("/api/admin/roles/fusion", json={"enabled": False})
    item = items(client)["DMA-GUL-014"]
    assert item["ranker"] == "fallback" and item["review_required"]
    assert item["assignment"]["crew_id"] is None


def test_api_ingest_rejects_bad_input(client):
    bad = "dma_id,ts,metered_consumption_kl,night_flow_kl_h,inflow_kl,data_quality_flags\nDMA-XXX,bad,1,1,1,ok\n"
    body = client.post("/api/ingest/metrics", content=bad).json()
    assert body["accepted"] == 0 and len(body["rejected"]) == 1
    assert client.post("/api/ingest/metrics", content="").status_code == 422


def test_false_positive_is_recorded_in_audit(client):
    case = client.post("/api/cases", json={"dma_id": "DMA-GUL-014", "owner": "nrw_analyst"}).json()
    url = f"/api/cases/{case['id']}/transition"
    early = {"to_status": "acknowledged", "actor": "op", "outcome": "false_positive"}
    assert client.post(url, json=early).status_code == 409
    client.post(url, json={"to_status": "acknowledged", "actor": "op"})
    client.post(url, json={"to_status": "in_progress", "actor": "op"})
    client.post(url, json={"to_status": "resolved", "actor": "op", "outcome": "false_positive"})
    assert client.get(f"/api/cases/{case['id']}/audit").json()[-1]["details"]["outcome"] == "false_positive"


def test_replaying_closure_twice_adds_nothing(client):
    client.post("/api/scenarios/e")
    first = len(client.get("/api/audit/export").json())
    client.post("/api/scenarios/e")
    assert len(client.get("/api/audit/export").json()) == first


def test_loss_band_and_stale_caveat(client):
    assert any("kL/day (needs verification)" in line for line in items(client)["DMA-GUL-014"]["evidence_lines"])
    client.post("/api/scenarios/c")
    assert "frozen at 14:32Z" in items(client)["DMA-GUL-014"]["caveat"]


def test_late_metrics_never_show_high_confidence(client):
    client.post("/api/scenarios/d")
    item = items(client)["DMA-GUL-014"]
    assert item["confidence"] <= 0.5 and item["review_required"]
    assert any("late" in c for c in item["conflicts"])
    assert items(client)["DMA-MDP-007"]["confidence"] > 0.5


def test_flagged_metrics_lower_confidence(client):
    header = "dma_id,ts,metered_consumption_kl,night_flow_kl_h,inflow_kl,data_quality_flags\n"
    client.post("/api/ingest/metrics", content=header + "DMA-GUL-014,2025-12-01T00:00:00Z,706,21.5,778,stale\n")
    item = items(client)["DMA-GUL-014"]
    assert item["confidence"] <= 0.5 and item["review_required"]


def test_quiet_area_alert_does_not_claim_a_problem(client):
    quiet = [i for i in items(client).values() if i["recommended_action"] == "monitor"][0]
    assert "ধরা পড়েনি" in quiet["bangla_alert"]


def test_reassign_changes_owner(client):
    case = client.post("/api/cases", json={"dma_id": "DMA-GUL-014", "owner": "first_owner"}).json()
    url = f"/api/cases/{case['id']}/transition"
    client.post(url, json={"to_status": "escalated", "actor": "op"})
    moved = client.post(url, json={"to_status": "assigned", "actor": "op", "owner": "second_owner"}).json()
    assert moved["owner"] == "second_owner"
