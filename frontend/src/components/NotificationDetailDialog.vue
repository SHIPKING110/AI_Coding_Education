<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from 'vue'

import type { NotificationOut } from '@/api/client'
import { fmtDateTimeFromIso } from '@/utils/date'

const props = defineProps<{
  notification: NotificationOut | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'go', n: NotificationOut): void
}>()

const typeLabels: Record<string, string> = {
  schedule_reminder: '上课提醒',
  low_balance: '课时提醒',
  order_confirmed: '到账通知',
  refund: '退费通知',
  feedback_published: '课后反馈',
  assignment_published: '新作业',
  submission_submitted: '作业提交',
  submission_graded: '作业批改',
  evaluation_published: '学习评估',
}

const typeCls: Record<string, string> = {
  schedule_reminder: 'cyan',
  low_balance: 'orange',
  order_confirmed: 'green',
  refund: 'red',
  feedback_published: 'blue',
  assignment_published: 'purple',
  submission_submitted: 'gold',
  submission_graded: 'green',
  evaluation_published: 'gold',
}

const type = computed(() => String(props.notification?.type ?? '').toLowerCase())
const label = computed(() => typeLabels[type.value] || props.notification?.type || '通知')

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') emit('close')
}

onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <Teleport to="body">
    <div v-if="notification" class="ndlg-mask" @click.self="emit('close')">
      <div class="ndlg" role="dialog" aria-modal="true">
        <header class="ndlg-head">
          <div class="ndlg-head-main">
            <span class="ndlg-pill" :class="typeCls[type] || 'blue'">{{ label }}</span>
            <h3 class="ndlg-title">{{ notification.title }}</h3>
            <div class="ndlg-time">{{ fmtDateTimeFromIso(notification.created_at) }}</div>
          </div>
          <button class="ndlg-x" type="button" title="关闭" @click="emit('close')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18" /></svg>
          </button>
        </header>
        <div class="ndlg-body">{{ notification.content }}</div>
        <footer class="ndlg-foot">
          <button class="ndlg-btn ghost" type="button" @click="emit('close')">关闭</button>
          <button class="ndlg-btn primary" type="button" @click="emit('go', notification)">前往查看</button>
        </footer>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.ndlg-mask {
  position: fixed;
  inset: 0;
  z-index: 5000;
  background: rgba(15, 23, 42, 0.5);
  backdrop-filter: blur(3px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
}

.ndlg {
  width: min(560px, 100%);
  max-height: min(76vh, 640px);
  background: var(--surface, #fff);
  border-radius: 16px;
  box-shadow: 0 24px 64px rgba(15, 23, 42, 0.28);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.ndlg-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 18px 20px 12px;
  border-bottom: 1px solid var(--line, #e2e8f0);
}

.ndlg-head-main {
  min-width: 0;
}

.ndlg-pill {
  display: inline-block;
  padding: 1px 9px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 700;
  margin-bottom: 8px;
}

.ndlg-pill.cyan { background: #cffafe; color: #0e7490; }
.ndlg-pill.orange { background: #fef3c7; color: #b45309; }
.ndlg-pill.green { background: #d1fae5; color: #047857; }
.ndlg-pill.red { background: #fee2e2; color: #b91c1c; }
.ndlg-pill.blue { background: #dbeafe; color: #1d4ed8; }
.ndlg-pill.purple { background: #ede9fe; color: #6d28d9; }
.ndlg-pill.gold { background: #fef9c3; color: #a16207; }

.ndlg-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--ink, #0f172a);
  line-height: 1.45;
  word-break: break-word;
}

.ndlg-time {
  margin-top: 6px;
  font-size: 12px;
  color: var(--ink-3, #94a3b8);
}

.ndlg-x {
  flex: none;
  width: 30px;
  height: 30px;
  border: 1px solid var(--line, #e2e8f0);
  border-radius: 8px;
  background: transparent;
  color: var(--ink-3, #94a3b8);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
}

.ndlg-x:hover {
  color: var(--ink-2, #475569);
  background: var(--bg, #f8fafc);
}

.ndlg-x svg {
  width: 14px;
  height: 14px;
}

.ndlg-body {
  padding: 16px 20px;
  overflow-y: auto;
  font-size: 13.5px;
  line-height: 1.75;
  color: var(--ink-2, #475569);
  white-space: pre-wrap;
  word-break: break-word;
}

.ndlg-foot {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 20px 16px;
  border-top: 1px solid var(--line, #e2e8f0);
}

.ndlg-btn {
  padding: 7px 16px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
}

.ndlg-btn.ghost {
  border: 1px solid var(--line, #e2e8f0);
  background: var(--surface, #fff);
  color: var(--ink-2, #475569);
}

.ndlg-btn.ghost:hover {
  border-color: var(--brand, #6366f1);
  color: var(--brand-strong, #4f46e5);
}

.ndlg-btn.primary {
  border: none;
  background: var(--brand, #6366f1);
  color: #fff;
}

.ndlg-btn.primary:hover {
  filter: brightness(1.06);
}
</style>
