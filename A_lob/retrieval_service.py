import math
from embedding_service import create_embedding, prepare_question_for_embedding

GRADES = ("ZAYIN", "TETH", "HE", "WAW", "ALEPH")


def cosine_similarity(vector_a, vector_b):
    if not vector_a or not vector_b:
        return 0.0

    dot_product = 0.0
    magnitude_a = 0.0
    magnitude_b = 0.0

    for element_a, element_b in zip(vector_a, vector_b):
        dot_product += element_a * element_b
        magnitude_a += element_a * element_a
        magnitude_b += element_b * element_b

    magnitude_a = math.sqrt(magnitude_a)
    magnitude_b = math.sqrt(magnitude_b)

    if magnitude_a == 0.0 or magnitude_b == 0.0:
        return 0.0

    return dot_product / (magnitude_a * magnitude_b)


def _keyword_boost(question: str, document: dict) -> float:
    q = question.strip().lower()
    if not q:
        return 0.0

    boost = 0.0
    title = str(document.get("환상체 이름") or document.get("title") or "").lower()
    code = str(document.get("식별 코드") or "").lower()
    grade = str(document.get("등급") or "").upper()
    aliases = document.get("별칭") or document.get("aliases") or []

    # 식별 코드나 환상체 이름 직접 일치
    if code and code in q:
        boost += 0.08
    if title and title in q:
        boost += 0.06

    # 별칭 리스트가 있는 경우 일치 여부 확인
    if isinstance(aliases, (list, tuple)):
        for alias in aliases:
            alias_str = str(alias).strip().lower()
            if alias_str and alias_str in q:
                boost += 0.06
                break

    # 등급 키워드 일치 (예: "ALEPH 등급 환상체")
    for g in GRADES:
        if g.lower() in q and grade == g:
            boost += 0.04
            break

    return boost


def retrieve_docs_by_embedding(client, doc_index, question, top_k, use_keyword_boost=True):
    if top_k <= 0 or not doc_index:
        return []

    question_text = prepare_question_for_embedding(question)
    question_embedding = create_embedding(client, question_text)
    retrieval_result = []

    for idx_item in doc_index:
        document = idx_item.get("document") or {}
        doc_embedding = idx_item.get("embedding") or []
        base_similarity = cosine_similarity(question_embedding, doc_embedding)
        score = base_similarity + (_keyword_boost(question, document) if use_keyword_boost else 0.0)

        retrieval_result.append(
            {
                "similarity": score,
                "embedding_similarity": base_similarity,
                "document": document,
            }
        )

    retrieval_result.sort(key=lambda result: result["similarity"], reverse=True)
    return retrieval_result[:top_k]


def filter_results_by_similarity(retrieval_results, min_similarity):
    return [
        result for result in retrieval_results
        if result.get("similarity", 0.0) >= min_similarity
    ]