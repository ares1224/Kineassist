from app.rag.fusion import RetrievedChunk
from app.rag.pipeline import build_safety_response, finalize_answer, prepare_context
from app.safety.red_flags import screen_text


def _chunk(cid: str, content: str, **kw) -> RetrievedChunk:
    kw.setdefault("document_title", "Doc")
    return RetrievedChunk(chunk_id=cid, document_id=f"doc-{cid}", content=content, **kw)


def test_prepare_context_blocks_high_risk_message():
    result = prepare_context("M. Dupont a mal à l'épaule.", history=[], candidates=[])
    assert result is None


def test_prepare_context_triggers_safety_and_skips_retrieval():
    text = "Lombalgie avec trouble sphinctérien depuis hier."
    candidates = [_chunk("1", "Contenu quelconque sur la lombalgie.")]
    result = prepare_context(text, history=[], candidates=candidates)
    assert result is not None
    assert result.safety.triggered
    assert result.passages == []


def test_prepare_context_abstains_without_relevant_candidates():
    text = "Douleur au genou depuis deux jours, pas de traumatisme."
    result = prepare_context(text, history=[], candidates=[])
    assert result is not None
    assert not result.safety.triggered
    assert result.abstain


def test_prepare_context_builds_prompt_with_relevant_passage():
    text = "Douleur antérieure de l'épaule en élévation depuis trois semaines."
    candidates = [
        _chunk(
            "1",
            "La douleur antérieure de l'épaule aggravée en élévation évoque un conflit "
            "sous-acromial ou une tendinopathie de la coiffe des rotateurs.",
        )
    ]
    result = prepare_context(text, history=[], candidates=candidates)
    assert result is not None
    assert not result.abstain
    assert result.user_prompt is not None
    assert "[1]" in result.user_prompt


def test_safety_response_mentions_urgency_and_guidance():
    screening = screen_text("Douleur thoracique brutale irradiant dans le bras gauche.")
    response = build_safety_response(screening)
    assert "vigilance" in response.content.lower() or "urgence" in response.content.lower()
    assert response.urgency in ("immediate", "urgent")


def test_finalize_answer_extracts_citations_for_used_references():
    passages = [
        _chunk(
            "1",
            "La rééducation précoce active est recommandée dans la tendinopathie de la "
            "coiffe des rotateurs selon la recommandation citée.",
            document_title="Recommandation Épaule",
        )
    ]
    raw_answer = (
        "La rééducation précoce active est recommandée dans la tendinopathie de la coiffe "
        "des rotateurs selon la recommandation citée [1]."
    )
    result = finalize_answer(raw_answer, passages)
    assert len(result.citations) == 1
    assert result.citations[0]["document_title"] == "Recommandation Épaule"


def test_finalize_answer_never_persists_empty_content():
    """Reproduction du bug « réponse invisible » (section 32) : si le
    fournisseur LLM renvoie un texte vide ou uniquement des espaces (ex.
    budget de génération épuisé par le raisonnement interne avant toute
    sortie visible), le message assistant ne doit jamais rester vide en
    base — un contenu d'abstention explicite doit être substitué.
    """
    passages = [_chunk("1", "La marche améliore la capacité cardio-respiratoire.")]
    for raw_answer in ("", "   ", "\n\n"):
        result = finalize_answer(raw_answer, passages)
        assert result.content.strip() != ""
        assert "suffisamment d'éléments fiables" in result.content
        assert result.citations == []


def test_finalize_answer_strips_unsupported_claims():
    passages = [_chunk("1", "La marche améliore la capacité cardio-respiratoire.")]
    raw_answer = "Le traitement chirurgical du canal carpien nécessite une anesthésie générale systématique."
    result = finalize_answer(raw_answer, passages)
    assert "canal carpien" not in result.content
    assert "suffisamment d'éléments fiables" in result.content


def test_finalize_answer_preserves_reported_fact_when_question_is_passed():
    """Reproduction du bug signalé le 2026-08-09 : `finalize_answer` doit
    transmettre la question du kiné à `verify_answer` pour qu'une phrase
    reflétant simplement ce qu'il a rapporté ne soit pas supprimée faute de
    recouvrement avec les sources documentaires.
    """
    passages = [_chunk("1", "Contenu documentaire sans rapport direct.")]
    question = "Vertige continu depuis plusieurs heures, nausées, difficulté à marcher."
    raw_answer = "Vertige continu depuis plusieurs heures, nausées, difficulté à marcher."
    result = finalize_answer(raw_answer, passages, question)
    assert "Vertige continu" in result.content


def test_finalize_answer_strips_fabricated_citation_number():
    """Une citation [n] hors bornes (aucun passage n) doit être traitée
    comme une source fabriquée et supprimée, jamais affichée telle quelle.
    """
    passages = [
        _chunk(
            "1",
            "La rééducation active précoce est recommandée dans la tendinopathie de la "
            "coiffe des rotateurs.",
        )
    ]
    raw_answer = (
        "La rééducation active précoce est recommandée dans la tendinopathie de la coiffe "
        "des rotateurs [5]."
    )
    result = finalize_answer(raw_answer, passages)
    assert "[5]" not in result.content
    assert result.citations == []
