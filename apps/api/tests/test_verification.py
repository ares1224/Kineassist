from app.rag.fusion import RetrievedChunk
from app.rag.verification import ClaimStatus, DocumentationLevel, verify_answer


def _chunk(cid: str, content: str) -> RetrievedChunk:
    return RetrievedChunk(chunk_id=cid, document_id="doc-1", document_title="Doc", content=content)


def test_supported_claim_is_marked_supported():
    chunks = [
        _chunk(
            "1",
            "La recommandation HAS indique que la rééducation active précoce est bénéfique "
            "dans la tendinopathie de la coiffe des rotateurs sans rupture transfixiante.",
        )
    ]
    answer = (
        "La rééducation active précoce est bénéfique dans la tendinopathie de la coiffe "
        "des rotateurs sans rupture transfixiante selon la source citée."
    )
    report = verify_answer(answer, chunks)
    assert report.documentation_level in (DocumentationLevel.SOLID, DocumentationLevel.PARTIAL)
    assert report.unsupported_count == 0


def test_fully_unrelated_claim_is_unsupported_and_insufficient():
    chunks = [_chunk("1", "La marche nordique améliore la capacité cardio-respiratoire.")]
    answer = "Le traitement chirurgical du canal carpien nécessite une anesthésie locale spécifique."
    report = verify_answer(answer, chunks)
    assert report.unsupported_count >= 1
    assert report.documentation_level == DocumentationLevel.INSUFFICIENT


def test_non_clinical_question_sentence_is_not_counted_as_unsupported():
    chunks = [_chunk("1", "contenu quelconque")]
    answer = "Pouvez-vous préciser depuis quand la douleur a évolué ?"
    report = verify_answer(answer, chunks)
    assert report.unsupported_count == 0


def test_forbidden_absolute_language_is_detected():
    chunks = [_chunk("1", "contenu")]
    answer = "Il s'agit certainement d'une tendinite."
    report = verify_answer(answer, chunks)
    assert report.has_forbidden_absolute_language


def test_citation_referencing_nonexistent_passage_is_rejected():
    """Section 20/24 : une citation qui ne correspond à aucun passage
    réellement récupéré (numéro fabriqué ou hors bornes) doit invalider
    l'affirmation, même si le texte a par ailleurs un recouvrement lexical
    plausible avec un vrai passage.
    """
    chunks = [
        _chunk(
            "1",
            "La rééducation active précoce est bénéfique dans la tendinopathie de la "
            "coiffe des rotateurs.",
        )
    ]
    answer = (
        "La rééducation active précoce est bénéfique dans la tendinopathie de la coiffe "
        "des rotateurs [3]."
    )
    report = verify_answer(answer, chunks)
    assert report.citation_missing_count == 1
    assert report.claims[0].status == ClaimStatus.CITATION_MISSING
    assert report.documentation_level == DocumentationLevel.INSUFFICIENT


def test_faithful_french_translation_of_english_source_is_not_stripped():
    """Section 13 : Groq doit traduire fidèlement une source anglaise en
    français naturel. Le recouvrement lexical mot-à-mot entre le français
    généré et l'anglais de la source est quasi nul par construction — ce
    n'est pas un signe d'hallucination tant que la citation vers le
    passage réellement récupéré est en bornes. Sans ce garde-fou, toute
    traduction correcte serait supprimée comme « non soutenue ».
    """
    chunks = [
        _chunk(
            "1",
            "Vestibular rehabilitation therapy is recommended for patients with unilateral "
            "peripheral vestibular hypofunction to promote central compensation.",
        )
    ]
    answer = (
        "Une rééducation vestibulaire active est documentée pour favoriser la compensation "
        "centrale dans ce contexte [1]."
    )
    report = verify_answer(answer, chunks)
    assert report.unsupported_count == 0
    assert report.citation_missing_count == 0
    assert report.claims[0].status == ClaimStatus.PARTIALLY_SUPPORTED
    assert report.documentation_level != DocumentationLevel.INSUFFICIENT


def test_citation_referencing_real_passage_is_not_flagged_as_missing():
    chunks = [
        _chunk(
            "1",
            "La rééducation active précoce est bénéfique dans la tendinopathie de la "
            "coiffe des rotateurs.",
        )
    ]
    answer = (
        "La rééducation active précoce est bénéfique dans la tendinopathie de la coiffe "
        "des rotateurs [1]."
    )
    report = verify_answer(answer, chunks)
    assert report.citation_missing_count == 0
