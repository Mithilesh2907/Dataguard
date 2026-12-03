export type Row = Record<string, unknown>;
export interface Page<T> {
  items: T[];
  has_more: boolean;
  limit: number;
  offset: number;
  run_id?: string;
}
export interface Dataset {
  id: string;
  name: string;
  description: string;
  created_at: string;
  archived_at: string | null;
}
export interface Version {
  id: string;
  batch_id: string;
  version_number: number;
  source_name: string;
  size_bytes: number;
  created_at: string;
}
export interface Run {
  id: string;
  dataset_id: string;
  version_id: string;
  status: string;
  created_at: string;
  remote_run_id: number | null;
  error_message?: string;
  workspace_run_url?: string;
  duration_seconds?: number;
  tasks?: Row[];
}
export interface Pipeline {
  id: string;
  name: string;
  dataset_id: string;
  job_id: number;
  schedule?: { interval_minutes: number };
  tasks?: string[];
}
export interface Rule {
  id: string;
  dataset_id: string;
  name: string;
  description: string;
  enabled: boolean;
  severity: string;
  rule_type: string;
  parameters: Row;
  target_columns: string[];
}
export interface Submission {
  run_id: string;
  dataset_id: string;
  version_id: string;
}
export interface Preferences {
  defaults: { page_size: number };
  databricks: string;
  schedule_enabled: boolean;
}
export interface Dashboard {
  active_alerts: number;
  registered_datasets: number;
  total_records: number;
  invalid_records: number;
  quality_score: number | null;
  pipeline_success_rate: number | null;
  recent_runs: Run[];
  quality_trend: {
    processed_at: string;
    quality_score: number | null;
    run_id: string;
  }[];
  datasets_requiring_attention: string[];
}
