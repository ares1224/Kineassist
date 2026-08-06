from app.safety.red_flags import SafetyCategory, screen_text


def test_benign_message_does_not_trigger():
    text = "Douleur antérieure d'épaule depuis trois semaines, aggravée en élévation."
    result = screen_text(text)
    assert not result.triggered
    assert result.flags == []


def test_cauda_equina_combo_triggers():
    text = "Patient avec lombalgie et trouble sphinctérien apparu depuis hier."
    result = screen_text(text)
    assert result.triggered
    categories = {f.category for f in result.flags}
    assert SafetyCategory.CAUDA_EQUINA in categories
    assert result.is_immediate


def test_chest_pain_radiating_triggers_cardiovascular():
    text = "Douleur thoracique apparue brutalement, irradiant dans le bras gauche."
    result = screen_text(text)
    categories = {f.category for f in result.flags}
    assert SafetyCategory.CARDIOVASCULAIRE in categories


def test_suicide_risk_single_keyword_triggers_immediately():
    text = "Le patient m'a dit qu'il avait des idées suicidaires en ce moment."
    result = screen_text(text)
    assert result.triggered
    categories = {f.category for f in result.flags}
    assert SafetyCategory.SUICIDE in categories
    assert result.is_immediate


def test_fever_and_back_pain_triggers_infection():
    text = "Douleur rachidienne intense avec fièvre depuis deux jours."
    result = screen_text(text)
    categories = {f.category for f in result.flags}
    assert SafetyCategory.INFECTION in categories


def test_isolated_fever_word_alone_does_not_trigger():
    text = "Léger épisode de fièvre la semaine dernière, sans lien avec la consultation actuelle."
    result = screen_text(text)
    categories = {f.category for f in result.flags}
    assert SafetyCategory.INFECTION not in categories


def test_pediatric_limp_with_fever_triggers():
    text = "Enfant de 4 ans, boiterie depuis ce matin, refuse de marcher."
    result = screen_text(text)
    categories = {f.category for f in result.flags}
    assert SafetyCategory.PEDIATRIE in categories


def test_progressive_deficit_triggers():
    text = "Faiblesse du membre inférieur qui s'aggrave depuis trois jours."
    result = screen_text(text)
    categories = {f.category for f in result.flags}
    assert SafetyCategory.DEFICIT_PROGRESSIF in categories
