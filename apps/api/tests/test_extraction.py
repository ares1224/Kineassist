from app.rag.extraction import extract, extract_html, extract_plain_text
from app.services.ingestion import infer_content_type


def test_plain_text_extraction_roundtrips():
    result = extract_plain_text("Contenu de test.".encode("utf-8"))
    assert result.markdown_text == "Contenu de test."
    assert result.warning is None


def test_html_extraction_strips_tags():
    html = b"<html><body><h1>Titre</h1><p>Paragraphe <b>important</b>.</p></body></html>"
    result = extract_html(html)
    assert "<h1>" not in result.markdown_text
    assert "Titre" in result.markdown_text
    assert "Paragraphe" in result.markdown_text


def test_extract_dispatches_by_content_type():
    result = extract("text/plain", b"abc")
    assert result.markdown_text == "abc"


def test_extract_unsupported_type_raises():
    import pytest

    with pytest.raises(ValueError):
        extract("application/zip", b"abc")


def test_infer_content_type_from_extension():
    assert infer_content_type("guide.md", None) == "text/markdown"
    assert infer_content_type("recommandation.pdf", None) == "application/pdf"
    assert infer_content_type("notes.txt", None) == "text/plain"


def test_infer_content_type_unsupported_extension_raises():
    import pytest

    with pytest.raises(ValueError):
        infer_content_type("archive.zip", None)
