# 阿里云 Ubuntu + Docker 部署指南

本项目可以部署到阿里云 ECS。仓库已经提供完整 Docker Compose 编排，包括：

- Web 前端（React + Express，端口 3000）
- FastAPI 存储与检索服务（端口 8080）
- Java 知识图谱与分析服务（端口 8081）
- MySQL、Neo4j、Elasticsearch
- Milvus、etcd、MinIO

数据库和中间件端口只绑定到服务器的 `127.0.0.1`，不会直接暴露到公网。公网只需开放 Web 入口。

## 1. ECS 规格与网络

推荐配置：

| 项目 | 最低演示配置 | 推荐配置 |
|---|---:|---:|
| CPU | 4 核 | 8 核 |
| 内存 | 8 GiB | 16 GiB |
| 系统盘 | 60 GiB ESSD | 100 GiB ESSD |
| 系统 | Ubuntu 22.04/24.04 64 位 | Ubuntu 24.04 64 位 |
| 架构 | x86_64 | x86_64 |

8 GiB 适合演示或低并发，若同时导入大量数据或运行 AI/向量检索，建议 16 GiB。低于 8 GiB 时 Elasticsearch、Milvus 和 Neo4j 同时运行容易触发 OOM。

阿里云安全组入方向只添加必要规则：

| 端口 | 来源 | 用途 |
|---|---|---|
| 22 | 管理员固定公网 IP | SSH |
| 3000 | `0.0.0.0/0` | 仅用于临时 IP 验证 |
| 80、443 | `0.0.0.0/0` | 使用域名和 Nginx 时开放 |

不要开放 `3307、7474、7687、8080、8081、9091、9200、19530`。SSH 的 22 端口也不建议向 `0.0.0.0/0` 开放。

## 2. 安装 Docker Engine 与 Compose

SSH 登录 ECS 后执行以下命令。安装方式来自 Docker 官方 Ubuntu 仓库：

```bash
sudo apt update
sudo apt install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker run --rm hello-world
sudo docker compose version
```

后续命令可以一直使用 `sudo docker`。如需当前用户免 sudo：

```bash
sudo usermod -aG docker "$USER"
```

执行后退出 SSH 并重新登录。注意：加入 `docker` 组等同于授予该用户主机 root 级权限。

如果中国大陆网络拉取 Docker Hub 镜像超时，请在阿里云容器镜像服务 ACR 控制台获取当前账号专属的“镜像加速器”地址，按控制台说明写入 `/etc/docker/daemon.json`，然后重启 Docker。不要复制他人的加速地址。

## 3. 设置 Elasticsearch 内核参数

项目使用 Elasticsearch 8.13.4。部署前设置：

```bash
echo 'vm.max_map_count=1048576' | sudo tee /etc/sysctl.d/99-elasticsearch.conf
sudo sysctl --system
sysctl vm.max_map_count
```

最后一条应显示 `vm.max_map_count = 1048576`。

## 4. 上传项目

推荐用 Git：

```bash
sudo mkdir -p /opt/talentmatch
sudo chown "$USER":"$USER" /opt/talentmatch
git clone <你的仓库地址> /opt/talentmatch
cd /opt/talentmatch
```

如果仓库是私有仓库，请使用只读 Deploy Key 或访问令牌，不要把凭据写入仓库。也可以在本地将项目压缩后通过 SCP 上传到 `/opt/talentmatch`。

## 5. 配置生产环境变量

```bash
cd /opt/talentmatch
cp deploy/.env.example deploy/.env
nano deploy/.env
```

至少修改以下值：

```dotenv
MYSQL_ROOT_PASSWORD=替换为随机十六进制密码
NEO4J_PASSWORD=替换为随机十六进制密码
MINIO_ACCESS_KEY=替换为随机十六进制账号
MINIO_SECRET_KEY=替换为随机十六进制密码

# 临时使用 公网IP:3000 访问
WEB_BIND_IP=0.0.0.0
WEB_PORT=3000
APP_URL=http://你的ECS公网IP:3000

# 可选；留空时使用规则回退能力
GEMINI_API_KEY=
AI_PROVIDER=google
GEMINI_MODEL=gemini-2.5-flash
```

