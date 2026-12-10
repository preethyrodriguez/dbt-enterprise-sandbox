import json
import sys
from pathlib import Path

target = Path(sys.argv[1] if len(sys.argv) > 1 else "target")

manifest = json.loads(
    (target / "manifest.json").read_text()
)

run_results = json.loads(
    (target / "run_results.json").read_text()
)

expected_models = {
    node_id
    for node_id, node in manifest["nodes"].items()
    if node["resource_type"] == "model"
}

expected_tests = {
    node_id
    for node_id, node in manifest["nodes"].items()
    if node["resource_type"] == "test"
}

results = run_results["results"]

successful_models = {
    r["unique_id"]
    for r in results
    if r["unique_id"].startswith("model.")
    and r["status"] == "success"
}

successful_tests = {
    r["unique_id"]
    for r in results
    if r["unique_id"].startswith("test.")
    and r["status"] == "pass"
}

assert expected_models, "Manifest contains no models"
assert expected_tests, "Manifest contains no tests"

assert successful_models == expected_models, (
    "Not all expected models were deployed"
)

assert successful_tests == expected_tests, (
    "Not all expected tests passed"
)

assert all(
    r["status"] in ("success", "pass")
    for r in results
), "Deployment contains unsuccessful results"

print("====================================")
print("DEPLOYMENT VALIDATED")
print(f"Models deployed: {len(successful_models)}")
print(f"Tests passed: {len(successful_tests)}")
print("Manifest approved for publication")
print("====================================")
