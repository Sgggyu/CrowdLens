-- CrowdLens SQLite 物理 DDL 快照
-- 与 Alembic 迁移 0002_phase3_fusion 保持一致；应用连接必须开启 PRAGMA foreign_keys = ON。

PRAGMA foreign_keys = ON;

CREATE TABLE scene (
    scene_id VARCHAR(64) NOT NULL,
    name VARCHAR(128) NOT NULL,
    description TEXT,
    world_origin_x_m FLOAT DEFAULT 0 NOT NULL,
    world_origin_y_m FLOAT DEFAULT 0 NOT NULL,
    coordinate_unit VARCHAR(16) DEFAULT 'm' NOT NULL,
    width_m FLOAT NOT NULL,
    height_m FLOAT NOT NULL,
    alarm_threshold INTEGER,
    created_at VARCHAR(24) NOT NULL,
    updated_at VARCHAR(24) NOT NULL,
    grid_resolution_m FLOAT DEFAULT 0.5 NOT NULL,
    regions JSON,
    PRIMARY KEY (scene_id),
    CONSTRAINT ck_scene_alarm_threshold CHECK (alarm_threshold IS NULL OR alarm_threshold >= 0),
    CONSTRAINT ck_scene_coordinate_unit CHECK (coordinate_unit = 'm'),
    CONSTRAINT ck_scene_height_positive CHECK (height_m > 0),
    CONSTRAINT ck_scene_width_positive CHECK (width_m > 0)
);

CREATE TABLE camera (
    camera_id VARCHAR(64) NOT NULL,
    scene_id VARCHAR(64) NOT NULL,
    name VARCHAR(128) NOT NULL,
    enabled BOOLEAN DEFAULT 1 NOT NULL,
    created_at VARCHAR(24) NOT NULL,
    updated_at VARCHAR(24) NOT NULL,
    install_position JSON,
    pose JSON,
    fov_deg FLOAT,
    visible_polygon JSON,
    PRIMARY KEY (camera_id),
    CONSTRAINT ck_camera_enabled CHECK (enabled IN (0, 1)),
    CONSTRAINT fk_camera_scene FOREIGN KEY (scene_id) REFERENCES scene (scene_id) ON DELETE RESTRICT
);
CREATE INDEX ix_camera_scene_id ON camera (scene_id);

CREATE TABLE capture_session (
    session_id VARCHAR(64) NOT NULL,
    scene_id VARCHAR(64) NOT NULL,
    name VARCHAR(128) NOT NULL,
    source VARCHAR(16) NOT NULL,
    expected_camera_ids JSON NOT NULL,
    capture_interval_ms INTEGER,
    status VARCHAR(16) DEFAULT 'active' NOT NULL,
    started_at VARCHAR(24),
    ended_at VARCHAR(24),
    created_at VARCHAR(24) NOT NULL,
    PRIMARY KEY (session_id),
    CONSTRAINT ck_session_capture_interval_positive CHECK (capture_interval_ms IS NULL OR capture_interval_ms > 0),
    CONSTRAINT ck_session_expected_cameras_array CHECK (json_valid(expected_camera_ids) AND json_type(expected_camera_ids) = 'array'),
    CONSTRAINT ck_session_expected_cameras_not_empty CHECK (json_array_length(expected_camera_ids) > 0),
    CONSTRAINT ck_session_source CHECK (source IN ('simulation', 'camera')),
    CONSTRAINT ck_session_status CHECK (status IN ('active', 'ended')),
    CONSTRAINT fk_session_scene FOREIGN KEY (scene_id) REFERENCES scene (scene_id) ON DELETE RESTRICT
);
CREATE INDEX ix_capture_session_scene_id ON capture_session (scene_id);

