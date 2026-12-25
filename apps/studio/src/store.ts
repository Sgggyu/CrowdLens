import { computed, ref, shallowRef, watch } from 'vue'
import { getPath } from './api'
import { refreshPage, useQuery } from './query'
import type { Camera, Scene, Session } from './types'

export const pages = {
  overview: '总览', monitor: '多视角监控', scenes: '场景与标定',
  history: '历史分析', alarms: '告警管理', devices: '设备管理',
}
export type PageName = keyof typeof pages
export const page = ref<PageName>('overview')
export const scene = shallowRef<Scene>()
export const sessions = shallowRef<Session[]>([])
export const cameras = shallowRef<Camera[]>([])
export const sceneId = computed(() => scene.value?.scene_id ?? '')
export const selectedSessionId = ref('')
export const selectedBatchId = ref('')
export const selectedFusionId = ref('')

// 切换场景，清除跨场景无效的选择。
export function selectScene(next?: Scene) {
  if (next?.scene_id !== sceneId.value) {
    sessions.value = []
    cameras.value = []
    selectSession('')
  }
  scene.value = next
}

// 重新选择会话时恢复跟随最新批次。
export function selectSession(id: string) {
  selectedSessionId.value = id
  selectedBatchId.value = ''
  selectedFusionId.value = ''
}

// 导航时可同时指定回放的会话、批次和融合版本。
export function openPage(next: PageName, record?: { session_id: string; batch_id: string; fusion_id?: string | null }) {
  if (record) selectedSessionId.value = record.session_id
  selectedBatchId.value = record?.batch_id ?? ''
  selectedFusionId.value = record?.fusion_id ?? ''
  page.value = next
  window.scrollTo(0, 0)
  refreshPage()
}

// 在应用生命周期内维护当前场景的公共目录。
export function useCatalog() {
  const scenes = useQuery<Scene[]>(() => '/scenes', undefined, [])
  const sessionList = useQuery<Session[]>(() => sceneId.value && getPath('/sessions', { scene_id: sceneId.value }), undefined, [])
  const cameraList = useQuery<Camera[]>(() => sceneId.value && getPath('/cameras', { scene_id: sceneId.value }), undefined, [])

  // 目录刷新时保留仍存在的选择。
  watch(() => scenes.data, list => {
    if (list) selectScene(list.find(item => item.scene_id === sceneId.value) ?? list[0])
  })
  watch(() => sessionList.data, list => {
    sessions.value = list ?? []
    if (list && !selectedSessionId.value && list.length) {
      const preferred = list.find(item => item.expected_camera_ids.length > 1) ?? list[list.length - 1]
      selectedSessionId.value = preferred.session_id
    }
    if (list && selectedSessionId.value && !list.some(item => item.session_id === selectedSessionId.value)) {
      selectSession('')
    }
  })
  watch(() => cameraList.data, list => { cameras.value = list ?? [] })
  return { scenes, sessionList, cameraList }
}
