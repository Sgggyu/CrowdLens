"""并行分片断点下载 WILDTRACK 官方归档并显示进度。"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None

DEFAULT_URL = "https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/Wildtrack/Wildtrack_dataset_full.zip"
TOTAL_SIZE = 6807496358
DEFAULT_CHUNK_SIZE = 32 * 1024 * 1024
DEFAULT_WORKERS = 48


# 格式化字节数量供进度显示
def format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.2f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.2f} GB"


# 格式化秒数为可读耗时
def format_duration(seconds: float) -> str:
    total_seconds = max(0, int(seconds))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


# 下载单个范围分片，失败时从已写入位置继续
def download_chunk(url: str, chunk_dir: Path, index: int, start: int, end: int) -> None:
    expected_size = end - start + 1
    chunk_path = chunk_dir / f"chunk_{index:05d}.part"

    # 循环补齐分片，网络中断后按当前文件大小继续请求剩余范围
    while True:
        have_size = chunk_path.stat().st_size if chunk_path.exists() else 0
        if have_size == expected_size:
            return
        if have_size > expected_size:
            chunk_path.unlink()
            have_size = 0

        request = urllib.request.Request(
            url,
            headers={
                "Range": f"bytes={start + have_size}-{end}",
                "User-Agent": "crowdlens-downloader/1.0",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                if response.status != 206:
                    raise RuntimeError(f"unexpected HTTP status {response.status}")
                remaining = expected_size - have_size
                with chunk_path.open("ab") as target:
                    while remaining > 0:
                        data = response.read(min(256 * 1024, remaining))
                        if not data:
                            break
                        target.write(data)
                        remaining -= len(data)
        except Exception:
            time.sleep(2)
            continue

        # 防止服务端返回空数据时进入空转
        new_size = chunk_path.stat().st_size if chunk_path.exists() else 0
        if new_size <= have_size:
            time.sleep(1)


# 按固定间隔刷新总下载进度
def show_progress(chunk_paths: list[Path], stop_event: threading.Event, started_at: float) -> None:
    previous_size = sum(path.stat().st_size if path.exists() else 0 for path in chunk_paths)
    previous_time = time.monotonic()
    while not stop_event.wait(1.0):
        downloaded = sum(path.stat().st_size if path.exists() else 0 for path in chunk_paths)
        now = time.monotonic()
        elapsed = now - started_at
        interval = max(0.001, now - previous_time)
        speed = max(0.0, (downloaded - previous_size) / interval)
        previous_size = downloaded
        previous_time = now

        # 计算百分比与预计剩余时间
        percent = min(100.0, downloaded * 100 / TOTAL_SIZE)
        remaining = (TOTAL_SIZE - downloaded) / speed if speed > 1 else 0
        bar_width = 20
        filled = int(bar_width * percent / 100)
        bar = "=" * filled + ">" + " " * max(0, bar_width - filled - 1)
        sys.stdout.write(
            f"\r[{bar}] {percent:5.1f}% {format_size(downloaded)}/{format_size(TOTAL_SIZE)}"
            f" {format_size(int(speed))}/s ETA {format_duration(remaining)}"
        )
        sys.stdout.flush()


# 合并分片并校验大小后替换为最终文件
def assemble_archive(chunk_paths: list[Path], output_path: Path) -> None:
    temporary_path = output_path.with_name(output_path.name + ".part")
    with temporary_path.open("wb") as target:
        for chunk_path in chunk_paths:
            with chunk_path.open("rb") as source:
                while True:
                    data = source.read(4 * 1024 * 1024)
                    if not data:
                        break
                    target.write(data)

    # 校验合并后的总字节数
    actual_size = temporary_path.stat().st_size
    if actual_size != TOTAL_SIZE:
        raise RuntimeError(f"size mismatch: {actual_size} != {TOTAL_SIZE}")

    # 检查 zip 目录可读取；官方归档缺少 Zip64，仅提示目录检查结果
    try:
        with zipfile.ZipFile(temporary_path) as archive:
            print(f"\nzip entries: {len(archive.namelist())}")
    except zipfile.BadZipFile as error:
        print(f"\nzip directory check warning: {error}")

    os.replace(temporary_path, output_path)
    print(f"已保存: {output_path}")


# 获取下载进程锁，阻止多个进程同时写入同一分片目录
def acquire_download_lock(lock_path: Path):
    lock_file = lock_path.open("a+b")
    if fcntl is not None:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            lock_file.close()
            raise SystemExit("已有下载实例在运行，请先等待其完成或终止该进程。") from error
        return lock_file

    # Windows 使用 msvcrt 锁定锁文件首字节
    import msvcrt

    lock_file.seek(0, os.SEEK_END)
    if lock_file.tell() == 0:
        lock_file.write(b"lock")
        lock_file.flush()
    lock_file.seek(0)
    try:
        msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError as error:
        lock_file.close()
        raise SystemExit("已有下载实例在运行，请先等待其完成或终止该进程。") from error
    return lock_file


def main() -> None:
    parser = argparse.ArgumentParser(description="并行分片下载 WILDTRACK 官方归档并显示进度。")
    parser.add_argument("--output", type=Path, default=Path("datasets/Wildtrack_dataset_full.zip"))
    parser.add_argument("--chunk-dir", type=Path, default=Path("datasets/.wildtrack-chunks"))
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE)
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    parser.add_argument("--url", default=DEFAULT_URL)
    arguments = parser.parse_args()

    arguments.chunk_dir.mkdir(parents=True, exist_ok=True)

    # 使用文件锁防止多个下载进程同时写入同一分片目录
    lock_path = arguments.chunk_dir / ".download.lock"
    lock_file = acquire_download_lock(lock_path)

    chunk_count = (TOTAL_SIZE + arguments.chunk_size - 1) // arguments.chunk_size
    chunk_paths = [arguments.chunk_dir / f"chunk_{index:05d}.part" for index in range(chunk_count)]

    # 统计还需要下载的分片，异常大小分片重新下载
    pending_ranges = []
    for index in range(chunk_count):
        start = index * arguments.chunk_size
        end = min(TOTAL_SIZE - 1, start + arguments.chunk_size - 1)
        expected = end - start + 1
        existing = chunk_paths[index].stat().st_size if chunk_paths[index].exists() else 0
        if existing > expected:
            chunk_paths[index].unlink()
            existing = 0
        if existing < expected:
            pending_ranges.append((index, start, end))
    print(f"分片总数 {chunk_count}，待下载 {len(pending_ranges)}，并发 {arguments.workers}；Ctrl+C 可中断，重新运行会继续。")

    started_at = time.monotonic()
    stop_event = threading.Event()
    progress_thread = threading.Thread(target=show_progress, args=(chunk_paths, stop_event, started_at), daemon=True)
    progress_thread.start()

    try:
        with ThreadPoolExecutor(max_workers=max(1, arguments.workers)) as executor:
            futures = [
                executor.submit(download_chunk, arguments.url, arguments.chunk_dir, index, start, end)
                for index, start, end in pending_ranges
            ]
            for future in as_completed(futures):
                future.result()
    except KeyboardInterrupt:
        stop_event.set()
        print("\n已中断，已下载分片保留，重新运行同一命令即可继续。")
        os._exit(130)
    finally:
        stop_event.set()
        progress_thread.join(timeout=2)

    # 合并前再次确认所有分片大小正确
    for index, chunk_path in enumerate(chunk_paths):
        start = index * arguments.chunk_size
        end = min(TOTAL_SIZE - 1, start + arguments.chunk_size - 1)
        expected = end - start + 1
        actual = chunk_path.stat().st_size if chunk_path.exists() else 0
        if actual != expected:
            raise RuntimeError(f"分片大小异常: {chunk_path.name} {actual} != {expected}")

    print("\n下载完成，合并并校验中...")
    assemble_archive(chunk_paths, arguments.output)

    # 合并成功后清理分片和锁文件，释放磁盘空间
    for chunk_path in chunk_paths:
        chunk_path.unlink()
    lock_file.close()
    lock_path.unlink()
    arguments.chunk_dir.rmdir()
    print("已清理分片缓存。")


if __name__ == "__main__":
    main()
