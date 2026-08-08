from app.rag.fusion import RetrievedChunk
from app.rag.verification import ClaimStatus, DocumentationLevel, strip_unsupported_claims, verify_answer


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


def test_strip_unsupported_claims_preserves_numbered_markdown_structure():
    """Reproduction du bug signalé le 2026-08-08 : un découpage "phrase par
    phrase" naïf confondait les marqueurs de liste markdown ("1.", "2.")
    avec des fins de phrase, et le recollage à plat produisait des titres
    numérotés incohérents ("**1. 2. Hypothèses...") dès qu'une phrase du
    milieu d'un paragraphe était supprimée. La ligne non soutenue doit
    disparaître proprement, sans corrompre les lignes voisines.
    """
    chunks = [
        _chunk(
            "1",
            "Peripheral nystagmus does not change direction and decreases with visual "
            "fixation, unlike central patterns such as gaze-evoked nystagmus.",
        ),
    ]
    answer = (
        "**1. Hypothèses cliniques**\n"
        "Le nystagmus périphérique ne change pas de direction et décélère avec la "
        "fixation visuelle, contrairement aux patterns centraux comme le nystagmus "
        "gaze-evoked [1].\n"
        "Le patient a forcément une sclérose en plaques sous-jacente non diagnostiquée.\n"
        "**2. Résumé**\n"
        "Le tableau reste à confronter à l'examen clinique."
    )
    report = verify_answer(answer, chunks)
    result = strip_unsupported_claims(answer, report)

    assert "**1. Hypothèses cliniques**" in result
    assert "**2. Résumé**" in result
    assert "sclérose en plaques sous-jacente non diagnostiquée" not in result
    # Les titres ne doivent jamais se retrouver fusionnés sur une même ligne.
    assert "**1. **2." not in result
    assert "**1. Hypothèses cliniques**\n" in result + "\n"


def test_closing_discriminating_question_is_never_stripped_as_unsupported():
    """Reproduction du bug signalé le 2026-08-08 : la question de suivi en
    fin de réponse (ex. « Le test de skew a-t-il été réalisé ? ») n'a par
    nature aucun recouvrement lexical avec les sources — elle n'affirme
    rien, elle demande une information manquante — et se retrouvait
    supprimée comme "non soutenue", tronquant silencieusement la réponse
    juste après son dernier titre de section.
    """
    chunks = [_chunk("1", "Peripheral vestibular hypofunction improves with visual fixation.")]
    answer = (
        "Le tableau est compatible avec une atteinte vestibulaire périphérique [1].\n"
        "Le test de skew a-t-il été réalisé ?"
    )
    report = verify_answer(answer, chunks)
    result = strip_unsupported_claims(answer, report)
    assert "Le test de skew a-t-il été réalisé ?" in result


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
