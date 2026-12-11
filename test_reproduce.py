import tempfile
from pathlib import Path
import unittest

from reproduce import check_input, compare_values, sha256


class ReproductionChecks(unittest.TestCase):
    def test_hash_check_rejects_same_size_different_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'input'
            path.write_bytes(b'first')
            expected = dict(bytes=5, sha256=sha256(path))
            check_input(path, expected)
            path.write_bytes(b'other')
            with self.assertRaisesRegex(ValueError, 'snapshot mismatch'):
                check_input(path, expected)

    def test_missing_inputs_fail_with_instructions(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, 'Missing input'):
                check_input(Path(directory) / 'missing', dict(bytes=1, sha256='unused'))

    def test_metrics_accept_small_numeric_drift(self):
        compare_values({'metric': .47836148}, {'metric': .47836149}, 1e-6)

    def test_metrics_reject_missing_or_nonfinite_values(self):
        for actual in [{}, {'metric': float('nan')}, {'metric': float('inf')}]:
            with self.assertRaises(ValueError):
                compare_values(actual, {'metric': .47836149}, 1e-6)

    def test_sample_counts_require_exact_equality(self):
        with self.assertRaises(ValueError):
            compare_values({'rows': 609201}, {'rows': 609202}, 1e-6)

    def test_nested_profiles_cannot_be_substituted(self):
        with self.assertRaises(ValueError):
            compare_values({'paper_text': {'time_series_r2': .4075}},
                           {'paper_text': {'time_series_r2': .3571}}, 1e-6)


if __name__ == '__main__':
    unittest.main()
