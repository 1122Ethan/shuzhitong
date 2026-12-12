<template>
  <div class="table-wrap">
    <div v-if="!rows || rows.length === 0" class="placeholder">没有数据</div>
    <table v-else>
      <thead>
        <tr>
          <th v-for="(c, i) in columns" :key="i">{{ c }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(r, ri) in rows.slice(0, 200)" :key="ri">
          <td v-for="(v, ci) in r" :key="ci">{{ fmt(v) }}</td>
        </tr>
      </tbody>
    </table>
    <p v-if="rows && rows.length > 200" class="more">
      仅显示前 200 行，共 {{ rows.length }} 行
    </p>
  </div>
</template>

<script setup>
defineProps({
  columns: { type: Array, default: () => [] },
  rows: { type: Array, default: () => [] },
})

function fmt(v) {
  if (v === null || v === undefined) return '—'
  if (typeof v === 'number') {
    return Number.isInteger(v) ? v.toLocaleString() : v.toLocaleString(undefined, { maximumFractionDigits: 2 })
  }
  return String(v)
}
</script>

<style scoped>
.table-wrap {
  max-height: 460px;
  overflow: auto;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
th,
td {
  padding: 8px 10px;
  text-align: left;
  border-bottom: 1px solid #21262d;
  white-space: nowrap;
}
th {
  position: sticky;
  top: 0;
  background: #161b22;
  color: #8b949e;
  font-weight: 500;
}
tbody tr:hover {
  background: #161b22;
}
.more {
  margin: 10px 0 0;
  color: #8b949e;
  font-size: 12px;
}
</style>
