from app.taxonomy import ALL_TERMS, classify_document, term_by_id
from app.taxonomy.vestibular import VESTIBULAR_TERMS


def test_taxonomy_has_no_duplicate_ids():
    ids = [t.id for t in ALL_TERMS]
    assert len(ids) == len(set(ids))


def test_vestibular_pathology_classified_as_vestibular_priority():
    result = classify_document(
        "Vestibular rehabilitation for unilateral vestibular hypofunction: a systematic review",
        "Patients with unilateral vestibular hypofunction benefit from gaze stabilization exercises.",
    )
    assert result.specialty == "vestibular"
    assert result.vestibular_priority is True
    assert "uvh" in result.matched_term_ids


def test_musculoskeletal_document_not_tagged_vestibular_priority():
    result = classify_document(
        "Effects of exercise on knee osteoarthritis: A systematic review",
        "Knee osteoarthritis is the most common joint disease.",
    )
    assert result.specialty == "musculoskeletal"
    assert result.vestibular_priority is False


def test_neurology_document_classified_as_neurology():
    result = classify_document(
        "Stroke rehabilitation and gait training outcomes",
        "Task-oriented practice improves gait disorders after stroke.",
    )
    assert result.specialty == "neurology"
    assert "stroke" in result.matched_term_ids


def test_unrelated_text_falls_back_to_general():
    result = classify_document("A completely unrelated title about cooking recipes", "")
    assert result.specialty == "general"
    assert result.subspecialty is None
    assert result.matched_term_ids == ()


def test_acute_vestibular_syndrome_flagged_as_red_flag_term():
    term = term_by_id("acute_vestibular_syndrome")
    assert term is not None
    assert term.is_red_flag is True
    result = classify_document("Acute vestibular syndrome: distinguishing central from peripheral causes")
    assert "acute_vestibular_syndrome" in result.matched_red_flags


def test_vppb_posterior_and_horizontal_are_distinct_terms():
    """Le système ne doit pas fusionner des variantes différentes du VPPB
    (section 33 du cahier des charges)."""
    posterior = classify_document("Posterior canal BPPV: diagnosis and treatment with the Epley maneuver")
    horizontal = classify_document("Horizontal canal BPPV: the barbecue roll maneuver")
    assert "vppb_posterior" in posterior.matched_term_ids
    assert "vppb_horizontal" not in posterior.matched_term_ids
    assert "vppb_horizontal" in horizontal.matched_term_ids
    assert "vppb_posterior" not in horizontal.matched_term_ids


def test_all_vestibular_terms_have_bilingual_keywords():
    for term in VESTIBULAR_TERMS:
        assert term.label_fr
        assert term.label_en
