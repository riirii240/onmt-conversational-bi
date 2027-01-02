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


# ---------- nouvelles règles : réponses directes, chiffres clés, anti-hallucination ----------
from onmt_assistant.agent.orchestrator import (  # noqa: E402
    EtapesLive,
    agent_par_mots,
    chiffres_cles,
    est_salutation,
    format_valeur,
    libelle,
    question_donnees,
    reponse_directe,
    retire_chiffres_inventes,
)

MOIS = [
    {"mois": "2025-01", "total_arrivees": 548287},
    {"mois": "2025-08", "total_arrivees": 1197559},
    {"mois": "2025-12", "total_arrivees": 770000},
]


def test_salutations():
    assert est_salutation("Bonjour")
    assert est_salutation("salam")
    assert not est_salutation("Bonjour, combien de touristes en 2025 ?")
    assert not est_salutation("")


def test_agent_par_mots():
    assert agent_par_mots({"budget"}, "marches") == "budget"
    assert agent_par_mots({"nuitées"}, "marches") == "saisonnalite"
    assert agent_par_mots({"france"}, "general") == "marches"
    assert agent_par_mots({"bonjour"}, "general") == "general"


def test_libelles_et_formats():
    assert libelle("total_arrivees") == "arrivées"
    assert libelle("taux_occupation_moyen") == "% de taux d'occupation"
    assert libelle("autre_colonne") == "autre colonne"
    assert format_valeur(3444944) == "3 444 944"
    assert format_valeur(62.456) == "62,5"


def test_reponse_directe():
    texte = reponse_directe(
        [{"total_arrivees": 3444944}], [{"qvd": "arrivees.qvd", "filtres": "marche = 'France'"}]
    )
    assert texte.startswith("Résultat : 3 444 944 arrivées.")
    assert "arrivees.qvd" in texte
    assert reponse_directe(MOIS, []) is None  # plusieurs lignes -> le LLM rédige
    assert reponse_directe([{"pays": "France"}], []) is None  # aucun nombre


def test_chiffres_cles_serie_temporelle():
    constat, autorises = chiffres_cles(MOIS)
    assert "Total : 2 515 846 arrivées." in constat
    assert "Maximum : 1 197 559 (2025-08)" in constat
    assert "Évolution entre 2025-01 et 2025-12" in constat
    assert 2515846 in autorises and 1197559 in autorises


def test_chiffres_cles_classement_et_taux():
    top = [{"marche": "MRE", "total": 9112953}, {"marche": "France", "total": 3444944}]
    assert "MRE représente 72,6 % du total." in chiffres_cles(top)[0]
    taux = [{"ville": "Agadir", "taux_occupation": 60.0}, {"ville": "Fes", "taux_occupation": 40.0}]
    assert "Moyenne : 50 % de taux d'occupation." in chiffres_cles(taux)[0]
    assert chiffres_cles([{"total": 1}])[0] == ""


def test_retire_les_chiffres_inventes():
    _, autorises = chiffres_cles(MOIS)
    texte = "1. Les arrivées s'élèvent à 3 092 297. Le pic est en août. Hypothèse : vacances."
    propre, retirees = retire_chiffres_inventes(texte, autorises)
    assert retirees == 1
    assert "3 092 297" not in propre and "pic est en août" in propre


def test_question_donnees_pour_une_analyse():
    q = question_donnees("Analyse les arrivées des MRE en 2025 et donne des recommandations")
    assert q.endswith("les arrivées des MRE en 2025")
    q = question_donnees("Pourquoi les nuitées à Fès sont faibles en novembre 2024 ?")
    assert "novembre" not in q and "Fès" in q


def test_etapes_live_previent_a_chaque_ajout():
    recues = []
    etapes = EtapesLive(recues.append)
    etapes.append("a")
    etapes += ["b", "c"]
    assert recues == ["a", "b", "c"] and list(etapes) == ["a", "b", "c"]


def test_memoire_sur_toute_la_conversation():
    from onmt_assistant.agent.orchestrator import memoire_conversation

    anciennes = ["Arrivées de la France en 2024 ?", "Et à Marrakech ?"] + ["question"] * 40
    attendu = "Contexte mémorisé : marché france, ville marrakech, année 2024"
    assert memoire_conversation(anciennes) == attendu
    assert memoire_conversation(["bonjour"]) == ""
