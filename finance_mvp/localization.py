from __future__ import annotations


UI_TEXT = {
    "Personal Finance Reconciliation MVP": "MVP de Reconciliação de Finanças Pessoais",
    "Batch": "Lote",
    "Refresh Batches": "Atualizar Lotes",
    "Run Reconciliation": "Executar Reconciliação",
    "Export Validation Workbook": "Exportar Workbook de Validação",
    "Selected Batch": "Lote Selecionado",
    "Transactions": "Transações",
    "Anomalies": "Anomalias",
    "Statement Summary": "Resumo do Extrato",
    "CSV/PDF Comparison": "Comparação CSV/PDF",
    "Batch Diagnostics": "Diagnóstico de Lotes",
    "Import History": "Histórico de Importações",
    "Monthly Summary": "Resumo Mensal",
    "Historical Transactions": "Transações Históricas",
    "Categorization": "Categorização",
    "Merchant Mapping": "Mapeamento de Estabelecimentos",
    "Rules": "Regras",
    "Search": "Pesquisar",
    "Filters": "Filtros",
    "Category": "Categoria",
    "Subcategory": "Subcategoria",
    "Merchant": "Estabelecimento",
    "Source": "Origem",
    "Payment Type": "Tipo de Pagamento",
    "Apply Filters": "Aplicar Filtros",
    "Reset": "Repor",
    "Apply": "Aplicar",
    "Bulk Actions": "Ações em Massa",
    "Manual Actions": "Ações Manuais",
    "Traceability": "Rastreabilidade",
    "Alias Merchant": "Estabelecimento Alias",
    "Alias Payment": "Pagamento Alias",
    "Assign Selected": "Atribuir Selecionada",
    "Apply To Similar": "Aplicar a Semelhantes",
    "Create Rule": "Criar Regra",
    "Update Alias": "Atualizar Alias",
    "Apply Exclusion": "Aplicar Exclusão",
    "Run Web Enrichment": "Executar Enriquecimento Web",
    "Debug Enrichment": "Diagnosticar Enriquecimento",
    "Uncategorized only": "Apenas sem categoria",
    "Low confidence": "Baixa confiança",
    "Needs review": "Requer revisão",
    "Recurring candidates": "Candidatos recorrentes",
    "Clear selection": "Limpar seleção",
    "Exclude from categorization": "Excluir da categorização",
    "Mapping Editor": "Editor de Mapeamento",
    "Canonical Merchant": "Estabelecimento Canónico",
    "Enabled": "Ativo",
    "Save Mapping": "Guardar Mapeamento",
    "Disable/Enable": "Desativar/Ativar",
    "Delete Mapping": "Eliminar Mapeamento",
    "Rule Editor": "Editor de Regras",
    "Rule Name": "Nome da Regra",
    "Priority": "Prioridade",
    "Confidence": "Confiança",
    "Conditions (ALL)": "Condições (TODAS)",
    "Preview": "Pré-visualização",
    "Test Rule": "Testar Regra",
    "Add Condition": "Adicionar Condição",
    "Run Test Rule": "Executar Teste da Regra",
    "New Rule": "Nova Regra",
    "Save Rule": "Guardar Regra",
    "Remove": "Remover",
    "Financial Role": "Papel Financeiro",
    "Semantic Source": "Origem Semântica",
    "Semantic Reason": "Motivo Semântico",
    "Updated At": "Atualizado Em",
    "Override Editor": "Editor de Override",
    "Save Financial Role": "Guardar Papel Financeiro",
    "Missing batch": "Lote em falta",
    "Please select a valid batch.": "Selecione um lote válido.",
    "Please select a valid batch first.": "Selecione primeiro um lote válido.",
    "Processing failed": "Processamento falhou",
    "Export failed": "Exportação falhou",
    "Missing selection": "Seleção em falta",
    "Select one row first.": "Selecione uma linha primeiro.",
    "No batch processed yet.": "Nenhum lote processado ainda.",
    "No historical imports registered yet.": "Ainda não existem importações históricas registadas.",
    "No monthly summaries available yet.": "Ainda não existem resumos mensais disponíveis.",
    "No historical transactions available yet.": "Ainda não existem transações históricas disponíveis.",
    "Web enrichment is optional and only runs when triggered manually.": "O enriquecimento web é opcional e só é executado quando acionado manualmente.",
    "Categorization source summary will appear after processing.": "O resumo das origens de categorização será mostrado após o processamento.",
    "Categorization skipped.": "A categorização foi ignorada.",
    "Validation workbook exported to {path}": "Workbook de validação exportado para {path}",
    "Processed {batch_date} into {output_directory}": "Lote {batch_date} processado para {output_directory}",
    "Saved financial role override for transaction {transaction_id}.": "Override do papel financeiro guardado para a transação {transaction_id}.",
}


