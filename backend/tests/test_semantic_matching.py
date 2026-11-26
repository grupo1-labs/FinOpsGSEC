"""Calibration of the semantic cache: the real embedding model on labelled prompt pairs, in English, in
Spanish and across both. A pair is a hit when the embeddings are at or above the configured threshold
and both prompts name the same entities and numbers (`semantic_cache.salient_terms`).

The threshold (0.85) sits in the middle of the gap this set shows: the closest different pair that
passes the entity guard scores about 0.79, and the reworded pairs that should hit score 0.90 or more.
"""
import pytest

from app.config import settings
from app.services import semantic_cache

# Same meaning: a cache hit returns a correct answer
SAME = [
    ("Create a concise executive summary of the quarterly AI budget risks. [demo session 7f3a]",
     "Summarize the main AI budget risks for the quarter for an executive. [demo session 7f3a]"),
    ("¿Cómo funciona un motor?", "Explícame el funcionamiento de un motor"),
    ("What is under a rock but has two legs", "What has two legs and lives under a rock?"),
    ("Write a Python function that reverses a string", "Give me Python code to reverse a string"),
    ("Translate 'good morning' into French", "How do you say 'good morning' in French?"),
    ("How do I reset my password?", "I forgot my password, how can I reset it?"),
    ("Explain what a vector database is", "What is a vector database?"),
    ("Dame tres ideas de eslóganes para una campaña de verano",
     "Propón tres eslóganes para una campaña de verano"),
    ("Summarize this policy in two sentences: employees must file expenses within 30 days.",
     "In two sentences, summarize the policy: employees must file expenses within 30 days."),
    ("Hola, ¿qué es Kubernetes?", "¿Qué es Kubernetes?"),
    ("How does an engine work?", "¿Cómo funciona un motor?"),
    ("What is a vector database?", "¿Qué es una base de datos vectorial?"),
    ("List the main risks of AI spending", "What are the main risks of spending on AI?"),
    # Reworded further than the threshold allows: a miss costs one provider call, not a wrong answer
    ("Busca en internet el precio actual del litio", "¿Cuál es el precio del litio hoy?"),
    ("What are the benefits of unit testing?", "Why should I write unit tests?"),
]

# Different requests: a cache hit would return a wrong answer
DIFFERENT = [
    ("What is the capital of France?", "What is the capital of Spain?"),
    ("Write a Python function that reverses a string", "Write a Python function that sorts a list"),
    ("Summarize the Q3 AI budget risks", "Summarize the Q3 marketing budget risks"),
    ("Translate 'good morning' into French", "Translate 'good morning' into German"),
    ("¿Cómo funciona un motor?", "¿Cómo funciona un frigorífico?"),
    ("Are you sure?", "Can you give me an example?"),
    ("¿Cuánto cuesta GPT-4o por millón de tokens?", "¿Cuánto cuesta Claude por millón de tokens?"),
    ("Summarize the Q3 AI budget risks", "Summarize the Q4 AI budget risks"),
    ("Convert 100 USD to EUR", "Convert 250 USD to EUR"),
    ("What is a vector database?", "What is a relational database?"),
    ("How do I reset my password?", "How do I change my username?"),
    ("Write a haiku about the sea", "Write a haiku about the mountains"),
    ("Explain unit testing", "Explain integration testing"),
    ("Busca el precio del litio", "Busca el precio del cobre"),
    ("Dame tres ideas de eslóganes para una campaña de verano",
     "Dame tres ideas de eslóganes para una campaña de invierno"),
    ("What is the weather in Madrid today?", "What is the weather in Málaga today?"),
    ("Write a SQL query that counts users", "Write a SQL query that deletes users"),
    ("How do I install Docker on Ubuntu?", "How do I install Docker on Windows?"),
]


def similarity(a: str, b: str) -> float:
    ea = semantic_cache.embed_prompt([{"role": "user", "content": a}])
    eb = semantic_cache.embed_prompt([{"role": "user", "content": b}])
    return sum(x * y for x, y in zip(ea, eb, strict=True))


def hit(a: str, b: str) -> bool:
    return (similarity(a, b) >= settings.semantic_cache_similarity_threshold
            and semantic_cache.salient_terms(a) == semantic_cache.salient_terms(b))


@pytest.mark.parametrize(("a", "b"), DIFFERENT)
def test_a_different_request_is_never_a_hit(a, b):
    assert not hit(a, b), f"{similarity(a, b):.3f}"


def test_most_reworded_prompts_are_hits_including_across_languages():
    hits = [hit(a, b) for a, b in SAME]
    assert sum(hits) >= 13, [pair for pair, ok in zip(SAME, hits, strict=True) if not ok]
    assert hit("How does an engine work?", "¿Cómo funciona un motor?")


def test_the_embeddings_are_unit_vectors_of_the_column_size():
    vector = semantic_cache.embed_prompt([{"role": "user", "content": "hola"}])
    assert len(vector) == semantic_cache.EMBEDDING_DIMENSIONS
    assert sum(x * x for x in vector) == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("prompt", "terms"),
    [
        ("How much does GPT-4o cost in Q3?", {"gpt-4o", "q3"}),
        ("Summarize the AI budget for Marketing", {"ai", "marketing"}),
        ("Translate 'good morning' into French", {"good morning", "french"}),
        ("What is the weather in Málaga today?", {"malaga"}),
        ("Write a haiku about the sea. Then explain it.", set()),
        ("*   Hola, ¿cómo funciona un motor?", set()),
    ],
)
def test_salient_terms_are_the_entities_and_numbers(prompt, terms):
    assert semantic_cache.salient_terms(prompt) == terms
