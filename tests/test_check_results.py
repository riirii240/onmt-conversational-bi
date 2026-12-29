import importlib.util
from pathlib import Path

CHEMIN = Path(__file__).resolve().parents[1] / "performance" / "check_results.py"
spec = importlib.util.spec_from_file_location("check_results", CHEMIN)
check_results = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_results)


def jtl(tmp_path, lignes):
    fichier = tmp_path / "results.jtl"
    contenu = ["timeStamp,elapsed,label,responseCode,success"]
    contenu += [f"0,{duree},POST /chat,200,{succes}" for duree, succes in lignes]
    fichier.write_text("\n".join(contenu), encoding="utf-8")
    return fichier


def test_performances_valides(tmp_path, monkeypatch):
    monkeypatch.delenv("MAX_P95_MS", raising=False)
    fichier = jtl(tmp_path, [(100, "true")] * 100)
    assert check_results.analyser(fichier) == (100, 0.0, 100)
    assert check_results.main(["x", str(fichier)]) == 0


def test_echec_si_p95_ou_erreurs_trop_eleves(tmp_path, monkeypatch):
    lent = jtl(tmp_path, [(100, "true")] * 90 + [(900, "true")] * 10)
    assert check_results.main(["x", str(lent)]) == 1
    erreurs = jtl(tmp_path, [(50, "true")] * 95 + [(50, "false")] * 5)
    assert check_results.main(["x", str(erreurs)]) == 1
    monkeypatch.setenv("MAX_P95_MS", "10")  # expérimentation : seuil trop strict
    assert check_results.main(["x", str(jtl(tmp_path, [(50, "true")] * 10))]) == 1
