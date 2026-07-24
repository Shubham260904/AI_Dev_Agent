"""
Unit tests for Root Cause Analyzer and Fix Generator integration.
"""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from src.tools.fix_generator import generate_fixes
from src.tools.root_cause_analyzer import (
    API_FAILURE,
    COMPILATION_ERROR,
    CONFIGURATION_ERROR,
    DEPENDENCY_ERROR,
    ENVIRONMENT_ERROR,
    IMPORT_ERROR,
    LOGIC_BUG,
    PERMISSION_ERROR,
    RUNTIME_ERROR,
    SYNTAX_ERROR,
    VALID_ERROR_TYPES,
    analyze_root_cause,
    classify_error_type_deterministic,
)


class TestRootCauseAnalyzer(unittest.TestCase):

    def test_valid_error_types_count(self):
        """Verify exactly 10 error categories exist as requested."""
        self.assertEqual(len(VALID_ERROR_TYPES), 10)
        expected = [
            "Syntax Error",
            "Compilation Error",
            "Runtime Error",
            "Dependency Error",
            "Import Error",
            "Configuration Error",
            "Environment Error",
            "Logic Bug",
            "Permission Error",
            "API Failure",
        ]
        self.assertEqual(VALID_ERROR_TYPES, expected)

    def test_deterministic_classification_all_categories(self):
        """Test deterministic categorization for all 10 error types."""
        # 1. Import Error
        res = classify_error_type_deterministic(stdout="", stderr="ModuleNotFoundError: No module named 'foo'")
        self.assertEqual(res, IMPORT_ERROR)

        # 2. Dependency Error
        res = classify_error_type_deterministic(stdout="", stderr="ERROR: Could not find a version that satisfies the requirement bar")
        self.assertEqual(res, DEPENDENCY_ERROR)

        # 3. Syntax Error
        res = classify_error_type_deterministic(stdout="", stderr="SyntaxError: invalid syntax")
        self.assertEqual(res, SYNTAX_ERROR)

        # 4. Compilation Error
        res = classify_error_type_deterministic(stdout="", stderr="fatal error: stdio.h: No such file", command="gcc main.c")
        self.assertEqual(res, COMPILATION_ERROR)

        # 5. Permission Error
        res = classify_error_type_deterministic(stdout="", stderr="PermissionError: [Errno 13] Permission denied: '/etc/shadow'")
        self.assertEqual(res, PERMISSION_ERROR)

        # 6. Environment Error
        res = classify_error_type_deterministic(stdout="", stderr="'gcc' is not recognized as an internal or external command")
        self.assertEqual(res, ENVIRONMENT_ERROR)

        # 7. Configuration Error
        res = classify_error_type_deterministic(stdout="", stderr="json.decoder.JSONDecodeError: Expecting value: line 1 column 1")
        self.assertEqual(res, CONFIGURATION_ERROR)

        # 8. API Failure
        res = classify_error_type_deterministic(stdout="", stderr="ConnectionRefusedError: Connection refused on port 8080")
        self.assertEqual(res, API_FAILURE)

        # 9. Logic Bug
        res = classify_error_type_deterministic(stdout="", stderr="AssertionError: Expected 42 but got 0")
        self.assertEqual(res, LOGIC_BUG)

        # 10. Runtime Error
        res = classify_error_type_deterministic(stdout="", stderr="ZeroDivisionError: division by zero")
        self.assertEqual(res, RUNTIME_ERROR)

    def test_analyze_root_cause_json_schema(self):
        """Verify the dictionary structure returned by analyze_root_cause."""
        rca = analyze_root_cause(
            stdout="",
            stderr="ModuleNotFoundError: No module named 'requests'",
            command="python main.py",
            file_path="main.py",
        )
        self.assertIn("error_type", rca)
        self.assertIn("root_cause", rca)
        self.assertIn("confidence", rca)
        self.assertIn("affected_files", rca)
        self.assertIn("recommended_fix_strategy", rca)

        self.assertEqual(rca["error_type"], IMPORT_ERROR)
        self.assertIsInstance(rca["confidence"], float)
        self.assertGreaterEqual(rca["confidence"], 0.0)
        self.assertLessEqual(rca["confidence"], 1.0)
        self.assertIsInstance(rca["affected_files"], list)

    def test_never_raises_on_empty_input(self):
        """Verify graceful fallback without throwing exceptions on empty inputs."""
        rca = analyze_root_cause()
        self.assertEqual(rca["error_type"], RUNTIME_ERROR)
        self.assertIsNotNone(rca["root_cause"])

    def test_fix_generator_consumes_root_cause_json(self):
        """Verify Fix Generator consumes Root Cause Analyzer JSON payload."""
        rca_payload = {
            "error_type": "Import Error",
            "root_cause": "No module named 'flask'",
            "confidence": 0.95,
            "affected_files": ["app.py"],
            "recommended_fix_strategy": "Install flask package using pip",
        }
        plan = generate_fixes(rca_payload, code_context="import flask", file_path="app.py")
        self.assertIn("fixes", plan)
        self.assertGreater(len(plan["fixes"]), 0)
        self.assertEqual(plan["fixes"][0]["target"], "flask")
        self.assertEqual(plan["fixes"][0]["type"], "install_dependency")


if __name__ == "__main__":
    unittest.main()
