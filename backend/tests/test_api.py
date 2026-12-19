import gzip
import json


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok", "database": True}


def test_meta(client):
    d = client.get("/api/meta").json()
    assert d["last_refresh"]["status"] == "success"
    assert d["counts"]["elements"] > 0


def test_catalog_payload_and_etag(client):
    r = client.get("/api/catalog", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    d = r.json()  # httpx transparently decompresses
    assert d["count"] == len(d["rows"]) > 100
    assert d["fields"][0] == "id" and "lookups" in d
    row = dict(zip(d["fields"], d["rows"][0], strict=True))
    assert d["lookups"]["cat"][row["cat"]]
    etag = r.headers["etag"]
    r2 = client.get("/api/catalog", headers={"If-None-Match": etag})
    assert r2.status_code == 304


def test_catalog_uncompressed_when_not_accepted(client):
    r = client.get("/api/catalog", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in r.headers
    json.loads(r.content)


def test_search_and_object_detail(client):
    d = client.get("/api/catalog/search", params={"q": "ISS"}).json()
    assert any(row["norad_id"] == 25544 for row in d["rows"])
    obj = client.get("/api/objects/25544").json()
    assert obj["derived"]["orbit_class"] == "LEO"
    assert -90 <= obj["now"]["lat"] <= 90
    assert client.get("/api/objects/123456789").status_code == 404


def test_ground_track(client):
    d = client.get("/api/objects/25544/track", params={"minutes": 30, "step_s": 60}).json()
    assert len(d["points"]) == 31


def test_passes_endpoint(client):
    r = client.get("/api/passes", params={"lat": 12.97, "lon": 77.59, "days": 2})
    assert r.status_code == 200
    d = r.json()
    assert d["object"]["norad_id"] == 25544
    assert d["passes"] and {"rise", "set", "visible", "path"} <= d["passes"][0].keys()
    assert client.get("/api/passes", params={"lat": 100, "lon": 0}).status_code == 422


def test_visible_passes_endpoint(client):
    d = client.get("/api/passes/visible", params={"lat": 12.97, "lon": 77.59, "hours": 24}).json()
    assert d["objects_considered"] > 0
    assert all(p["visible"] for p in d["passes"])
    phases = {t["phase"] for t in d["twilight"]}
    assert {"day", "civil", "night"} <= phases
    assert client.get("/api/passes/visible", params={"lat": 0, "lon": 0, "hours": 999}).status_code == 422


def test_bright_objects(client):
    names = [o["name"] for o in client.get("/api/passes/bright").json()["objects"]]
    assert "ISS (ZARYA)" in names


def test_stats(client):
    r = client.get("/api/stats", headers={"Accept-Encoding": "gzip"})
    d = r.json()
    for key in ("summary", "launches_by_year", "orbit_crowding", "starlink_growth", "population_over_time"):
        assert key in d


def test_ml_endpoints(client):
    m = client.get("/api/ml/metrics").json()
    assert m["version"] and "model_comparison" in m
    p = client.post(
        "/api/ml/predict", json={"inclination": 98.6, "apogee_km": 900, "perigee_km": 800, "size": "small"}
    ).json()
    assert p["predicted"] in ("working_satellite", "rocket_body", "debris")
    bad = client.post("/api/ml/predict", json={"inclination": 50, "apogee_km": 500, "perigee_km": 900})
    assert bad.status_code == 422
    ex = client.get("/api/ml/examples").json()["examples"]
    assert ex
    o = client.get(f"/api/ml/objects/{ex[0]['norad_id']}").json()
    assert o["truth"] is None or o["truth"] in ("working_satellite", "rocket_body", "debris")


def test_blob_is_really_gzip():
    from overhead.api.store import Blob

    b = Blob.of({"a": [1, 2, 3]})
    assert json.loads(gzip.decompress(b.gz)) == {"a": [1, 2, 3]}