CREATE TABLE camera_calibration (
    calibration_id VARCHAR(64) NOT NULL,
    camera_id VARCHAR(64) NOT NULL,
    version INTEGER NOT NULL,
    image_width INTEGER NOT NULL,
    image_height INTEGER NOT NULL,
    intrinsic_matrix JSON NOT NULL,
    distortion_coeffs JSON NOT NULL,
    rotation_matrix JSON NOT NULL,
    translation_vector JSON NOT NULL,
    homography_matrix JSON,
    source VARCHAR(64) NOT NULL,
    source_file VARCHAR(255) NOT NULL,
    coordinate_unit VARCHAR(16) NOT NULL,
    world_coordinate_note TEXT NOT NULL,
    distortion_note TEXT NOT NULL,
    preprocessing_note TEXT NOT NULL,
    is_active BOOLEAN DEFAULT 0 NOT NULL,
    created_at VARCHAR(24) NOT NULL,
    PRIMARY KEY (calibration_id),
    CONSTRAINT ck_calibration_image_height_positive CHECK (image_height > 0),
    CONSTRAINT ck_calibration_image_width_positive CHECK (image_width > 0),
    CONSTRAINT ck_calibration_is_active CHECK (is_active IN (0, 1)),
    CONSTRAINT ck_calibration_version_positive CHECK (version >= 1),
    CONSTRAINT fk_calibration_camera FOREIGN KEY (camera_id) REFERENCES camera (camera_id) ON DELETE RESTRICT,
    CONSTRAINT uq_camera_calibration_camera_id UNIQUE (camera_id, calibration_id),
    CONSTRAINT uq_camera_calibration_camera_version UNIQUE (camera_id, version)
);
CREATE UNIQUE INDEX uq_camera_calibration_active_camera
    ON camera_calibration (camera_id) WHERE is_active = 1;

CREATE TABLE capture_batch (
    session_id VARCHAR(64) NOT NULL,
    batch_id VARCHAR(64) NOT NULL,
    sequence INTEGER NOT NULL,
    expected_camera_ids JSON,
    scheduled_at VARCHAR(24),
    status VARCHAR(16) DEFAULT 'pending' NOT NULL,
    created_at VARCHAR(24) NOT NULL,
    completed_at VARCHAR(24),
    PRIMARY KEY (session_id, batch_id),
    CONSTRAINT ck_batch_expected_cameras_array CHECK (expected_camera_ids IS NULL OR (json_valid(expected_camera_ids) AND json_type(expected_camera_ids) = 'array')),
    CONSTRAINT ck_batch_sequence_non_negative CHECK (sequence >= 0),
    CONSTRAINT ck_batch_status CHECK (status IN ('pending', 'complete')),
    CONSTRAINT fk_batch_session FOREIGN KEY (session_id) REFERENCES capture_session (session_id) ON DELETE RESTRICT
);
CREATE INDEX ix_capture_batch_session_sequence ON capture_batch (session_id, sequence);

CREATE TABLE photo (
    capture_id VARCHAR(36) NOT NULL,
    session_id VARCHAR(64) NOT NULL,
    batch_id VARCHAR(64) NOT NULL,
    camera_id VARCHAR(64) NOT NULL,
    calibration_id VARCHAR(64),
    captured_at VARCHAR(24) NOT NULL,
    sent_at VARCHAR(24) NOT NULL,
    received_at VARCHAR(24) NOT NULL,
    source_frame_id VARCHAR(64),
    source_timestamp VARCHAR(24),
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    format VARCHAR(16) NOT NULL,
    object_key VARCHAR(255) NOT NULL,
    size_bytes BIGINT NOT NULL,
    sha256 VARCHAR(64) NOT NULL,
    schema_version VARCHAR(16) NOT NULL,
    PRIMARY KEY (capture_id),
    CONSTRAINT ck_photo_format_jpeg CHECK (format = 'jpeg'),
    CONSTRAINT ck_photo_height_positive CHECK (height > 0),
    CONSTRAINT ck_photo_sha256_length CHECK (length(sha256) = 64),
    CONSTRAINT ck_photo_sha256_lowercase CHECK (sha256 = lower(sha256)),
    CONSTRAINT ck_photo_size_bytes_positive CHECK (size_bytes > 0),
    CONSTRAINT ck_photo_width_positive CHECK (width > 0),
    CONSTRAINT fk_photo_batch FOREIGN KEY (session_id, batch_id) REFERENCES capture_batch (session_id, batch_id) ON DELETE RESTRICT,
    CONSTRAINT fk_photo_calibration FOREIGN KEY (camera_id, calibration_id) REFERENCES camera_calibration (camera_id, calibration_id) ON DELETE RESTRICT,
    CONSTRAINT fk_photo_camera FOREIGN KEY (camera_id) REFERENCES camera (camera_id) ON DELETE RESTRICT,
    CONSTRAINT uq_photo_batch_camera UNIQUE (session_id, batch_id, camera_id),
    CONSTRAINT uq_photo_object_key UNIQUE (object_key)
);
CREATE INDEX ix_photo_camera_captured_at ON photo (camera_id, captured_at);
CREATE INDEX ix_photo_captured_at ON photo (captured_at);

