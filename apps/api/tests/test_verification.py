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
        "Le nystagmus périphérique décélère avec la fixation visuelle [1]."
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


def test_bold_only_header_without_list_marker_is_never_stripped():
    """Reproduction du bug signalé le 2026-08-09 : un titre purement en gras
    ("**Hypothèses cliniques en cours**", sans "1." ni puce en tête) n'était
    pas reconnu comme un titre par le garde-fou existant (qui exige un
    marqueur de liste) et se faisait supprimer comme "non soutenu", laissant
    des sections vides ou orphelines de leur titre alors que le brouillon
    initial était complet.
    """
    chunks = [_chunk("1", "Vestibular rehabilitation improves postural control.")]
    answer = (
        "**Hypothèses cliniques en cours**\n"
        "La rééducation vestibulaire améliore le contrôle postural [1]."
    )
    report = verify_answer(answer, chunks)
    result = strip_unsupported_claims(answer, report)
    assert "**Hypothèses cliniques en cours**" in result


def test_reported_fact_restating_the_kine_message_is_preserved():
    """Reproduction du bug signalé le 2026-08-09 : une phrase qui reflète
    simplement ce que le kiné vient de rapporter ("vertige continu depuis
    plusieurs heures...") n'a par nature aucun recouvrement avec un article
    PubMed — ce n'est pas une affirmation clinique à sourcer — et se
    faisait supprimer comme "non soutenue", faisant disparaître du contexte
    factuel pourtant nécessaire à la suite du raisonnement.
    """
    chunks = [_chunk("1", "Some unrelated content about tendinopathy.")]
    question = (
        "Patient de 60 ans, vertige continu depuis plusieurs heures, nausees. "
        "Nystagmus spontane present. Difficulte a marcher, necessite un appui."
    )
    answer = "Vertige continu depuis plusieurs heures, nausées, difficulté à marcher nécessitant un appui."
    report = verify_answer(answer, chunks, question=question)
    assert report.claims[0].status == ClaimStatus.SUPPORTED
    result = strip_unsupported_claims(answer, report)
    assert "Vertige continu" in result


def test_central_hypothesis_under_differential_header_is_not_dropped_asymmetrically():
    """Reproduction en direct du bug le plus critique signalé le 2026-08-09 :
    sur le pipeline réel (AVS, HIT/skew non réalisés), l'hypothèse
    PÉRIPHÉRIQUE survivait car le brouillon reprenait mot pour mot un terme
    anglais de la source ("acute unilateral vestibulopathy"), alors que
    l'hypothèse CENTRALE ("AVC du territoire postérieur"), sans terme
    anglais copié ni citation sur cette ligne précise, était supprimée. Une
    ligne qui se contente de NOMMER une hypothèse dans une liste de
    différentiel (jamais une affirmation catégorique) doit survivre même
    sans grounding lexical direct — c'est une consigne de sécurité du
    prompt système (ne jamais omettre la possibilité centrale), pas un fait
    à prouver.
    """
    chunks = [
        _chunk(
            "1",
            "Acute unilateral vestibulopathy diagnostic criteria include continuous "
            "vertigo, spontaneous nystagmus and abnormal head impulse test.",
        ),
    ]
    answer = (
        "**Hypothèses cliniques en cours**\n"
        "1. Syndrome vestibulaire aigu d'origine périphérique (acute unilateral "
        "vestibulopathy) [1]\n"
        "2. AVS d'origine centrale (ex accident vasculaire cérébral du territoire "
        "postérieur)"
    )
    report = verify_answer(answer, chunks)
    result = strip_unsupported_claims(answer, report)
    assert "AVS d'origine centrale" in result
    assert "Syndrome vestibulaire aigu d'origine périphérique" in result


def test_missing_information_items_under_uncertainty_header_are_preserved():
    """Reproduction du bug signalé le 2026-08-09 : une liste sous "Ce qui
    manque encore" énumère des éléments PAS ENCORE CONNUS — on ne peut pas
    citer une source pour prouver qu'une information manque. Ces items se
    faisaient supprimer un par un (2 sur 3 dans le cas réel reproduit).
    """
    chunks = [_chunk("1", "Contenu documentaire sans rapport avec ces items.")]
    answer = (
        "**Ce qui manque encore**\n"
        "- Résultat du Head-Impulse Test (normal → suggère central ; anormal → périphérique).\n"
        "- Présence ou absence d'un test de skew positif (déviation verticale = signe central)."
    )
    report = verify_answer(answer, chunks)
    result = strip_unsupported_claims(answer, report)
    assert "Résultat du Head-Impulse Test" in result
    assert "test de skew positif" in result


