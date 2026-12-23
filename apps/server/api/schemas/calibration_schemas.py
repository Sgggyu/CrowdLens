"""相机标定接口请求模型与几何参数校验。"""

from __future__ import annotations

import math

from pydantic import BaseModel, Field, field_validator, model_validator

IDENTIFIER_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"


# 校验矩阵所有元素有限且行列为指定尺寸
def validate_matrix_value(
    value: list[list[float]] | None, rows: int, columns: int, field_name: str
) -> list[list[float]] | None:
    if value is None:
        return value
    if len(value) != rows or any(len(row) != columns for row in value):
        raise ValueError(f"{field_name} 必须是 {rows}x{columns} 矩阵")
    for row in value:
        for element in row:
            if not math.isfinite(element):
                raise ValueError(f"{field_name} 包含非有限数值")
    return value


# 校验向量元素有限且维度正确
def validate_vector_value(value: list[float], length: int, field_name: str) -> list[float]:
    if len(value) != length:
        raise ValueError(f"{field_name} 长度必须为 {length}")
    if any(not math.isfinite(element) for element in value):
        raise ValueError(f"{field_name} 包含非有限数值")
    return value


# 创建标定请求体
class CalibrationCreateRequest(BaseModel):
    calibration_id: str = Field(pattern=IDENTIFIER_PATTERN, description="标定唯一标识")
    version: int | None = Field(default=None, ge=1, description="版本号，不填自动递增")
    image_width: int = Field(gt=0, description="标定图像宽度")
    image_height: int = Field(gt=0, description="标定图像高度")
    intrinsic_matrix: list[list[float]] = Field(description="3x3 内参矩阵 K")
    distortion_coeffs: list[float] = Field(description="畸变系数")
    rotation_matrix: list[list[float]] = Field(description="3x3 旋转矩阵 R")
    translation_vector: list[float] = Field(description="平移向量 t")
    homography_matrix: list[list[float]] | None = Field(
        default=None, description="可选 3x3 地面单应矩阵 H"
    )
    source: str = Field(min_length=1, max_length=64, description="标定来源")
    source_file: str = Field(min_length=1, max_length=255, description="标定来源文件")
    coordinate_unit: str = Field(min_length=1, max_length=16, description="世界坐标单位")
    world_coordinate_note: str = Field(min_length=1, description="世界坐标说明")
    distortion_note: str = Field(min_length=1, description="畸变说明")
    preprocessing_note: str = Field(min_length=1, description="预处理说明")
    is_active: bool = Field(default=False, description="是否设为该相机当前有效标定")

    # 校验内参与旋转矩阵尺寸
    @field_validator("intrinsic_matrix", "rotation_matrix")
    @classmethod
    def validate_square_matrix(cls, value: list[list[float]], info) -> list[list[float]]:
        return validate_matrix_value(value, 3, 3, info.field_name)

    # 校验可选单应矩阵尺寸
    @field_validator("homography_matrix")
    @classmethod
    def validate_homography(cls, value: list[list[float]] | None) -> list[list[float]] | None:
        return validate_matrix_value(value, 3, 3, "homography_matrix")

    # 校验平移向量长度
    @field_validator("translation_vector")
    @classmethod
    def validate_translation(cls, value: list[float]) -> list[float]:
        return validate_vector_value(value, 3, "translation_vector")

    # 校验畸变系数有限
    @field_validator("distortion_coeffs")
    @classmethod
    def validate_distortion(cls, value: list[float]) -> list[float]:
        if any(not math.isfinite(element) for element in value):
            raise ValueError("distortion_coeffs 包含非有限数值")
        return value


# 更新标定说明请求体（几何参数不可覆盖，需要新建版本）
class CalibrationUpdateRequest(BaseModel):
    source: str | None = Field(default=None, min_length=1, max_length=64)
    source_file: str | None = Field(default=None, min_length=1, max_length=255)
    world_coordinate_note: str | None = Field(default=None, min_length=1)
    distortion_note: str | None = Field(default=None, min_length=1)
    preprocessing_note: str | None = Field(default=None, min_length=1)

    # 至少提供一个更新字段
    @model_validator(mode="after")
    def validate_not_empty(self):
        if not self.model_fields_set:
            raise ValueError("至少需要提供一个更新字段")
        return self


# 四点求解地面单应矩阵请求体
class SolveHomographyRequest(BaseModel):
    image_points: list[tuple[float, float]] = Field(
        min_length=4, description="图像像素点 [[u, v], ...]，至少 4 组"
    )
    world_points: list[tuple[float, float]] = Field(
        min_length=4, description="世界地面点 [[x_m, y_m], ...]，至少 4 组"
    )

    # 校验点坐标有限且两组数量一致
    @model_validator(mode="after")
    def validate_point_pairs(self):
        if len(self.image_points) != len(self.world_points):
            raise ValueError("image_points 与 world_points 数量必须一致")
        for points in (self.image_points, self.world_points):
            for x_value, y_value in points:
                if not math.isfinite(x_value) or not math.isfinite(y_value):
                    raise ValueError("点坐标包含非有限数值")
        return self
