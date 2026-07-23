# TalentMatch 数据库备份恢复说明

备份时间：2026-07-23 10:47（Asia/Shanghai）

## 文件

- `mysql-job_kg.sql`：MySQL 8.4 的 `job_kg` 逻辑备份，包含表结构、数据、触发器、事件与存储过程。
- `neo4j.dump`：Neo4j 5.26 Community 的 `neo4j` 数据库原生备份。
- `backup-manifest.json`：来源、记录规模、校验结果与 SHA-256。
- `SHA256SUMS.txt`：独立校验和文件。

## 恢复 MySQL

先启动目标 MySQL 容器，再在本目录执行：

```powershell
Get-Content -Raw -LiteralPath .\mysql-job_kg.sql |
  docker exec -i xh-job-mysql sh -lc 'exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD"'
```

该 SQL 包含 `CREATE DATABASE job_kg` 和 `USE job_kg`。如果目标中已有同名表，请先自行确认覆盖策略。

## 恢复 Neo4j

Neo4j 原生恢复要求数据库未挂载。下面示例使用本机源卷名；恢复到其他环境时，将 `talentmatch_neo4j_data` 替换为目标 Neo4j 数据卷名。

```powershell
docker stop xh-job-neo4j
docker run --rm `
  -v "talentmatch_neo4j_data:/data" `
  -v "${PWD}:/backups" `
  neo4j:5.26-community `
  neo4j-admin database load neo4j --from-path=/backups --overwrite-destination=true
docker start xh-job-neo4j
```

`--overwrite-destination=true` 会覆盖目标 `neo4j` 数据库，执行恢复前请确认目标卷。

## 校验文件

```powershell
Get-FileHash -Algorithm SHA256 .\mysql-job_kg.sql, .\neo4j.dump
```

应与 `SHA256SUMS.txt` 一致。
