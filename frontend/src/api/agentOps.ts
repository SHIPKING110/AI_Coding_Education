import http from './http'

export interface AgentRun {
  id: string
  run_id: string
  conversation_id: string | null
  message_id: string | null
  agent_id: string
  user_id: string | null
  domain: string
  intent: string
  intent_confidence: number
  intent_source: string
  needs_rag: boolean
  rag_decision: string
  rag_status?: string
  rag_skip_reason: string
  retrieval_trace_id: string | null
  task_kind: string
  status: string
  started_at: string | null
  finished_at: string | null
  latency_ms: number
  first_token_ms: number
  model_calls: number
  tool_calls: number
  rag_calls: number
  mcp_calls: number
  skill_calls: number
  input_tokens: number
  output_tokens: number
  cost_estimate: number
  cost_used?: number | null
  cost_known?: boolean
  ppt_target_pages: number
  ppt_current_pages: number
  ppt_aligned: boolean
  ppt_project_key: string
  artifact_url: string
  error_code: string
  error_message: string
  attributes: Record<string, unknown>
  created_at: string | null
}

export interface AgentRunSpan {
  id: string
  run_id: string
  span_id: string
  parent_span_id: string | null
  span_type: string
  name: string
  status: string
  started_at: string | null
  ended_at: string | null
  latency_ms: number
  model: string
  provider: string
  input_tokens: number
  output_tokens: number
  cost_estimate: number
  summary: string
  error: string
  attributes: Record<string, unknown>
}

export interface AgentOpsStats {
  total_runs: number
  ok_runs: number
  error_runs: number
  success_rate: number | null
  needs_rag: number
  rag_used: number
  rag_skipped: number
  rag_missed: number
  rag_miss_rate: number | null
  rag_status_counts: { used: number; skipped: number; error: number; needed: number; not_needed: number }
  ppt_runs: number
  ppt_planned_runs?: number
  ppt_delivered?: number
  ppt_aligned: number
  ppt_alignment_rate: number | null
  ppt_delivery_rate?: number | null
  ppt_pages_target?: number
  ppt_pages_current?: number
  ppt_task_runs?: number
  ppt_task_aligned?: number
  ppt_task_delivered?: number
  ppt_task_alignment_rate?: number | null
  ppt_task_delivery_rate?: number | null
  ppt_task_pages_target?: number
  ppt_task_pages_current?: number
  avg_latency_ms: number | null
  p95_latency_ms: number | null
  latency_by_task?: Record<string, { runs: number; avg_ms: number | null; p50_ms: number | null; p95_ms: number | null; first_token_p95_ms?: number | null }>
  interactive_latency?: { runs: number; p50_ms: number | null; p95_ms: number | null; first_token_p95_ms: number | null }
  long_task_latency?: { runs: number; p50_ms: number | null; p95_ms: number | null }
  input_tokens: number
  output_tokens: number
  cost_estimate: number
  intents: { intent: string; runs: number }[]
  rag_decisions: { decision: string; runs: number }[]
  task_kinds: { task_kind: string; runs: number }[]
  component_synergy: {
    rag_used: number
    tool_runs: number
    skill_runs: number
    mcp_runs: number
    pure_rag: number
    pure_tool: number
    rag_plus_tool: number
  }
  // 生产观测（R1–R7/R9、Q2/Q4/Q5-lite），口径见 app/services/observability.py
  error_breakdown?: { code: string; runs: number }[]
  model_calls_distribution?: Record<string, number>
  loop?: { tool_runs: number; runs_with_cycles: number; loop_rate: number | null; threshold: number }
  span_errors?: {
    span_total: number
    span_failed: number
    span_error_rate: number | null
    model_error_rate: number | null
    tool_error_rate: number | null
    span_errors: { timeout: number; rate_limit: number; provider_server: number; other: number }
  }
  tool_health?: { tool: string; calls: number; errors: number; error_rate: number | null; p50_ms: number | null; p95_ms: number | null }[]
  efficiency?: {
    costed_runs: number
    cost_coverage_rate: number | null
    cost_total: number
    cost_per_success: number | null
    tokens_total: number
    tokens_per_success: number | null
    output_input_ratio: number | null
  }
  trace_meta?: { trace_sample_rate: number; trace_sampled: boolean; trace_retention_days: number; window_days: number }
  answer_quality?: {
    answered_runs: number
    empty_answers: number
    empty_answer_rate: number | null
    no_rag_answers: number
    over_refusal_cases: number
    over_refusal_rate: number | null
  }
  reask?: { pairs: number; repeats: number; reask_rate: number | null; threshold: number }
  // B 业务采纳（B1 草稿采纳 / B2 通知触达 / B4 使用渗透）
  adoption?: {
    total: number
    counts: { fully: number; light: number; heavy: number; abandoned: number }
    fully_rate: number | null
    adopted_rate: number | null
    avg_changed_chars_ratio: number | null
  }
  notification_reach?: {
    total: number
    read: number
    read_rate: number | null
    read_24h: number
    read_24h_rate: number | null
    read_72h: number
    read_72h_rate: number | null
    by_type: { type: string; total: number; read: number; read_rate: number | null }[]
  }
  usage_penetration?: {
    window_days: number
    users: number
    runs: number
    runs_per_user: number | null
    users_prev_week: number
    wow_rate: number | null
  }
}

