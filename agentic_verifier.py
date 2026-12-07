"""
verification/agentic_verifier.py — LLM-Based Organization Verification
=========================================================================

Uses LLMs as intelligent verification agents to validate detected
criminal organizations. This is the final quality-control step.

Why Agentic Verification?
    - Automated clustering can produce false positives
    - Shared identifiers don't always mean the same organization
      (e.g., a shared Bitcoin address could be an exchange wallet)
    - LLMs can reason about context and assess whether a cluster
      makes sense as an organization
    - The LLM acts as a "cyber analyst" reviewing each detection

Verification Checks:
    1. Are the shared identifiers plausible organization links?
    2. Do the crime categories of member domains make sense together?
    3. Is the cluster size reasonable for an organization?
    4. Are there red flags for false positives?

Confidence Adjustment:
    - High confidence: LLM agrees with detection → keep
    - Medium confidence: LLM uncertain → flag for human review
    - Low confidence: LLM disagrees → downgrade or remove

Usage:
    from verification.agentic_verifier import AgenticVerifier
    verifier = AgenticVerifier()
    result = verifier.verify_organization(org_dict)
"""

import sys
import os
import json
import re
from datetime import datetime, timezone

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import (
    VERIFICATION_PROMPT, LLM_PROVIDER, LLM_API_KEY, LLM_MODEL,
    setup_logging
)

logger = setup_logging("agentic_verifier")


