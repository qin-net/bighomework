import csv

import pytest

from analyze import report

MONTHLY = (
    "month,total,source_only,test_only,both,other,both_ratio_all,both_ratio_touch\n"
    "2025-01,10,2,1,3,4,0.3,0.5\n"
    "2025-02,4,0,0,0,4,0.0,0\n"
    "2025-03,5,1,1,3,0,0.6,0.6\n"
)
BREAKDOWN = (
    "month,both,functions,assertions,helpers,parse_error,assertions_added_only,helpers_only,unclassified\n"
    "2025-01,3,2,2,1,0,0,0,1\n"
    "2025-02,0,0,0,0,0,0,0,0\n"
    "2025-03,3,3,3,2,0,0,0,0\n"
)
DELTAS = (
    "month,functions_added,asserts_added,asserts_removed,asserts_net\n"
    "2025-01,4,10,2,8\n"
    "2025-02,0,0,0,0\n"
    "2025-03,2,6,1,5\n"
)


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_summary_uses_hand_computed_totals(tmp_path):
    monthly = write(tmp_path, "monthly.csv", MONTHLY)
    text = report.generate(monthly)
    # 19 条提交，6 条同改，触及源码或测试 6+3+2=11 条。
    assert "19" in text and "6" in text
    assert "6/19 = 31.58%" in text
    assert "6/11 = 54.55%" in text


def test_monthly_table_has_header_totals_and_percentages(tmp_path):
    monthly = write(tmp_path, "monthly.csv", MONTHLY)
    text = report.generate(monthly)
    assert "| 月份 | 提交数 | 仅源码 | 仅测试 | 同改 | 其他 | both_ratio_all | both_ratio_touch |" in text
    assert "| 2025-01 | 10 | 2 | 1 | 3 | 4 | 30.00% | 50.00% |" in text
    assert "| 2025-02 | 4 | 0 | 0 | 0 | 4 | 0.00% | 0.00% |" in text
    assert "| 合计 | 19 | 3 | 2 | 6 | 8 | 31.58% | 54.55% |" in text


def test_empty_input_writes_header_only(tmp_path):
    monthly = write(tmp_path, "monthly.csv",
                     "month,total,source_only,test_only,both,other,both_ratio_all,both_ratio_touch\n")
    text = report.generate(monthly)
    assert "无数据" in text
    assert "| 合计 | 0 |" in text


def test_breakdown_and_deltas_are_optional(tmp_path):
    monthly = write(tmp_path, "monthly.csv", MONTHLY)
    plain = report.generate(monthly)
    assert "同改构成" not in plain and "测试函数与断言增量" not in plain
    text = report.generate(monthly, write(tmp_path, "both_breakdown.csv", BREAKDOWN),
                           write(tmp_path, "monthly_deltas.csv", DELTAS))
    assert "| 合计 | 6 | 5 | 5 | 3 | 0 | 0 | 0 | 1 |" in text
    assert "| 合计 | 6 | 16 | 3 | 13 |" in text


def test_missing_file_raises_value_error(tmp_path):
    with pytest.raises(ValueError):
        report.generate(tmp_path / "missing.csv")


def test_cli_writes_next_to_monthly_csv(tmp_path, capsys):
    monthly = write(tmp_path, "monthly.csv", MONTHLY)
    assert report.main([str(monthly)]) == 0
    target = tmp_path / "report_tables.md"
    assert target.is_file()
    assert target.read_text(encoding="utf-8") == report.generate(monthly)
    assert "report_tables.md" in capsys.readouterr().out


def test_cli_custom_out_and_missing_file(tmp_path, capsys):
    monthly = write(tmp_path, "monthly.csv", MONTHLY)
    target = tmp_path / "sub" / "tables.md"
    assert report.main([str(monthly), "--out", str(target)]) == 0
    assert target.is_file()
    assert report.main([str(tmp_path / "nope.csv")]) == 1
    assert "报告生成失败" in capsys.readouterr().err


def test_commas_and_whitespace_in_csv_are_tolerated(tmp_path):
    monthly = write(tmp_path, "monthly.csv",
                    "﻿month,total,source_only,test_only,both,other,both_ratio_all,both_ratio_touch\r\n"
                    "2025-01,2,1,0,1,0,0.5,0.5\r\n")
    text = report.generate(monthly)
    assert "| 2025-01 | 2 | 1 | 0 | 1 | 0 | 50.00% | 50.00% |" in text
