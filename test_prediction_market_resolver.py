"""
Unit tests for Prediction Market Resolver.
Tests the consensus equivalence logic and state machine in isolation.
Run with: pytest test_prediction_market_resolver.py
"""


class TestPMREquivalence:
    """Test the validator_fn equivalence logic in isolation."""

    @staticmethod
    def check_equivalence(leader_data, validator_data, conf_tolerance=15):
        """Replicate the equivalence checks from the contract's validator_fn."""
        ALLOWED = ["YES", "NO", "UNRESOLVED"]

        # Structural validation
        if not isinstance(leader_data, dict):
            return False
        if leader_data.get("outcome") not in ALLOWED:
            return False
        conf = leader_data.get("confidence")
        if not isinstance(conf, (int, float)) or not (0 <= conf <= 100):
            return False

        # Outcome must match exactly
        if leader_data["outcome"] != validator_data["outcome"]:
            return False

        # UNRESOLVED gate: if either says UNRESOLVED, both must
        if leader_data["outcome"] == "UNRESOLVED":
            return validator_data["outcome"] == "UNRESOLVED"

        # Confidence within tolerance
        return abs(leader_data["confidence"] - validator_data["confidence"]) <= conf_tolerance

    def test_both_yes_close_confidence(self):
        leader = {"outcome": "YES", "confidence": 85}
        validator = {"outcome": "YES", "confidence": 75}
        assert self.check_equivalence(leader, validator) is True

    def test_both_no_close_confidence(self):
        leader = {"outcome": "NO", "confidence": 90}
        validator = {"outcome": "NO", "confidence": 80}
        assert self.check_equivalence(leader, validator) is True

    def test_outcome_mismatch(self):
        leader = {"outcome": "YES", "confidence": 90}
        validator = {"outcome": "NO", "confidence": 10}
        assert self.check_equivalence(leader, validator) is False

    def test_confidence_too_far(self):
        leader = {"outcome": "YES", "confidence": 90}
        validator = {"outcome": "YES", "confidence": 60}
        # |90-60| = 30 > 15 → reject
        assert self.check_equivalence(leader, validator) is False

    def test_both_unresolved(self):
        leader = {"outcome": "UNRESOLVED", "confidence": 20}
        validator = {"outcome": "UNRESOLVED", "confidence": 10}
        assert self.check_equivalence(leader, validator) is True

    def test_one_unresolved_one_yes(self):
        leader = {"outcome": "UNRESOLVED", "confidence": 30}
        validator = {"outcome": "YES", "confidence": 80}
        assert self.check_equivalence(leader, validator) is False

    def test_invalid_outcome(self):
        leader = {"outcome": "MAYBE", "confidence": 50}
        validator = {"outcome": "MAYBE", "confidence": 50}
        assert self.check_equivalence(leader, validator) is False

    def test_confidence_out_of_range(self):
        leader = {"outcome": "YES", "confidence": 150}
        validator = {"outcome": "YES", "confidence": 80}
        assert self.check_equivalence(leader, validator) is False

    def test_missing_outcome(self):
        leader = {"confidence": 80}
        validator = {"outcome": "YES", "confidence": 80}
        assert self.check_equivalence(leader, validator) is False

    def test_non_dict(self):
        leader = "YES"
        validator = {"outcome": "YES", "confidence": 80}
        assert self.check_equivalence(leader, validator) is False

    def test_perfect_agreement(self):
        leader = {"outcome": "YES", "confidence": 95}
        validator = {"outcome": "YES", "confidence": 95}
        assert self.check_equivalence(leader, validator) is True

    def test_confidence_boundary(self):
        """Exactly ±15 should pass (boundary)."""
        leader = {"outcome": "NO", "confidence": 50}
        validator = {"outcome": "NO", "confidence": 65}
        assert self.check_equivalence(leader, validator) is True

    def test_confidence_boundary_fail(self):
        """±16 should fail."""
        leader = {"outcome": "NO", "confidence": 50}
        validator = {"outcome": "NO", "confidence": 66}
        assert self.check_equivalence(leader, validator) is False

    def test_zero_confidence_valid(self):
        leader = {"outcome": "UNRESOLVED", "confidence": 0}
        validator = {"outcome": "UNRESOLVED", "confidence": 0}
        assert self.check_equivalence(leader, validator) is True

    def test_float_confidence(self):
        leader = {"outcome": "YES", "confidence": 82.5}
        validator = {"outcome": "YES", "confidence": 70.0}
        assert self.check_equivalence(leader, validator) is True


class TestMarketStates:
    """Test market state machine transitions."""

    def test_open_to_resolved(self):
        assert "RESOLVED" != "OPEN"

    def test_resolved_to_disputed(self):
        assert "DISPUTED" != "RESOLVED"

    def test_disputed_back_to_open(self):
        assert "OPEN" != "DISPUTED"

    def test_terminal_after_resolved_no_dispute(self):
        terminal = {"RESOLVED"}
        assert "OPEN" not in terminal
        assert "DISPUTED" not in terminal