CREATE TABLE detection_result (
    detection_id VARCHAR(36) NOT NULL,
    capture_id VARCHAR(36) NOT NULL,
    model_version VARCHAR(128) NOT NULL,
    config_hash VARCHAR(64) NOT NULL,
    inference_config JSON NOT NULL,
    boxes JSON NOT NULL,
    person_count INTEGER NOT NULL,
    inference_ms FLOAT NOT NULL,
    created_at VARCHAR(24) NOT NULL,
    PRIMARY KEY (detection_id),
    CONSTRAINT ck_detection_boxes_array CHECK (json_valid(boxes) AND json_type(boxes) = 'array'),
    CONSTRAINT ck_detection_config_hash_length CHECK (length(config_hash) = 64),
    CONSTRAINT ck_detection_config_object CHECK (json_valid(inference_config) AND json_type(inference_config) = 'object'),
    CONSTRAINT ck_detection_inference_ms CHECK (inference_ms >= 0),
    CONSTRAINT ck_detection_person_count CHECK (person_count >= 0),
    CONSTRAINT ck_detection_person_count_matches_boxes CHECK (person_count = json_array_length(boxes)),
    CONSTRAINT fk_detection_photo FOREIGN KEY (capture_id) REFERENCES photo (capture_id) ON DELETE RESTRICT,
    CONSTRAINT uq_detection_capture_model_config UNIQUE (capture_id, model_version, config_hash)
);
CREATE INDEX ix_detection_model_config ON detection_result (model_version, config_hash);

CREATE TABLE fusion_result (
    fusion_id VARCHAR(36) NOT NULL,
    scene_id VARCHAR(64) NOT NULL,
    session_id VARCHAR(64) NOT NULL,
    batch_id VARCHAR(64) NOT NULL,
    algorithm_version VARCHAR(32) NOT NULL,
    config_hash VARCHAR(64) NOT NULL,
    options JSON NOT NULL,
    person_count INTEGER NOT NULL,
    fused_positions JSON NOT NULL,
    density_grid JSON NOT NULL,
    coverage_mask JSON NOT NULL,
    region_stats JSON NOT NULL,
    metadata JSON NOT NULL,
    created_at VARCHAR(24) NOT NULL,
    PRIMARY KEY (fusion_id),
    CONSTRAINT ck_fusion_coverage_mask_array CHECK (json_valid(coverage_mask) AND json_type(coverage_mask) = 'array'),
    CONSTRAINT ck_fusion_density_grid_object CHECK (json_valid(density_grid) AND json_type(density_grid) = 'object'),
    CONSTRAINT ck_fusion_metadata_object CHECK (json_valid(metadata) AND json_type(metadata) = 'object'),
    CONSTRAINT ck_fusion_options_object CHECK (json_valid(options) AND json_type(options) = 'object'),
    CONSTRAINT ck_fusion_person_count CHECK (person_count >= 0),
    CONSTRAINT ck_fusion_person_count_matches_positions CHECK (person_count = json_array_length(fused_positions)),
    CONSTRAINT ck_fusion_positions_array CHECK (json_valid(fused_positions) AND json_type(fused_positions) = 'array'),
    CONSTRAINT ck_fusion_region_stats_array CHECK (json_valid(region_stats) AND json_type(region_stats) = 'array'),
    CONSTRAINT fk_fusion_batch FOREIGN KEY (session_id, batch_id) REFERENCES capture_batch (session_id, batch_id) ON DELETE RESTRICT,
    CONSTRAINT fk_fusion_scene FOREIGN KEY (scene_id) REFERENCES scene (scene_id) ON DELETE RESTRICT,
    CONSTRAINT uq_fusion_batch_config UNIQUE (session_id, batch_id, algorithm_version, config_hash)
);
CREATE INDEX ix_fusion_scene_created_at ON fusion_result (scene_id, created_at);
CREATE INDEX ix_fusion_session_batch ON fusion_result (session_id, batch_id);

