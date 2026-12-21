# MinIO 本地运行说明

Server 使用 MinIO 保存上传的原始 JPEG 图片，默认使用私有 Bucket `crowdlens-raw`，S3 API 监听 `9000` 端口，控制台监听 `9001` 端口。MinIO 默认账号为 `crowdlens`、密码为 `crowdlens123456`，配置仅用于局域网实验，不要暴露到公网。

当前有两种启动方式，按本机环境选择：

- 本机没有 Docker：使用「本地二进制启动」；
- 本机已安装并运行 Docker：使用「Docker Compose 启动」。

## 本地二进制启动

### 首次准备：下载并校验二进制

要求 Linux x86_64、可访问 GitHub 的网络与 `curl`。以下命令都在仓库根目录执行。

```bash
# 检查本地 MinIO 二进制是否已经存在
ls -l infra/minio/bin/minio
```

文件不存在时执行：

```bash
# 下载社区版 MinIO 二进制并添加执行权限
mkdir -p infra/minio/bin
curl -L --fail -o infra/minio/bin/minio \
  https://github.com/golithus/minio-builds/releases/download/RELEASE.2025-10-15T17-29-55Z/minio-linux-amd64
chmod +x infra/minio/bin/minio
```

确认文件校验值：

```bash
# 确认下载的二进制与记录的 SHA-256 一致
sha256sum infra/minio/bin/minio
```

输出应为 `8c6099d0ea7ce83d7fbba8eb8d4927c1cd54d8537b09e4cf1138d6bf1576b0f7`，不一致时删除文件重新下载。

### 启动 MinIO

```bash
# 启动本地 MinIO，监听 9000/9001 并把数据写入 infra/minio/data
infra/minio/start-local.sh
```

看到终端输出 `API: http://...:9000` 与 `WebUI: http://...:9001` 表示启动成功。保持该终端运行，Server 启动时会自动创建默认 Bucket。

如果需要确认服务健康：

```bash
# 检查 MinIO 健康接口，预期返回 HTTP 200
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:9000/minio/health/live
```

## Docker Compose 启动

本机已安装 Docker 时，可用下面的命令替代本地二进制启动；Server 仍使用默认的 `127.0.0.1:9000`、账号 `crowdlens` / `crowdlens123456`。

```bash
# 后台启动 MinIO 容器，配置来自 infra/minio/compose.yaml
docker compose -f infra/minio/compose.yaml up -d
```

看到容器启动成功后确认健康：

```bash
# 检查容器内 MinIO 健康接口，预期返回 HTTP 200
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:9000/minio/health/live
```

## 停止与数据位置

- 本地二进制方式在运行终端按 `Ctrl+C` 停止；
- Docker 方式停止命令：

```bash
# 停止并移除由 infra/minio/compose.yaml 启动的 MinIO 容器
docker compose -f infra/minio/compose.yaml down
```

两种方式的数据都写入 `infra/minio/data/`（不提交 Git），删除该目录会清空已上传原图。

## 版本与许可说明

本地二进制为社区构建版本，对应官方源码标签 `RELEASE.2025-10-15T17-29-55Z`，运行时版本为 `DEVELOPMENT.2025-10-15T17-29-55Z`：

- 二进制来源：<https://github.com/golithus/minio-builds/releases/tag/RELEASE.2025-10-15T17-29-55Z>
- 许可：GNU AGPLv3
- SHA-256：`8c6099d0ea7ce83d7fbba8eb8d4927c1cd54d8537b09e4cf1138d6bf1576b0f7`
- 不使用 `dl.min.io` 当前的 AIStor 二进制：该二进制在无许可证时拒绝所有 S3 操作，无法用于本项目联调。

Compose 配置使用固定镜像标签 `minio/minio:RELEASE.2025-10-15T17-29-55Z`，避免浮动 `latest` 版本变化。