def test_closing_safety_synthesis_paragraph_is_preserved():
    """Reproduction du dernier élément encore perdu après le correctif du
    2026-08-09 (headers/hypothèses/incertitudes) : un paragraphe de clôture
    orientant vers une réévaluation médicale, hors de toute section
    structurée, n'a pas de citation propre et disparaissait encore.
    """
    chunks = [_chunk("1", "Contenu documentaire sans rapport direct avec cette phrase de synthèse.")]
    answer = (
        "Cette information vous permettra de mieux orienter la prise en charge "
        "(réévaluation médicale urgente si les signes pointent vers une cause centrale)."
    )
    report = verify_answer(answer, chunks)
    result = strip_unsupported_claims(answer, report)
    assert "réévaluation médicale urgente" in result


def test_blank_line_between_surviving_paragraphs_is_preserved():
    """Deux paragraphes distincts qui survivent tous les deux ne doivent pas
    se retrouver recollés en un seul paragraphe visuel : un simple "\\n" ne
    crée pas de nouveau paragraphe en Markdown, contrairement à "\\n\\n" —
    la réponse finale semblait alors « plus condensée » que le brouillon dès
    qu'une phrase intermédiaire (même non liée aux deux paragraphes
    survivants) était retirée entre eux (trouvé le 2026-08-09).
    """
    chunks = [
        _chunk(
            "1",
            "Vestibular rehabilitation improves postural control and reduces fall risk "
            "in peripheral hypofunction.",
        )
    ]
    answer = (
        "La rééducation vestibulaire améliore le contrôle postural [1].\n\n"
        "Le patient a certainement une sclérose en plaques non diagnostiquée au passage.\n\n"
        "Elle réduit également le risque de chute selon les données disponibles [1]."
    )
    report = verify_answer(answer, chunks)
    result = strip_unsupported_claims(answer, report)
    assert "\n\n" in result
    paragraphs = [p for p in result.split("\n\n") if p]
    assert len(paragraphs) == 2


def test_orphaned_header_with_no_surviving_content_is_removed():
    """Garde-fou de dernier recours (section 7) : un titre dont tout le
    contenu a été retiré (cas non couvert par les assouplissements
    ci-dessus, ex. hors d'un titre "Hypothèses"/"manque") ne doit jamais
    rester affiché seul, sans aucune ligne en dessous.
    """
    chunks = [_chunk("1", "Contenu documentaire totalement sans rapport avec la phrase suivante.")]
    answer = (
        "**Résumé**\n"
        "Le patient a inventé une affirmation totalement fantaisiste sans aucun lien.\n"
        "**Conclusion**\n"
        "La rééducation active est recommandée dans ce contexte [1]."
    )
    report = verify_answer(answer, chunks)
    result = strip_unsupported_claims(answer, report)
    assert "**Résumé**" not in result
    assert "**Conclusion**" in result


def test_hypothesis_naming_with_absolute_certainty_language_is_still_dropped():
    """Garde-fou : l'assouplissement pour les lignes de différentiel ne doit
    jamais couvrir une affirmation formulée avec une certitude absolue
    (`_FORBIDDEN_ABSOLUTE_PHRASES`) — même sous un titre "Hypothèses".
    """
    chunks = [_chunk("1", "Contenu documentaire sans rapport.")]
    answer = (
        "**Hypothèses cliniques**\n"
        "1. Il s'agit certainement d'un accident vasculaire cérébral."
    )
    report = verify_answer(answer, chunks)
    result = strip_unsupported_claims(answer, report)
    assert "accident vasculaire cérébral" not in result


def test_fabricated_claim_unrelated_to_any_passage_or_question_still_dropped():
    """Garde-fou de non-régression : les assouplissements ci-dessus (phrase
    reflétant le message du kiné, synthèse multi-passages) ne doivent pas
    élargir la porte à une affirmation réellement inventée, sans rapport ni
    avec les sources ni avec ce que le kiné a rapporté.
    """
    chunks = [_chunk("1", "La marche nordique améliore la capacité cardio-respiratoire.")]
    question = "Douleur au genou après course à pied."
    answer = "Le patient présente une rupture certaine du ligament croisé antérieur controlatéral."
    report = verify_answer(answer, chunks, question=question)
    assert report.claims[0].status == ClaimStatus.UNSUPPORTED
    result = strip_unsupported_claims(answer, report)
    assert "ligament croisé antérieur" not in result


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
