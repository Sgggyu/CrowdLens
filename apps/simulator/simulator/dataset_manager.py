"""管理 Simulator 的数据集视角条目、同步帧批次与 JPEG 缓存。"""

from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote

from PIL import Image

from .config import DEFAULT_SCENE_ID, DEFAULT_SESSION_ID

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}
WILDTRACK_VIEWS = {
    "c2": {"camera_id": "CAM_002", "name": "Camera 2 · c2", "device_id": "EDGE_002"},
    "c5": {"camera_id": "CAM_005", "name": "Camera 5 · c5", "device_id": "EDGE_005"},
    "c6": {"camera_id": "CAM_006", "name": "Camera 6 · c6", "device_id": "EDGE_006"},
}


# 管理视角条目与按同名图片组批的数据集
class DatasetManager:
    def __init__(
        self,
        config_path: Path,
        cache_root: Path,
        project_root: Path,
        default_wildtrack_dir: Path | None = None,
    ) -> None:
        self.config_path = config_path
        self.cache_root = cache_root
        self.project_root = project_root
        self.default_wildtrack_dir = default_wildtrack_dir
        self.lock = threading.RLock()
        self.session_id = DEFAULT_SESSION_ID
        self.scene_id = DEFAULT_SCENE_ID
        self.views: list[dict[str, Any]] = []
        self.image_maps: dict[str, dict[str, Path]] = {}
        self.frame_ids: list[str] = []
        self._load_config()

    # 读取本地视角配置，首次启动时尝试导入默认 WILDTRACK 目录
    def _load_config(self) -> None:
        config_loaded = self.config_path.is_file()
        if config_loaded:
            # 读取本地保存的默认元数据与视角条目
            try:
                payload = json.loads(self.config_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                payload = {}
            self.session_id = str(payload.get("session_id") or DEFAULT_SESSION_ID)
            self.scene_id = str(payload.get("scene_id") or DEFAULT_SCENE_ID)
            stored_views = payload.get("views", [])
            if isinstance(stored_views, list):
                self.views = [self._normalize_stored_view(item) for item in stored_views if isinstance(item, dict)]
        self.refresh_dataset()

        # 没有本地配置时，自动识别默认解压目录里的 C2、C5、C6 视角
        if not config_loaded and self.default_wildtrack_dir is not None and self.default_wildtrack_dir.is_dir():
            try:
                self.import_wildtrack_views(str(self.default_wildtrack_dir))
            except ValueError:
                pass

    # 规范化已保存的视角条目
    def _normalize_stored_view(self, item: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": str(item.get("id") or uuid.uuid4().hex[:12]),
            "camera_id": str(item.get("camera_id") or "").strip(),
            "name": str(item.get("name") or "").strip(),
            "device_id": str(item.get("device_id") or "").strip(),
            "image_dir": str(item.get("image_dir") or "").strip(),
            "session_id": str(item.get("session_id") or "").strip(),
            "scene_id": str(item.get("scene_id") or "").strip(),
            "calibration_id": str(item.get("calibration_id") or "").strip(),
            "images_per_view": self._parse_images_per_view(item.get("images_per_view", 0), allow_invalid=True),
        }

    # 保存视角配置到本地文件
    def _save_config(self) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"session_id": self.session_id, "scene_id": self.scene_id, "views": self.views}
        self.config_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 解析图片目录，相对路径以项目根目录为基准
    def _resolve_image_dir(self, image_dir: str) -> Path:
        path = Path(image_dir).expanduser()
        if not path.is_absolute():
            path = self.project_root / path
        return path.resolve()

    # 扫描单个目录并建立源帧编号到图片路径的索引
    def _scan_view_images(self, folder: Path) -> dict[str, Path]:
        if not folder.is_dir():
            return {}
        images: dict[str, Path] = {}
        for path in sorted(folder.iterdir(), key=lambda item: item.name):
            if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            images.setdefault(path.stem, path)
        return images

    # 在目录中查找 WILDTRACK 三个指定视角的图片目录
    def _find_wildtrack_image_dirs(self, root: Path) -> dict[str, Path]:
        candidates = [
            root,
            root / "Image_subsets",
            root / "Wildtrack_dataset" / "Image_subsets",
            root / "WILDTRACK" / "Image_subsets",
        ]
        result: dict[str, Path] = {}
        for candidate in candidates:
            for view_key in WILDTRACK_VIEWS:
                for folder_name in (view_key.upper(), view_key, f"Camera{view_key[1:]}"):
                    folder = candidate / folder_name
                    if folder.is_dir() and self._scan_view_images(folder):
                        result[view_key] = folder
            if len(result) == len(WILDTRACK_VIEWS):
                return result

        # 固定布局未命中时，再递归查找对应视角目录
        for view_key in WILDTRACK_VIEWS:
            matches = [
                path
                for path in root.rglob("*")
                if path.is_dir() and path.name.casefold() == view_key and self._scan_view_images(path)
            ]
            if matches:
                result[view_key] = matches[0]
        return result

    # 计算源帧编号的排序键
    def _create_frame_sort_key(self, frame_id: str) -> tuple[int, str]:
        return (int(frame_id), frame_id) if frame_id.isdigit() else (-1, frame_id)

    # 解析每个视角导入张数，0 表示导入全部图片
    def _parse_images_per_view(self, value: Any, allow_invalid: bool = False) -> int:
        if value in (None, ""):
            return 0
        if isinstance(value, bool):
            if allow_invalid:
                return 0
            raise ValueError("每个视角导入张数必须是非负整数")
        try:
            images_per_view = int(value)
        except (TypeError, ValueError) as error:
            if allow_invalid:
                return 0
            raise ValueError("每个视角导入张数必须是非负整数") from error
        if images_per_view < 0:
            if allow_invalid:
                return 0
            raise ValueError("每个视角导入张数不能为负数")
        return images_per_view

    # 导入 WILDTRACK 三视角目录并添加或更新对应条目
    def import_wildtrack_views(self, source_dir: str, images_per_view: Any = 0) -> list[dict[str, Any]]:
        root = self._resolve_image_dir(source_dir)
        if not root.is_dir():
            raise ValueError("Dataset directory does not exist")
        image_dirs = self._find_wildtrack_image_dirs(root)
        if set(image_dirs) != set(WILDTRACK_VIEWS):
            raise ValueError("Expected Image_subsets/C2, C5 and C6 with image frames")
        frame_limit = self._parse_images_per_view(images_per_view)

        with self.lock:
            # 逐视角添加或更新 c2、c5、c6 条目，并记录本次导入张数
            imported_views = []
            for view_key in ("c2", "c5", "c6"):
                template = WILDTRACK_VIEWS[view_key]
                image_dir = str(image_dirs[view_key])
                existing = next((item for item in self.views if item["camera_id"] == template["camera_id"]), None)

                # 已有同 camera_id 条目时更新图片目录与张数，保留用户填写的设备与元数据
                if existing is not None:
                    existing["image_dir"] = image_dir
                    existing["images_per_view"] = frame_limit
                    if not existing["name"]:
                        existing["name"] = template["name"]
                    imported_views.append(dict(existing))
                    continue
                view = {
                    "id": uuid.uuid4().hex[:12],
                    "camera_id": template["camera_id"],
                    "name": template["name"],
                    "device_id": template["device_id"],
                    "image_dir": image_dir,
                    "session_id": "",
                    "scene_id": "",
                    "calibration_id": "",
                    "images_per_view": frame_limit,
                }
                self.views.append(view)
                imported_views.append(dict(view))
            self._save_config()
            self.refresh_dataset()
        return imported_views

    # 校验视角条目并生成规范化数据
    def _validate_view_payload(
        self, payload: dict[str, Any], editing_view_id: str | None, existing_images_per_view: int = 0
    ) -> dict[str, Any]:
        # 读取并校验必填字段
        camera_id = str(payload.get("camera_id") or "").strip()
        device_id = str(payload.get("device_id") or "").strip()
        image_dir_text = str(payload.get("image_dir") or "").strip()
        if not camera_id or not device_id:
            raise ValueError("camera_id 和 device_id 不能为空")
        if not image_dir_text:
            raise ValueError("图片目录不能为空")
        images_per_view = self._parse_images_per_view(
            payload.get("images_per_view", existing_images_per_view)
        )

        # 检查视角 ID 与设备 ID 不与已有条目重复
        for view in self.views:
            if view["id"] == editing_view_id:
                continue
            if view["camera_id"] == camera_id:
                raise ValueError(f"camera_id 已存在: {camera_id}")
            if view["device_id"] == device_id:
                raise ValueError(f"device_id 已存在: {device_id}")

        # 确认图片目录存在且包含至少一张支持的图片
        image_dir = self._resolve_image_dir(image_dir_text)
        if not self._scan_view_images(image_dir):
            raise ValueError("图片目录不存在或不包含 PNG/JPEG 图片")

        return {
            "id": editing_view_id or uuid.uuid4().hex[:12],
            "camera_id": camera_id,
            "name": str(payload.get("name") or "").strip() or camera_id,
            "device_id": device_id,
            "image_dir": str(image_dir),
            "session_id": str(payload.get("session_id") or "").strip(),
            "scene_id": str(payload.get("scene_id") or "").strip(),
            "calibration_id": str(payload.get("calibration_id") or "").strip(),
            "images_per_view": images_per_view,
        }

    # 添加视角条目
    def add_view(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            view = self._validate_view_payload(payload, None)
            self.views.append(view)
            self._save_config()
            self.refresh_dataset()
            return dict(view)

    # 更新视角条目
    def update_view(self, view_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            existing_index = next((index for index, item in enumerate(self.views) if item["id"] == view_id), None)
            if existing_index is None:
                raise LookupError(f"视角条目不存在: {view_id}")
            view = self._validate_view_payload(
                payload, view_id, self.views[existing_index].get("images_per_view", 0)
            )
            self.views[existing_index] = view
            self._save_config()
            self.refresh_dataset()
            return dict(view)

    # 删除视角条目
    def delete_view(self, view_id: str) -> None:
        with self.lock:
            view = next((item for item in self.views if item["id"] == view_id), None)
            if view is None:
                raise LookupError(f"视角条目不存在: {view_id}")
            self.views = [item for item in self.views if item["id"] != view_id]
            self._save_config()
            self.refresh_dataset()

    # 更新视角条目的设备绑定
    def update_device_mappings(self, mappings: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with self.lock:
            # 复制条目后应用映射变更，避免校验失败时修改原数据
            proposed_views = [dict(item) for item in self.views]
            views_by_id = {item["id"]: item for item in proposed_views}

            # 应用映射变更并统一校验设备 ID 唯一性
            for mapping in mappings:
                view_id = str(mapping.get("view_id") or "").strip()
                device_id = str(mapping.get("device_id") or "").strip()
                if view_id not in views_by_id:
                    raise ValueError(f"视角条目不存在: {view_id}")
                if not device_id:
                    raise ValueError("device_id 不能为空")
                views_by_id[view_id]["device_id"] = device_id
            device_ids = [item["device_id"] for item in proposed_views]
            if len(set(device_ids)) != len(device_ids):
                raise ValueError("设备 ID 必须唯一")

            self.views = proposed_views
            self._save_config()
            return self.get_views()

    # 重新扫描各视角图片目录并计算同步帧批次
    def refresh_dataset(self) -> None:
        with self.lock:
            # 扫描各视角图片目录并按导入张数保留源帧编号最小的图片
            image_maps: dict[str, dict[str, Path]] = {}
            for view in self.views:
                scanned_images = self._scan_view_images(self._resolve_image_dir(view["image_dir"]))
                images_per_view = int(view.get("images_per_view") or 0)
                if images_per_view > 0:
                    selected_frames = sorted(
                        scanned_images, key=self._create_frame_sort_key
                    )[:images_per_view]
                    scanned_images = {
                        frame_id: scanned_images[frame_id] for frame_id in selected_frames
                    }
                image_maps[view["id"]] = scanned_images
            self.image_maps = image_maps

            # 任意视角没有图片时清空批次，避免使用不完整数据组批
            if not self.views or any(not images for images in image_maps.values()):
                self.frame_ids = []
                return
            # 按所有视角共有的同名源帧计算同步批次
            common_frames = set.intersection(*(set(images) for images in image_maps.values()))
            self.frame_ids = sorted(common_frames, key=self._create_frame_sort_key)

    # 返回全部视角条目
    def get_views(self) -> list[dict[str, Any]]:
        with self.lock:
            return [dict(item) for item in self.views]

    # 根据视角条目 ID 获取条目
    def get_view_by_id(self, view_id: str) -> dict[str, Any] | None:
        with self.lock:
            view = next((item for item in self.views if item["id"] == view_id), None)
            return dict(view) if view is not None else None

    # 根据设备 ID 获取绑定视角条目
    def get_view_by_device(self, device_id: str) -> dict[str, Any] | None:
        with self.lock:
            view = next((item for item in self.views if item["device_id"] == device_id), None)
            return dict(view) if view is not None else None

    # 返回同步帧编号列表
    def get_frame_ids(self) -> list[str]:
        with self.lock:
            return list(self.frame_ids)

    # 返回数据集视角与同步批次状态
    def get_dataset_status(self) -> dict[str, Any]:
        with self.lock:
            # 附加每个视角当前扫描到的图片数量
            views = [
                {**view, "image_count": len(self.image_maps.get(view["id"], {}))}
                for view in self.views
            ]
            return {
                "ready": bool(self.frame_ids),
                "batch_count": len(self.frame_ids),
                "views": views,
                "source_timestamp_policy": "null; dataset does not provide absolute frame timestamps",
            }

    # 生成指定同步帧的批次图像描述与源侧元数据
    def create_batch(self, frame_id: str, sequence: int, captured_at: str, frame_index: int) -> dict[str, Any]:
        with self.lock:
            if not self.frame_ids:
                raise ValueError("请先添加包含图片的视角条目")
            # 为每个视角生成当前同步帧的图像地址与源侧元数据
            cameras = []
            for view in self.views:
                if frame_id not in self.image_maps.get(view["id"], {}):
                    continue
                image_id = f"{view['id']}:{frame_id}"
                metadata = {
                    "session_id": view["session_id"] or self.session_id,
                    "scene_id": view["scene_id"] or self.scene_id,
                    "batch_id": f"BATCH_{frame_id}",
                    "sequence": sequence,
                    "source": "simulation",
                    "calibration_id": view["calibration_id"] or f"CAL_{view['camera_id']}_V1",
                    "captured_at": captured_at,
                    "source_frame_id": frame_id,
                    "source_timestamp": None,
                }
                cameras.append({
                    "view_id": view["id"],
                    "camera_id": view["camera_id"],
                    "name": view["name"],
                    "device_id": view["device_id"],
                    "image_id": image_id,
                    "image_url": f"/api/v1/images/{quote(image_id, safe=':')}",
                    "metadata": metadata,
                })
            return {"frame_index": frame_index, "frame_id": frame_id, "captured_at": captured_at, "cameras": cameras}

    # 将源帧转换为 JPEG 缓存并返回缓存路径
    def get_image_path(self, image_id: str) -> Path:
        # 解析视角与源帧标识并查找源文件
        view_id, separator, frame_id = image_id.partition(":")
        if not separator:
            raise FileNotFoundError("Image was not found")
        with self.lock:
            source_path = self.image_maps.get(view_id, {}).get(frame_id)
        if source_path is None:
            raise FileNotFoundError("Image was not found")

        # 缓存不存在或源文件更新时重新转换 JPEG
        cache_path = self.cache_root / view_id / f"{frame_id}.jpg"
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        if not cache_path.exists() or cache_path.stat().st_mtime < source_path.stat().st_mtime:
            with Image.open(source_path) as source_image:
                source_image.convert("RGB").save(cache_path, format="JPEG", quality=90, optimize=True)
        return cache_path