export interface AgentOpsTrendPoint {
  date: string
  metrics: Partial<AgentOpsStats>
  sampled_rate: number | null
  window_days: number
}

export interface EvalCoverageItem {
  agent_scope: string
  cases: number
  trace_cases: number
  trace_ratio: number | null
  splits: { split: string; cases: number; trace_cases: number }[]
}

export interface EvalGateHistoryItem {
  agent_scope: string
  gate: string
  runs: number
}

export async function getAgentOpsTrend(days = 30, scope = 'global'): Promise<{
  scope: string
  days: number
  items: AgentOpsTrendPoint[]
}> {
  const { data } = await http.get('/admin/agent-ops/trend', { params: { days, scope } })
  return data
}

export async function saveRunAsEvalCase(
  runId: string,
  payload: {
    set_id: string
    query: string
    messages?: { role: string; content: string }[] | null
    split?: string
    business_criticality?: string
    notes?: string
  },
): Promise<{ ok: boolean; created: boolean; case_id: string }> {
  const { data } = await http.post(`/admin/agent-ops/runs/${runId}/to-eval-case`, payload)
  return data
}

export async function getEvalCoverage(): Promise<{ items: EvalCoverageItem[]; total_cases: number }> {
  const { data } = await http.get('/admin/agent-ops/eval-coverage')
  return data
}

export async function getEvalGateHistory(weeks = 8): Promise<{ weeks: number; items: EvalGateHistoryItem[] }> {
  const { data } = await http.get('/admin/agent-ops/eval-gate-history', { params: { weeks } })
  return data
}

export async function listAgentRuns(params: Record<string, unknown> = {}): Promise<{
  total: number
  page: number
  page_size: number
  items: AgentRun[]
}> {
  const { data } = await http.get('/admin/agent-ops/runs', { params })
  return data
}

export async function getAgentOpsStats(days = 7): Promise<AgentOpsStats> {
  const { data } = await http.get('/admin/agent-ops/stats', { params: { days } })
  return data
}

export async function getAgentRun(runId: string): Promise<{ run: AgentRun; spans: AgentRunSpan[] }> {
  const { data } = await http.get(`/admin/agent-ops/runs/${runId}`)
  return data
}

export interface AgentSessionSummary {
  conversation_id: string
  title: string
  agent_id: string
  owner_id: string | null
  rag_enabled: boolean
  stage: string
  created_at: string | null
  updated_at: string | null
  message_count: number
  run_count: number
  ok_runs: number
  error_runs: number
  needs_rag: number
  rag_used: number
  input_tokens: number
  output_tokens: number
  cost_estimate: number
  cost_known: boolean
  intents: { intent: string; runs: number }[]
  last_run_at: string | null
}

export async function listAgentSessions(params: Record<string, unknown> = {}): Promise<{
  total: number
  page: number
  page_size: number
  items: AgentSessionSummary[]
}> {
  const { data } = await http.get('/admin/agent-ops/sessions', { params })
  return data
}

export async function getAgentSession(conversationId: string): Promise<{
  conversation: Record<string, unknown>
  messages: { id: string; role: string; content: string; created_at: string | null; run_id: string | null }[]
  runs: AgentRun[]
}> {
  const { data } = await http.get(`/admin/agent-ops/sessions/${conversationId}`)
  return data
}
