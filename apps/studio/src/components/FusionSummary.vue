<script setup lang="ts">
import { formatTime } from '../api'
import { openPage } from '../store'
import type { Fusion } from '../types'
import Icon from './Icon.vue'

defineProps<{ fusion: Fusion; showLink?: boolean }>()
</script>

<template>
  <div class="row">
    <strong class="count">{{ fusion.person_count }} <small>人</small></strong>
    <button v-if="showLink" class="link" @click="openPage('monitor', fusion)">查看热力图 <Icon name="arrow" /></button>
  </div>
  <dl class="facts">
    <dt>融合批次</dt><dd>{{ fusion.batch_id }}</dd>
    <dt>所属会话</dt><dd>{{ fusion.session_id }}</dd>
    <dt>有效视角</dt><dd>{{ fusion.metadata.valid_camera_ids?.join('、') || '—' }}</dd>
    <dt>算法版本</dt><dd>{{ fusion.algorithm_version }}</dd>
    <dt>生成时间</dt><dd>{{ formatTime(fusion.created_at) }}</dd>
  </dl>
  <p v-for="warning in fusion.metadata.warnings" :key="warning" class="warn">{{ warning }}</p>
</template>

<style scoped>
.count { color: var(--primary); font-size: 26px; }
</style>