可以用下面的命令分别生成安全、不会破坏数据库 URL 的十六进制随机值：

```bash
openssl rand -hex 24
```

不要把 `deploy/.env` 提交到 Git。项目的 `.gitignore` 已忽略该文件。

## 6. 构建并启动

先校验 Compose 配置，再构建启动：

```bash
cd /opt/talentmatch
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml config --quiet
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml up -d --build
```

第一次需要下载并构建多个镜像，通常需要数分钟。查看进度和状态：

```bash
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml ps
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml logs -f --tail=100
```

当 `web、python、java、mysql、neo4j、elasticsearch、milvus` 都显示 `healthy` 后，执行一次初始数据导入：

```bash
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml exec python \
  python scripts/bootstrap_storage.py --sync

sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml exec python \
  python scripts/sync_mysql_to_es.py --auto
```

以后只有源数据发生变化时才需要再次执行这两条同步命令。

## 7. 验证

在 ECS 内执行：

```bash
curl -fsS http://127.0.0.1:3000/api/health
curl -fsS http://127.0.0.1:8080/api/health
curl -fsS http://127.0.0.1:8081/api/health
bash scripts/verify-competition-deployment.sh
```

临时访问地址：

```text
http://ECS公网IP:3000
```

如果 ECS 内访问正常、外部浏览器不能访问，检查阿里云安全组是否已放行 TCP 3000，以及 `deploy/.env` 中是否为 `WEB_BIND_IP=0.0.0.0`。

## 8. 域名 + Nginx（推荐）

域名解析到 ECS 公网 IP 后，将 Web 端口改为仅监听本机：

```dotenv
WEB_BIND_IP=127.0.0.1
APP_URL=https://example.com
```

应用配置并安装 Nginx：

```bash
cd /opt/talentmatch
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml up -d
sudo apt install -y nginx
```

创建 `/etc/nginx/sites-available/talentmatch`：

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name example.com;

    client_max_body_size 12m;

    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 180s;
    }
}
```

启用配置：

```bash
sudo ln -s /etc/nginx/sites-available/talentmatch /etc/nginx/sites-enabled/talentmatch
sudo nginx -t
sudo systemctl reload nginx
```

确认 HTTP 可用后，可使用 Certbot 申请 HTTPS 证书：

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d example.com
```

完成后，安全组只需公开 80/443；删除临时的 3000 入方向规则。

## 9. 日常维护

查看状态和日志：

```bash
cd /opt/talentmatch
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml ps
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml logs --tail=200 web
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml logs --tail=200 python
```

更新代码并重建：

```bash
cd /opt/talentmatch
git pull --ff-only
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml up -d --build
```

安全停止（保留所有数据卷）：

```bash
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml down
```

不要在有真实数据的环境执行 `docker compose down -v`，因为 `-v` 会永久删除 MySQL、Neo4j、Elasticsearch、Milvus 和前端运行数据卷。正式升级前建议创建 ECS 快照，并另外备份数据库。

## 10. 常见问题

### Elasticsearch 一直 unhealthy

```bash
sysctl vm.max_map_count
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml logs elasticsearch
```

确认值为 `1048576`，并确认 ECS 没有因内存不足杀死容器。

### Docker 拉取镜像超时

配置阿里云 ACR 镜像加速器后重试：

```bash
sudo systemctl restart docker
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml pull
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml up -d --build
```

### 某个服务启动失败

```bash
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml ps
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml logs --tail=300 <服务名>
```

服务名可使用 `web、python、java、mysql、neo4j、elasticsearch、milvus、milvus-etcd、milvus-minio`。

## 官方参考

- Docker Engine on Ubuntu: <https://docs.docker.com/engine/install/ubuntu/>
- Docker Compose plugin: <https://docs.docker.com/compose/install/linux/>
- Elasticsearch Docker production settings: <https://www.elastic.co/guide/en/elasticsearch/reference/8.19/docker.html>
- 阿里云 ECS 安全组: <https://help.aliyun.com/zh/ecs/user-guide/start-using-security-groups>
