import anomaliesJson from "./anomalies.json";
import categorizationJson from "./categorization.json";
import historicalTransactionsJson from "./historical_transactions.json";
import importsJson from "./imports.json";
import merchantMappingJson from "./merchant_mapping.json";
import rulesJson from "./rules.json";
import shellJson from "./shell.json";
import textPanelsJson from "./text_panels.json";
import transactionsJson from "./transactions.json";
import type {
  AnomalyRecord,
  CategorizationRecord,
  HistoricalTransactionRecord,
  ImportBatch,
  MerchantMappingRecord,
  RuleRecord,
  ShellData,
  TextPanelsData,
  TransactionRecord,
} from "../types";

export const shellData = shellJson as ShellData;
export const importBatches = importsJson as ImportBatch[];
export const transactions = transactionsJson as TransactionRecord[];
export const anomalies = anomaliesJson as AnomalyRecord[];
export const textPanels = textPanelsJson as TextPanelsData;
export const historicalTransactions = historicalTransactionsJson as HistoricalTransactionRecord[];
export const categorizationRows = categorizationJson as CategorizationRecord[];
export const merchantMappings = merchantMappingJson as MerchantMappingRecord[];
export const rules = rulesJson as RuleRecord[];
