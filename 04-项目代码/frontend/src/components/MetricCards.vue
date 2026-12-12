<template>
  <div class="cards">
    <div class="card">
      <p class="label">GMV（近 30 天）</p>
      <p class="value">{{ money(meta?.gmv) }}</p>
    </div>
    <div class="card">
      <p class="label">支付订单数</p>
      <p class="value">{{ count(meta?.order_cnt) }}</p>
    </div>
    <div class="card">
      <p class="label">客单价</p>
      <p class="value">{{ money(meta?.aov) }}</p>
    </div>
    <div class="card">
      <p class="label">退款率</p>
      <p class="value">{{ pct(meta?.refund_rate) }}</p>
    </div>
    <div class="card range">
      <p class="label">统计区间</p>
      <p class="value small">
        {{ meta?.start_date || '—' }} ~ {{ meta?.end_date || '—' }}
      </p>
    </div>
  </div>
</template>

<script setup>
defineProps({
  meta: { type: Object, default: null },
})

function money(v) {
  if (v === null || v === undefined) return '—'
  return '¥' + Number(v).toLocaleString(undefined, { maximumFractionDigits: 0 })
}
function count(v) {
  if (v === null || v === undefined) return '—'
  return Number(v).toLocaleString()
}
function pct(v) {
  if (v === null || v === undefined) return '—'
  return (Number(v) * 100).toFixed(2) + '%'
}
</script>

<style scoped>
.cards {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 12px;
  padding: 0 20px 12px;
}
.card {
  background: #161b22;
  border: 1px solid #21262d;
  border-radius: 10px;
  padding: 12px 14px;
}
.label {
  margin: 0 0 6px;
  color: #8b949e;
  font-size: 12px;
}
.value {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: #e6edf3;
}
.value.small {
  font-size: 13px;
  font-weight: 400;
  color: #c9d1d9;
}
@media (max-width: 1100px) {
  .cards {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
