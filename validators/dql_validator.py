"""
validators/dql_validator.py
Validates generated DQL to ensure only safe SELECT statements are returned.
"""

import re
import logging

logger = logging.getLogger(__name__)

# Operations that are never allowed in generated DQL
FORBIDDEN_KEYWORDS = [
    "DELETE", "UPDATE", "INSERT", "DROP", "ALTER",
    "TRUNCATE", "EXECUTE", "EXEC", "CREATE", "GRANT",
    "REVOKE", "CALL", "MERGE",
]

# Expected beginning of every safe DQL query
ALLOWED_START = re.compile(r"^\s*SELECT\b", re.IGNORECASE)


class DQLValidator:
    def validate(self, dql: str) -> dict:
        """
        Check that dql is a safe SELECT-only statement.
        Returns { "safe": bool, "reason": str }
        """
        if not dql or not dql.strip():
            return {"safe": False, "reason": "Empty query returned."}

        # Must start with SELECT
        if not ALLOWED_START.match(dql):
            return {
                "safe": False,
                "reason": "Query must begin with SELECT. Non-SELECT statements are not allowed.",
            }

        # Tokenise and check for forbidden keywords
        # Use word-boundary regex to avoid false positives (e.g. "EXECUTE" inside a string value)
        for keyword in FORBIDDEN_KEYWORDS:
            pattern = re.compile(r"\b" + re.escape(keyword) + r"\b", re.IGNORECASE)
            if pattern.search(dql):
                logger.warning("Forbidden keyword '%s' found in DQL: %s", keyword, dql[:200])
                return {
                    "safe": False,
                    "reason": f"Forbidden operation '{keyword}' detected in generated query.",
                }

        # Basic length sanity check
        if len(dql) > 4000:
            return {"safe": False, "reason": "Generated query is unusually long. Please refine your request."}

        return {"safe": True, "reason": ""}

    def assess_complexity(self, dql: str) -> str:
        """
        Rough complexity label based on query structure.
        Returns 'Simple' | 'Moderate' | 'Complex'
        """
        dql_upper = dql.upper()
        score = 0
        if "JOIN" in dql_upper:
            score += 2
        if "WHERE" not in dql_upper:
            score += 2
        if "SELECT *" in dql_upper:
            score += 1
        if dql_upper.count("AND") > 2 or dql_upper.count("OR") > 1:
            score += 1
        if "ORDER BY" in dql_upper or "GROUP BY" in dql_upper:
            score += 1

        if score <= 1:
            return "Simple"
        elif score <= 3:
            return "Moderate"
        return "Complex"
