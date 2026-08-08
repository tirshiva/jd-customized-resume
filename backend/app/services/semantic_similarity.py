"""Semantic similarity scoring service."""

from typing import Any

from app.llm.base import EmbeddingProvider
from app.rag.embeddings import EmbeddingService


class SemanticSimilarityService:
    """Calculate semantic similarity between resume and job description."""

    def __init__(self, embedding_service: EmbeddingService):
        self.embedding_service = embedding_service

    async def calculate_similarity(
        self,
        resume_text: str,
        job_description: str,
    ) -> float:
        """Calculate cosine similarity between resume and JD.
        
        Args:
            resume_text: Resume content
            job_description: Job description text
            
        Returns:
            Similarity score between 0.0 and 1.0
        """
        try:
            # Get embeddings for both texts
            resume_embedding = await self.embedding_service.embed_query(resume_text[:2000])
            jd_embedding = await self.embedding_service.embed_query(job_description[:2000])

            # Calculate cosine similarity
            if not resume_embedding or not jd_embedding:
                return 0.0

            return _cosine_similarity(resume_embedding, jd_embedding)
        except Exception as e:
            # Fall back to keyword-based similarity if embedding fails
            return _keyword_similarity(resume_text, job_description)

    async def calculate_section_similarity(
        self,
        resume_sections: dict[str, str],
        job_description: str,
    ) -> dict[str, float]:
        """Calculate similarity for each resume section.
        
        Args:
            resume_sections: Dictionary of resume sections (e.g., skills, experience)
            job_description: Job description text
            
        Returns:
            Dictionary of section name to similarity score
        """
        scores = {}
        for section_name, section_text in resume_sections.items():
            if section_text.strip():
                score = await self.calculate_similarity(section_text, job_description)
                scores[section_name] = round(score, 2)
        return scores


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Calculate cosine similarity between two vectors.
    
    Args:
        vec_a: First embedding vector
        vec_b: Second embedding vector
        
    Returns:
        Cosine similarity score (0-1)
    """
    if len(vec_a) != len(vec_b) or not vec_a:
        return 0.0

    # Calculate dot product
    dot_product = sum(a * b for a, b in zip(vec_a, vec_b))

    # Calculate magnitudes
    mag_a = sum(a ** 2 for a in vec_a) ** 0.5
    mag_b = sum(b ** 2 for b in vec_b) ** 0.5

    if mag_a == 0 or mag_b == 0:
        return 0.0

    similarity = dot_product / (mag_a * mag_b)
    # Normalize to 0-1 range (cosine similarity is -1 to 1)
    return max(0.0, min(1.0, (similarity + 1) / 2))


def _keyword_similarity(resume_text: str, job_description: str) -> float:
    """Fallback keyword-based similarity calculation.
    
    Args:
        resume_text: Resume content
        job_description: Job description text
        
    Returns:
        Similarity score based on keyword overlap (0-1)
    """
    resume_words = set(w.lower() for w in resume_text.split() if len(w) > 3)
    jd_words = set(w.lower() for w in job_description.split() if len(w) > 3)

    if not resume_words or not jd_words:
        return 0.0

    intersection = resume_words & jd_words
    union = resume_words | jd_words

    return len(intersection) / len(union) if union else 0.0