class AgenticVerifier:
    """
    LLM-based verification agent for criminal organization detections.

    Reviews each detected organization and assesses:
        - Validity: Is this a real organization?
        - Confidence: How certain is the detection?
        - Reasoning: Why is the assessment positive or negative?
        - Recommendations: What follow-up actions are needed?

    Attributes:
        provider: LLM provider name
        client: API client
        model: Model identifier
        stats: Verification statistics
    """

    def __init__(self):
        """Initialize the verification agent."""
        self.provider = LLM_PROVIDER
        self.api_key = LLM_API_KEY
        self.model = LLM_MODEL
        self.client = None
        self._init_client()

        self.stats = {
            "total_verified": 0,
            "confirmed": 0,
            "rejected": 0,
            "uncertain": 0,
            "api_errors": 0,
        }

    def _init_client(self):
        """Initialize the LLM API client."""
        if not self.api_key:
            self.provider = "none"
            return

        try:
            if self.provider == "anthropic":
                import anthropic
                self.client = anthropic.Anthropic(api_key=self.api_key)
            elif self.provider == "groq":
                from groq import Groq
                self.client = Groq(api_key=self.api_key)
            else:
                self.provider = "none"
        except (ImportError, Exception) as e:
            logger.warning(f"LLM client init failed: {e}")
            self.provider = "none"

    def _build_verification_prompt(self, organization: dict) -> str:
        """
        Build the verification prompt for the LLM.

        Args:
            organization: Organization dict from OrganizationDetector

        Returns:
            Formatted prompt string
        """
        # Build a summary of the organization
        org_summary = (
            f"Organization ID: {organization.get('org_id', 'Unknown')}\n"
            f"Member Domains ({organization.get('num_members', 0)}):\n"
        )
        for domain in organization.get("member_domains", []):
            org_summary += f"  - {domain}\n"

        org_summary += f"\nShared Identifiers ({organization.get('num_shared_identifiers', 0)}):\n"
        for ident in organization.get("shared_identifiers", [])[:10]:
            org_summary += (
                f"  - {ident['type']}: {ident['value'][:40]} "
                f"(found on {ident.get('num_domains', 0)} domains)\n"
            )

        org_summary += f"\nCrime Categories: {', '.join(organization.get('crime_categories', []))}\n"
        org_summary += f"Detection Confidence: {organization.get('confidence', 0)}\n"

        # Use VERIFICATION_PROMPT template from config
        prompt = VERIFICATION_PROMPT.format(
            organization_data=org_summary
        )

        return prompt

    def _call_llm(self, prompt: str) -> str:
        """Make an API call to the configured LLM provider."""
        if self.provider == "anthropic":
            response = self.client.messages.create(
                model=self.model,
                max_tokens=600,
                messages=[{"role": "user", "content": prompt}],
            )
            return response.content[0].text
        elif self.provider == "groq":
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=600,
                temperature=0.1,
            )
            return response.choices[0].message.content
        else:
            raise ValueError("No LLM provider configured")

    def _parse_verification_response(self, response: str) -> dict:
        """
        Parse the LLM's verification response.

        Expected format:
            Verdict: CONFIRMED / REJECTED / UNCERTAIN
            Adjusted Confidence: 0.0-1.0
            Reasoning: <explanation>
            Red Flags: <list of concerns>
            Recommendations: <follow-up actions>

        Args:
            response: Raw LLM response

        Returns:
            Parsed verification result dict
        """
        result = {
            "verdict": "UNCERTAIN",
            "adjusted_confidence": 0.5,
            "reasoning": "",
            "red_flags": [],
            "recommendations": [],
        }

        try:
            # Try JSON parsing first
            if "{" in response:
                json_match = re.search(r"\{[^{}]*\}", response, re.DOTALL)
                if json_match:
                    parsed = json.loads(json_match.group())
                    result.update({
                        "verdict": parsed.get("verdict",
                                              parsed.get("Verdict",
                                                          "UNCERTAIN")).upper(),
                        "adjusted_confidence": float(
                            parsed.get("adjusted_confidence",
                                       parsed.get("confidence", 0.5))
                        ),
                        "reasoning": parsed.get("reasoning",
                                                parsed.get("Reasoning", "")),
                        "red_flags": parsed.get("red_flags",
                                                parsed.get("Red Flags", [])),
                        "recommendations": parsed.get("recommendations",
                                                       parsed.get("Recommendations", [])),
                    })
                    return result

            # Line-by-line parsing
            for line in response.strip().split("\n"):
                line = line.strip()
                if line.lower().startswith("verdict:"):
                    verdict = line.split(":", 1)[1].strip().upper()
                    if verdict in ("CONFIRMED", "REJECTED", "UNCERTAIN"):
                        result["verdict"] = verdict

                elif "confidence" in line.lower() and ":" in line:
                    try:
                        conf = re.search(r"[\d.]+", line.split(":", 1)[1])
                        if conf:
                            result["adjusted_confidence"] = min(
                                1.0, float(conf.group())
                            )
                    except (ValueError, AttributeError):
                        pass

                elif line.lower().startswith("reasoning:"):
                    result["reasoning"] = line.split(":", 1)[1].strip()

                elif line.lower().startswith("red flag"):
                    flags = line.split(":", 1)[1].strip()
                    result["red_flags"] = [
                        f.strip() for f in flags.split(",") if f.strip()
                    ]

                elif line.lower().startswith("recommend"):
                    recs = line.split(":", 1)[1].strip()
                    result["recommendations"] = [
                        r.strip() for r in recs.split(",") if r.strip()
                    ]

        except Exception as e:
            logger.warning(f"Verification response parsing error: {e}")

        return result

    def verify_organization(self, organization: dict) -> dict:
        """
        Verify a single detected organization using LLM reasoning.

        Args:
            organization: Organization dict from OrganizationDetector

        Returns:
            Verification result with verdict and adjusted confidence
        """
        self.stats["total_verified"] += 1

        # If no LLM available, use rule-based verification
        if self.provider == "none" or self.client is None:
            return self._rule_based_verification(organization)

        try:
            prompt = self._build_verification_prompt(organization)
            response = self._call_llm(prompt)
            result = self._parse_verification_response(response)
            result["model"] = f"{self.provider}/{self.model}"
            result["raw_response"] = response[:500]

            # Update stats
            verdict = result["verdict"]
            if verdict == "CONFIRMED":
                self.stats["confirmed"] += 1
            elif verdict == "REJECTED":
                self.stats["rejected"] += 1
            else:
                self.stats["uncertain"] += 1

            return result

        except Exception as e:
            self.stats["api_errors"] += 1
            logger.error(f"Verification API error: {e}")
            return self._rule_based_verification(organization)

    def _rule_based_verification(self, organization: dict) -> dict:
        """
        Fallback rule-based verification when LLM is unavailable.

        Rules:
            - ≥3 shared identifiers + ≤10 members → CONFIRMED
            - 1-2 shared identifiers + ≤5 members → UNCERTAIN
            - 0 shared identifiers or >20 members → REJECTED
            - Mixed crime categories reduce confidence

        Args:
            organization: Organization dict

        Returns:
            Verification result dict
        """
        num_members = organization.get("num_members", 0)
        num_shared = organization.get("num_shared_identifiers", 0)
        categories = organization.get("crime_categories", [])
        confidence = organization.get("confidence", 0.5)

        red_flags = []
        recommendations = []

        # Check shared identifiers
        if num_shared == 0:
            red_flags.append("No shared identifiers found")
            verdict = "REJECTED"
            adjusted = 0.1

        elif num_shared >= 3 and num_members <= 10:
            verdict = "CONFIRMED"
            adjusted = min(confidence * 1.1, 0.95)

        elif num_shared >= 1 and num_members <= 5:
            verdict = "UNCERTAIN"
            adjusted = confidence * 0.9
            recommendations.append("Manual review recommended")

        else:
            verdict = "UNCERTAIN"
            adjusted = confidence * 0.8

        # Check for red flags
        if num_members > 20:
            red_flags.append(
                f"Large cluster ({num_members} members) may indicate "
                "shared infrastructure, not organization"
            )
            adjusted *= 0.7

        if len(set(categories)) > 3:
            red_flags.append(
                "Highly diverse crime categories suggest unrelated sites"
            )
            adjusted *= 0.8

        # Check identifier types
        shared_ids = organization.get("shared_identifiers", [])
        id_types = set(i.get("type", "") for i in shared_ids)
        if "bitcoin" in id_types and len(id_types) == 1:
            red_flags.append(
                "Only Bitcoin address shared — could be exchange wallet"
            )
            adjusted *= 0.85

        # Update stats
        if verdict == "CONFIRMED":
            self.stats["confirmed"] += 1
        elif verdict == "REJECTED":
            self.stats["rejected"] += 1
        else:
            self.stats["uncertain"] += 1

        return {
            "verdict": verdict,
            "adjusted_confidence": round(max(0.0, min(1.0, adjusted)), 4),
            "reasoning": (
                f"Rule-based: {num_shared} shared identifiers across "
                f"{num_members} domains."
            ),
            "red_flags": red_flags,
            "recommendations": recommendations,
            "model": "rule_based_fallback",
        }

    def verify_all(self, organizations: list[dict]) -> list[dict]:
        """
        Verify all detected organizations.

        Args:
            organizations: List of organization dicts

        Returns:
            List of organizations with verification results added
        """
        logger.info(f"Verifying {len(organizations)} organizations...")

        for i, org in enumerate(organizations):
            logger.info(
                f"  [{i + 1}/{len(organizations)}] Verifying {org['org_id']}..."
            )
            verification = self.verify_organization(org)
            org["verification"] = verification
            org["verified_confidence"] = verification["adjusted_confidence"]

        logger.info(
            f"Verification complete: "
            f"{self.stats['confirmed']} confirmed, "
            f"{self.stats['rejected']} rejected, "
            f"{self.stats['uncertain']} uncertain"
        )

        return organizations

    def get_stats(self) -> dict:
        """Get verification statistics."""
        return dict(self.stats)


# =============================================================================
# MODULE TEST
# =============================================================================
if __name__ == "__main__":
    print("Testing AgenticVerifier...")
    verifier = AgenticVerifier()

    test_org = {
        "org_id": "ORG-0001",
        "member_domains": ["market1.onion", "market2.onion", "market3.onion"],
        "num_members": 3,
        "shared_identifiers": [
            {"type": "email", "value": "boss@proton.me", "num_domains": 3},
            {"type": "bitcoin", "value": "1A1zP1...", "num_domains": 2},
        ],
        "num_shared_identifiers": 2,
        "crime_categories": ["Drugs", "Drugs"],
        "confidence": 0.75,
    }

    result = verifier.verify_organization(test_org)
    print(f"  Verdict: {result['verdict']}")
    print(f"  Adjusted confidence: {result['adjusted_confidence']}")
    print(f"  Reasoning: {result['reasoning']}")
    print(f"  Red flags: {result['red_flags']}")
    print(f"  Model: {result['model']}")
    print(f"  Stats: {verifier.get_stats()}")
    print("  AgenticVerifier OK!")
