from onmt_assistant.rag.glossary import Glossary
from onmt_assistant.semantic.layer import SemanticLayer


def make_glossary():
    return Glossary(SemanticLayer.load().kpis)


def test_acronyme_dans_une_phrase_en_darija():
    codes = [e.code for e in make_glossary().search("chhal ATI f Marrakech ?")]
    assert codes[0] == "ati"


def test_nom_complet():
    question = "Quel est le taux de croissance annuel moyen ?"
    codes = [e.code for e in make_glossary().search(question)]
    assert codes[0] == "tcam"


def test_synonyme():
    codes = [e.code for e in make_glossary().search("indice de herfindahl des marchés")]
    assert "icme" in codes


def test_aucun_kpi():
    assert make_glossary().context_for("bonjour") == "Aucun KPI spécifique."


def test_contexte_contient_la_formule():
    texte = make_glossary().context_for("donne moi la DMS")
    assert "DMS" in texte and "Formule" in texte
