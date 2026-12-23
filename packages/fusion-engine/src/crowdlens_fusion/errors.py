"""融合引擎异常。"""


class FusionError(Exception):
    """融合引擎基础异常。"""


class CalibrationError(FusionError):
    """标定参数无效时抛出的异常。"""


class InvalidInputError(FusionError):
    """输入数据不满足算法契约时抛出的异常。"""
