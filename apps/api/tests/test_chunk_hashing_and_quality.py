"""Tests purs (sans DB) pour app.knowledge.chunk_hashing / chunk_quality."""

from app.knowledge.chunk_hashing import compute_content_hash, compute_normalized_hash, normalize_chunk_content
from app.knowledge.chunk_quality import is_boilerplate_line, score_chunk


def test_identical_content_produces_identical_hash():
    a = "La rééducation vestibulaire active est recommandée."
    b = "La rééducation vestibulaire active est recommandée."
    assert compute_content_hash(a) == compute_content_hash(b)


def test_different_content_produces_different_hash():
    assert compute_content_hash("texte A") != compute_content_hash("texte B")


def test_normalized_hash_matches_despite_whitespace_and_case_differences():
    a = "La Rééducation   Vestibulaire active EST recommandée."
    b = "la rééducation vestibulaire active est recommandée"
    assert compute_normalized_hash(a) == compute_normalized_hash(b)


def test_normalize_chunk_content_collapses_whitespace_and_case():
    assert normalize_chunk_content("  Test   MULTIPLE   Spaces\n\nHere.  ") == "test multiple spaces here"


def test_boilerplate_lines_detected():
    assert is_boilerplate_line("Page 12")
    assert is_boilerplate_line("© Copyright 2021 Elsevier")
    assert is_boilerplate_line("References")
    assert is_boilerplate_line("Table of Contents")
    assert is_boilerplate_line("https://doi.org/10.1000/xyz")


def test_real_clinical_paragraph_is_not_boilerplate():
    assert not is_boilerplate_line(
        "La rééducation vestibulaire active précoce est recommandée dans l'hypofonction "
        "vestibulaire unilatérale, associant stabilisation du regard et exercices d'équilibre."
    )


def test_score_chunk_penalizes_boilerplate_to_zero():
    assert score_chunk("Page 4") == 0.0
    assert score_chunk("References") == 0.0


def test_score_chunk_rewards_substantial_clinical_content():
    clinical = (
        "La recommandation soutient une manœuvre de repositionnement (Epley) pour le VPPB du "
        "canal postérieur, avec une sensibilité et une spécificité élevées du Dix-Hallpike pour "
        "le diagnostic. Les contre-indications incluent une instabilité cervicale significative."
    )
    assert score_chunk(clinical) > 0.6


def test_score_chunk_penalizes_very_short_fragment():
    assert score_chunk("Voir figure 2 ci-dessus.") < 0.5


def test_score_chunk_empty_content_is_zero():
    assert score_chunk("") == 0.0
    assert score_chunk("   ") == 0.0
