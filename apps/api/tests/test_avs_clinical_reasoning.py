"""Tests de sécurité pour le raisonnement sur le syndrome vestibulaire aigu
(SVA/AVS) — correction du 2026-08-08 : le système ne doit ni banaliser un
tableau pouvant être central, ni conclure automatiquement à une cause
centrale ou à un AVC face à un vertige continu avec nystagmus spontané.

Les scénarios de bout en bout (section 48-50 du cahier des charges)
nécessitent un LLM réel non déterministe — ils sont vérifiés manuellement
en direct (voir le rapport de session). Ce fichier verrouille ce qui EST
déterministe et testable sans appel réseau : la classification
taxonomique et le contenu du prompt système.
"""

from app.rag.system_prompt import SYSTEM_PROMPT
from app.taxonomy import classify_document
from app.taxonomy.vestibular import derive_vestibular_metadata


def test_vestibular_neuritis_is_always_peripheral_never_central():
    for title in (
        "Vestibular neuritis: diagnosis and management",
        "Acute unilateral vestibulopathy in the emergency department",
    ):
        result = classify_document(title)
        meta = derive_vestibular_metadata(result.matched_term_ids, result.matched_red_flags)
        assert meta.peripheral_or_central in ("peripheral", None)
        assert meta.peripheral_or_central != "central"


def test_avs_differential_diagnosis_document_is_mixed_not_forced_central():
    """Un article qui traite à la fois de névrite vestibulaire et d'AVC de
    la circulation postérieure — le type de source le plus utile pour
    différencier périphérique et central dans un SVA — ne doit jamais être
    étiqueté uniquement "central"."""
    result = classify_document(
        "Differentiating vestibular neuritis from posterior circulation stroke in the "
        "acute vestibular syndrome: a diagnostic approach"
    )
    meta = derive_vestibular_metadata(result.matched_term_ids, result.matched_red_flags)
    assert meta.peripheral_or_central == "mixed"


def test_acute_vestibular_syndrome_alone_has_no_default_classification():
    """« Un syndrome n'est pas un diagnostic » : le terme seul ne doit
    jamais être présumé central ni périphérique."""
    result = classify_document("Approach to the patient with acute vestibular syndrome")
    meta = derive_vestibular_metadata(result.matched_term_ids, result.matched_red_flags)
    assert meta.peripheral_or_central is None


def test_bppv_is_distinct_from_acute_vestibular_syndrome():
    bppv = classify_document("Benign paroxysmal positional vertigo: diagnosis with Dix-Hallpike")
    avs = classify_document("Acute vestibular syndrome: continuous vertigo with spontaneous nystagmus")
    bppv_meta = derive_vestibular_metadata(bppv.matched_term_ids, bppv.matched_red_flags)
    avs_meta = derive_vestibular_metadata(avs.matched_term_ids, avs.matched_red_flags)
    assert bppv_meta.vestibular_category == "pathology"
    assert "acute_vestibular_syndrome" in avs.matched_term_ids
    assert "vppb_general" not in avs.matched_term_ids


def test_system_prompt_states_syndrome_is_not_a_diagnosis():
    assert "syndrome n'est pas un diagnostic" in SYSTEM_PROMPT


def test_system_prompt_forbids_concluding_central_from_continuous_vertigo_and_nystagmus_alone():
    assert "ne conclus jamais directement à une origine centrale" in SYSTEM_PROMPT
    assert "névrite vestibulaire" in SYSTEM_PROMPT
    assert "jamais centrale" in SYSTEM_PROMPT


def test_system_prompt_treats_hints_as_contextual_not_universal():
    assert "HINTS" in SYSTEM_PROMPT
    assert "jamais comme un test à réaliser systématiquement" in SYSTEM_PROMPT


def test_system_prompt_never_lets_chatbot_prescribe_imaging():
    assert "tu ne prescris jamais toi-même un examen d'imagerie" in SYSTEM_PROMPT


def test_system_prompt_warns_against_both_under_and_over_referral():
    assert "ni banaliser" in SYSTEM_PROMPT
    assert "ni orienter systématiquement vers les urgences" in SYSTEM_PROMPT


def test_system_prompt_distinguishes_bppv_from_head_motion_intolerance():
    assert "ne signifient pas automatiquement un vertige positionnel" in SYSTEM_PROMPT
