from app.pii.detector import RiskLevel, anonymize


def test_clean_clinical_message_passes_through_unchanged():
    text = (
        "Patient adulte avec douleur antérieure de l'épaule depuis trois semaines, "
        "aggravée en élévation, pas de traumatisme connu."
    )
    result = anonymize(text)
    assert result.risk_level == RiskLevel.NONE
    assert not result.blocked
    assert result.cleaned_text == text
    assert result.matches == []


def test_full_name_with_title_is_blocked():
    text = "M. Dupont se plaint d'une douleur lombaire depuis deux jours."
    result = anonymize(text)
    assert result.blocked
    assert result.risk_level == RiskLevel.HIGH
    assert "nom" in result.categories


def test_phone_number_is_blocked():
    text = "Vous pouvez le joindre au 06 12 34 56 78 pour plus d'informations."
    result = anonymize(text)
    assert result.blocked
    assert "telephone" in result.categories


def test_email_is_blocked():
    text = "Le patient a écrit depuis jean.dupont@example.com pour signaler une douleur."
    result = anonymize(text)
    assert result.blocked
    assert "email" in result.categories


def test_exact_birth_date_is_blocked():
    text = "Patiente née le 12/03/1985, douleur cervicale depuis une semaine."
    result = anonymize(text)
    assert result.blocked
    assert "date" in result.categories


def test_relative_duration_is_not_treated_as_date():
    text = "Douleur évoluant depuis 3 semaines, sans amélioration."
    result = anonymize(text)
    assert result.risk_level == RiskLevel.NONE


def test_street_address_is_blocked():
    text = "Il habite au 12 rue des Lilas, difficulté à monter les escaliers."
    result = anonymize(text)
    assert result.blocked
    assert "adresse" in result.categories


def test_social_security_number_is_blocked():
    text = "Numéro de sécurité sociale : 1 85 03 75 108 121 45."
    result = anonymize(text)
    assert result.blocked
    assert "identifiant" in result.categories


def test_dossier_number_is_blocked():
    text = "Voir dossier numéro : 2024-004821 pour le suivi antérieur."
    result = anonymize(text)
    assert result.blocked
    assert "identifiant" in result.categories


def test_medium_risk_postal_code_is_redacted_not_blocked():
    text = "Le cabinet est situé dans le secteur 75013, patient sportif régulier."
    result = anonymize(text)
    assert not result.blocked
    assert result.risk_level == RiskLevel.MEDIUM
    assert "[ADRESSE_SUPPRIMÉE]" in result.cleaned_text


def test_named_relative_is_blocked():
    text = "Sa femme, Nathalie, l'accompagne aux séances de rééducation."
    result = anonymize(text)
    assert result.blocked
    assert "nom" in result.categories


def test_generic_patient_adjective_is_not_flagged_as_name():
    text = "Patient sportif présentant une douleur au genou droit."
    result = anonymize(text)
    assert result.risk_level == RiskLevel.NONE
