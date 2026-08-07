"""Tests unitaires purs (aucune DB) : chargement du catalogue de requêtes,
y compris la structure en répertoire par thème (section 35)."""

from app.source_acquisition.query_catalog import load_all_queries, load_specialty_queries


def test_vestibular_directory_structure_loads_all_topic_files():
    entries = load_specialty_queries("vestibular")
    assert len(entries) > 40  # plusieurs dizaines de requêtes réparties sur les fichiers thématiques
    assert all(e.specialty == "vestibular" for e in entries)


def test_vestibular_query_ids_are_unique_across_topic_files():
    entries = load_specialty_queries("vestibular")
    ids = [e.id for e in entries]
    assert len(ids) == len(set(ids))


def test_vestibular_covers_expected_high_priority_topics():
    entries = load_specialty_queries("vestibular")
    ids = {e.id for e in entries}
    expected_present = {
        "bppv_overview",
        "bppv_posterior_canal",
        "bppv_horizontal_canal",
        "uvh_guidelines",
        "bvh_guidelines",
        "vestibular_neuritis_overview",
        "hints_exam_evidence",
        "vestibular_migraine_criteria",
        "pppd_criteria",
        "meniere_diagnostic_criteria",
        "bilateral_vestibulopathy_criteria",
        "presbyvestibulopathy_criteria",
        "post_concussion_vestibular_overview",
        "central_vestibular_disorders_overview",
        "dix_hallpike_test_properties",
        "dizziness_handicap_inventory",
        "vestibular_rehabilitation_overview",
        "vor_adaptation_exercises",
        "vestibular_balance_training",
        "vestibular_gait_training",
        "vestibular_red_flags_overview",
    }
    assert expected_present <= ids


def test_single_file_specialties_still_work_unchanged():
    """La restructuration en répertoire pour vestibular ne doit pas casser
    les autres spécialités encore organisées en fichier unique."""
    neuro = load_specialty_queries("neurology")
    msk = load_specialty_queries("musculoskeletal")
    assert len(neuro) > 0
    assert len(msk) > 0
    assert all(e.specialty == "neurology" for e in neuro)
    assert all(e.specialty == "musculoskeletal" for e in msk)


def test_unknown_specialty_returns_empty_list():
    assert load_specialty_queries("does_not_exist") == []


def test_load_all_queries_prioritizes_vestibular_at_equal_priority():
    entries = load_all_queries()
    priority_1 = [e for e in entries if e.priority == 1]
    # À priorité égale, le vestibulaire doit apparaître en premier (axe
    # prioritaire n°1, section 2).
    first_specialties = [e.specialty for e in priority_1[:5]]
    assert first_specialties[0] == "vestibular"
