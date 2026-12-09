<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import PageHead from '@/components/PageHead.vue'
import RagTabs from '@/components/RagTabs.vue'
import {
  getAgentOpsStats,
  getAgentOpsTrend,
  getAgentRun,
  getEvalCoverage,
  getEvalGateHistory,
  listAgentRuns,
  saveRunAsEvalCase,
  type AgentOpsStats,
  type AgentOpsTrendPoint,
  type AgentRun,
  type AgentRunSpan,
  type EvalCoverageItem,
  type EvalGateHistoryItem,
} from '@/api/agentOps'
import { listSets, type AgentEvalSet } from '@/api/agentEval'

const loading = ref(false)
const error = ref('')
const stats = ref<AgentOpsStats | null>(null)
const items = ref<AgentRun[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const detail = ref<{ run: AgentRun; spans: AgentRunSpan[] } | null>(null)
const detailLoading = ref(false)

// 趋势（observability_daily 快照）与治理数据（G1/G3）
const trend = ref<AgentOpsTrendPoint[]>([])
const coverage = ref<EvalCoverageItem[]>([])
const gateHistory = ref<EvalGateHistoryItem[]>([])

// A2：把运行沉淀为评测用例
const evalSets = ref<AgentEvalSet[]>([])
const caseDialog = ref(false)
const caseSaving = ref(false)
const caseMsg = ref('')
const caseForm = ref({ set_id: '', split: 'regression', query: '', notes: '' })

const filters = ref({
  days: 7,
  intent: '',
  task_kind: '',
  status: '',
  rag_decision: '',
  rag_status: '',
  needs_rag: '' as '' | 'true' | 'false',
  ppt_aligned: '' as '' | 'true' | 'false',
})

const INTENT_LABEL: Record<string, string> = {
  chitchat: '闲聊',
  knowledge_qa: '知识问答',
  business_data: '业务数据',
  ppt_task: 'PPT 任务',
  document_task: '文档任务',
  mcp_task: 'MCP 任务',
  mixed: '混合',
  unknown: '未知',
}
const DECISION_LABEL: Record<string, string> = {
  pending: '待定',
  used: '已检索',
  auto: '自动检索',
  skipped_by_intent: '意图无需检索',
  skipped_no_docs: '无可用文档',
  error: '检索异常',
  not_applicable: '不适用',
}

function pct(v: number | null | undefined) {
  return v == null ? '-' : `${Math.round(v * 100)}%`
}
function ms(v: number | null | undefined) {
  return v == null ? '-' : `${Math.round(v)} ms`
}
function tokens(v: number | null | undefined) {
  return (v ?? 0).toLocaleString()
}
function money(v: number | null | undefined) {
  if (v == null) return '—'
  const n = Number(v)
  return `¥${n.toFixed(n >= 1 ? 2 : 4)}`
}
function fmt(v: string | null | undefined) {
  return v ? v.slice(0, 19).replace('T', ' ') : '-'
}
function intentLabel(v: string) {
  return INTENT_LABEL[v] || v || '-'
}
function decisionLabel(v: string) {
  return DECISION_LABEL[v] || v || '-'
}

const pptDisplay = computed(() => {
  const s = stats.value
  if (!s) return { rate: null as number | null, aligned: 0, denom: 0, delivered: 0, note: '' }
  const taskRuns = s.ppt_task_runs ?? 0
  if (taskRuns > 0) {
    return {
      rate: s.ppt_task_alignment_rate ?? null,
      aligned: s.ppt_task_aligned ?? 0,
      denom: taskRuns,
      delivered: s.ppt_task_delivered ?? 0,
      note: `PPT 任务契约 ${taskRuns} 个，交付 ${s.ppt_task_delivered ?? 0} 个`,
    }
  }
  const planned = s.ppt_planned_runs ?? 0
  const extra = Math.max(0, (s.ppt_runs ?? 0) - planned)
  return {
    rate: planned ? (s.ppt_alignment_rate ?? null) : null,
    aligned: s.ppt_aligned ?? 0,
    denom: planned,
    delivered: s.ppt_delivered ?? 0,
    note: extra
      ? `另有 ${extra} 次运行未指定目标页数，不计入分母；已交付 ${s.ppt_delivered ?? 0} 次`
      : `已交付 ${s.ppt_delivered ?? 0} 次`,
  }
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    const params: Record<string, unknown> = {
      page: page.value,
      page_size: pageSize,
      days: filters.value.days,
    }
    for (const key of ['intent', 'task_kind', 'status', 'rag_decision'] as const) {
      if (filters.value[key]) params[key] = filters.value[key]
    }
    if (filters.value.needs_rag) params.needs_rag = filters.value.needs_rag === 'true'
    if (filters.value.ppt_aligned) params.ppt_aligned = filters.value.ppt_aligned === 'true'
    const [s, r] = await Promise.all([getAgentOpsStats(filters.value.days), listAgentRuns(params)])
    stats.value = s
    items.value = r.items
    total.value = r.total
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally {
    loading.value = false
  }
}

async function openRun(run: AgentRun) {
  detailLoading.value = true
  caseDialog.value = false
  caseMsg.value = ''
  try {
    detail.value = await getAgentRun(run.run_id)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载运行详情失败'
  } finally {
    detailLoading.value = false
  }
}

// A1：span 瀑布（按 run 起点计算偏移与宽度，parent_span_id 计算缩进层级）
const waterfall = computed(() => {
  const d = detail.value
  if (!d) return []
  const toTs = (v: string | null | undefined) => (v ? new Date(v).getTime() : Number.NaN)
  const rows = d.spans.map((s) => ({ s, st: toTs(s.started_at), en: toTs(s.ended_at) }))
  const starts = [toTs(d.run.started_at), ...rows.map((r) => r.st)].filter((t) => !Number.isNaN(t))
  const start = starts.length ? Math.min(...starts) : 0
  const ends = rows
    .map((r) => (Number.isNaN(r.en) ? r.st + (r.s.latency_ms || 0) : r.en))
    .filter((t) => !Number.isNaN(t))
  const total = Math.max((ends.length ? Math.max(...ends) : start + 1) - start, 1)
  const byId = new Map(d.spans.map((s) => [s.span_id, s]))
  const depthOf = (s: AgentRunSpan) => {
    let depth = 0
    let cur = s.parent_span_id ? byId.get(s.parent_span_id) : undefined
    while (cur && depth < 6) {
      depth += 1
      cur = cur.parent_span_id ? byId.get(cur.parent_span_id) : undefined
    }
    return depth
  }
  return rows
    .map(({ s, st, en }) => {
      const latency = s.latency_ms || (Number.isNaN(en) || Number.isNaN(st) ? 0 : en - st)
      return {
        span: s,
        left: Number.isNaN(st) ? 0 : ((st - start) / total) * 100,
        width: Math.max(1.5, (latency / total) * 100),
        depth: depthOf(s),
      }
    })
    .sort((a, b) => a.left - b.left)
})

// A4：趋势（快照按日）与治理数据
const trendPoints = computed(() =>
  trend.value.filter((t) => t.metrics && typeof t.metrics.success_rate === 'number'),
)
const gateTotal = computed(() => gateHistory.value.reduce((n, x) => n + x.runs, 0))

async function loadGovernance() {
  const [t, c, g] = await Promise.allSettled([
    getAgentOpsTrend(30),
    getEvalCoverage(),
    getEvalGateHistory(8),
  ])
  trend.value = t.status === 'fulfilled' ? t.value.items : []
  coverage.value = c.status === 'fulfilled' ? c.value.items : []
  gateHistory.value = g.status === 'fulfilled' ? g.value.items : []
}

// A2：存为评测用例
function guessQuery(run: AgentRun): string {
  const attrs = run.attributes || {}
  for (const key of ['query', 'user_message', 'question', 'original_query']) {
    const v = attrs[key]
    if (typeof v === 'string' && v.trim()) return v
  }
  return ''
}

async function openCaseDialog(run: AgentRun) {
  caseMsg.value = ''
  caseForm.value = {
    set_id: evalSets.value.find((s) => s.agent_scope === run.domain)?.id || evalSets.value[0]?.id || '',
    split: 'regression',
    query: guessQuery(run),
    notes: `来自生产运行 ${run.run_id}`,
  }
  caseDialog.value = true
  if (!evalSets.value.length) {
    try {
      evalSets.value = await listSets()
      if (!caseForm.value.set_id) caseForm.value.set_id = evalSets.value[0]?.id || ''
    } catch (e) {
      caseMsg.value = e instanceof Error ? e.message : '加载评测集失败'
    }
  }
}

async function submitEvalCase() {
  const run = detail.value?.run
  if (!run) return
  if (!caseForm.value.set_id) {
    caseMsg.value = '请先选择评测集（可在「Agent 评测」页创建）'
    return
  }
  if (!caseForm.value.query.trim()) {
    caseMsg.value = '请填写原始问题'
    return
  }
  caseSaving.value = true
  caseMsg.value = ''
  try {
    const r = await saveRunAsEvalCase(run.run_id, {
      set_id: caseForm.value.set_id,
      query: caseForm.value.query.trim(),
      split: caseForm.value.split,
      notes: caseForm.value.notes,
    })
    caseMsg.value = r.created ? `已创建用例 ${r.case_id.slice(0, 8)}…` : `用例已存在（幂等命中）${r.case_id.slice(0, 8)}…`
    void loadGovernance()
  } catch (e) {
    caseMsg.value = e instanceof Error ? e.message : '保存失败'
  } finally {
    caseSaving.value = false
  }
}

function gateClass(gate: string) {
  return gate === 'pass' ? 'active' : gate === 'fail' ? 'danger' : ''
}

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
function goPage(p: number) {
  page.value = Math.min(Math.max(1, p), totalPages.value)
  void load()
}
function applyFilters() {
  page.value = 1
  void load()
}

onMounted(() => {
  void load()
  void loadGovernance()
})
</script>

<template>
  <div>
    <PageHead title="任务监控" eyebrow="AGENT OPS" sub="意图、RAG 决策、模型与工具调用一屏追溯">
      <template #actions>
        <button class="btn" :disabled="loading" @click="load">{{ loading ? '刷新中…' : '刷新' }}</button>
        <RouterLink class="btn ghost" to="/rag/overview">返回总览</RouterLink>
        <RouterLink class="btn ghost" to="/rag/traces">检索追踪</RouterLink>
      </template>
    </PageHead>

    <RagTabs />

    <p v-if="error" class="error">{{ error }}</p>

    <section v-if="stats" class="grid cards">
      <div class="card">
        <div class="card-label">运行数</div>
        <div class="card-value">{{ stats.total_runs }}</div>
        <div class="card-sub">成功 {{ stats.ok_runs }} · 异常 {{ stats.error_runs }} · 成功率 {{ pct(stats.success_rate) }}</div>
      </div>
      <div class="card">
        <div class="card-label">RAG 漏检</div>
        <div class="card-value">{{ stats.rag_missed }}</div>
        <div class="card-sub">需要 RAG {{ stats.needs_rag }} · 实际检索 {{ stats.rag_used }} · 漏检率 {{ pct(stats.rag_miss_rate) }}</div>
      </div>
      <div class="card">
        <div class="card-label">PPT 页数对齐</div>
        <div class="card-value">{{ pct(pptDisplay.rate) }}</div>
        <div class="card-sub">{{ pptDisplay.aligned }} / {{ pptDisplay.denom }} 个带目标页数任务对齐 · 已交付 {{ pptDisplay.delivered }} 次</div>
        <div class="card-sub">{{ pptDisplay.note }}</div>
      </div>
      <div class="card">
        <div class="card-label">时延 / Token / 成本</div>
        <div class="card-value">{{ ms(stats.p95_latency_ms) }}</div>
        <div class="card-sub">平均 {{ ms(stats.avg_latency_ms) }} · 输入 {{ tokens(stats.input_tokens) }} · 输出 {{ tokens(stats.output_tokens) }}</div>
        <div class="card-sub">已计价成本 {{ money(stats.cost_estimate) }}</div>
      </div>
    </section>

    <section v-if="stats" class="panel">
      <div class="panel-head">
        <h3>可靠性（R1–R7）与在线质量（Q-lite）</h3>
        <span v-if="stats.trace_meta" class="muted">
          {{ stats.trace_meta.trace_sampled ? `采样 ${pct(stats.trace_meta.trace_sample_rate)}` : '全量采集' }} ·
          保留 {{ stats.trace_meta.trace_retention_days }} 天 · 窗口 {{ stats.trace_meta.window_days }} 天
        </span>
      </div>
      <div class="ops-grid">
        <div>
          <span>错误分型（R1）</span>
          <b>{{ stats.error_runs }}</b>
          <small v-if="stats.error_breakdown?.length">
            <template v-for="(x, i) in stats.error_breakdown.slice(0, 4)" :key="x.code">
              {{ i ? ' · ' : '' }}{{ x.code }} {{ x.runs }}
            </template>
          </small>
          <small v-else>窗口内无错误</small>
        </div>
        <div>
          <span>多次模型调用（R2）</span>
          <b>{{ (stats.model_calls_distribution?.['2'] ?? 0) + (stats.model_calls_distribution?.['3+'] ?? 0) }}</b>
          <small>0 次 {{ stats.model_calls_distribution?.['0'] ?? '-' }} · 1 次 {{ stats.model_calls_distribution?.['1'] ?? '-' }} · 2 次 {{ stats.model_calls_distribution?.['2'] ?? '-' }} · 3+ 次 {{ stats.model_calls_distribution?.['3+'] ?? '-' }}</small>
        </div>
        <div>
          <span>工具循环率（R3）</span>
          <b>{{ pct(stats.loop?.loop_rate) }}</b>
          <small>{{ stats.loop?.runs_with_cycles ?? 0 }} / {{ stats.loop?.tool_runs ?? 0 }} 个含工具运行的会话 · 阈值 {{ stats.loop?.threshold ?? 3 }} 次同名</small>
        </div>
        <div>
          <span>span 错误/超时/限流（R4）</span>
          <b>{{ pct(stats.span_errors?.span_error_rate) }}</b>
          <small>模型 {{ pct(stats.span_errors?.model_error_rate) }} · 工具 {{ pct(stats.span_errors?.tool_error_rate) }} · 超时 {{ stats.span_errors?.span_errors.timeout ?? 0 }} · 限流 {{ stats.span_errors?.span_errors.rate_limit ?? 0 }} · 5xx {{ stats.span_errors?.span_errors.provider_server ?? 0 }}</small>
        </div>
        <div>
          <span>成本覆盖率（R6）</span>
          <b>{{ pct(stats.efficiency?.cost_coverage_rate) }}</b>
          <small>已计价 {{ stats.efficiency?.costed_runs ?? 0 }} / {{ stats.total_runs }} 次运行；未计价不计为 0</small>
        </div>
        <div>
          <span>成本效率（R7）</span>
          <b>{{ money(stats.efficiency?.cost_per_success) }}</b>
          <small>每次成功 · {{ tokens(stats.efficiency?.tokens_per_success) }} tok/成功 · 输出/输入 {{ stats.efficiency?.output_input_ratio ?? '-' }}</small>
        </div>
        <div>
          <span>空答率（Q5）</span>
          <b>{{ pct(stats.answer_quality?.empty_answer_rate) }}</b>
          <small>{{ stats.answer_quality?.empty_answers ?? 0 }} / {{ stats.answer_quality?.answered_runs ?? 0 }} 条已观测回复为空</small>
        </div>
        <div>
          <span>过度拒答（Q2）/ 重问率（Q4）</span>
          <b>{{ pct(stats.answer_quality?.over_refusal_rate) }} / {{ pct(stats.reask?.reask_rate) }}</b>
          <small>无需检索却拒答 {{ stats.answer_quality?.over_refusal_cases ?? 0 }} 次 · 相邻提问相似 {{ stats.reask?.repeats ?? 0 }} / {{ stats.reask?.pairs ?? 0 }} 对（阈值 {{ stats.reask?.threshold ?? 0.9 }}）</small>
        </div>
      </div>
      <div v-if="stats.tool_health?.length" class="tool-health">
        <table class="table">
          <thead><tr><th>工具（R5）</th><th>调用</th><th>错误率</th><th>P50</th><th>P95</th></tr></thead>
          <tbody>
            <tr v-for="t in stats.tool_health.slice(0, 8)" :key="t.tool">
              <td class="mono">{{ t.tool }}</td>
              <td>{{ t.calls }}</td>
              <td>{{ pct(t.error_rate) }}</td>
              <td>{{ ms(t.p50_ms) }}</td>
              <td>{{ ms(t.p95_ms) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="metric-note">口径：错误分型按 run.error_code 分组；span 错误按 span.status/error 归类（timeout / rate_limit / 5xx / other）；成本只统计 llm_usage_events 已计价事件，覆盖率单独展示，避免把「未知成本」误读为 0。</p>
    </section>

    <section v-if="stats" class="panel">
      <div class="panel-head">
        <h3>业务采纳与触达（B1/B2/B4）</h3>
        <span class="muted">AI 草稿采纳发布时冻结 · 通知已读按窗口 · WAU 近 7 天</span>
      </div>
      <div class="ops-grid">
        <div>
          <span>草稿采纳率（B1）</span>
          <b>{{ pct(stats.adoption?.adopted_rate) }}</b>
          <small>完全采纳 {{ stats.adoption?.counts.fully ?? 0 }} · 轻改 {{ stats.adoption?.counts.light ?? 0 }} · 重改 {{ stats.adoption?.counts.heavy ?? 0 }} · 废弃 {{ stats.adoption?.counts.abandoned ?? 0 }} / 共 {{ stats.adoption?.total ?? 0 }} 次发布</small>
        </div>
        <div>
          <span>通知触达率（B2）</span>
          <b>{{ pct(stats.notification_reach?.read_24h_rate) }} / {{ pct(stats.notification_reach?.read_72h_rate) }}</b>
          <small>24h 已读 {{ stats.notification_reach?.read_24h ?? 0 }} · 72h 已读 {{ stats.notification_reach?.read_72h ?? 0 }} · 总已读 {{ stats.notification_reach?.read ?? 0 }} / {{ stats.notification_reach?.total ?? 0 }} 条</small>
        </div>
        <div>
          <span>周活教师（B4）</span>
          <b>{{ stats.usage_penetration?.users ?? 0 }}</b>
          <small>近 {{ stats.usage_penetration?.window_days ?? 7 }} 天 · 人均 {{ stats.usage_penetration?.runs_per_user ?? '-' }} 次 · 周环比 {{ pct(stats.usage_penetration?.wow_rate) }}（上周 {{ stats.usage_penetration?.users_prev_week ?? 0 }}）</small>
        </div>
      </div>
      <div v-if="stats.notification_reach?.by_type?.length" class="tool-health">
        <table class="table">
          <thead><tr><th>通知类型（B2）</th><th>发送</th><th>已读</th><th>已读率</th></tr></thead>
          <tbody>
            <tr v-for="n in stats.notification_reach.by_type" :key="n.type">
              <td class="mono">{{ n.type }}</td>
              <td>{{ n.total }}</td>
              <td>{{ n.read }}</td>
              <td>{{ pct(n.read_rate) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="metric-note">口径：B1 在反馈/评估发布时按字段 diff 冻结（完全采纳=逐字段一致，轻改=改写 &lt;20%，重改、废弃分列）；B2 通知以 created_at→read_at 计时，统计窗口与页面一致；B4 仅统计有 user_id 归属的运行，避免匿名拉高活跃数。</p>
    </section>

    <section v-if="stats" class="panel">
      <div class="panel-head">
        <h3>生产指标趋势（observability_daily 快照 · 30 天）</h3>
        <span class="muted">快照每日 00:05 滚动 24h；保留 400 天，突破 trace 30 天保留期</span>
      </div>
      <template v-if="trendPoints.length">
        <div class="spark">
          <div
            v-for="p in trendPoints"
            :key="p.date"
            class="spark-col"
            :title="`${p.date} · 成功率 ${pct(p.metrics.success_rate)}`"
          >
            <i :style="{ height: `${Math.max(4, Math.round((p.metrics.success_rate || 0) * 100))}%` }" />
          </div>
        </div>
        <div class="spark-axis"><span>{{ trendPoints[0]?.date }}</span><span>{{ trendPoints[trendPoints.length - 1]?.date }}</span></div>
        <p class="metric-note">列高 = 当日成功率；悬停查看日期。快照同时固化当周采样率，防止口径漂移后无法追溯。</p>
      </template>
      <p v-else class="muted">暂无快照数据：等待每日 00:05 任务，或手动执行 <code>scripts/observability_snapshot.py</code>。</p>
    </section>

    <section v-if="coverage.length || gateHistory.length" class="two-col">
      <div class="panel">
        <div class="panel-head"><h3>评测覆盖度（G1）</h3><span class="muted">source=trace 为生产沉淀用例</span></div>
        <table class="table">
          <thead><tr><th>范围</th><th>用例</th><th>trace 用例</th><th>trace 占比</th></tr></thead>
          <tbody>
            <tr v-for="c in coverage" :key="c.agent_scope">
              <td>{{ c.agent_scope }}</td>
              <td>{{ c.cases }}</td>
              <td>{{ c.trace_cases }}</td>
              <td>{{ pct(c.trace_ratio) }}</td>
            </tr>
            <tr v-if="!coverage.length"><td colspan="4" class="muted">暂无评测用例</td></tr>
          </tbody>
        </table>
      </div>
      <div class="panel">
        <div class="panel-head"><h3>发版闸门历史（G3 · 近 8 周）</h3><span class="muted">共 {{ gateTotal }} 次评测运行</span></div>
        <table class="table">
          <thead><tr><th>范围</th><th>闸门</th><th>运行</th></tr></thead>
          <tbody>
            <tr v-for="g in gateHistory" :key="`${g.agent_scope}-${g.gate}`">
              <td>{{ g.agent_scope }}</td>
              <td><span class="tag" :class="gateClass(g.gate)">{{ g.gate }}</span></td>
              <td>{{ g.runs }}</td>
            </tr>
            <tr v-if="!gateHistory.length"><td colspan="3" class="muted">窗口内暂无评测运行</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="stats" class="two-col">
      <div class="panel">
        <div class="panel-head"><h3>意图分布</h3></div>
        <div class="bars">
          <div v-for="x in stats.intents" :key="x.intent" class="bar-row">
            <span>{{ intentLabel(x.intent) }}</span>
            <div class="bar"><i :style="{ width: `${stats.total_runs ? (x.runs / stats.total_runs) * 100 : 0}%` }" /></div>
            <b>{{ x.runs }}</b>
          </div>
        </div>
      </div>
      <div class="panel">
        <div class="panel-head"><h3>RAG 决策</h3></div>
        <div class="bars">
          <div v-for="x in stats.rag_decisions" :key="x.decision" class="bar-row">
            <span>{{ decisionLabel(x.decision) }}</span>
            <div class="bar"><i :style="{ width: `${stats.total_runs ? (x.runs / stats.total_runs) * 100 : 0}%` }" /></div>
            <b>{{ x.runs }}</b>
          </div>
        </div>
      </div>
    </section>

    <section v-if="stats" class="panel">
      <div class="panel-head"><h3>Component synergy</h3></div>
      <div class="bars">
        <div class="bar-row"><span>RAG only</span><div class="bar"><i :style="{ width: `${stats.total_runs ? (stats.component_synergy.pure_rag / stats.total_runs) * 100 : 0}%` }" /></div><b>{{ stats.component_synergy.pure_rag }}</b></div>
        <div class="bar-row"><span>Tool only</span><div class="bar"><i :style="{ width: `${stats.total_runs ? (stats.component_synergy.pure_tool / stats.total_runs) * 100 : 0}%` }" /></div><b>{{ stats.component_synergy.pure_tool }}</b></div>
        <div class="bar-row"><span>RAG + Tool</span><div class="bar"><i :style="{ width: `${stats.total_runs ? (stats.component_synergy.rag_plus_tool / stats.total_runs) * 100 : 0}%` }" /></div><b>{{ stats.component_synergy.rag_plus_tool }}</b></div>
        <div class="bar-row"><span>Skill runs</span><div class="bar"><i :style="{ width: `${stats.total_runs ? (stats.component_synergy.skill_runs / stats.total_runs) * 100 : 0}%` }" /></div><b>{{ stats.component_synergy.skill_runs }}</b></div>
        <div class="bar-row"><span>MCP runs</span><div class="bar"><i :style="{ width: `${stats.total_runs ? (stats.component_synergy.mcp_runs / stats.total_runs) * 100 : 0}%` }" /></div><b>{{ stats.component_synergy.mcp_runs }}</b></div>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <h3>运行列表</h3>
        <span class="muted">共 {{ total }} 条</span>
      </div>
      <div class="filters">
        <select v-model.number="filters.days" @change="applyFilters">
          <option :value="1">近 1 天</option>
          <option :value="7">近 7 天</option>
          <option :value="30">近 30 天</option>
        </select>
        <select v-model="filters.intent" @change="applyFilters">
          <option value="">全部意图</option>
          <option v-for="(v, k) in INTENT_LABEL" :key="k" :value="k">{{ v }}</option>
        </select>
        <select v-model="filters.task_kind" @change="applyFilters">
          <option value="">全部任务</option>
          <option value="chat">普通对话</option>
          <option value="ppt">PPT</option>
          <option value="document">文档</option>
          <option value="rag_qa">RAG 问答</option>
          <option value="business_data">业务数据</option>
        </select>
        <select v-model="filters.status" @change="applyFilters">
          <option value="">全部状态</option>
          <option value="ok">成功</option>
          <option value="error">异常</option>
          <option value="running">运行中</option>
        </select>
        <select v-model="filters.rag_decision" @change="applyFilters">
          <option value="">全部 RAG 决策</option>
          <option v-for="(v, k) in DECISION_LABEL" :key="k" :value="k">{{ v }}</option>
        </select>
        <select v-model="filters.rag_status" @change="applyFilters">
          <option value="">all RAG statuses</option>
          <option value="used">used</option>
          <option value="skipped">skipped</option>
          <option value="error">error</option>
          <option value="needed">needed</option>
          <option value="not_needed">not_needed</option>
        </select>
        <select v-model="filters.needs_rag" @change="applyFilters">
          <option value="">RAG 需求不限</option>
          <option value="true">需要 RAG</option>
          <option value="false">无需 RAG</option>
        </select>
        <select v-model="filters.ppt_aligned" @change="applyFilters">
          <option value="">PPT 对齐不限</option>
          <option value="true">已对齐</option>
          <option value="false">未对齐</option>
        </select>
      </div>
      <table class="table">
        <thead>
          <tr>
            <th>时间</th><th>意图</th><th>任务</th><th>RAG</th><th>RAG状态</th><th>模型/工具</th><th>PPT</th><th>时延</th><th>Token/成本</th><th>状态</th><th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in items" :key="r.run_id">
            <td class="mono">{{ fmt(r.created_at) }}</td>
            <td>{{ intentLabel(r.intent) }}</td>
            <td>{{ r.task_kind }}</td>
            <td>{{ decisionLabel(r.rag_decision) }}</td>
            <td>{{ r.rag_status || '-' }}</td>
            <td>{{ r.model_calls }} / {{ r.tool_calls }}</td>
            <td>
              <span v-if="r.task_kind === 'ppt'" class="tag" :class="{ active: r.ppt_aligned }">
                {{ r.ppt_current_pages }}/{{ r.ppt_target_pages }}
              </span>
              <span v-else class="muted">-</span>
            </td>
            <td>{{ r.latency_ms }} ms</td>
            <td class="mono">
              {{ tokens((r.input_tokens || 0) + (r.output_tokens || 0)) }}
              <div class="muted">{{ r.cost_known ? money(r.cost_used) : '未记账' }}</div>
            </td>
            <td><span class="tag" :class="{ active: r.status === 'ok', danger: r.status === 'error' }">{{ r.status }}</span></td>
            <td><button class="link-btn" @click="openRun(r)">详情</button></td>
          </tr>
          <tr v-if="!items.length"><td colspan="11" class="muted">暂无运行记录</td></tr>
        </tbody>
      </table>
      <div class="pager">
        <button class="btn ghost" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
        <span class="muted">{{ page }} / {{ totalPages }}</span>
        <button class="btn ghost" :disabled="page >= totalPages" @click="goPage(page + 1)">下一页</button>
      </div>
    </section>

    <section v-if="detail" class="panel">
      <div class="panel-head">
        <h3>运行详情 · {{ detail.run.run_id.slice(0, 12) }}</h3>
        <div class="head-actions">
          <button class="btn ghost" @click="openCaseDialog(detail.run)">存为评测用例</button>
          <button class="link-btn" @click="detail = null">收起</button>
        </div>
      </div>
      <p v-if="detailLoading" class="muted">加载中…</p>
      <div v-else>
        <div class="detail-grid">
          <div><span>意图</span><b>{{ intentLabel(detail.run.intent) }}（{{ detail.run.intent_source }}）</b></div>
          <div><span>RAG 决策</span><b>{{ decisionLabel(detail.run.rag_decision) }}</b></div>
          <div><span>会话</span><b class="mono">{{ detail.run.conversation_id || '-' }}</b></div>
          <div><span>任务</span><b>{{ detail.run.task_kind }}</b></div>
          <div><span>Token</span><b>输入 {{ tokens(detail.run.input_tokens) }} · 输出 {{ tokens(detail.run.output_tokens) }}</b></div>
          <div><span>成本</span><b>{{ detail.run.cost_known ? money(detail.run.cost_used) : '未记账（无用量事件）' }}</b></div>
          <div v-if="detail.run.task_kind === 'ppt'"><span>PPT 契约</span><b>{{ detail.run.ppt_current_pages }} / {{ detail.run.ppt_target_pages }} 页 · {{ detail.run.ppt_aligned ? '已对齐' : '未对齐' }}</b></div>
          <div v-if="detail.run.error_message"><span>错误</span><b class="error-text">{{ detail.run.error_message }}</b></div>
        </div>
        <div class="timeline">
          <div v-for="w in waterfall" :key="w.span.span_id" class="span" :class="w.span.status">
            <div class="span-head">
              <span class="tag">{{ w.span.span_type }}</span>
              <b>{{ w.span.name }}</b>
              <span class="muted">{{ w.span.latency_ms }} ms</span>
              <span v-if="w.span.model" class="muted">{{ w.span.model }}</span>
              <span v-if="(w.span.input_tokens || 0) + (w.span.output_tokens || 0) > 0" class="muted">{{ tokens(w.span.input_tokens) }}/{{ tokens(w.span.output_tokens) }} tok</span>
              <span class="tag" :class="{ active: w.span.status === 'ok', danger: w.span.status === 'error' }">{{ w.span.status }}</span>
            </div>
            <div class="wf-track" :style="{ marginLeft: `${w.depth * 10}px` }">
              <i class="wf-bar" :class="w.span.status" :style="{ left: `${w.left}%`, width: `${w.width}%` }" />
            </div>
            <div v-if="w.span.summary" class="span-summary">{{ w.span.summary }}</div>
            <div v-if="w.span.error" class="error-text">{{ w.span.error }}</div>
          </div>
          <p v-if="!detail.spans.length" class="muted">暂无 span 记录</p>
        </div>
      </div>
      <div v-if="caseDialog" class="case-card">
        <div class="panel-head">
          <h3>存为评测用例（source=trace）</h3>
          <button class="link-btn" @click="caseDialog = false">关闭</button>
        </div>
        <div class="case-form">
          <label>评测集
            <select v-model="caseForm.set_id">
              <option value="" disabled>选择评测集</option>
              <option v-for="s in evalSets" :key="s.id" :value="s.id">{{ s.name }}（{{ s.agent_scope }}）</option>
            </select>
          </label>
          <label>切片
            <select v-model="caseForm.split">
              <option value="regression">regression</option>
              <option value="frozen">frozen</option>
              <option value="smoke">smoke</option>
            </select>
          </label>
          <label class="wide">原始问题
            <textarea v-model="caseForm.query" rows="2" placeholder="从 trace 带出或手动粘贴用户原话" />
          </label>
          <label class="wide">备注
            <input v-model="caseForm.notes" type="text" placeholder="可选，默认记录来源 run_id" />
          </label>
        </div>
        <div class="case-actions">
          <button class="btn" :disabled="caseSaving" @click="submitEvalCase">{{ caseSaving ? '保存中…' : '保存用例' }}</button>
          <span v-if="caseMsg" class="case-msg">{{ caseMsg }}</span>
        </div>
        <p class="metric-note">同集同问（忽略大小写）幂等去重；沉淀后的用例可在「Agent 评测」页直接运行，用于发版闸门。</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.btn { padding: 8px 14px; border-radius: 9px; border: 1px solid var(--brand); background: var(--brand); color: #fff; font-weight: 600; cursor: pointer; text-decoration: none; font-size: 13px; }
.btn.ghost { background: var(--surface); color: var(--brand-strong); border-color: var(--line); }
.btn:disabled { opacity: .6; cursor: default; }
.grid.cards { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin-bottom: 16px; }
.card { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 16px; box-shadow: var(--shadow-sm); }
.card-label { color: var(--ink-3); font-size: 12px; font-weight: 600; }
.card-value { font-size: 24px; font-weight: 800; margin: 6px 0 4px; color: var(--ink); }
.card-sub { color: var(--ink-3); font-size: 12px; }
.panel { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 16px; margin-bottom: 16px; box-shadow: var(--shadow-sm); }
.panel-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.panel-head h3 { font-size: 14px; font-weight: 800; }
.two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.table th, .table td { text-align: left; padding: 8px 6px; border-bottom: 1px solid var(--line); }
.table th { color: var(--ink-3); font-weight: 600; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11.5px; }
.muted { color: var(--ink-3); font-size: 12px; }
.error { color: #b91c1c; background: #fef2f2; padding: 10px 12px; border-radius: 10px; margin-bottom: 12px; }
.error-text { color: #b91c1c; }
.filters { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }
.filters select { padding: 7px 9px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); color: var(--ink); font-size: 12px; }
.pager { display: flex; align-items: center; gap: 10px; justify-content: flex-end; margin-top: 12px; }
.link-btn { border: 0; background: none; color: var(--brand-strong); cursor: pointer; font-size: 12px; padding: 0; }
.tag { display: inline-block; padding: 2px 8px; border-radius: 999px; background: #f1f5f9; color: var(--ink-3); font-size: 11px; }
.tag.active { background: var(--success-soft); color: #047857; }
.tag.danger { background: #fef2f2; color: #b91c1c; }
.bars { display: flex; flex-direction: column; gap: 9px; }
.bar-row { display: grid; grid-template-columns: 90px 1fr 38px; gap: 8px; align-items: center; font-size: 12px; }
.bar { height: 8px; background: #eef2f7; border-radius: 999px; overflow: hidden; }
.bar i { display: block; height: 100%; background: var(--brand); border-radius: 999px; }
.detail-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 16px; font-size: 12.5px; margin-bottom: 14px; }
.detail-grid span { color: var(--ink-3); margin-right: 6px; }
.timeline { display: flex; flex-direction: column; gap: 8px; }
.span { border: 1px solid var(--line); border-radius: 10px; padding: 9px 11px; background: #fbfdff; }
.span.error { border-color: #fecaca; background: #fef2f2; }
.span-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12.5px; }
.span-summary { margin-top: 5px; color: var(--ink-3); font-size: 12px; word-break: break-all; }
@media (max-width: 1100px) { .grid.cards { grid-template-columns: 1fr 1fr; } .two-col { grid-template-columns: 1fr; } .detail-grid { grid-template-columns: 1fr; } }
.ops-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.ops-grid > div { display: flex; flex-direction: column; gap: 3px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 10px; background: #fbfdff; }
.ops-grid span { color: var(--ink-3); font-size: 12px; }
.ops-grid b { font-size: 18px; }
.ops-grid small { color: var(--ink-3); font-size: 11px; line-height: 1.6; }
.metric-note { margin: 10px 0 0; color: var(--ink-3); font-size: 11.5px; line-height: 1.7; background: #f8fafc; border-radius: 8px; padding: 8px 10px; }
.tool-health { margin-top: 12px; }
.spark { display: flex; align-items: flex-end; gap: 3px; height: 56px; padding: 4px; border: 1px solid var(--line); border-radius: 10px; background: #fbfdff; }
.spark-col { flex: 1; height: 100%; display: flex; align-items: flex-end; min-width: 3px; }
.spark-col i { display: block; width: 100%; background: linear-gradient(180deg, #34d399, #06b6d4); border-radius: 3px 3px 0 0; }
.spark-axis { display: flex; justify-content: space-between; color: var(--ink-3); font-size: 11px; margin-top: 4px; }
.wf-track { position: relative; height: 8px; margin-top: 6px; background: #eef2f7; border-radius: 999px; overflow: hidden; }
.wf-bar { position: absolute; top: 0; bottom: 0; display: block; border-radius: 999px; background: var(--brand); }
.wf-bar.error { background: #ef4444; }
.head-actions { display: flex; align-items: center; gap: 12px; }
.case-card { margin-top: 14px; border: 1px solid var(--line); border-radius: 12px; padding: 14px; background: #fbfdff; }
.case-form { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.case-form label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--ink-3); }
.case-form label.wide { grid-column: 1 / -1; }
.case-form select, .case-form textarea, .case-form input { padding: 7px 9px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); color: var(--ink); font-size: 12.5px; font-family: inherit; }
.case-actions { display: flex; align-items: center; gap: 12px; margin-top: 10px; }
.case-msg { font-size: 12px; color: var(--brand-strong); }
@media (max-width: 1100px) { .ops-grid { grid-template-columns: 1fr 1fr; } .case-form { grid-template-columns: 1fr; } }
</style>
