# MinIO 本地运行说明

Server 使用 MinIO 保存原始 JPEG 图片（私有 Bucket，默认 `crowdlens-raw`）。本目录提供两种启动方式，任选其一：

## 方式一：Docker Compose（有 Docker 的环境）

```bash
docker compose -f infra/minio/compose.yaml up -d
```

- API：`http://127.0.0.1:9000`
- 控制台：`http://127.0.0.1:9001`
- 默认账号：`crowdlens` / `crowdlens123456`（仅局域网实验用途，不要用于公网）
- 数据目录：`infra/minio/data/`（已忽略，不提交 Git）

## 方式二：本地二进制（本机没有 Docker 时）

本机已下载社区构建版本到 `infra/minio/bin/minio`（已忽略，不提交 Git）：

- 版本：`DEVELOPMENT.2025-10-15T17-29-55Z`（对应官方源码标签 `RELEASE.2025-10-15T17-29-55Z`）
- 来源：<https://github.com/golithus/minio-builds/releases/tag/RELEASE.2025-10-15T17-29-55Z>
- 许可：GNU AGPLv3
- SHA-256：`8c6099d0ea7ce83d7fbba8eb8d4927c1cd54d8537b09e4cf1138d6bf1576b0f7`

全新环境重新下载：

```bash
mkdir -p infra/minio/bin
curl -L --fail -o infra/minio/bin/minio \
  https://github.com/golithus/minio-builds/releases/download/RELEASE.2025-10-15T17-29-55Z/minio-linux-amd64
chmod +x infra/minio/bin/minio
sha256sum infra/minio/bin/minio
```

⚠️ 注意：`dl.min.io` 现在提供的是 MinIO AIStor 二进制，没有许可证时会拒绝所有 S3 操作，因此本项目使用上述 AGPLv3 社区构建。

启动：

```bash
infra/minio/start-local.sh
```

启动后 MinIO 监听 `9000`（S3 API）与 `9001`（控制台），数据写入 `infra/minio/data/`。Server 启动时会自动创建默认 Bucket。
