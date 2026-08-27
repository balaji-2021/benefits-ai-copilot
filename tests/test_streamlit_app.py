"""Streamlit integration tests for natural-language coverage questions."""

from pathlib import Path

from streamlit.testing.v1 import AppTest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_full_coverage_question_is_resolved_in_ui(monkeypatch) -> None:
    monkeypatch.chdir(PROJECT_ROOT)
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
    app.run()

    app.text_input[0].set_value("Is Ozempic covered?")
    app.button[0].click()
    app.run()

    assert not app.exception
    assert not app.warning
    rendered = [item.value for item in app.markdown]
    assert any(
        "**Coverage:** Covered" in item and "**Confidence:** 100%" in item
        for item in rendered
    )
    assert any(
        "**Prior authorization:** Yes" in item.value
        for item in app.markdown
    )


def test_treatment_comparison_routes_to_healthcare_professional(monkeypatch) -> None:
    monkeypatch.chdir(PROJECT_ROOT)
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
    app.run()

    app.text_input[0].set_value("Can I take Wegovy instead of Ozempic?")
    app.button[0].click()
    app.run()

    assert not app.exception
    warnings = [str(item.value) for item in app.warning]
    assert any("Healthcare Professional" in warning for warning in warnings)
    assert any(
        "**Coverage:** Unable to determine" in item.value
        for item in app.markdown
    )
    assert any(
        "Medical advice request is outside the prototype scope" in reason.value
        for reason in app.markdown
    )


def test_alternatives_question_leads_with_formulary_alternatives(monkeypatch) -> None:
    monkeypatch.chdir(PROJECT_ROOT)
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
    app.run()

    app.text_input[0].set_value(
        "What are the alternatives to Ozempic under my plan?"
    )
    app.button[0].click()
    app.run()

    assert not app.exception
    assert any(
        "Metformin |Jardiance |Farxiga | Victoza" in item.value
        for item in app.markdown
    )
    assert any(
        "the formulary lists these covered alternatives to Ozempic" in item.value
        for item in app.markdown
    )


def test_multiple_questions_render_as_ordered_conversation(monkeypatch) -> None:
    monkeypatch.chdir(PROJECT_ROOT)
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
    app.run()

    app.text_input[0].set_value("Is Ozempic covered?")
    app.button[0].click()
    app.run()
    app.text_input[0].set_value(
        "What are the alternatives under my plan?"
    )
    app.button[0].click()
    app.run()

    assert not app.exception
    assert len(app.chat_message) == 4
    rendered_text = [item.value for item in app.markdown]
    first_question = rendered_text.index("Is Ozempic covered?")
    second_question = rendered_text.index(
        "What are the alternatives under my plan?"
    )
    assert second_question < first_question
