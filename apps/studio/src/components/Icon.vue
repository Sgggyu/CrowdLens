<script setup lang="ts">
const paths = {
  overview: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  monitor: 'M5 5h9q2 0 2 2v10q0 2-2 2H5q-2 0-2-2V7q0-2 2-2 M16 10l6-4v12l-6-4',
  scenes: 'M8 3H4q-1 0-1 1v4 M16 3h4q1 0 1 1v4 M8 21H4q-1 0-1-1v-4 M16 21h4q1 0 1-1v-4 M12 7a5 5 0 1 0 .01 0 M12 11v2 M11 12h2',
  heatmap: 'M3 7l9-5 9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5',
  history: 'M3 3v17h18 M7 14l4-5 4 3 6-8',
  alarms: 'M5 10a7 7 0 0 1 14 0q0 5 2 7H3q2-2 2-7 M10 20q2 3 4 0 M12 2v1',
  devices: 'M4 3h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V5q0-2 2-2 M12 17v4 M8 21h8 M6 13h3',
  people: 'M9 3a4 4 0 1 0 .01 0 M2 20v-2a7 5 0 0 1 14 0v2 M16 4a3 3 0 0 1 0 6 M18 14q4 1 4 6',
  batch: 'M4 4h16v5H4z M4 12h16v5H4z M7 20h10',
  health: 'M2 12h5l3-8 4 16 3-8h5',
  refresh: 'M20 10a8 8 0 0 0-14-4L3 9 M3 4v5h5 M4 14a8 8 0 0 0 14 4l3-3 M21 20v-5h-5',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  location: 'M12 22S4 15 4 10a8 8 0 1 1 16 0q0 5-8 12 M12 7a3 3 0 1 0 .01 0',
}
defineProps<{ name: keyof typeof paths }>()
</script>

<template>
  <svg class="icon" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" fill="none"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path :d="paths[name]" />
  </svg>
</template>
