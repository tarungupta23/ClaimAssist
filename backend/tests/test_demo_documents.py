import shutil

from tools.claims import SAMPLES, complete, run


def test_demo_documents():
    cases = run()
    assert [(c["invoice"], c["reduction"], c["eligible"], c["flags"]) for c in cases] == [
        ("8100.00", "0.00", "8100.00", []),
        ("13500.00", "1500.00", "12000.00", []),
        ("8300.00", "0.00", None, ["request_mismatch"]),
    ]
    assert cases[2]["fields"]["requested"] == "9000.00"
    assert all(c["duration_minutes"] == 1560 for c in cases)


def test_missing_summary(tmp_path):
    for kind in ("claim_form", "hospital_bill"):
        shutil.copy(SAMPLES/"claims"/"DEMO-001"/(kind+".pdf"), tmp_path)
    assert not complete(tmp_path)
