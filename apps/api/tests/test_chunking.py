from app.rag.chunking import chunk_document, estimate_tokens


def test_single_section_no_headings():
    text = "Ceci est un paragraphe simple.\n\nEt un second paragraphe qui suit."
    chunks = chunk_document(text)
    assert len(chunks) == 1
    assert chunks[0].section_title is None
    assert "second paragraphe" in chunks[0].content


def test_headings_produce_section_titles_and_parent():
    text = (
        "# Chapitre 1\n\n"
        "Introduction générale.\n\n"
        "## Section 1.1\n\n"
        "Contenu de la sous-section.\n"
    )
    chunks = chunk_document(text)
    titles = {(c.section_title, c.parent_section_title) for c in chunks}
    assert ("Chapitre 1", None) in titles
    assert ("Section 1.1", "Chapitre 1") in titles


def test_page_markers_are_tracked_and_stripped():
    text = (
        "# Titre\n\n"
        "<!-- page:1 -->\n"
        "Premier paragraphe sur la page 1.\n\n"
        "<!-- page:2 -->\n"
        "Second paragraphe sur la page 2.\n"
    )
    chunks = chunk_document(text)
    pages = [c.page_number for c in chunks]
    assert 1 in pages or 2 in pages
    for c in chunks:
        assert "page:" not in c.content


def test_large_section_is_split_into_multiple_chunks_within_bounds():
    paragraph = "Ceci est une phrase de test répétée pour simuler du contenu long. " * 20
    paragraphs = "\n\n".join([paragraph] * 10)
    text = f"# Grand chapitre\n\n{paragraphs}"
    chunks = chunk_document(text, min_tokens=500, max_tokens=900, overlap_tokens=50)
    assert len(chunks) > 1
    for c in chunks[:-1]:
        assert c.token_count <= 950  # tolérance pour le dernier paragraphe ajouté avant flush


def test_estimate_tokens_positive():
    assert estimate_tokens("un deux trois") > 0
    assert estimate_tokens("") == 1
