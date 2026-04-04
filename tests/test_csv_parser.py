from __future__ import annotations

import unittest
from pathlib import Path

from finance_mvp.parser.csv_parser import parse_csv_statement
from tests.support import repo_scratch_dir


CSV_SAMPLE = """Account number:;1234;
IBAN:;CH00 0000 0000 0000 0000 0;
From:;2026-01-01;
Until:;2026-01-31;
Opening balance:;10.00;
Closing balance:;15.00;
Valued in:;CHF;
Numbers of transactions in this period:;2;

Trade date;Trade time;Booking date;Value date;Currency;Debit;Credit;Individual amount;Balance;Transaction no.;Description1;Description2;Description3;Footnotes;
2026-01-02;;2026-01-02;2026-01-02;CHF;-5.00;;;5.00;A1;Coffee Shop;;;;
2026-01-03;;2026-01-03;2026-01-03;CHF;;10.00;;15.00;A2;Salary;;;;
"""


class CsvParserTests(unittest.TestCase):
    def test_parses_metadata_and_transactions(self) -> None:
        with repo_scratch_dir() as tmpdir:
            path = tmpdir / "sample.csv"
            path.write_text(CSV_SAMPLE, encoding="utf-8")

            metadata, transactions = parse_csv_statement(path)

            self.assertEqual("1234", metadata.account_number)
            self.assertEqual("CHF", metadata.currency)
            self.assertEqual(2, len(transactions))
            self.assertEqual("A2", transactions[1].transaction_number)


if __name__ == "__main__":
    unittest.main()
