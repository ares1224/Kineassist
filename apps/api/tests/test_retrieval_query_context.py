"""Tests unitaires purs (aucune DB) : construction de la requête de
recherche à partir du contexte conversationnel récent (sections 6/7/18).
"""

from app.rag.retrieval import build_retrieval_query


def test_short_followup_gets_expanded_with_recent_context():
    history = [
        ("user", "Patiente de 65 ans avec gonalgie chronique, arthrose du genou diagnostiquée."),
        ("assistant", "Les éléments décrits peuvent être compatibles avec une prise en charge par exercice."),
    ]
    query = build_retrieval_query(history, "Quelle rééducation puis-je lui faire faire ?")
    assert "genou" in query
    assert "Quelle rééducation puis-je lui faire faire ?" in query


def test_new_message_always_included_even_with_empty_history():
    query = build_retrieval_query([], "Douleur au genou depuis deux jours.")
    assert query == "Douleur au genou depuis deux jours."


def test_only_recent_messages_are_used_not_entire_history():
    """Section 18 : ne pas réutiliser aveuglément toute la conversation — la
    fenêtre reste bornée, un sujet ancien ne doit pas polluer indéfiniment."""
    history = [
        ("user", "Douleur d'épaule depuis une semaine."),
        ("assistant", "Cela peut évoquer une tendinopathie de la coiffe des rotateurs."),
        ("user", "Merci, autre chose : patient avec vertiges positionnels depuis 2 jours."),
        ("assistant", "Cela peut évoquer un VPPB."),
    ]
    query = build_retrieval_query(history, "Quel test dois-je réaliser ?", max_context_messages=2)
    assert "vertiges" in query
    assert "épaule" not in query


def test_history_order_preserved_new_message_last():
    history = [("user", "Premier message.")]
    query = build_retrieval_query(history, "Message de suivi.")
    assert query.index("Premier message") < query.index("Message de suivi")
