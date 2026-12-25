export type Point = [number, number]
export interface Region {
  region_id: string
  name: string
  polygon: Point[]
}

export interface Scene {
  scene_id: string
  name: string
  description: string | null
  world_origin_x_m: number
  world_origin_y_m: number
  width_m: number
  height_m: number
  alarm_threshold: number | null
  grid_resolution_m: number
  regions: Region[]
}

export interface Camera {
  camera_id: string
  scene_id: string
  name: string
  enabled: boolean
  install_position: number[] | null
  pose: { yaw_deg?: number | null; pitch_deg?: number | null; roll_deg?: number | null } | null
  fov_deg: number | null
  visible_polygon: Point[] | null
  active_calibration_id: string | null
}

export interface CalibrationNotes {
  source: string
  source_file: string
  world_coordinate_note: string
  distortion_note: string
  preprocessing_note: string
}

export interface Calibration extends CalibrationNotes {
  calibration_id: string
  camera_id: string
  version: number
  image_width: number
  image_height: number
  intrinsic_matrix: number[][]
  distortion_coeffs: number[]
  rotation_matrix: number[][]
  translation_vector: number[]
  homography_matrix: number[][] | null
  coordinate_unit: string
  is_active: boolean
  created_at: string
}

export interface Session {
  session_id: string
  name: string
  source: string
  expected_camera_ids: string[]
  status: string
  created_at: string
}

export interface Batch {
  session_id: string
  batch_id: string
  sequence: number
  expected_camera_ids: string[]
  received_camera_ids: string[]
  missing_camera_ids: string[]
  complete: boolean
  status: string
}

export interface Photo {
  capture_id: string
  camera_id: string
  session_id: string
  batch_id: string
  calibration_id: string | null
  captured_at: string
  image: { width: number; height: number; format: string }
}

export interface Detection {
  model_version: string
  person_count: number
  inference_ms: number
  boxes: { x1: number; y1: number; x2: number; y2: number; confidence: number }[]
  created_at: string
  reused?: boolean
}

export interface RegionStat {
  region_id: string
  name: string
  person_count: number
  area_m2: number
  mean_density_person_per_m2: number
}

export interface Fusion {
  fusion_id: string
  scene_id: string
  session_id: string
  batch_id: string
  algorithm_version: string
  person_count: number
  fused_positions: { x_m: number; y_m: number; confidence: number; camera_ids: string[]; capture_ids: string[] }[]
  coverage_mask: boolean[][]
  region_stats: RegionStat[]
  density_grid: {
    origin_x_m: number
    origin_y_m: number
    rows: number
    cols: number
    cell_size_m: number
    unit: string
    values: number[][]
  }
  metadata: { valid_camera_ids?: string[]; invalid_camera_ids?: string[]; warnings?: string[] }
  created_at: string
}

export interface FusionTask {
  task_id: string
  status: 'pending' | 'running' | 'succeeded' | 'failed'
  result: { fusion: Fusion; reused?: boolean } | null
  error: { code: string; detail: string } | null
}

export interface TrendItem extends Batch {
  captured_at: string | null
  camera_counts: Record<string, number | null>
  fused_person_count: number | null
  fusion_id: string | null
  region_stats: RegionStat[]
  alarm_status: string | null
}

export interface Trends {
  items: TrendItem[]
  summary: {
    batch_count: number
    fused_batch_count: number
    alarm_count: number
    latest_fused_person_count: number | null
  }
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface Alarm {
  alarm_id: string
  scene_id: string
  session_id: string
  batch_id: string
  fusion_id: string
  threshold: number
  person_count: number
  level: 'warning' | 'critical'
  message: string
  status: 'active' | 'acknowledged'
  created_at: string
  acknowledged_at: string | null
  acknowledge_note: string | null
}

export interface Alarms extends Page<Alarm> {
  status_counts: { active: number; acknowledged: number }
}

export interface ClearBatchesResult {
  session_id: string
  deleted_batches: number
  deleted_photos: number
  deleted_detections: number
  deleted_fusion_results: number
  deleted_alarms: number
  deleted_objects: number
}
