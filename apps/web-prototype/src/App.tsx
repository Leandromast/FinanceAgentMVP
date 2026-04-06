import { useMemo, useState } from "react";
import type { ReactNode } from "react";
import {
  anomalies,
  categorizationRows,
  historicalTransactions,
  importBatches,
  merchantMappings,
  rules,
  shellData,
  textPanels,
  transactions,
} from "./data";
import type {
  CategorizationRecord,
  HistoricalTransactionRecord,
  MerchantMappingRecord,
  RuleRecord,
  TabKey,
  TransactionRecord,
} from "./types";

const tabs: Array<{ key: TabKey; label: string }> = [
  { key: "transactions", label: "Transactions" },
  { key: "anomalies", label: "Anomalies" },
  { key: "statementSummary", label: "Statement Summary" },
  { key: "csvPdfComparison", label: "CSV/PDF Comparison" },
  { key: "batchDiagnostics", label: "Batch Diagnostics" },
  { key: "importHistory", label: "Import History" },
  { key: "monthlySummary", label: "Monthly Summary" },
  { key: "historicalTransactions", label: "Historical Transactions" },
  { key: "categorization", label: "Categorization" },
  { key: "merchantMapping", label: "Merchant Mapping" },
  { key: "rules", label: "Rules" },
];

function App() {
  const [activeTab, setActiveTab] = useState<TabKey>("transactions");
  const [selectedBatch, setSelectedBatch] = useState(shellData.selected_batch);
  const [selectedTransactionId, setSelectedTransactionId] = useState(transactions[0]?.transaction_id ?? "");
  const [selectedHistoricalId, setSelectedHistoricalId] = useState(
    historicalTransactions[0]?.historical_transaction_id ?? "",
  );
  const [selectedCategorizationKey, setSelectedCategorizationKey] = useState(
    categorizationRows[0]?.transaction_key ?? "",
  );
  const [selectedMappingMerchant, setSelectedMappingMerchant] = useState(
    merchantMappings[0]?.canonical_merchant ?? "",
  );
  const [selectedRuleId, setSelectedRuleId] = useState(rules[0]?.rule_id ?? "");
  const [categorizationSearch, setCategorizationSearch] = useState("");
  const [categorizationCategory, setCategorizationCategory] = useState("All");
  const [categorizationMerchant, setCategorizationMerchant] = useState("");
  const [categorizationSource, setCategorizationSource] = useState("All");
  const [categorizationPaymentType, setCategorizationPaymentType] = useState("All");
  const [uncategorizedOnly, setUncategorizedOnly] = useState(false);
  const [lowConfidenceOnly, setLowConfidenceOnly] = useState(false);
  const [needsReviewOnly, setNeedsReviewOnly] = useState(false);
  const [recurringOnly, setRecurringOnly] = useState(false);
  const [mappingSearch, setMappingSearch] = useState("");
  const [mappingCategorySearch, setMappingCategorySearch] = useState("");

  const selectedBatchMeta = useMemo(
    () => importBatches.find((item) => item.batch_id === selectedBatch),
    [selectedBatch],
  );
  const selectedBatchDetails = useMemo(
    () => shellData.batch_details.find((item) => item.batch_date === selectedBatch)?.details_text ?? "No batch selected.",
    [selectedBatch],
  );
  const selectedTransaction = useMemo(
    () => transactions.find((item) => item.transaction_id === selectedTransactionId) ?? transactions[0],
    [selectedTransactionId],
  );
  const selectedHistoricalTransaction = useMemo(
    () =>
      historicalTransactions.find((item) => item.historical_transaction_id === selectedHistoricalId) ??
      historicalTransactions[0],
    [selectedHistoricalId],
  );
  const filteredCategorizationRows = useMemo(() => {
    const search = categorizationSearch.trim().toLowerCase();
    return categorizationRows.filter((row) => {
      const matchesSearch =
        search.length === 0 ||
        row.raw_description.toLowerCase().includes(search) ||
        row.canonical_merchant.toLowerCase().includes(search) ||
        row.transaction_key.toLowerCase().includes(search);
      const matchesCategory = categorizationCategory === "All" || row.category === categorizationCategory;
      const matchesMerchant =
        categorizationMerchant.trim().length === 0 ||
        row.canonical_merchant.toLowerCase().includes(categorizationMerchant.trim().toLowerCase());
      const matchesSource = categorizationSource === "All" || row.source === categorizationSource;
      const matchesPaymentType = categorizationPaymentType === "All" || row.payment_type === categorizationPaymentType;
      const matchesUncategorized = !uncategorizedOnly || row.category === "Uncategorized";
      const matchesLowConfidence = !lowConfidenceOnly || row.confidence < 0.8;
      const matchesNeedsReview = !needsReviewOnly || row.needs_review;
      const matchesRecurring = !recurringOnly || row.recurring_candidate;
      return (
        matchesSearch &&
        matchesCategory &&
        matchesMerchant &&
        matchesSource &&
        matchesPaymentType &&
        matchesUncategorized &&
        matchesLowConfidence &&
        matchesNeedsReview &&
        matchesRecurring
      );
    });
  }, [
    categorizationCategory,
    categorizationMerchant,
    categorizationPaymentType,
    categorizationSearch,
    categorizationSource,
    lowConfidenceOnly,
    needsReviewOnly,
    recurringOnly,
    uncategorizedOnly,
  ]);
  const selectedCategorizationRow = useMemo(
    () =>
      filteredCategorizationRows.find((item) => item.transaction_key === selectedCategorizationKey) ??
      filteredCategorizationRows[0] ??
      categorizationRows[0],
    [filteredCategorizationRows, selectedCategorizationKey],
  );
  const filteredMappings = useMemo(() => {
    const merchantNeedle = mappingSearch.trim().toLowerCase();
    const categoryNeedle = mappingCategorySearch.trim().toLowerCase();
    return merchantMappings.filter((item) => {
      const matchesMerchant =
        merchantNeedle.length === 0 || item.canonical_merchant.toLowerCase().includes(merchantNeedle);
      const matchesCategory =
        categoryNeedle.length === 0 ||
        item.default_category.toLowerCase().includes(categoryNeedle) ||
        item.default_subcategory.toLowerCase().includes(categoryNeedle);
      return matchesMerchant && matchesCategory;
    });
  }, [mappingCategorySearch, mappingSearch]);
  const selectedMapping = useMemo(
    () =>
      filteredMappings.find((item) => item.canonical_merchant === selectedMappingMerchant) ??
      filteredMappings[0] ??
      merchantMappings[0],
    [filteredMappings, selectedMappingMerchant],
  );
  const selectedRule = useMemo(
    () => rules.find((item) => item.rule_id === selectedRuleId) ?? rules[0],
    [selectedRuleId],
  );

  return (
    <div className="app-shell">
      <header className="app-header">
        <div>
          <p className="window-label">FinanceAgentMVP</p>
          <h1>{shellData.title}</h1>
          <p className="subtitle">{shellData.subtitle}</p>
        </div>
        <div className="header-statuses">
          <Badge tone="neutral">Read-only prototype</Badge>
          <Badge tone={selectedBatchMeta?.processing_status === "reconciled" ? "success" : "warning"}>
            {selectedBatchMeta?.processing_status ?? "fixture"}
          </Badge>
        </div>
      </header>

      <section className="toolbar surface-panel">
        <div className="toolbar-group">
          <label className="field">
            <span>Batch</span>
            <select value={selectedBatch} onChange={(event) => setSelectedBatch(event.target.value)}>
              {shellData.available_batches.map((batch) => (
                <option key={batch} value={batch}>
                  {batch}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="toolbar-group toolbar-actions">
          <button type="button" className="toolbar-button" disabled>
            Refresh Batches
          </button>
          <button type="button" className="toolbar-button toolbar-button-primary" disabled>
            Run Reconciliation
          </button>
          <button type="button" className="toolbar-button" disabled>
            Export Validation Workbook
          </button>
        </div>
        <p className="toolbar-summary">{shellData.summary_message}</p>
      </section>

      <section className="surface-panel detail-panel">
        <div className="section-title">
          <h2>Selected Batch</h2>
          {selectedBatchMeta ? (
            <div className="header-statuses">
              <Badge tone="neutral">{selectedBatchMeta.matched_account}</Badge>
              <Badge tone="neutral">{selectedBatchMeta.statement_period}</Badge>
            </div>
          ) : null}
        </div>
        <pre className="text-surface">{selectedBatchDetails}</pre>
      </section>

      <nav className="tab-strip" aria-label="Notebook tabs">
        {tabs.map((tab) => (
          <button
            key={tab.key}
            type="button"
            className={`tab-button ${activeTab === tab.key ? "is-active" : ""}`}
            onClick={() => setActiveTab(tab.key)}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      <main className="surface-panel main-panel">
        {activeTab === "transactions" ? (
          <TransactionsTab
            rows={transactions}
            selectedId={selectedTransaction?.transaction_id ?? ""}
            onSelect={setSelectedTransactionId}
          />
        ) : null}
        {activeTab === "anomalies" ? <AnomaliesTab /> : null}
        {activeTab === "statementSummary" ? (
          <TextTab title="Statement Summary" content={textPanels.statement_summary} />
        ) : null}
        {activeTab === "csvPdfComparison" ? (
          <TextTab title="CSV/PDF Comparison" content={textPanels.csv_pdf_comparison} />
        ) : null}
        {activeTab === "batchDiagnostics" ? (
          <TextTab title="Batch Diagnostics" content={textPanels.batch_diagnostics} />
        ) : null}
        {activeTab === "importHistory" ? <TextTab title="Import History" content={textPanels.import_history} /> : null}
        {activeTab === "monthlySummary" ? (
          <TextTab title="Monthly Summary" content={textPanels.monthly_summary} />
        ) : null}
        {activeTab === "historicalTransactions" ? (
          <HistoricalTransactionsTab
            rows={historicalTransactions}
            selectedRow={selectedHistoricalTransaction}
            onSelect={setSelectedHistoricalId}
          />
        ) : null}
        {activeTab === "categorization" ? (
          <CategorizationTab
            rows={filteredCategorizationRows}
            selectedRow={selectedCategorizationRow}
            selectedTransactionKey={selectedCategorizationRow?.transaction_key ?? ""}
            onSelect={setSelectedCategorizationKey}
            filters={{
              category: categorizationCategory,
              merchant: categorizationMerchant,
              paymentType: categorizationPaymentType,
              search: categorizationSearch,
              source: categorizationSource,
              uncategorizedOnly,
              lowConfidenceOnly,
              needsReviewOnly,
              recurringOnly,
            }}
            onChangeCategory={setCategorizationCategory}
            onChangeMerchant={setCategorizationMerchant}
            onChangePaymentType={setCategorizationPaymentType}
            onChangeSearch={setCategorizationSearch}
            onChangeSource={setCategorizationSource}
            onToggleLowConfidence={setLowConfidenceOnly}
            onToggleNeedsReview={setNeedsReviewOnly}
            onToggleRecurring={setRecurringOnly}
            onToggleUncategorized={setUncategorizedOnly}
            onResetFilters={() => {
              setCategorizationSearch("");
              setCategorizationCategory("All");
              setCategorizationMerchant("");
              setCategorizationSource("All");
              setCategorizationPaymentType("All");
              setUncategorizedOnly(false);
              setLowConfidenceOnly(false);
              setNeedsReviewOnly(false);
              setRecurringOnly(false);
            }}
          />
        ) : null}
        {activeTab === "merchantMapping" ? (
          <MerchantMappingTab
            rows={filteredMappings}
            selectedRow={selectedMapping}
            onSelect={setSelectedMappingMerchant}
            mappingSearch={mappingSearch}
            mappingCategorySearch={mappingCategorySearch}
            onChangeMappingSearch={setMappingSearch}
            onChangeMappingCategorySearch={setMappingCategorySearch}
            onResetFilters={() => {
              setMappingSearch("");
              setMappingCategorySearch("");
            }}
          />
        ) : null}
        {activeTab === "rules" ? (
          <RulesTab rows={rules} selectedRow={selectedRule} onSelect={setSelectedRuleId} />
        ) : null}
      </main>
    </div>
  );
}

function TransactionsTab(props: {
  rows: TransactionRecord[];
  selectedId: string;
  onSelect: (id: string) => void;
}) {
  return (
    <section className="tab-content">
      <div className="section-title">
        <h2>Transactions</h2>
        <p className="section-note">Original CSV row order preserved. Opening balance rows remain visible and visually distinct.</p>
      </div>
      <DataTable>
        <table className="grid-table">
          <thead>
            <tr>
              <th>Source Row Number</th>
              <th>Booking Date</th>
              <th>Value Date</th>
              <th>Raw Description</th>
              <th>Counterparty Guess</th>
              <th>Debit</th>
              <th>Credit</th>
              <th>Signed Amount</th>
              <th>Running Balance</th>
              <th>Row Type</th>
              <th>Reconciliation Status</th>
              <th>Reconciliation Difference</th>
            </tr>
          </thead>
          <tbody>
            {props.rows.map((row) => (
              <tr
                key={row.transaction_id}
                className={[
                  props.selectedId === row.transaction_id ? "is-selected" : "",
                  row.row_type === "opening_balance" ? "is-opening" : "",
                  row.reconciliation_status === "failed" ? "is-danger" : "",
                  row.reconciliation_status === "warning" ? "is-warning" : "",
                ].join(" ")}
              >
                <td>
                  <button type="button" className="link-button" onClick={() => props.onSelect(row.transaction_id)}>
                    {row.source_row_number}
                  </button>
                </td>
                <td>{row.booking_date}</td>
                <td>{row.value_date}</td>
                <td>{row.raw_description}</td>
                <td>{row.counterparty_guess}</td>
                <td>{formatNullableCurrency(row.debit)}</td>
                <td>{formatNullableCurrency(row.credit)}</td>
                <td className={row.signed_amount >= 0 ? "amount-positive" : "amount-negative"}>
                  {formatCurrency(row.signed_amount)}
                </td>
                <td>{formatCurrency(row.running_balance)}</td>
                <td>{row.row_type}</td>
                <td>
                  <Badge tone={reconciliationTone(row.reconciliation_status)}>{row.reconciliation_status}</Badge>
                </td>
                <td>{formatCurrency(row.reconciliation_difference)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </DataTable>
    </section>
  );
}

function AnomaliesTab() {
  return (
    <section className="tab-content">
      <div className="section-title">
        <h2>Anomalies</h2>
        <p className="section-note">Anomalies remain a separate review surface, matching the desktop notebook.</p>
      </div>
      <DataTable>
        <table className="grid-table">
          <thead>
            <tr>
              <th>Category</th>
              <th>Severity</th>
              <th>Source Row Number</th>
              <th>Transaction Number</th>
              <th>Message</th>
            </tr>
          </thead>
          <tbody>
            {anomalies.map((row) => (
              <tr
                key={`${row.transaction_number}-${row.message}`}
                className={row.severity === "high" ? "is-danger" : row.severity === "warning" ? "is-warning" : ""}
              >
                <td>{row.category}</td>
                <td>
                  <Badge tone={row.severity === "high" ? "danger" : row.severity === "warning" ? "warning" : "neutral"}>
                    {row.severity}
                  </Badge>
                </td>
                <td>{row.source_row_number}</td>
                <td>{row.transaction_number}</td>
                <td>{row.message}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </DataTable>
    </section>
  );
}

function TextTab(props: { title: string; content: string }) {
  return (
    <section className="tab-content">
      <div className="section-title">
        <h2>{props.title}</h2>
      </div>
      <pre className="text-surface text-surface-large">{props.content}</pre>
    </section>
  );
}

function HistoricalTransactionsTab(props: {
  rows: HistoricalTransactionRecord[];
  selectedRow: HistoricalTransactionRecord | undefined;
  onSelect: (id: string) => void;
}) {
  return (
    <section className="tab-content">
      <fieldset className="editor-panel" disabled>
        <legend>Override Editor</legend>
        <div className="form-grid compact-form-grid">
          <label className="field">
            <span>Financial Role</span>
            <select value={props.selectedRow?.financial_role ?? ""}>
              <option>{props.selectedRow?.financial_role ?? ""}</option>
            </select>
          </label>
          <button type="button" className="toolbar-button" disabled>
            Save Financial Role
          </button>
        </div>
      </fieldset>

      <DataTable>
        <table className="grid-table">
          <thead>
            <tr>
              <th>Historical Transaction Id</th>
              <th>Batch Date</th>
              <th>Source Row Number</th>
              <th>Booking Date</th>
              <th>Raw Description</th>
              <th>Signed Amount</th>
              <th>Financial Role</th>
              <th>Planning Role</th>
              <th>Semantic Source</th>
              <th>Semantic Reason</th>
              <th>Updated At</th>
            </tr>
          </thead>
          <tbody>
            {props.rows.map((row) => (
              <tr
                key={row.historical_transaction_id}
                className={[
                  props.selectedRow?.historical_transaction_id === row.historical_transaction_id ? "is-selected" : "",
                  row.semantic_source === "manual_override" ? "is-info" : "",
                ].join(" ")}
              >
                <td>
                  <button type="button" className="link-button" onClick={() => props.onSelect(row.historical_transaction_id)}>
                    {row.historical_transaction_id}
                  </button>
                </td>
                <td>{row.batch_date}</td>
                <td>{row.source_row_number}</td>
                <td>{row.booking_date}</td>
                <td>{row.raw_description}</td>
                <td className={row.signed_amount >= 0 ? "amount-positive" : "amount-negative"}>
                  {formatCurrency(row.signed_amount)}
                </td>
                <td>{row.financial_role}</td>
                <td>{row.planning_role}</td>
                <td>{row.semantic_source}</td>
                <td>{row.semantic_reason}</td>
                <td>{row.updated_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </DataTable>

    </section>
  );
}

function CategorizationTab(props: {
  rows: CategorizationRecord[];
  selectedRow: CategorizationRecord | undefined;
  selectedTransactionKey: string;
  onSelect: (transactionKey: string) => void;
  filters: {
    category: string;
    merchant: string;
    paymentType: string;
    search: string;
    source: string;
    uncategorizedOnly: boolean;
    lowConfidenceOnly: boolean;
    needsReviewOnly: boolean;
    recurringOnly: boolean;
  };
  onChangeCategory: (value: string) => void;
  onChangeMerchant: (value: string) => void;
  onChangePaymentType: (value: string) => void;
  onChangeSearch: (value: string) => void;
  onChangeSource: (value: string) => void;
  onToggleUncategorized: (value: boolean) => void;
  onToggleLowConfidence: (value: boolean) => void;
  onToggleNeedsReview: (value: boolean) => void;
  onToggleRecurring: (value: boolean) => void;
  onResetFilters: () => void;
}) {
  const categoryOptions = ["All", ...new Set(categorizationRows.map((row) => row.category))];
  const sourceOptions = ["All", ...new Set(categorizationRows.map((row) => row.source))];
  const paymentTypeOptions = ["All", ...new Set(categorizationRows.map((row) => row.payment_type))];

  return (
    <section className="tab-content">
      <fieldset className="editor-panel">
        <legend>Filters</legend>
        <div className="checkbox-row">
          <label><input type="checkbox" checked={props.filters.uncategorizedOnly} onChange={(event) => props.onToggleUncategorized(event.target.checked)} /> Uncategorized only</label>
          <label><input type="checkbox" checked={props.filters.lowConfidenceOnly} onChange={(event) => props.onToggleLowConfidence(event.target.checked)} /> Low confidence</label>
          <label><input type="checkbox" checked={props.filters.needsReviewOnly} onChange={(event) => props.onToggleNeedsReview(event.target.checked)} /> Needs review</label>
          <label><input type="checkbox" checked={props.filters.recurringOnly} onChange={(event) => props.onToggleRecurring(event.target.checked)} /> Recurring candidates</label>
        </div>
        <p className="inline-note">Categorization source summary will appear after processing. Prototype keeps this static and read-only.</p>
        <p className="inline-note">Web enrichment is optional and only runs when triggered manually. This prototype never invokes external services.</p>
        <p className="inline-note">Enrichment diagnostics: provider configured unknown | cache rows 0 | failed rows 0</p>
        <p className="inline-note">Last debug report: not generated</p>
        <div className="form-grid">
          <label className="field">
            <span>Category</span>
            <select value={props.filters.category} onChange={(event) => props.onChangeCategory(event.target.value)}>
              {categoryOptions.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Merchant</span>
            <input value={props.filters.merchant} onChange={(event) => props.onChangeMerchant(event.target.value)} />
          </label>
          <label className="field">
            <span>Source</span>
            <select value={props.filters.source} onChange={(event) => props.onChangeSource(event.target.value)}>
              {sourceOptions.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Payment Type</span>
            <select value={props.filters.paymentType} onChange={(event) => props.onChangePaymentType(event.target.value)}>
              {paymentTypeOptions.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          <label className="field field-wide">
            <span>Search</span>
            <input value={props.filters.search} onChange={(event) => props.onChangeSearch(event.target.value)} />
          </label>
          <div className="action-row">
            <button type="button" className="toolbar-button">
              Apply Filters
            </button>
            <button type="button" className="toolbar-button" onClick={props.onResetFilters}>
              Reset
            </button>
          </div>
        </div>
      </fieldset>

      <DataTable>
        <table className="grid-table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Raw Description</th>
              <th>Canonical Merchant</th>
              <th>Payment Type</th>
              <th>Signed Amount</th>
              <th>Category</th>
              <th>Subcategory</th>
              <th>Confidence</th>
              <th>Source</th>
              <th>Source Detail</th>
              <th>Rule Name</th>
              <th>Enrichment Status</th>
              <th>Enrichment Confidence</th>
              <th>Needs Review</th>
            </tr>
          </thead>
          <tbody>
            {props.rows.map((row) => (
              <tr
                key={row.transaction_key}
                className={[
                  props.selectedTransactionKey === row.transaction_key ? "is-selected" : "",
                  row.needs_review ? "is-warning" : "",
                  row.source === "manual_override" ? "is-success" : "",
                ].join(" ")}
              >
                <td>
                  <button type="button" className="link-button" onClick={() => props.onSelect(row.transaction_key)}>
                    {row.date}
                  </button>
                </td>
                <td>{row.raw_description}</td>
                <td>{row.canonical_merchant}</td>
                <td>{row.payment_type}</td>
                <td className={row.signed_amount >= 0 ? "amount-positive" : "amount-negative"}>
                  {formatCurrency(row.signed_amount)}
                </td>
                <td>{row.category}</td>
                <td>{row.subcategory}</td>
                <td>{row.confidence.toFixed(2)}</td>
                <td>{row.source}</td>
                <td>{row.source_detail}</td>
                <td>{row.rule_name || "-"}</td>
                <td>{row.enrichment_status}</td>
                <td>{row.enrichment_confidence === null ? "-" : row.enrichment_confidence.toFixed(2)}</td>
                <td>{row.needs_review ? "yes" : "no"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </DataTable>

      <div className="editor-columns">
        <fieldset className="editor-panel" disabled>
          <legend>Bulk Actions</legend>
          <div className="form-grid compact-form-grid">
            <label className="field">
              <span>Category</span>
              <input value={props.selectedRow?.category ?? ""} readOnly />
            </label>
            <label className="field">
              <span>Subcategory</span>
              <input value={props.selectedRow?.subcategory ?? ""} readOnly />
            </label>
            <button type="button" className="toolbar-button" disabled>
              Apply to selected rows
            </button>
            <button type="button" className="toolbar-button" disabled>
              Clear selection
            </button>
          </div>
        </fieldset>

        <fieldset className="editor-panel" disabled>
          <legend>Manual Actions</legend>
          <div className="form-grid">
            <label className="field">
              <span>Category</span>
              <input value={props.selectedRow?.category ?? ""} readOnly />
            </label>
            <label className="field">
              <span>Subcategory</span>
              <input value={props.selectedRow?.subcategory ?? ""} readOnly />
            </label>
            <label className="field">
              <span>Alias Merchant</span>
              <input value={props.selectedRow?.canonical_merchant ?? ""} readOnly />
            </label>
            <label className="field">
              <span>Alias Payment</span>
              <input value={props.selectedRow?.payment_type ?? ""} readOnly />
            </label>
            <label className="field checkbox-field">
              <span>Exclude from categorization</span>
              <input type="checkbox" checked={props.selectedRow?.category === "Excluded"} readOnly />
            </label>
          </div>
          <div className="button-stack">
            <button type="button" className="toolbar-button" disabled>Assign Selected</button>
            <button type="button" className="toolbar-button" disabled>Apply To Similar</button>
            <button type="button" className="toolbar-button" disabled>Create Rule</button>
            <button type="button" className="toolbar-button" disabled>Update Alias</button>
            <button type="button" className="toolbar-button" disabled>Apply Exclusion</button>
            <button type="button" className="toolbar-button" disabled>Run Web Enrichment</button>
            <button type="button" className="toolbar-button" disabled>Debug Enrichment</button>
          </div>
        </fieldset>

        <fieldset className="editor-panel">
          <legend>Traceability</legend>
          <pre className="text-surface trace-surface">{props.selectedRow?.traceability ?? "No row selected."}</pre>
        </fieldset>
      </div>
    </section>
  );
}

function MerchantMappingTab(props: {
  rows: MerchantMappingRecord[];
  selectedRow: MerchantMappingRecord | undefined;
  onSelect: (merchant: string) => void;
  mappingSearch: string;
  mappingCategorySearch: string;
  onChangeMappingSearch: (value: string) => void;
  onChangeMappingCategorySearch: (value: string) => void;
  onResetFilters: () => void;
}) {
  return (
    <section className="tab-content">
      <fieldset className="editor-panel">
        <legend>Search</legend>
        <div className="form-grid compact-form-grid">
          <label className="field">
            <span>Merchant</span>
            <input value={props.mappingSearch} onChange={(event) => props.onChangeMappingSearch(event.target.value)} />
          </label>
          <label className="field">
            <span>Category</span>
            <input
              value={props.mappingCategorySearch}
              onChange={(event) => props.onChangeMappingCategorySearch(event.target.value)}
            />
          </label>
          <button type="button" className="toolbar-button">
            Apply
          </button>
          <button type="button" className="toolbar-button" onClick={props.onResetFilters}>
            Reset
          </button>
        </div>
      </fieldset>

      <DataTable>
        <table className="grid-table">
          <thead>
            <tr>
              <th>Canonical Merchant</th>
              <th>Default Category</th>
              <th>Default Subcategory</th>
              <th>Mapping Source</th>
              <th>Linked Rule Count</th>
              <th>Last Used</th>
              <th>Last Updated</th>
              <th>Enabled</th>
            </tr>
          </thead>
          <tbody>
            {props.rows.map((row) => (
              <tr
                key={row.canonical_merchant}
                className={props.selectedRow?.canonical_merchant === row.canonical_merchant ? "is-selected" : ""}
              >
                <td>
                  <button type="button" className="link-button" onClick={() => props.onSelect(row.canonical_merchant)}>
                    {row.canonical_merchant}
                  </button>
                </td>
                <td>{row.default_category}</td>
                <td>{row.default_subcategory}</td>
                <td>{row.mapping_source}</td>
                <td>{row.linked_rule_count}</td>
                <td>{row.last_used}</td>
                <td>{row.last_updated}</td>
                <td><Badge tone={row.enabled ? "success" : "warning"}>{row.enabled ? "enabled" : "disabled"}</Badge></td>
              </tr>
            ))}
          </tbody>
        </table>
      </DataTable>

      <fieldset className="editor-panel" disabled>
        <legend>Mapping Editor</legend>
        <div className="form-grid">
          <label className="field">
            <span>Canonical Merchant</span>
            <input value={props.selectedRow?.canonical_merchant ?? ""} readOnly />
          </label>
          <label className="field">
            <span>Category</span>
            <input value={props.selectedRow?.default_category ?? ""} readOnly />
          </label>
          <label className="field">
            <span>Subcategory</span>
            <input value={props.selectedRow?.default_subcategory ?? ""} readOnly />
          </label>
          <label className="field">
            <span>Source</span>
            <input value={props.selectedRow?.mapping_source ?? ""} readOnly />
          </label>
          <label className="field checkbox-field">
            <span>Enabled</span>
            <input type="checkbox" checked={props.selectedRow?.enabled ?? false} readOnly />
          </label>
        </div>
        <div className="button-row">
          <button type="button" className="toolbar-button" disabled>Save Mapping</button>
          <button type="button" className="toolbar-button" disabled>Disable/Enable</button>
          <button type="button" className="toolbar-button" disabled>Delete Mapping</button>
        </div>
      </fieldset>
    </section>
  );
}

function RulesTab(props: { rows: RuleRecord[]; selectedRow: RuleRecord | undefined; onSelect: (ruleId: string) => void }) {
  return (
    <section className="tab-content">
      <DataTable>
        <table className="grid-table">
          <thead>
            <tr>
              <th>Rule Id</th>
              <th>Name</th>
              <th>Priority</th>
              <th>Enabled</th>
              <th>Source</th>
              <th>Category</th>
              <th>Subcategory</th>
              <th>Confidence</th>
              <th>Conditions</th>
            </tr>
          </thead>
          <tbody>
            {props.rows.map((row) => (
              <tr key={row.rule_id} className={props.selectedRow?.rule_id === row.rule_id ? "is-selected" : ""}>
                <td>
                  <button type="button" className="link-button" onClick={() => props.onSelect(row.rule_id)}>
                    {row.rule_id}
                  </button>
                </td>
                <td>{row.name}</td>
                <td>{row.priority}</td>
                <td><Badge tone={row.enabled ? "success" : "warning"}>{row.enabled ? "enabled" : "disabled"}</Badge></td>
                <td>{row.source}</td>
                <td>{row.category}</td>
                <td>{row.subcategory}</td>
                <td>{row.confidence.toFixed(2)}</td>
                <td>{row.conditions_summary}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </DataTable>

      <fieldset className="editor-panel" disabled>
        <legend>Rule Editor</legend>
        <div className="form-grid">
          <label className="field">
            <span>Rule Name</span>
            <input value={props.selectedRow?.name ?? ""} readOnly />
          </label>
          <label className="field">
            <span>Priority</span>
            <input value={String(props.selectedRow?.priority ?? "")} readOnly />
          </label>
          <label className="field checkbox-field">
            <span>Enabled</span>
            <input type="checkbox" checked={props.selectedRow?.enabled ?? false} readOnly />
          </label>
          <label className="field">
            <span>Source</span>
            <input value={props.selectedRow?.source ?? ""} readOnly />
          </label>
          <label className="field">
            <span>Category</span>
            <input value={props.selectedRow?.category ?? ""} readOnly />
          </label>
          <label className="field">
            <span>Subcategory</span>
            <input value={props.selectedRow?.subcategory ?? ""} readOnly />
          </label>
          <label className="field">
            <span>Confidence</span>
            <input value={props.selectedRow ? props.selectedRow.confidence.toFixed(2) : ""} readOnly />
          </label>
        </div>

        <div className="nested-panel">
          <h3>Conditions (ALL)</h3>
          <DataTable>
            <table className="grid-table compact-grid-table">
              <thead>
                <tr>
                  <th>Field</th>
                  <th>Operator</th>
                  <th>Value</th>
                  <th>Min</th>
                  <th>Max</th>
                </tr>
              </thead>
              <tbody>
                {props.selectedRow?.conditions.map((condition, index) => (
                  <tr key={`${condition.field}-${index}`}>
                    <td>{condition.field}</td>
                    <td>{condition.operator}</td>
                    <td>{condition.value ?? "-"}</td>
                    <td>{condition.min ?? "-"}</td>
                    <td>{condition.max ?? "-"}</td>
                  </tr>
                )) ?? null}
              </tbody>
            </table>
          </DataTable>
          <button type="button" className="toolbar-button" disabled>
            Add Condition
          </button>
        </div>

        <div className="nested-panel">
          <h3>Preview</h3>
          <p className="inline-note">{props.selectedRow?.preview ?? ""}</p>
        </div>

        <div className="nested-panel">
          <h3>Test Rule</h3>
          <p className="inline-note">{props.selectedRow?.test_result ?? ""}</p>
          <button type="button" className="toolbar-button" disabled>
            Run Test Rule
          </button>
        </div>

        <div className="button-row">
          <button type="button" className="toolbar-button" disabled>New Rule</button>
          <button type="button" className="toolbar-button" disabled>Save Rule</button>
        </div>
      </fieldset>
    </section>
  );
}

function DataTable(props: { children: ReactNode }) {
  return <div className="table-scroller">{props.children}</div>;
}

function Badge(props: { tone: "neutral" | "success" | "warning" | "danger"; children: ReactNode }) {
  return <span className={`badge badge-${props.tone}`}>{props.children}</span>;
}

function reconciliationTone(status: TransactionRecord["reconciliation_status"]) {
  if (status === "matched") {
    return "success";
  }
  if (status === "warning") {
    return "warning";
  }
  return "danger";
}

function formatCurrency(value: number) {
  return new Intl.NumberFormat("en-CH", {
    currency: "CHF",
    style: "currency",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value);
}

function formatNullableCurrency(value: number | null) {
  if (value === null) {
    return "-";
  }
  return formatCurrency(value);
}

export default App;
