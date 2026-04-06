export type TabKey =
  | "transactions"
  | "anomalies"
  | "statementSummary"
  | "csvPdfComparison"
  | "batchDiagnostics"
  | "importHistory"
  | "monthlySummary"
  | "historicalTransactions"
  | "categorization"
  | "merchantMapping"
  | "rules";

export interface ShellBatchDetails {
  batch_date: string;
  details_text: string;
}

export interface ShellData {
  title: string;
  subtitle: string;
  summary_message: string;
  available_batches: string[];
  selected_batch: string;
  batch_details: ShellBatchDetails[];
}

export interface ImportBatch {
  batch_id: string;
  matched_account: string;
  statement_period: string;
  inserted_rows: number;
  skipped_duplicates: number;
  overlap_status: "none" | "possible" | "detected";
  processing_status: "ready" | "reconciled" | "warning";
  latest_artifacts: string[];
}

export interface TransactionRecord {
  transaction_id: string;
  source_row_number: number;
  booking_date: string;
  value_date: string;
  raw_description: string;
  counterparty_guess: string;
  debit: number | null;
  credit: number | null;
  signed_amount: number;
  running_balance: number;
  row_type: "opening_balance" | "transaction";
  reconciliation_status: "matched" | "warning" | "failed";
  reconciliation_difference: number;
}

export interface AnomalyRecord {
  category: string;
  severity: "info" | "warning" | "high";
  source_row_number: number;
  transaction_number: string;
  message: string;
}

export interface TextPanelsData {
  statement_summary: string;
  csv_pdf_comparison: string;
  batch_diagnostics: string;
  import_history: string;
  monthly_summary: string;
}

export interface HistoricalTransactionRecord {
  historical_transaction_id: string;
  batch_date: string;
  source_row_number: number;
  booking_date: string;
  raw_description: string;
  signed_amount: number;
  financial_role: string;
  planning_role: string;
  semantic_source: string;
  semantic_reason: string;
  updated_at: string;
}

export interface CategorizationRecord {
  date: string;
  raw_description: string;
  canonical_merchant: string;
  payment_type: string;
  signed_amount: number;
  category: string;
  subcategory: string;
  confidence: number;
  source: string;
  source_detail: string;
  rule_name: string;
  enrichment_status: string;
  enrichment_confidence: number | null;
  needs_review: boolean;
  recurring_candidate: boolean;
  transaction_key: string;
  traceability: string;
}

export interface MerchantMappingRecord {
  canonical_merchant: string;
  default_category: string;
  default_subcategory: string;
  mapping_source: string;
  linked_rule_count: number;
  last_used: string;
  last_updated: string;
  enabled: boolean;
}

export interface RuleCondition {
  field: string;
  operator: string;
  value?: string;
  min?: string;
  max?: string;
}

export interface RuleRecord {
  rule_id: string;
  name: string;
  source: string;
  priority: number;
  enabled: boolean;
  category: string;
  subcategory: string;
  confidence: number;
  conditions_summary: string;
  conditions: RuleCondition[];
  preview: string;
  test_result: string;
  last_match_count: number;
}
