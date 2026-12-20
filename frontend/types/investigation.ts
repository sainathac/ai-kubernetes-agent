/** Diagnosis returned by POST /investigate (authoritative source for the card). */
export interface Diagnosis {
  root_cause: string;
  explanation: string;
  fix: string;
  kubectl_command: string;
  prevention: string;
  confidence: number;
}

/** One row of the "Previous Investigations" table. */
export interface HistoryRow {
  id: string;
  root_cause: string | null;
  namespace: string | null;
  confidence: number | null;
  created_at: string;
}
