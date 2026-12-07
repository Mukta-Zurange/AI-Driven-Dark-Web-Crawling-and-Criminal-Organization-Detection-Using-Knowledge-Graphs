"""
classifier/agentic_classifier.py — LLM-Based Agentic Classification
=====================================================================

Uses Large Language Models (Claude/Groq) as intelligent agents to
classify dark web pages into crime categories with reasoning.

Why Agentic AI + ML Together?
    - ML models are fast but can be uncertain on ambiguous pages
    - LLMs understand context, nuance, and can REASON about content
    - Agentic approach: LLM acts as an expert analyst, not just a classifier
    - Pages with low ML confidence get sent to the LLM for a second opinion
    - The LLM provides natural-language reasoning for its classification

Supported LLM Providers:
    - Anthropic Claude (via API)
    - Groq (via API — fast inference for Llama/Mixtral)
    - Fallback to keyword-based classification if no API key

Usage:
    from classifier.agentic_classifier import AgenticClassifier
    ac = AgenticClassifier()
    result = ac.classify("page text here")
"""

import sys
import os
import json
import re
from datetime import datetime, timezone

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import (
    CRIME_CATEGORIES, CLASSIFICATION_PROMPT,
    LLM_PROVIDER, LLM_API_KEY, LLM_MODEL,
    setup_logging
)
from preprocessing.preprocessor import Preprocessor

logger = setup_logging("agentic_classifier")


