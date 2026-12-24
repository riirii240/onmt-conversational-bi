import pytest

from onmt_assistant.nlu.language import detect_language


@pytest.mark.parametrize(
    "question, attendu",
    [
        ("Combien de touristes français sont arrivés en 2025 ?", "fr"),
        ("Quelle ville accueille le plus de nuitées ?", "fr"),
        ("How many tourists visited Marrakech last year?", "en"),
        ("¿Cuántos turistas llegaron a Marruecos en 2025?", "es"),
        ("كم عدد السياح الذين زاروا مراكش في سنة 2025؟", "ar"),
        ("شحال من سائح جا لمراكش ؟", "darija"),
        ("واش كاين معطيات على فاس ؟", "darija"),
        ("chhal dyal touristes jaw f 2025 ?", "darija_latin"),
        ("wach kayna chi data 3la agadir", "darija_latin"),
    ],
)
def test_detection(question, attendu):
    assert detect_language(question).code == attendu


def test_consigne_de_reponse():
    langue = detect_language("شحال من سائح ؟")
    assert "darija" in langue.consigne and "arabes" in langue.consigne


def test_texte_vide_ou_chiffres():
    assert detect_language("").code == "fr"
    assert detect_language("2025 ?").code == "fr"
