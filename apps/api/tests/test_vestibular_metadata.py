"""Tests unitaires purs (aucune DB) : dérivation des métadonnées
vestibulaires fines (section 21) — jamais devinées, toujours issues des
termes taxonomiques déjà trouvés."""

from app.taxonomy import classify_document
from app.taxonomy.vestibular import derive_vestibular_metadata


def test_bppv_posterior_derives_canal_and_peripheral():
    result = classify_document("Posterior canal BPPV: diagnosis and treatment with the Epley maneuver")
    meta = derive_vestibular_metadata(result.matched_term_ids, result.matched_red_flags)
    assert meta.affected_canal == "posterior"
    assert meta.peripheral_or_central == "peripheral"
    assert meta.vestibular_category in {"pathology", "maneuver"}


def test_bppv_horizontal_derives_different_canal_than_posterior():
    result = classify_document("Horizontal canal BPPV: the barbecue roll maneuver")
    meta = derive_vestibular_metadata(result.matched_term_ids, result.matched_red_flags)
    assert meta.affected_canal == "horizontal"


def test_canalolithiasis_mechanism_derived_when_mentioned():
    result = classify_document("Canalolithiasis as the mechanism of posterior canal BPPV")
    meta = derive_vestibular_metadata(result.matched_term_ids, result.matched_red_flags)
    assert meta.bppv_mechanism == "canalolithiasis"


def test_central_vestibular_disorder_derives_central():
    result = classify_document("Central vestibular disorders: differentiating from peripheral causes")
    meta = derive_vestibular_metadata(result.matched_term_ids, result.matched_red_flags)
    assert meta.peripheral_or_central == "central"


def test_acute_vestibular_syndrome_derives_red_flag_category():
    result = classify_document("Acute vestibular syndrome: distinguishing central from peripheral causes")
    meta = derive_vestibular_metadata(result.matched_term_ids, result.matched_red_flags)
    assert meta.red_flag_category == "acute_vestibular_syndrome"


def test_non_vestibular_content_derives_nothing():
    result = classify_document("Effects of exercise on knee osteoarthritis: A systematic review")
    meta = derive_vestibular_metadata(result.matched_term_ids, result.matched_red_flags)
    assert meta.vestibular_category is None
    assert meta.peripheral_or_central is None
    assert meta.affected_canal is None
    assert meta.bppv_mechanism is None
    assert meta.red_flag_category is None


def test_no_field_is_guessed_when_not_determinable():
    """Un article vestibulaire réel mais sans indice de canal/mécanisme ne
    doit jamais se voir attribuer une valeur inventée (section 38)."""
    result = classify_document(
        "Vestibular rehabilitation for unilateral vestibular hypofunction: a systematic review"
    )
    meta = derive_vestibular_metadata(result.matched_term_ids, result.matched_red_flags)
    assert meta.affected_canal is None
    assert meta.bppv_mechanism is None
