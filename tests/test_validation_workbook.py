from __future__ import annotations

import re
import sqlite3
import unittest
from datetime import date
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree

from finance_mvp.historical.service import (
    generate_financial_validation_report,
    get_financial_validation_report_path,
    persist_historical_ledger,
)
from tests.support import repo_scratch_dir
from tests.test_historical_ledger import make_assignment, make_result, make_transaction, with_categorization


class ValidationWorkbookTests(unittest.TestCase):
    def test_workbook_generation_succeeds_and_expected_sheets_exist(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = self._seed_historical_data(tmpdir)
            output_path = tmpdir / "output" / result.batch.batch_date / "financial_validation_report.xlsx"

            generated_path = generate_financial_validation_report(tmpdir, output_path, account_id=1)

            self.assertEqual(output_path, generated_path)
            self.assertTrue(generated_path.exists())
            self.assertGreater(generated_path.stat().st_size, 0)
            with ZipFile(generated_path) as workbook:
                entries = set(workbook.namelist())
                self.assertIn("xl/workbook.xml", entries)
                self.assertIn("xl/worksheets/sheet1.xml", entries)
                self.assertIn("xl/worksheets/sheet2.xml", entries)
                self.assertIn("xl/worksheets/sheet3.xml", entries)
                self.assertIn("xl/worksheets/sheet4.xml", entries)
                self.assertIn("xl/worksheets/sheet5.xml", entries)
                workbook_xml = workbook.read("xl/workbook.xml").decode("utf-8")
            sheet_names = re.findall(r'<sheet name="([^"]+)"', workbook_xml)
            self.assertEqual(
                [
                    "Histórico de Importações",
                    "Transações Históricas",
                    "Resumo Mensal",
                    "Resumo Mensal por Categoria",
                    "Diagnóstico de Validação",
                ],
                sheet_names,
            )

    def test_workbook_contains_required_headers(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = self._seed_historical_data(tmpdir)
            output_path = tmpdir / "output" / result.batch.batch_date / "financial_validation_report.xlsx"

            generated_path = generate_financial_validation_report(tmpdir, output_path, account_id=1)

            with ZipFile(generated_path) as workbook:
                self.assertEqual(
                    [
                        "data_lote",
                        "conta",
                        "ficheiro_csv",
                        "ficheiro_pdf",
                        "periodo_inicio",
                        "periodo_fim",
                        "transacoes_inseridas",
                        "transacoes_duplicadas",
                        "estado_sobreposicao",
                        "timestamp_importacao",
                    ],
                    self._sheet_headers(workbook, 1),
                )
                self.assertEqual(
                    [
                        "conta",
                        "data_lote",
                        "linha_origem",
                        "data_lancamento",
                        "data_valor",
                        "data_operacao",
                        "montante_assinado",
                        "saldo_corrente",
                        "tipo_linha",
                        "estabelecimento_canonico",
                        "categoria",
                        "subcategoria",
                        "origem_categorizacao",
                        "papel_financeiro",
                        "papel_planeamento",
                        "origem_semantica",
                    ],
                    self._sheet_headers(workbook, 2),
                )
                self.assertEqual(
                    [
                        "mes",
                        "total_receitas",
                        "total_despesas",
                        "total_transferencias",
                        "total_pagamentos_cartao_credito",
                        "total_investimentos",
                        "total_tarifas",
                        "total_impostos",
                        "total_levantamentos_dinheiro",
                        "fluxo_caixa_operacional_liquido",
                    ],
                    self._sheet_headers(workbook, 3),
                )
                self.assertEqual(
                    ["mes", "categoria", "subcategoria", "montante", "numero_transacoes"],
                    self._sheet_headers(workbook, 4),
                )
                self.assertEqual(["metrica", "valor"], self._sheet_headers(workbook, 5))

    def test_export_does_not_alter_stored_data_or_immutable_fields(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = self._seed_historical_data(tmpdir)
            output_path = tmpdir / "output" / result.batch.batch_date / "financial_validation_report.xlsx"

            before = self._fetch_historical_snapshot(tmpdir)
            generate_financial_validation_report(tmpdir, output_path, account_id=1)
            after = self._fetch_historical_snapshot(tmpdir)

            self.assertEqual(before["historical_transaction_count"], after["historical_transaction_count"])
            self.assertEqual(before["semantics_count"], after["semantics_count"])
            self.assertEqual(before["signed_amount"], after["signed_amount"])
            self.assertEqual(before["running_balance"], after["running_balance"])
            self.assertEqual(before["row_type"], after["row_type"])
            self.assertEqual(before["reconciliation_status"], after["reconciliation_status"])
            self.assertEqual(before["reconciliation_difference"], after["reconciliation_difference"])

    def test_default_validation_report_path_uses_latest_import_batch(self) -> None:
        with repo_scratch_dir() as tmpdir:
            older = with_categorization(
                make_result(
                    batch_date="20260331",
                    transactions=(make_transaction(1, "Salary March", "4000.00", "5000.00", booking_date=date(2026, 3, 31)),),
                    period_from=date(2026, 3, 1),
                    period_until=date(2026, 3, 31),
                ),
                (
                    make_assignment(
                        make_transaction(1, "Salary March", "4000.00", "5000.00", booking_date=date(2026, 3, 31)),
                        canonical_merchant="Employer AG",
                        payment_type="bank_transfer",
                        transaction_key="salary-march",
                        category="Income",
                        subcategory="Salary",
                    ),
                ),
            )
            persist_historical_ledger(older, tmpdir)

            latest = self._seed_historical_data(tmpdir)

            path = get_financial_validation_report_path(tmpdir)

            self.assertEqual(
                tmpdir / "output" / latest.batch.batch_date / "financial_validation_report.xlsx",
                path,
            )

    @staticmethod
    def _seed_historical_data(tmpdir: Path):
        salary = make_transaction(1, "Salary April", "5000.00", "6000.00", booking_date=date(2026, 4, 1))
        groceries = make_transaction(
            2,
            "Debit card payment Migros Basel",
            "-120.00",
            "5880.00",
            booking_date=date(2026, 4, 2),
        )
        card_bill = make_transaction(
            3,
            "Swisscard credit card bill payment",
            "-900.00",
            "4980.00",
            booking_date=date(2026, 4, 3),
        )
        result = with_categorization(
            make_result(
                batch_date="20260430",
                transactions=(salary, groceries, card_bill),
                period_from=date(2026, 4, 1),
                period_until=date(2026, 4, 30),
            ),
            (
                make_assignment(
                    salary,
                    canonical_merchant="Employer AG",
                    payment_type="bank_transfer",
                    transaction_key="salary",
                    category="Income",
                    subcategory="Salary",
                ),
                make_assignment(
                    groceries,
                    canonical_merchant="Migros",
                    payment_type="card",
                    transaction_key="groceries",
                    category="Groceries",
                ),
                make_assignment(
                    card_bill,
                    canonical_merchant="Swisscard",
                    payment_type="transfer",
                    transaction_key="card-bill",
                    category="Transfers",
                    subcategory="Card Payment",
                ),
            ),
        )
        persist_historical_ledger(result, tmpdir)
        return result

    @staticmethod
    def _fetch_historical_snapshot(tmpdir: Path) -> dict[str, object]:
        connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
        connection.row_factory = sqlite3.Row
        try:
            row = connection.execute(
                """
                SELECT signed_amount, running_balance, row_type, reconciliation_status, reconciliation_difference
                FROM historical_transactions
                WHERE source_row_number = 2
                """
            ).fetchone()
            historical_transaction_count = connection.execute(
                "SELECT COUNT(*) AS count FROM historical_transactions"
            ).fetchone()["count"]
            semantics_count = connection.execute(
                "SELECT COUNT(*) AS count FROM transaction_financial_semantics"
            ).fetchone()["count"]
        finally:
            connection.close()
        return {
            "historical_transaction_count": int(historical_transaction_count),
            "semantics_count": int(semantics_count),
            "signed_amount": row["signed_amount"],
            "running_balance": row["running_balance"],
            "row_type": row["row_type"],
            "reconciliation_status": row["reconciliation_status"],
            "reconciliation_difference": row["reconciliation_difference"],
        }

    @staticmethod
    def _sheet_headers(workbook: ZipFile, sheet_index: int) -> list[str]:
        xml = workbook.read(f"xl/worksheets/sheet{sheet_index}.xml")
        root = ElementTree.fromstring(xml)
        namespace = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        row = root.find("main:sheetData/main:row", namespace)
        if row is None:
            return []
        headers: list[str] = []
        for cell in row.findall("main:c", namespace):
            inline = cell.find("main:is/main:t", namespace)
            if inline is not None:
                headers.append(inline.text or "")
                continue
            value = cell.find("main:v", namespace)
            headers.append("" if value is None else value.text or "")
        return headers


if __name__ == "__main__":
    unittest.main()