COLUMN_LABELS = {
    "source_row_number": "Linha de Origem",
    "booking_date": "Data de Lançamento",
    "value_date": "Data-valor",
    "trade_date": "Data da Operação",
    "raw_description": "Descrição Bruta",
    "counterparty_guess": "Contraparte Estimada",
    "debit": "Débito",
    "credit": "Crédito",
    "signed_amount": "Montante Assinado",
    "running_balance": "Saldo Corrente",
    "row_type": "Tipo de Linha",
    "reconciliation_status": "Estado da Reconciliação",
    "reconciliation_difference": "Diferença de Reconciliação",
    "category": "Categoria",
    "severity": "Severidade",
    "transaction_number": "N.º da Transação",
    "message": "Mensagem",
    "date": "Data",
    "canonical_merchant": "Estabelecimento Canónico",
    "payment_type": "Tipo de Pagamento",
    "confidence": "Confiança",
    "source": "Origem",
    "source_detail": "Detalhe da Origem",
    "rule_name": "Nome da Regra",
    "enrichment_status": "Estado do Enriquecimento",
    "enrichment_confidence": "Confiança do Enriquecimento",
    "needs_review": "Requer Revisão",
    "transaction_key": "Chave da Transação",
    "default_category": "Categoria Padrão",
    "default_subcategory": "Subcategoria Padrão",
    "mapping_source": "Origem do Mapeamento",
    "linked_rule_count": "N.º de Regras Ligadas",
    "last_used": "Última Utilização",
    "last_updated": "Última Atualização",
    "enabled": "Ativo",
    "historical_transaction_id": "ID Histórico",
    "financial_role": "Papel Financeiro",
    "planning_role": "Papel de Planeamento",
    "semantic_source": "Origem Semântica",
    "semantic_reason": "Motivo Semântico",
    "updated_at": "Atualizado Em",
}


FINANCIAL_ROLE_LABELS = {
    "income": "Receita",
    "expense": "Despesa",
    "transfer": "Transferência",
    "credit_card_payment": "Pagamento de Cartão de Crédito",
    "investment": "Investimento",
    "fee": "Tarifa",
    "tax": "Imposto",
    "cash_withdrawal": "Levantamento em Dinheiro",
    "refund": "Reembolso",
    "unknown": "Desconhecido",
}


PLANNING_ROLE_LABELS = {
    "fixed_recurring": "Fixo recorrente",
    "variable_recurring": "Variável recorrente",
    "discretionary": "Discricionário",
    "settlement": "Liquidação",
    "non_operational": "Não operacional",
    "ignore_for_budget": "Ignorar no orçamento",
    "unknown": "Desconhecido",
}


SEMANTIC_SOURCE_LABELS = {
    "manual_override": "Override manual",
    "rule_based": "Baseado em regras",
    "inferred_local": "Inferido localmente",
}


def tr(text: str) -> str:
    return UI_TEXT.get(text, text)


def tr_format(text: str, **kwargs: object) -> str:
    template = UI_TEXT.get(text, text)
    return template.format(**kwargs)


def column_label(name: str) -> str:
    return COLUMN_LABELS.get(name, name)


def financial_role_label(value: str | None) -> str:
    key = str(value or "").strip()
    return FINANCIAL_ROLE_LABELS.get(key, key or "-")


def planning_role_label(value: str | None) -> str:
    key = str(value or "").strip()
    return PLANNING_ROLE_LABELS.get(key, key or "-")


def semantic_source_label(value: str | None) -> str:
    key = str(value or "").strip()
    return SEMANTIC_SOURCE_LABELS.get(key, key or "-")
