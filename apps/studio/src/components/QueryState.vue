<script setup lang="ts">
defineProps<{ query: { loading: boolean; error: string; data?: unknown }; empty?: string }>()
</script>

<template>
  <p v-if="query.error" class="error" role="alert">{{ query.error }}{{ query.data ? '（保留上次结果）' : '' }}</p>
  <p v-else-if="query.loading && query.data === undefined" class="empty" role="status">正在加载…</p>
  <p v-else-if="empty" class="empty">{{ empty }}</p>
</template>
