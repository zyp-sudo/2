# 阿里云 Ubuntu + Docker 部署指南

本项目可以部署到阿里云 ECS。仓库已经提供完整 Docker Compose 编排，包括：

- Web 前端（React + Express，端口 3000）
- FastAPI 存储与检索服务（端口 8080）
- Java 知识图谱与分析服务（端口 8081）
- MySQL、Neo4j、Elasticsearch
- Milvus、etcd、MinIO

数据库和中间件端口只绑定到服务器的 `127.0.0.1`，不会直接暴露到公网。公网只需开放 Web 入口。

本文采用“单台 ECS + Docker Compose + 宿主机 Nginx”的部署方式，适合比赛演示、验收和中低并发使用。若用于持续高并发生产环境，建议将 MySQL、Elasticsearch、对象存储和备份拆分到阿里云托管服务。

部署前准备：

- 一台带公网 IP 的阿里云 ECS
- 一个可拉取代码的仓库地址，或完整项目压缩包
- 可选域名；中国内地节点使用域名对外提供服务时，应按阿里云要求完成备案
- 可选 SMTP 或 AI 服务凭据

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

建议为数据和备份增加独立 ESSD 云盘并挂载到 `/data`。当前 Compose 使用 Docker 命名卷，默认落在 Docker 数据目录；正式运行前应确认系统盘剩余空间：

```bash
df -h
docker system df
```

阿里云安全组入方向只添加必要规则：

| 端口 | 来源 | 用途 |
|---|---|---|
| 22 | 管理员固定公网 IP | SSH |
| 3000 | `0.0.0.0/0` | 仅用于临时 IP 验证 |
| 80、443 | `0.0.0.0/0` | 使用域名和 Nginx 时开放 |

不要开放 `3307、7474、7687、8080、8081、9091、9200、19530`。SSH 的 22 端口也不建议向 `0.0.0.0/0` 开放。

若启用 Ubuntu UFW，规则应与阿里云安全组同时满足：

```bash
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
sudo ufw status
```

`Nginx Full` 是安装 Nginx 后才会出现的 UFW 应用配置，因此这里直接放行 80/443，不依赖其是否已经安装。临时使用 3000 端口验证时，再执行 `sudo ufw allow 3000/tcp`；切换到 Nginx 后使用 `sudo ufw delete allow 3000/tcp` 删除该规则。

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

APP_ENV=production
ENABLE_DEV_SEED=0
ADMIN_EMAIL=admin@example.com
ADMIN_PASSWORD=替换为首个管理员强密码

AUTH_ENCRYPTION_KEY=替换为Fernet密钥
EMAIL_CODE_PEPPER=替换为随机长字符串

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

生成 `AUTH_ENCRYPTION_KEY`：

```bash
openssl rand -base64 32 | tr '+/' '-_'
```

`EMAIL_CODE_PEPPER` 可使用 `openssl rand -hex 32`。`ADMIN_EMAIL` 和 `ADMIN_PASSWORD` 仅在数据库中尚无用户时创建首个管理员；创建成功后应从 `deploy/.env` 删除 `ADMIN_PASSWORD`，再执行一次 `docker compose up -d` 应用配置。

不使用 SMTP 时，建议设置：

```dotenv
SMTP_ENABLED=false
EMAIL_DELIVERY_MODE=capture
```

此时验证码只进入后台邮件管理页，适合演示。真实用户环境应配置 SMTP，并使用邮箱服务商提供的授权码，而不是网页登录密码。

不要把 `deploy/.env` 提交到 Git。项目的 `.gitignore` 已忽略该文件。

限制环境文件权限：

```bash
chmod 600 deploy/.env
```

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

如果只想等待容器启动完成，可使用：

```bash
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml up -d --build --wait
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

验证证书自动续期：

```bash
sudo systemctl status certbot.timer
sudo certbot renew --dry-run
```

## 9. 备份与恢复

仅做 ECS 快照不能替代数据库逻辑备份。建议至少每天备份 MySQL，并在重要发布前备份 Neo4j 和创建 ECS 云盘快照。以下命令将备份写到宿主机 `/data/backups`：

```bash
sudo install -d -m 700 /data/backups
cd /opt/talentmatch

sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml \
  exec -T mysql sh -lc 'exec mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" \
  --single-transaction --routines --events --triggers job_kg' \
  | sudo tee "/data/backups/mysql-job_kg-$(date +%F-%H%M%S).sql" >/dev/null
```

Neo4j 的一致性备份需要停库。先安排维护窗口，再执行：

```bash
cd /opt/talentmatch
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml stop neo4j
sudo docker run --rm \
  -v xh202621-competition_comp_neo4j_data:/data \
  -v /data/backups:/backups \
  neo4j:5.26-community \
  neo4j-admin database dump neo4j --to-path=/backups --overwrite-destination=true
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml start neo4j
```

卷名受 Compose 项目名影响，执行前用 `docker volume ls` 确认实际名称。备份完成后应复制到 OSS 或另一台机器，并定期做恢复演练。仓库中的 `backups/.../RESTORE.md` 也提供了已有 MySQL、Neo4j 备份的恢复说明。

## 10. 日常维护与升级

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
git rev-parse HEAD > /data/backups/pre-upgrade-commit.txt
git pull --ff-only
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml config --quiet
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml up -d --build
bash scripts/verify-competition-deployment.sh
```

若新版本异常，先查看 `pre-upgrade-commit.txt`，将代码切回该提交，再重新构建。数据库结构或数据已发生变化时，不应只回退代码；应按发布前备份恢复数据。生产升级前先创建 ECS 快照。

安全停止（保留所有数据卷）：

```bash
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml down
```

不要在有真实数据的环境执行 `docker compose down -v`，因为 `-v` 会永久删除 MySQL、Neo4j、Elasticsearch、Milvus 和前端运行数据卷。正式升级前建议创建 ECS 快照，并另外备份数据库。

建议配置阿里云云监控告警：CPU、内存、磁盘使用率，以及 ECS 状态。磁盘使用率达到 80% 前应扩容或清理无用镜像；不要清理仍在使用的数据卷。

## 11. 常见问题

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

### Python 服务提示缺少加密密钥

确认 `deploy/.env` 中的 `AUTH_ENCRYPTION_KEY` 和 `EMAIL_CODE_PEPPER` 均非空，然后重新创建 Python 容器：

```bash
sudo docker compose --env-file deploy/.env -f deploy/docker-compose.competition.yml up -d --force-recreate python web
```

### 磁盘空间不足

```bash
df -h
sudo docker system df
sudo du -sh /var/lib/docker/* 2>/dev/null | sort -h
```

只删除已经确认不再使用的镜像和构建缓存。不要删除未知卷，也不要执行 `docker compose down -v`。

## 官方参考

- Docker Engine on Ubuntu: <https://docs.docker.com/engine/install/ubuntu/>
- Docker Compose plugin: <https://docs.docker.com/compose/install/linux/>
- Elasticsearch Docker production settings: <https://www.elastic.co/guide/en/elasticsearch/reference/8.19/docker.html>
- 阿里云 ECS 安全组: <https://help.aliyun.com/zh/ecs/user-guide/start-using-security-groups>
