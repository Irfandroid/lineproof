from lineproof.registry import evaluate_promotion, sha256_file, write_registry


def test_sha256_file(tmp_path):
    p = tmp_path / "a.bin"
    p.write_bytes(b"lineproof")
    digest = sha256_file(p)
    assert len(digest) == 64
    assert digest == sha256_file(p)


def test_promotion_gate_accepts_improvement_and_rejects_regression():
    champion = {"metrics": {"log_loss": 1.00, "ece": 0.04}}
    better = {"metrics": {"log_loss": 0.99, "ece": 0.045}}
    worse = {"metrics": {"log_loss": 1.02, "ece": 0.04}}
    too_miscalibrated = {"metrics": {"log_loss": 0.98, "ece": 0.09}}
    assert evaluate_promotion(better, champion)["promote"] is True
    assert evaluate_promotion(worse, champion)["promote"] is False
    assert evaluate_promotion(too_miscalibrated, champion)["promote"] is False
    assert evaluate_promotion(better, None)["promote"] is True


def test_write_registry_marks_only_one_champion(tmp_path):
    idx = tmp_path / "registry" / "index.json"
    write_registry(idx, {"version": "v1", "metrics": {"log_loss": 1.0, "ece": 0.03}}, status="champion")
    data = write_registry(idx, {"version": "v2", "metrics": {"log_loss": 0.98, "ece": 0.03}}, status="champion")
    champs = [m for m in data["models"] if m["status"] == "champion"]
    assert len(champs) == 1 and champs[0]["version"] == "v2"
    assert any(m["version"] == "v1" and m["status"] == "archived" for m in data["models"])


def test_failed_revalidation_of_same_version_keeps_incumbent_champion(tmp_path):
    idx = tmp_path / "registry" / "index.json"
    original = {"version": "v1", "metrics": {"log_loss": 1.0078, "ece": 0.0208}, "artifact_sha256": "abc"}
    write_registry(idx, original, status="champion")
    failed = {
        "version": "v1", "metrics": {"log_loss": 1.0079, "ece": 0.02}, "artifact_sha256": "new",
        "gate": {"promote": False, "reasons": ["log_loss regressed"]},
    }
    data = write_registry(idx, failed, status="challenger")
    champs = [m for m in data["models"] if m["status"] == "champion"]
    assert len(champs) == 1
    assert champs[0]["version"] == "v1"
    assert champs[0]["artifact_sha256"] == "abc"
    assert champs[0]["metrics"]["log_loss"] == 1.0078
    assert champs[0]["last_revalidation"]["gate"]["promote"] is False