class AgenticClassifier:
    """
    LLM-based agentic classifier for dark web content.

    Acts as an AI "expert analyst" that reads page content and provides:
        - Crime category classification
        - Confidence score
        - Natural language reasoning for the classification
        - Key evidence extracted from the page

    Attributes:
        preprocessor: Text cleaning pipeline
        provider: LLM provider name ("anthropic", "groq", or "none")
        client: API client for the selected provider
        model: Model identifier for API calls
    """

    def __init__(self):
        """Initialize the agentic classifier with the configured LLM provider."""
        self.preprocessor = Preprocessor()
        self.provider = LLM_PROVIDER
        self.api_key = LLM_API_KEY
        self.model = LLM_MODEL
        self.client = None

        # Initialize API client
        self._init_client()

        # Stats
        self.stats = {
            "total_classified": 0,
            "api_calls": 0,
            "api_errors": 0,
            "fallback_used": 0,
        }

    def _init_client(self):
        """Initialize the LLM API client based on provider setting."""
        if not self.api_key:
            logger.warning(
                "No LLM API key configured. "
                "Set ANTHROPIC_API_KEY or GROQ_API_KEY in .env"
            )
            self.provider = "none"
            return

        try:
            if self.provider == "anthropic":
                import anthropic
                self.client = anthropic.Anthropic(api_key=self.api_key)
                logger.info(f"Anthropic client initialized (model: {self.model})")

            elif self.provider == "groq":
                from groq import Groq
                self.client = Groq(api_key=self.api_key)
                logger.info(f"Groq client initialized (model: {self.model})")

            else:
                logger.warning(f"Unknown LLM provider: {self.provider}")
                self.provider = "none"

        except ImportError as e:
            logger.error(f"LLM provider library not installed: {e}")
            self.provider = "none"
        except Exception as e:
            logger.error(f"Failed to initialize LLM client: {e}")
            self.provider = "none"

    def _build_prompt(self, text: str, max_chars: int = 3000) -> str:
        """
        Build the classification prompt for the LLM.

        Uses the CLASSIFICATION_PROMPT template from config.py and
        truncates the page content to fit within token limits.

        Args:
            text: Preprocessed page text
            max_chars: Maximum characters of page content to include

        Returns:
            Formatted prompt string
        """
        # Truncate if necessary
        truncated = text[:max_chars]
        if len(text) > max_chars:
            truncated += "\n[... content truncated ...]"

        # Format the prompt template
        prompt = CLASSIFICATION_PROMPT.format(
            categories=", ".join(CRIME_CATEGORIES),
            page_content=truncated,
        )

        return prompt

    def _call_anthropic(self, prompt: str) -> str:
        """
        Make an API call to Anthropic Claude.

        Args:
            prompt: The classification prompt

        Returns:
            LLM response text
        """
        response = self.client.messages.create(
            model=self.model,
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text

    def _call_groq(self, prompt: str) -> str:
        """
        Make an API call to Groq.

        Args:
            prompt: The classification prompt

        Returns:
            LLM response text
        """
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=500,
            temperature=0.1,  # Low temperature for consistent classification
        )
        return response.choices[0].message.content

    def _parse_llm_response(self, response: str) -> dict:
        """
        Parse the LLM's response into a structured classification result.

        Expected LLM response format (from CLASSIFICATION_PROMPT):
            Category: <category_name>
            Confidence: <0.0-1.0>
            Reasoning: <explanation>
            Evidence: <key phrases from page>

        Args:
            response: Raw LLM response text

        Returns:
            Parsed dict with category, confidence, reasoning, evidence
        """
        result = {
            "category": "Other Illegal",
            "confidence": 0.5,
            "reasoning": "",
            "evidence": [],
        }

        try:
            # Try JSON first (some models format as JSON)
            if "{" in response:
                json_match = re.search(r"\{[^{}]*\}", response, re.DOTALL)
                if json_match:
                    parsed = json.loads(json_match.group())
                    result.update({
                        "category": parsed.get("category",
                                               parsed.get("Category",
                                                           "Other Illegal")),
                        "confidence": float(parsed.get("confidence",
                                                        parsed.get("Confidence",
                                                                    0.5))),
                        "reasoning": parsed.get("reasoning",
                                                parsed.get("Reasoning", "")),
                        "evidence": parsed.get("evidence",
                                               parsed.get("Evidence", [])),
                    })
                    return result

            # Fallback: parse line-by-line
            lines = response.strip().split("\n")
            for line in lines:
                line = line.strip()
                if line.lower().startswith("category:"):
                    cat = line.split(":", 1)[1].strip()
                    # Match to nearest valid category
                    for valid_cat in CRIME_CATEGORIES:
                        if valid_cat.lower() in cat.lower():
                            result["category"] = valid_cat
                            break

                elif line.lower().startswith("confidence:"):
                    try:
                        conf = re.search(r"[\d.]+", line.split(":", 1)[1])
                        if conf:
                            result["confidence"] = min(1.0, float(conf.group()))
                    except (ValueError, AttributeError):
                        pass

                elif line.lower().startswith("reasoning:"):
                    result["reasoning"] = line.split(":", 1)[1].strip()

                elif line.lower().startswith("evidence:"):
                    evidence_text = line.split(":", 1)[1].strip()
                    result["evidence"] = [
                        e.strip() for e in evidence_text.split(",")
                        if e.strip()
                    ]

        except Exception as e:
            logger.warning(f"Response parsing error: {e}")

        return result

    def classify(self, text: str, is_html: bool = True) -> dict:
        """
        Classify a page using the LLM agent.

        Pipeline:
            1. Preprocess text
            2. Build classification prompt
            3. Call LLM API
            4. Parse response
            5. Return structured result

        Falls back to keyword classification if LLM is unavailable.

        Args:
            text: Raw HTML or plain text
            is_html: Whether input is HTML

        Returns:
            Dict with category, confidence, reasoning, model info
        """
        self.stats["total_classified"] += 1

        # Preprocess
        clean_text = self.preprocessor.preprocess(text, is_html=is_html)

        # Check if LLM is available
        if self.provider == "none" or self.client is None:
            self.stats["fallback_used"] += 1
            return self._keyword_fallback(clean_text)

        # Build prompt
        prompt = self._build_prompt(clean_text)

        # Call LLM
        try:
            self.stats["api_calls"] += 1

            if self.provider == "anthropic":
                response = self._call_anthropic(prompt)
            elif self.provider == "groq":
                response = self._call_groq(prompt)
            else:
                return self._keyword_fallback(clean_text)

            # Parse response
            result = self._parse_llm_response(response)
            result["model"] = f"{self.provider}/{self.model}"
            result["raw_response"] = response[:500]  # Truncated for storage

            return result

        except Exception as e:
            self.stats["api_errors"] += 1
            logger.error(f"LLM classification error: {e}")
            # Fallback to keyword
            self.stats["fallback_used"] += 1
            return self._keyword_fallback(clean_text)

    def classify_batch(self, texts: list[str],
                        is_html: bool = True) -> list[dict]:
        """
        Classify multiple texts.

        Args:
            texts: List of raw text/HTML strings
            is_html: Whether inputs are HTML

        Returns:
            List of classification result dicts
        """
        results = []
        for i, text in enumerate(texts):
            if (i + 1) % 10 == 0:
                logger.info(f"Classifying {i + 1}/{len(texts)}...")
            results.append(self.classify(text, is_html))
        return results

    def _keyword_fallback(self, clean_text: str) -> dict:
        """
        Keyword-based classification fallback.

        Identical to MLClassifier._keyword_classify but returns
        the agentic format with reasoning field.

        Args:
            clean_text: Already-preprocessed text

        Returns:
            Classification result dict
        """
        from config import CATEGORY_KEYWORDS

        text_lower = clean_text.lower()
        scores = {}

        for category, keywords in CATEGORY_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw.lower() in text_lower)
            scores[category] = score

        total = sum(scores.values())
        if total == 0:
            return {
                "category": "Other Illegal",
                "confidence": 0.1,
                "reasoning": "No recognizable keywords found in page content.",
                "evidence": [],
                "model": "keyword_fallback",
            }

        best_category = max(scores, key=scores.get)
        confidence = scores[best_category] / total if total > 0 else 0.0

        # Build reasoning
        from config import CATEGORY_KEYWORDS
        matched_keywords = [
            kw for kw in CATEGORY_KEYWORDS.get(best_category, [])
            if kw.lower() in text_lower
        ]

        return {
            "category": best_category,
            "confidence": round(confidence, 4),
            "reasoning": (
                f"Keyword match: found {len(matched_keywords)} keywords "
                f"associated with '{best_category}' category."
            ),
            "evidence": matched_keywords[:10],
            "model": "keyword_fallback",
        }

    def get_stats(self) -> dict:
        """Get classification statistics."""
        return dict(self.stats)


# =============================================================================
# MODULE TEST
# =============================================================================
if __name__ == "__main__":
    print("Testing AgenticClassifier...")
    ac = AgenticClassifier()

    test_text = """
    <html><body>
    <h1>Hacking Services</h1>
    <p>Professional hacking services available. We offer:</p>
    <ul>
        <li>DDoS attacks for hire</li>
        <li>Zero-day exploits</li>
        <li>Ransomware deployment</li>
        <li>Database breaching</li>
    </ul>
    <p>Contact: hacker@protonmail.com</p>
    </body></html>
    """

    result = ac.classify(test_text)
    print(f"  Category: {result['category']}")
    print(f"  Confidence: {result['confidence']}")
    print(f"  Model: {result['model']}")
    print(f"  Reasoning: {result['reasoning']}")
    print(f"  Evidence: {result['evidence']}")
    print(f"  Stats: {ac.get_stats()}")
    print("  AgenticClassifier OK!")
