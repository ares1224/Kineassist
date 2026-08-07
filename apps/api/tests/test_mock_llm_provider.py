import pytest

from app.llm.mock_provider import MockLLMProvider
from app.llm.models import LLMRequest
from app.rag.fusion import RetrievedChunk
from app.rag.pipeline import finalize_answer
from app.rag.prompt_builder import build_user_prompt
from app.rag.system_prompt import SYSTEM_PROMPT
from app.rag.verification import DocumentationLevel

pytestmark = pytest.mark.asyncio


async def test_mock_llm_grounds_answer_in_retrieved_passage_and_survives_verification():
    passage = RetrievedChunk(
        chunk_id="1",
        document_id="doc-1",
        document_title="Recommandation Épaule",
        content=(
            "La rééducation active précoce est recommandée dans la tendinopathie de la "
            "coiffe des rotateurs sans rupture transfixiante."
        ),
    )
    user_prompt = build_user_prompt(history=[], current_question="Douleur d'épaule", passages=[passage])

    request = LLMRequest(system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt)
    response = await MockLLMProvider().generate(request)
    raw_answer = response.content
    assert "[1]" in raw_answer

    # La réponse doit survivre à la vérification (recouvrement lexical réel
    # avec le passage), sinon le pipeline retomberait toujours en abstention
    # même quand la récupération a fonctionné.
    result = finalize_answer(raw_answer, [passage])
    assert result.documentation_level in (DocumentationLevel.SOLID, DocumentationLevel.PARTIAL)
    assert len(result.citations) == 1


async def test_mock_llm_abstains_when_no_passages_found():
    user_prompt = build_user_prompt(history=[], current_question="Douleur d'épaule", passages=[])
    request = LLMRequest(system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt)
    response = await MockLLMProvider().generate(request)
    assert "suffisamment d'éléments fiables" in response.content
