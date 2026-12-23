"""地面平面与图像平面的单应性计算。"""

from __future__ import annotations

import math

import numpy as np

from crowdlens_fusion.errors import CalibrationError
from crowdlens_fusion.models import CalibrationModel

# 校验数值矩阵形状和有限性
def _validate_matrix(matrix: object, shape: tuple[int, int], name: str) -> np.ndarray:
    try:
        array = np.asarray(matrix, dtype=float)
    except (TypeError, ValueError) as error:
        raise CalibrationError(f"{name} must be a numeric matrix") from error
    if array.shape != shape or not np.isfinite(array).all():
        raise CalibrationError(f"{name} must be finite with shape {shape}")
    return array

# 校验单应矩阵可逆
def _validate_homography(matrix: object) -> np.ndarray:
    homography = _validate_matrix(matrix, (3, 3), "homography_matrix")
    determinant = float(np.linalg.det(homography))
    if not math.isfinite(determinant) or abs(determinant) < 1e-12:
        raise CalibrationError("homography_matrix must be invertible")
    return homography

# 构造世界地面米制坐标到图像像素坐标的单应矩阵
# 直接传入的 homography_matrix 已约定为 world -> image
def build_ground_homography(calibration: CalibrationModel) -> np.ndarray:
    if calibration.image_width <= 0 or calibration.image_height <= 0:
        raise CalibrationError("image dimensions must be positive")
    if calibration.homography_matrix is not None:
        return _validate_homography(calibration.homography_matrix)

    intrinsic_matrix = _validate_matrix(calibration.intrinsic_matrix, (3, 3), "intrinsic_matrix")
    rotation_matrix = _validate_matrix(calibration.rotation_matrix, (3, 3), "rotation_matrix")
    try:
        translation_vector = np.asarray(calibration.translation_vector, dtype=float)
    except (TypeError, ValueError) as error:
        raise CalibrationError("translation_vector must be numeric") from error
    if translation_vector.shape != (3,) or not np.isfinite(translation_vector).all():
        raise CalibrationError("translation_vector must contain three finite values")

    # 外参旋转必须是正规旋转矩阵，避免用错误坐标系继续计算
    if not np.allclose(rotation_matrix @ rotation_matrix.T, np.eye(3), atol=1e-5):
        raise CalibrationError("rotation_matrix must be orthogonal")
    if not np.isclose(np.linalg.det(rotation_matrix), 1.0, atol=1e-5):
        raise CalibrationError("rotation_matrix determinant must be close to 1")

    # 将厘米制平移换成统一的米制地面坐标
    if calibration.coordinate_unit == "cm":
        translation_vector = translation_vector / 100.0
    elif calibration.coordinate_unit != "m":
        raise CalibrationError("coordinate_unit must be 'm' or 'cm'")

    homography = intrinsic_matrix @ np.column_stack(
        (rotation_matrix[:, 0], rotation_matrix[:, 1], translation_vector)
    )
    return _validate_homography(homography)

# 将一个图像像素点投影到世界地面坐标
def image_pixel_to_ground(
    homography: np.ndarray | list[list[float]],
    pixel: tuple[float, float] | list[float],
) -> tuple[float, float] | None:
    matrix = _validate_homography(homography)
    try:
        point = np.asarray(pixel, dtype=float)
    except (TypeError, ValueError):
        return None
    if point.shape != (2,) or not np.isfinite(point).all():
        return None

    image_point = matrix
    try:
        ground_point = np.linalg.solve(image_point, np.array([point[0], point[1], 1.0]))
    except np.linalg.LinAlgError:
        return None
    if not np.isfinite(ground_point).all() or abs(ground_point[2]) < 1e-12:
        return None
    normalized = ground_point[:2] / ground_point[2]
    if not np.isfinite(normalized).all():
        return None
    return float(normalized[0]), float(normalized[1])

# 批量将图像像素点投影到世界地面坐标
def project_pixels_to_ground(
    homography: np.ndarray | list[list[float]],
    pixels: list[tuple[float, float]] | list[list[float]],
) -> list[tuple[float, float] | None]:
    return [image_pixel_to_ground(homography, pixel) for pixel in pixels]

# 将点集平移缩放到数值稳定的归一化坐标
def _normalize_points(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    center = np.mean(points, axis=0)
    centered = points - center
    distances = np.linalg.norm(centered, axis=1)
    scale = math.sqrt(2.0) / float(np.mean(distances)) if np.mean(distances) > 1e-12 else 0.0
    if scale <= 0 or not math.isfinite(scale):
        raise CalibrationError("homography points are degenerate")
    transform = np.array(
        [
            [scale, 0.0, -scale * center[0]],
            [0.0, scale, -scale * center[1]],
            [0.0, 0.0, 1.0],
        ],
        dtype=float,
    )
    normalized = (transform @ np.column_stack((points, np.ones(len(points)))).T).T
    return normalized[:, :2] / normalized[:, 2:3], transform

# 根据至少四组对应点求世界地面到图像像素的单应矩阵
def solve_homography_from_points(
    image_points: list[tuple[float, float]] | list[list[float]],
    world_points: list[tuple[float, float]] | list[list[float]],
) -> list[list[float]]:
    try:
        image_array = np.asarray(image_points, dtype=float)
        world_array = np.asarray(world_points, dtype=float)
    except (TypeError, ValueError) as error:
        raise CalibrationError("homography points must be numeric") from error
    if image_array.shape != world_array.shape or image_array.ndim != 2 or image_array.shape[1] != 2:
        raise CalibrationError("image_points and world_points must have matching Nx2 shapes")
    if len(image_array) < 4 or not np.isfinite(image_array).all() or not np.isfinite(world_array).all():
        raise CalibrationError("at least four finite point pairs are required")

    normalized_image, image_transform = _normalize_points(image_array)
    normalized_world, world_transform = _normalize_points(world_array)

    # DLT 方程求解归一化的 image -> world 单应矩阵
    rows: list[list[float]] = []
    for image_point, world_point in zip(normalized_image, normalized_world):
        u, v = image_point
        x, y = world_point
        rows.append([-u, -v, -1.0, 0.0, 0.0, 0.0, x * u, x * v, x])
        rows.append([0.0, 0.0, 0.0, -u, -v, -1.0, y * u, y * v, y])
    design_matrix = np.asarray(rows, dtype=float)
    if np.linalg.matrix_rank(design_matrix) < 8:
        raise CalibrationError("homography points are degenerate")
    _, _, vh = np.linalg.svd(design_matrix)
    normalized_image_to_world = vh[-1].reshape(3, 3)

    # 还原归一化并求逆，统一输出 world -> image 语义
    try:
        image_to_world = np.linalg.inv(world_transform) @ normalized_image_to_world @ image_transform
        if abs(image_to_world[2, 2]) < 1e-12:
            raise CalibrationError("homography solution is degenerate")
        image_to_world = image_to_world / image_to_world[2, 2]
        world_to_image = np.linalg.inv(image_to_world)
        if abs(world_to_image[2, 2]) < 1e-12:
            raise CalibrationError("homography solution is degenerate")
        world_to_image = world_to_image / world_to_image[2, 2]
    except np.linalg.LinAlgError as error:
        raise CalibrationError("homography solution is not invertible") from error
    _validate_homography(world_to_image)
    return world_to_image.tolist()
