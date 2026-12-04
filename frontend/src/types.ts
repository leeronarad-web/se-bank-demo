export interface Account {
  id: string; customer_id: string; customer_name: string; customer_segment: string; type: string; name: string;
  iban: string; currency: string; balance: number; status: string; region: string; classification: string; opened_at: string;
}
export interface AccountDetail extends Account {
  stats: { tx_count: number; inflow_30d: number; outflow_30d: number; flagged: number };
  canFreeze: boolean;
}
export interface Transaction {
  id: number; posted_at: string; amount: number; currency: string; description: string; category: string;
  counterparty: string; channel: string; flagged: boolean;
}
export interface Customer {
  id: string; full_name: string; segment: string; region: string; classification: string; email: string; phone: string;
  tax_id: string; date_of_birth: string; address: string; kyc_status: string; risk_rating: string;
  relationship_manager: string; relationship_manager_name: string; account_count?: number; _masked: string[];
}
export interface CustomerDetail extends Customer {
  accounts: Account[];
  accountsError: { status: number; reason?: string } | null;
}
export interface Payment {
  id: string; from_account: string; region: string; classification: string; customer_name: string;
  beneficiary_name: string; beneficiary_iban: string; amount: number; currency: string; reference: string;
  status: string; created_by: string; created_at: string; decided_by: string | null; decided_at: string | null;
  decision_note: string | null; canApprove: boolean; approveBlockedReason: string | null;
}
export interface Summary {
  byRegion: { region: string; currency: string; accounts: number; deposits: number; lending: number; deposits_usd: number }[];
  byType: { type: string; accounts: number; balance_usd: number }[];
  spendByCategory: { category: string; spend_usd: number }[];
  weeklyFlow: { week: string; inflow: number; outflow: number }[];
  flagged: { id: number; account_id: string; posted_at: string; amount: number; currency: string; description: string; region: string }[];
  flaggedCount: number;
}
export interface AuditEvent {
  id: number; at: string; actor: string; actor_type: string; service: string; action: string; resource: string;
  outcome: string; details: Record<string, unknown>;
}