CREATE TABLE alarm (
    alarm_id VARCHAR(36) NOT NULL,
    scene_id VARCHAR(64) NOT NULL,
    session_id VARCHAR(64) NOT NULL,
    batch_id VARCHAR(64) NOT NULL,
    fusion_id VARCHAR(36) NOT NULL,
    threshold INTEGER NOT NULL,
    person_count INTEGER NOT NULL,
    level VARCHAR(16) DEFAULT 'warning' NOT NULL,
    message TEXT NOT NULL,
    status VARCHAR(16) DEFAULT 'active' NOT NULL,
    created_at VARCHAR(24) NOT NULL,
    acknowledged_at VARCHAR(24),
    acknowledge_note TEXT,
    PRIMARY KEY (alarm_id),
    CONSTRAINT ck_alarm_level CHECK (level IN ('warning', 'critical')),
    CONSTRAINT ck_alarm_person_count CHECK (person_count >= 0),
    CONSTRAINT ck_alarm_status CHECK (status IN ('active', 'acknowledged')),
    CONSTRAINT ck_alarm_threshold CHECK (threshold >= 0),
    CONSTRAINT fk_alarm_batch FOREIGN KEY (session_id, batch_id) REFERENCES capture_batch (session_id, batch_id) ON DELETE RESTRICT,
    CONSTRAINT fk_alarm_fusion FOREIGN KEY (fusion_id) REFERENCES fusion_result (fusion_id) ON DELETE RESTRICT,
    CONSTRAINT fk_alarm_scene FOREIGN KEY (scene_id) REFERENCES scene (scene_id) ON DELETE RESTRICT,
    CONSTRAINT uq_alarm_fusion UNIQUE (fusion_id)
);
CREATE INDEX ix_alarm_scene_status_created_at ON alarm (scene_id, status, created_at);

CREATE TRIGGER trg_camera_calibration_guard_referenced_update
BEFORE UPDATE ON camera_calibration
WHEN EXISTS (
    SELECT 1 FROM photo
    WHERE photo.camera_id = OLD.camera_id
      AND photo.calibration_id = OLD.calibration_id
)
AND (
    NEW.calibration_id IS NOT OLD.calibration_id
    OR NEW.camera_id IS NOT OLD.camera_id
    OR NEW.version IS NOT OLD.version
    OR NEW.image_width IS NOT OLD.image_width
    OR NEW.image_height IS NOT OLD.image_height
    OR NEW.intrinsic_matrix IS NOT OLD.intrinsic_matrix
    OR NEW.distortion_coeffs IS NOT OLD.distortion_coeffs
    OR NEW.rotation_matrix IS NOT OLD.rotation_matrix
    OR NEW.translation_vector IS NOT OLD.translation_vector
    OR NEW.homography_matrix IS NOT OLD.homography_matrix
)
BEGIN
    SELECT RAISE(ABORT, 'referenced camera calibration must not be overwritten');
END;

CREATE TRIGGER trg_photo_check_scene_insert
BEFORE INSERT ON photo
WHEN (
    SELECT scene_id FROM camera WHERE camera_id = NEW.camera_id
) IS NOT (
    SELECT scene_id FROM capture_session WHERE session_id = NEW.session_id
)
BEGIN
    SELECT RAISE(ABORT, 'camera and session must belong to the same scene');
END;

CREATE TRIGGER trg_photo_check_scene_update
BEFORE UPDATE OF camera_id, session_id ON photo
WHEN (
    SELECT scene_id FROM camera WHERE camera_id = NEW.camera_id
) IS NOT (
    SELECT scene_id FROM capture_session WHERE session_id = NEW.session_id
)
BEGIN
    SELECT RAISE(ABORT, 'camera and session must belong to the same scene');
END;
