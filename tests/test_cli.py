import unittest
from pathlib import Path
from openmetrics_text_check.cli import run

class ValidatorTests(unittest.TestCase):
    def test_argv_not_list(self):
        self.assertEqual(run("not-a-list"), (2, '', 'usage: openmetrics-text-check <path>\n'))

    def test_argv_missing_path(self):
        self.assertEqual(run(["openmetrics-text-check"]), (2, '', 'usage: openmetrics-text-check <path>\n'))

    def test_argv_extra_arg(self):
        self.assertEqual(run(["openmetrics-text-check", "a", "b"]), (2, '', 'usage: openmetrics-text-check <path>\n'))

    def test_argv_non_str_path(self):
        self.assertEqual(run(["openmetrics-text-check", 123]), (2, '', 'usage: openmetrics-text-check <path>\n'))

    def test_reader_not_found(self):
        def reader(path):
            raise FileNotFoundError()
        self.assertEqual(run(["openmetrics-text-check", "x"], reader), (2, '', 'not-found\n'))

    def test_reader_is_directory(self):
        def reader(path):
            raise IsADirectoryError()
        self.assertEqual(run(["openmetrics-text-check", "x"], reader), (2, '', 'not-file\n'))

    def test_reader_permission_error(self):
        def reader(path):
            raise PermissionError()
        self.assertEqual(run(["openmetrics-text-check", "x"], reader), (2, '', 'not-readable\n'))

    def test_reader_value_error(self):
        def reader(path):
            raise ValueError()
        self.assertEqual(run(["openmetrics-text-check", "x"], reader), (2, '', 'not-readable\n'))

    def test_reader_non_bytes_return(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: "text"), (2, '', 'not-readable\n'))

    def test_reader_bytearray_rejected(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: bytearray(b"# EOF\n")), (2, '', 'not-readable\n'))

    def test_literal_dash_and_help_paths(self):
        def reader(path):
            self.assertEqual(path, "--help")
            return b"# EOF\n"
        self.assertEqual(run(["openmetrics-text-check", "--help"], reader), (0, 'ok\n', ''))

    def test_literal_empty_path_not_found(self):
        def reader(path):
            raise FileNotFoundError()
        self.assertEqual(run(["openmetrics-text-check", ""], reader), (2, '', 'not-found\n'))

    def test_empty_file_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b''), (1, 'fail: empty-file\n', ''))

    def test_utf8_bom_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'\xef\xbb\xbf# EOF\n'), (1, 'fail: utf8-bom\n', ''))

    def test_invalid_utf8_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# HELP a \xff\n# EOF\n'), (1, 'fail: not-utf8\n', ''))

    def test_crlf_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo 1\r\n# EOF\r\n'), (1, 'fail: cr-not-allowed\n', ''))

    def test_cr_inside_label_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo{a="x\ry"} 1\n# EOF\n'), (1, 'fail: cr-not-allowed\n', ''))

    def test_eof_only_no_trailing_lf_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# EOF'), (0, 'ok\n', ''))

    def test_eof_only_with_trailing_lf_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# EOF\n'), (0, 'ok\n', ''))

    def test_missing_eof_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo 1\n'), (1, 'fail: missing-eof\n', ''))

    def test_missing_eof_truncated_histogram_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="1"} 2\n'), (1, 'fail: missing-eof\n', ''))

    def test_trailing_blank_after_eof_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# EOF\n\n'), (1, 'fail: line 2: trailing-after-eof\n', ''))

    def test_trailing_line_after_early_eof_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# EOF\nfoo 1\n# EOF\n'), (1, 'fail: line 2: trailing-after-eof\n', ''))

    def test_eof_trailing_space_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# EOF \n'), (1, 'fail: line 1: bad-comment\n', ''))

    def test_lowercase_eof_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# eof\n'), (1, 'fail: line 1: bad-comment\n', ''))

    def test_blank_line_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'\n# EOF\n'), (1, 'fail: line 1: blank-line\n', ''))

    def test_whitespace_only_line_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b' \t \n# EOF\n'), (1, 'fail: line 1: blank-line\n', ''))

    def test_arbitrary_comment_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# Prometheus comment\nfoo 1\n# EOF\n'), (1, 'fail: line 1: bad-comment\n', ''))

    def test_nul_in_help_and_label_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# HELP foo a\x00b\nfoo{k="x\x00y"} 1\n# EOF\n'), (0, 'ok\n', ''))

    def test_unicode_line_separator_not_split_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# HELP foo a\xe2\x80\xa8b\xc2\x85c\nfoo{k="x\xe2\x80\xa9y"} 1\n# EOF\n'), (0, 'ok\n', ''))

    def test_metadata_reordered_help_unit_type_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# HELP req_seconds Latency\n# UNIT req_seconds seconds\n# TYPE req_seconds counter\nreq_seconds_total 1\n# EOF\n'), (0, 'ok\n', ''))

    def test_empty_help_and_empty_unit_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE foo info\n# UNIT foo \n# HELP foo \nfoo_info 1\n# EOF\n'), (0, 'ok\n', ''))

    def test_help_missing_space_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# HELP foo\n# EOF\n'), (1, 'fail: line 1: bad-metadata\n', ''))

    def test_help_unescaped_quote_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# HELP foo say "hi"\n# EOF\n'), (1, 'fail: line 1: bad-metadata\n', ''))

    def test_help_dangling_backslash_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# HELP foo trail\\\n# EOF\n'), (1, 'fail: line 1: bad-metadata\n', ''))

    def test_help_valid_escapes_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# HELP foo line\\nquote\\"slash\\\\other\\a\nfoo 1\n# EOF\n'), (0, 'ok\n', ''))

    def test_type_uppercase_metric_type_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE foo Counter\n# EOF\n'), (1, 'fail: line 1: bad-metadata\n', ''))

    def test_type_unknown_type_name_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE foo timer\n# EOF\n'), (1, 'fail: line 1: bad-metadata\n', ''))

    def test_type_invalid_metricname_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE 9bad gauge\n# EOF\n'), (1, 'fail: line 1: bad-metadata\n', ''))

    def test_type_extra_space_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE foo  gauge\n# EOF\n'), (1, 'fail: line 1: bad-metadata\n', ''))

    def test_duplicate_type_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE foo gauge\n# TYPE foo gauge\n# EOF\n'), (1, 'fail: line 2: duplicate-metadata\n', ''))

    def test_duplicate_unit_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# UNIT foo_s s\n# UNIT foo_s s\n# EOF\n'), (1, 'fail: line 2: duplicate-metadata\n', ''))

    def test_duplicate_help_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# HELP foo one\n# HELP foo two\n# EOF\n'), (1, 'fail: line 2: duplicate-metadata\n', ''))

    def test_metadata_after_samples_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE foo gauge\nfoo 1\n# HELP foo late\n# EOF\n'), (1, 'fail: line 3: metadata-after-samples\n', ''))

    def test_metadata_after_implicit_sample_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo 1\n# TYPE foo gauge\n# EOF\n'), (1, 'fail: line 2: metadata-after-samples\n', ''))

    def test_unit_invalid_chars_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE foo_m gauge\n# UNIT foo_m m/s\n# EOF\n'), (1, 'fail: line 2: bad-metadata\n', ''))

    def test_unit_forbidden_on_info_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# UNIT app_v1 v1\n# TYPE app_v1 info\napp_v1_info 1\n# EOF\n'), (1, 'fail: line 1: unit-forbidden\n', ''))

    def test_unit_forbidden_on_stateset_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE mode_s stateset\n# UNIT mode_s s\n# EOF\n'), (1, 'fail: line 2: unit-forbidden\n', ''))

    def test_unit_suffix_mismatch_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE req counter\n# UNIT req seconds\nreq_total 1\n# EOF\n'), (1, 'fail: line 2: unit-suffix-mismatch\n', ''))

    def test_unit_empty_prefix_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE _seconds gauge\n# UNIT _seconds seconds\n_seconds 1\n# EOF\n'), (1, 'fail: line 2: unit-suffix-mismatch\n', ''))

    def test_zero_sample_family_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE empty_gauge gauge\n# HELP next_m desc\nnext_m 1\n# EOF\n'), (0, 'ok\n', ''))

    def test_duplicate_family_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE foo gauge\nfoo 1\n# TYPE bar gauge\nbar 2\n# TYPE foo gauge\n# EOF\n'), (1, 'fail: line 5: duplicate-family\n', ''))

    def test_interleaved_implicit_families_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo 1\nbar 2\nfoo 3\n# EOF\n'), (1, 'fail: line 3: duplicate-family\n', ''))

    def test_clash_counter_and_total_gauge_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE foo counter\nfoo_total 1\n# TYPE foo_total gauge\nfoo_total 2\n# EOF\n'), (1, 'fail: line 3: sample-name-clash\n', ''))

    def test_clash_total_gauge_then_counter_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE foo_total gauge\n# TYPE foo counter\n# EOF\n'), (1, 'fail: line 2: sample-name-clash\n', ''))

    def test_clash_counter_and_created_implicit_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE foo counter\nfoo_total 1\nfoo_created 100\nbar 1\nfoo_created 2\n# EOF\n'), (1, 'fail: line 5: sample-name-clash\n', ''))

    def test_clash_info_and_info_gauge_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE app info\n# TYPE app_info gauge\n# EOF\n'), (1, 'fail: line 2: sample-name-clash\n', ''))

    def test_no_clash_gauge_and_gauge_total_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE foo gauge\nfoo 1\n# TYPE foo_total gauge\nfoo_total 2\n# EOF\n'), (0, 'ok\n', ''))

    def test_no_clash_untyped_foo_and_foo_total_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo 1\nfoo_total 2\n# EOF\n'), (0, 'ok\n', ''))

    def test_sample_empty_braces_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo{} 1\n# EOF\n'), (0, 'ok\n', ''))

    def test_sample_colon_in_metricname_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'job:http_req:rate5m 1.5\n# EOF\n'), (0, 'ok\n', ''))

    def test_sample_trailing_comma_labels_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo{a="1",} 1\n# EOF\n'), (1, 'fail: line 1: bad-labels\n', ''))

    def test_sample_space_inside_labels_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo{ a="1"} 1\n# EOF\n'), (1, 'fail: line 1: bad-labels\n', ''))

    def test_sample_space_after_comma_labels_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo{a="1", b="2"} 1\n# EOF\n'), (1, 'fail: line 1: bad-labels\n', ''))

    def test_sample_colon_in_label_name_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo{a:b="1"} 1\n# EOF\n'), (1, 'fail: line 1: bad-labels\n', ''))

    def test_sample_digit_start_label_name_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo{1a="1"} 1\n# EOF\n'), (1, 'fail: line 1: bad-labels\n', ''))

    def test_sample_duplicate_label_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo{a="1",a="2"} 1\n# EOF\n'), (1, 'fail: line 1: duplicate-label\n', ''))

    def test_sample_unclosed_label_quote_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo{a="1} 1\n# EOF\n'), (1, 'fail: line 1: bad-labels\n', ''))

    def test_sample_dangling_backslash_label_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo{a="1\\"} 1\n# EOF\n'), (1, 'fail: line 1: bad-labels\n', ''))

    def test_sample_double_space_before_value_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo  1\n# EOF\n'), (1, 'fail: line 1: bad-sample\n', ''))

    def test_sample_tab_before_value_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo\t1\n# EOF\n'), (1, 'fail: line 1: bad-sample\n', ''))

    def test_sample_trailing_space_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo 1 \n# EOF\n'), (1, 'fail: line 1: bad-sample\n', ''))

    def test_sample_extra_token_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo 1 2 3\n# EOF\n'), (1, 'fail: line 1: bad-sample\n', ''))

    def test_sample_numbers_variety_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'a 0042\nb .5\nc 1.\nd 1.5E-2\ne +Inf\nf -infinity\ng NaN\nh -0.0\n# EOF\n'), (0, 'ok\n', ''))

    def test_sample_signed_nan_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo +NaN\n# EOF\n'), (1, 'fail: line 1: bad-sample\n', ''))

    def test_sample_neg_nan_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo -nan\n# EOF\n'), (1, 'fail: line 1: bad-sample\n', ''))

    def test_sample_underscore_number_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo 1_000\n# EOF\n'), (1, 'fail: line 1: bad-sample\n', ''))

    def test_sample_float64_overflow_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo 1e400\n# EOF\n'), (1, 'fail: line 1: bad-sample\n', ''))

    def test_sample_nonfinite_timestamp_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo 1 +Inf\n# EOF\n'), (1, 'fail: line 1: bad-sample\n', ''))

    def test_sample_nan_timestamp_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo 1 NaN\n# EOF\n'), (1, 'fail: line 1: bad-sample\n', ''))

    def test_sample_overflow_timestamp_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo 1 1e400\n# EOF\n'), (1, 'fail: line 1: bad-sample\n', ''))

    def test_sample_negative_timestamp_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'foo 1 -10.5\n# EOF\n'), (0, 'ok\n', ''))

    def test_sample_huge_4500_digit_exponent_and_zeros_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: ("foo 0e" + "9"*4500 + "\nbar 1e-" + "9"*4500 + "\nbaz " + "0"*4500 + "1\n# EOF\n").encode("utf-8")), (0, 'ok\n', ''))

    def test_invalid_suffix_gauge_total_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE g gauge\ng_total 1\n# EOF\n'), (1, 'fail: line 2: invalid-sample-suffix\n', ''))

    def test_invalid_suffix_counter_base_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc 1\n# EOF\n'), (1, 'fail: line 2: invalid-sample-suffix\n', ''))

    def test_invalid_suffix_info_base_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE i info\ni 1\n# EOF\n'), (1, 'fail: line 2: invalid-sample-suffix\n', ''))

    def test_invalid_suffix_gaugehistogram_created_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE gh gaugehistogram\ngh_bucket{le="+Inf"} 1\ngh_created 100\n# EOF\n'), (1, 'fail: line 3: invalid-sample-suffix\n', ''))

    def test_invalid_suffix_gaugehistogram_sum_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE gh gaugehistogram\ngh_bucket{le="+Inf"} 1\ngh_sum 1\n# EOF\n'), (1, 'fail: line 3: invalid-sample-suffix\n', ''))

    def test_invalid_suffix_histogram_gcount_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="+Inf"} 1\nh_gcount 1\n# EOF\n'), (1, 'fail: line 3: invalid-sample-suffix\n', ''))

    def test_counter_valid_total_inf_and_created_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc_total 0\nc_total{k="a"} +Inf\nc_created{k="a"} -5.5\n# EOF\n'), (0, 'ok\n', ''))

    def test_counter_negative_total_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc_total -0.1\n# EOF\n'), (1, 'fail: line 2: bad-counter-value\n', ''))

    def test_counter_nan_total_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc_total NaN\n# EOF\n'), (1, 'fail: line 2: bad-counter-value\n', ''))

    def test_counter_nonfinite_created_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc_created +Inf\n# EOF\n'), (1, 'fail: line 2: bad-created-value\n', ''))

    def test_info_value_1_point_0_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE app info\napp_info{v="1"} 1.0\n# EOF\n'), (0, 'ok\n', ''))

    def test_info_value_not_1_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE app info\napp_info{v="1"} 0\n# EOF\n'), (1, 'fail: line 2: bad-info-value\n', ''))

    def test_stateset_valid_0_1_and_empty_state_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE st stateset\nst{st=""} 0.0\nst{st="on"} 1.0\n# EOF\n'), (0, 'ok\n', ''))

    def test_stateset_missing_family_label_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE st stateset\nst{other="a"} 1\n# EOF\n'), (1, 'fail: line 2: missing-stateset-label\n', ''))

    def test_stateset_bad_value_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE st stateset\nst{st="a"} 2\n# EOF\n'), (1, 'fail: line 2: bad-stateset-value\n', ''))

    def test_summary_valid_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE s summary\ns{quantile="0"} 0\ns{quantile="0.5"} NaN\ns{quantile="1.0"} +Inf\ns_count 17.0\ns_sum 12.5\ns_created 1700000000\n# EOF\n'), (0, 'ok\n', ''))

    def test_summary_missing_quantile_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE s summary\ns 1.0\n# EOF\n'), (1, 'fail: line 2: missing-quantile-label\n', ''))

    def test_summary_quantile_above_1_precision_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE s summary\ns{quantile="1.00000000000000000001"} 1.0\n# EOF\n'), (1, 'fail: line 2: bad-quantile-label\n', ''))

    def test_summary_quantile_negative_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE s summary\ns{quantile="-0.01"} 1.0\n# EOF\n'), (1, 'fail: line 2: bad-quantile-label\n', ''))

    def test_summary_quantile_neg_value_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE s summary\ns{quantile="0.5"} -0.1\n# EOF\n'), (1, 'fail: line 2: bad-summary-value\n', ''))

    def test_summary_duplicate_quantile_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE s summary\ns{quantile="0.5"} 1\ns{quantile="0.50"} 2\n# EOF\n'), (1, 'fail: line 3: duplicate-quantile\n', ''))

    def test_summary_quantile_label_on_count_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE s summary\ns_count{quantile="0.5"} 1\n# EOF\n'), (1, 'fail: line 2: forbidden-quantile-label\n', ''))

    def test_summary_fractional_count_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE s summary\ns_count 1.5\n# EOF\n'), (1, 'fail: line 2: bad-summary-value\n', ''))

    def test_summary_high_precision_fractional_count_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE s summary\ns_count 9007199254740992.5\n# EOF\n'), (1, 'fail: line 2: bad-summary-value\n', ''))

    def test_summary_negative_sum_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE s summary\ns_sum -1\n# EOF\n'), (1, 'fail: line 2: bad-summary-value\n', ''))

    def test_summary_nan_created_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE s summary\ns_created NaN\n# EOF\n'), (1, 'fail: line 2: bad-created-value\n', ''))

    def test_histogram_label_order_and_timestamp_grouping_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{a="1",b="2",le="1"} 2 100\nh_bucket{b="2",le="+Inf",a="1"} 5 100.0\nh_sum{b="2",a="1"} 3.5 1e2\nh_count{a="1",b="2"} 5 100\n# EOF\n'), (0, 'ok\n', ''))

    def test_histogram_negative_le_without_sum_count_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="-2.0"} 1\nh_bucket{le="-1.0"} 2\nh_bucket{le="+Inf"} 3\nh_created 1700000000\n# EOF\n'), (0, 'ok\n', ''))

    def test_histogram_missing_le_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket 1\n# EOF\n'), (1, 'fail: line 2: missing-le-label\n', ''))

    def test_histogram_le_lowercase_inf_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="+inf"} 1\n# EOF\n'), (1, 'fail: line 2: bad-le-label\n', ''))

    def test_histogram_le_neg_inf_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="-Inf"} 1\nh_bucket{le="+Inf"} 1\n# EOF\n'), (1, 'fail: line 2: bad-le-label\n', ''))

    def test_histogram_le_nan_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="NaN"} 1\n# EOF\n'), (1, 'fail: line 2: bad-le-label\n', ''))

    def test_histogram_le_on_sum_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="+Inf"} 1\nh_sum{le="1"} 1\n# EOF\n'), (1, 'fail: line 3: forbidden-le-label\n', ''))

    def test_histogram_fractional_bucket_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="+Inf"} 1.5\n# EOF\n'), (1, 'fail: line 2: bad-histogram-value\n', ''))

    def test_histogram_duplicate_le_numeric_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="1"} 1\nh_bucket{le="1.0"} 1\nh_bucket{le="+Inf"} 1\n# EOF\n'), (1, 'fail: line 3: histogram-duplicate-le\n', ''))

    def test_histogram_unsorted_le_negative_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="-1"} 1\nh_bucket{le="-2"} 1\nh_bucket{le="+Inf"} 1\n# EOF\n'), (1, 'fail: line 3: histogram-unsorted-le\n', ''))

    def test_histogram_unsorted_le_after_inf_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="+Inf"} 1\nh_bucket{le="1"} 1\n# EOF\n'), (1, 'fail: line 3: histogram-unsorted-le\n', ''))

    def test_histogram_non_cumulative_bucket_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="1"} 5\nh_bucket{le="+Inf"} 4\n# EOF\n'), (1, 'fail: line 3: histogram-non-cumulative-bucket\n', ''))

    def test_histogram_missing_inf_bucket_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="1"} 2\n# EOF\n'), (1, 'fail: line 2: histogram-missing-inf-bucket\n', ''))

    def test_histogram_sum_without_count_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="+Inf"} 2\nh_sum 1.5\n# EOF\n'), (1, 'fail: line 2: histogram-sum-without-count\n', ''))

    def test_histogram_count_without_sum_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="+Inf"} 2\nh_count 2\n# EOF\n'), (1, 'fail: line 2: histogram-count-without-sum\n', ''))

    def test_histogram_sum_with_negative_le_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="-1"} 1\nh_bucket{le="+Inf"} 2\nh_sum 1\nh_count 2\n# EOF\n'), (1, 'fail: line 2: histogram-sum-with-negative-le\n', ''))

    def test_histogram_count_mismatch_high_precision_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="+Inf"} 9007199254740993\nh_sum 1\nh_count 9007199254740992\n# EOF\n'), (1, 'fail: line 2: histogram-count-mismatch\n', ''))

    def test_histogram_duplicate_sum_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="+Inf"} 1\nh_sum 1\nh_sum 1\nh_count 1\n# EOF\n'), (1, 'fail: line 4: duplicate-sample\n', ''))

    def test_gaugehistogram_negative_gsum_with_negative_le_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE gh gaugehistogram\ngh_bucket{le="-5"} 1\ngh_bucket{le="+Inf"} 2\ngh_gsum -Inf\ngh_gcount 2.0\n# EOF\n'), (0, 'ok\n', ''))

    def test_gaugehistogram_negative_gsum_without_negative_le_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE gh gaugehistogram\ngh_bucket{le="0.5"} 1\ngh_bucket{le="+Inf"} 2\ngh_gsum -1.0\ngh_gcount 2\n# EOF\n'), (1, 'fail: line 2: gaugehistogram-negative-gsum-without-negative-le\n', ''))

    def test_gaugehistogram_gsum_without_gcount_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE gh gaugehistogram\ngh_bucket{le="+Inf"} 2\ngh_gsum 1\n# EOF\n'), (1, 'fail: line 2: gaugehistogram-gsum-without-gcount\n', ''))

    def test_gaugehistogram_gcount_without_gsum_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE gh gaugehistogram\ngh_bucket{le="+Inf"} 2\ngh_gcount 2\n# EOF\n'), (1, 'fail: line 2: gaugehistogram-gcount-without-gsum\n', ''))

    def test_gaugehistogram_gcount_mismatch_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE gh gaugehistogram\ngh_bucket{le="+Inf"} 2\ngh_gsum 1\ngh_gcount 3\n# EOF\n'), (1, 'fail: line 2: gaugehistogram-gcount-mismatch\n', ''))

    def test_gaugehistogram_nan_gsum_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE gh gaugehistogram\ngh_bucket{le="+Inf"} 2\ngh_gsum NaN\ngh_gcount 2\n# EOF\n'), (1, 'fail: line 3: bad-histogram-value\n', ''))

    def test_exemplar_counter_total_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc_total 5 # {trace_id="t1"} +Inf 1700000000.5\n# EOF\n'), (0, 'ok\n', ''))

    def test_exemplar_not_allowed_on_gauge_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE g gauge\ng 1 # {} 1\n# EOF\n'), (1, 'fail: line 2: exemplar-not-allowed\n', ''))

    def test_exemplar_not_allowed_on_counter_created_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc_created 100 # {} 1\n# EOF\n'), (1, 'fail: line 2: exemplar-not-allowed\n', ''))

    def test_exemplar_not_allowed_on_histogram_sum_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="+Inf"} 1\nh_sum 1 # {} 1\nh_count 1\n# EOF\n'), (1, 'fail: line 3: exemplar-not-allowed\n', ''))

    def test_exemplar_missing_braces_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc_total 1 # 1\n# EOF\n'), (1, 'fail: line 2: bad-exemplar\n', ''))

    def test_exemplar_duplicate_label_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc_total 1 # {a="1",a="2"} 1\n# EOF\n'), (1, 'fail: line 2: duplicate-label\n', ''))

    def test_exemplar_exact_128_codepoints_multibyte_and_escapes_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: ('# TYPE c counter\nc_total 1 # {a="' + "\u00e9"*60 + '\\n\\"\\\\' + "x"*64 + '"} 1\n# EOF\n').encode("utf-8")), (0, 'ok\n', ''))

    def test_exemplar_129_codepoints_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: ('# TYPE c counter\nc_total 1 # {a="' + "x"*128 + '"} 1\n# EOF\n').encode("utf-8")), (1, 'fail: line 2: exemplar-too-long\n', ''))

    def test_exemplar_undefined_escape_counts_two_codepoints_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: ('# TYPE c counter\nc_total 1 # {a="' + "x"*126 + '\\z"} 1\n# EOF\n').encode("utf-8")), (1, 'fail: line 2: exemplar-too-long\n', ''))

    def test_exemplar_bucket_equal_le_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="0.5"} 1 # {} 0.5\nh_bucket{le="+Inf"} 1\n# EOF\n'), (0, 'ok\n', ''))

    def test_exemplar_bucket_above_le_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="0.5"} 1 # {} 0.5000000000000000001\nh_bucket{le="+Inf"} 1\n# EOF\n'), (1, 'fail: line 2: exemplar-value-out-of-range\n', ''))

    def test_exemplar_bucket_inf_value_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="+Inf"} 1 # {} +Inf\n# EOF\n'), (1, 'fail: line 2: exemplar-value-out-of-range\n', ''))

    def test_exemplar_bucket_nan_value_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="+Inf"} 1 # {} NaN\n# EOF\n'), (1, 'fail: line 2: exemplar-value-out-of-range\n', ''))

    def test_sample_clean(self):
        self.assertEqual(run(["openmetrics-text-check", 'samples/clean.om']), (0, 'ok\n', ''))

    def test_sample_bad(self):
        self.assertEqual(run(["openmetrics-text-check", 'samples/bad.om']), (1, 'fail: line 4: histogram-non-cumulative-bucket\n', ''))

    def test_duplicate_gauge_untimestamped_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE g gauge\ng 1\ng 2\n# EOF\n'), (1, 'fail: line 3: duplicate-sample\n', ''))

    def test_duplicate_gauge_same_timestamp_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE g gauge\ng 1 100\ng{} 2 100.0\n# EOF\n'), (1, 'fail: line 3: duplicate-sample\n', ''))

    def test_duplicate_unknown_info_stateset_counter_summary_fails(self):
        cases = [
            b'u 1\nu 2\n# EOF\n',
            b'# TYPE app info\napp_info{v="1"} 1\napp_info{v="1"} 1\n# EOF\n',
            b'# TYPE st stateset\nst{st="on"} 1\nst{st="on"} 0\n# EOF\n',
            b'# TYPE c counter\nc_total 1\nc_total 2\n# EOF\n',
            b'# TYPE c counter\nc_total 1\nc_created 10\nc_created 20\n# EOF\n',
            b'# TYPE s summary\ns_count 1\ns_count 2\n# EOF\n',
            b'# TYPE s summary\ns_sum 1\ns_sum 2\n# EOF\n',
            b'# TYPE s summary\ns_created 1\ns_created 2\n# EOF\n',
        ]
        for data in cases:
            code, out, err = run(["openmetrics-text-check", "x"], lambda path, d=data: d)
            self.assertEqual((code, err), (1, ''), data)
            self.assertIn('duplicate-sample\n', out, data)

    def test_counter_created_without_total_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc_created 123\n# EOF\n'), (1, 'fail: line 2: counter-missing-total\n', ''))
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc_total{k="a"} 1\nc_created{k="b"} 123\n# EOF\n'), (1, 'fail: line 3: counter-missing-total\n', ''))
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc_total 1 100\nc_created 10 200\n# EOF\n'), (1, 'fail: line 3: counter-missing-total\n', ''))

    def test_counter_created_with_matching_total_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc_created 10 100\nc_total 1 100.0\nc_total 2 200\nc_created 10 200\n# EOF\n'), (0, 'ok\n', ''))

    def test_descending_timestamps_fail_per_metric(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE g gauge\ng 1 200\ng 2 100\n# EOF\n'), (1, 'fail: line 3: out-of-order-timestamp\n', ''))
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE c counter\nc_total 1 100\nc_total 2 200\nc_created 50 100\n# EOF\n'), (1, 'fail: line 4: out-of-order-timestamp\n', ''))
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE st stateset\nst{st="a"} 1 200\nst{st="b"} 0 100\n# EOF\n'), (1, 'fail: line 3: out-of-order-timestamp\n', ''))
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE s summary\ns{quantile="0.5"} 1 200\ns_count 2 100\n# EOF\n'), (1, 'fail: line 3: out-of-order-timestamp\n', ''))
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE h histogram\nh_bucket{le="+Inf"} 1 200\nh_bucket{le="+Inf"} 2 100\n# EOF\n'), (1, 'fail: line 3: out-of-order-timestamp\n', ''))

    def test_increasing_and_independent_metric_timestamps_ok(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE g gauge\ng{a="1"} 1 100\ng{a="1"} 2 200\ng{a="2"} 3 50\n# EOF\n'), (0, 'ok\n', ''))
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE st stateset\nst{st="a"} 1 100\nst{st="b"} 0 100\nst{st="a"} 0 200\nst{st="b"} 1 200\n# EOF\n'), (0, 'ok\n', ''))

    def test_mixed_timestamped_and_untimestamped_fails(self):
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE g gauge\ng 1\ng 2 100\n# EOF\n'), (1, 'fail: line 3: mixed-timestamps\n', ''))
        self.assertEqual(run(["openmetrics-text-check", "x"], lambda path: b'# TYPE g gauge\ng 1 100\ng 2\n# EOF\n'), (1, 'fail: line 3: mixed-timestamps\n', ''))
