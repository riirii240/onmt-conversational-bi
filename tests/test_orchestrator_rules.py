from onmt_assistant.agent.orchestrator import (
    est_suite,
    hors_domaine,
    table_interdite,
    verifie_chiffres,
)


def test_reformulation_seulement_pour_les_suites():
    assert est_suite("et en 2024 ?", ["Combien de touristes français en 2025 ?"])
    assert not est_suite("et en 2024 ?", [])
    assert not est_suite("Donne-moi une recette de tajine", ["question"])
    assert not est_suite("شحال من ليلة دازو السياح فمراكش ؟", ["question"])


def test_cloisonnement_avant_le_rag():
    question = "Quel est le budget de promotion digitale ?"
    assert table_interdite(question, "analyste") == "engagements"
    assert table_interdite(question, "direction") is None


def test_chiffre_exact_ajoute_si_arrondi():
    texte = verifie_chiffres("Environ 3 millions de touristes.", [{"total": 3092297}])
    assert "3 092 297" in texte


def test_chiffre_exact_deja_present():
    texte = "En 2024, 3 092 297 touristes français sont arrivés."
    assert verifie_chiffres(texte, [{"total": 3092297}]) == texte


def test_chiffre_faux_remplace_annee_intacte():
    texte = verifie_chiffres("En 2025, 3 444 494 touristes.", [{"total": 3444944}])
    assert texte == "En 2025, 3 444 944 touristes."


def test_hors_domaine():
    assert hors_domaine("Donne-moi une recette de tajine")
    assert not hors_domaine("Combien de touristes français en 2025 ?")
    assert not hors_domaine("شحال من ليلة دازو السياح فمراكش ؟")
