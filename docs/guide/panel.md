# 安装面板

支持 Debian、Ubuntu 和 CentOS Linux 8，面板提供 amd64 / arm64 安装包，使用原生 systemd。

## 本地安装包

将 `install-panel.sh` 与对应架构的安装包放在同一目录：

```bash
sudo bash install-panel.sh --package ./fc-pass-panel-linux-amd64.tar.gz
```

ARM64 使用 `fc-pass-panel-linux-arm64.tar.gz`。

## 网络安装

从 GitHub Releases 下载：

```bash
wget https://github.com/fastcat920/FC-Pass/releases/latest/download/install-panel.sh -O install-panel.sh && sudo bash install-panel.sh
```

安装器可选择系统源或 PostgreSQL 官方源及数据库主版本，并创建数据库、配置 systemd、生成管理员随机密码和开启自启。支持 PostgreSQL 14 或以上。

| 默认入口 | 端口 |
| --- | --- |
| 网页 HTTP | `8080` |
| 节点控制连接 | `9443` |

打开 `http://服务器地址:8080`。云服务器还需放行安全组端口。

节点连接可选 `plain`（测试明文 HTTP/2）、`existing`（已有公共 CA 证书）或 `proxy`（Nginx 终止 TLS）；默认 `plain`，不生成自签 CA。网页 HTTPS 使用 [反向代理](./proxy.md)。

常用参数：

| 参数 | 用途 |
| --- | --- |
| `--host` | 用户和节点能访问的域名 / IP。 |
| `--http-port` / `--grpc-port` | 网页和节点控制监听端口。 |
| `--agent-host` / `--agent-port` | 节点连接的外部地址 / 端口，适用于代理或 NAT。 |
| `--postgres-source` / `--postgres-version` | 数据库来源和主版本。 |
| `--admin` / `--site-name` | 初始管理员和站点名称。 |
| `--reinstall` | 清空该服务的面板数据库并全新安装。 |
| `--yes` | 使用参数与默认值，不交互询问。 |
| `--dry-run` | 只验证参数，不安装。 |

全部参数：`bash install-panel.sh --help`。忘记密码见 [日常管理](./manage.md#重置管理员密码)。

## 重新安装

默认以 `control.env` 是否存在判断已有安装；配置不存在时允许重跑，复用同名数据库并保留已有管理员。

清空数据库并全新安装：

```bash
sudo bash install-panel.sh --reinstall
```

**此操作会删除所选 PostgreSQL 实例中该服务的全部面板数据，包括用户、余额、订单、套餐、节点和规则，并重新生成管理员密码。** 执行前自行备份。交互时输入服务名确认；加 `--yes` 会直接执行，不再确认。

只处理 `--service-name` 指定的面板，默认 `fc-pass`；同机节点端的配置与状态保留。原节点密钥会随面板数据库清空，节点需在新面板重新添加并配置密钥。

## CentOS Linux 8 原生部署

下载新版 `install-panel.sh` 后先执行 `sudo bash install-panel.sh --check`。这会显示端口、已安装的依赖和 PostgreSQL 探测结果。执行 `sudo bash install-panel.sh --host pass.example.com` 开始安装，请换成实际域名。已有网站通过 Nginx 反向代理到面板的 HTTP 端口。

全新安装默认选用 PostgreSQL 16 和端口 5432。安装器为本次 DNF 事务使用 CentOS 8.5.2111 归档与 PGDG RPM 源并校验软件包签名。复用已有本机 PostgreSQL 14+ 时，要求标准 PostgreSQL systemd 服务、可用的本机 peer 认证和管理客户端。可用 `--db-port` 和 `--db-socket` 指定运行实例。已有数据目录但服务已停止时，先启动对应 PostgreSQL 服务再执行安装。依赖已齐备的机器可用 `--skip-dependencies` 跳过 DNF。

CentOS 上使用 `sudo /usr/local/bin/fc-passctl` 打开服务菜单。若 Nginx 在 SELinux Enforcing 下反代得到 502，而面板本机健康检查正常，检查 AVC 日志。确认是 HTTP 服务出站连接被策略拒绝时，可由管理员执行 `sudo setsebool -P httpd_can_network_connect on`，该策略允许本机 HTTP 服务进程发起网络连接。

CentOS Linux 8 已于 2021 年底停止维护。归档软件包不提供新的系统安全更新。新版安装器的适配范围为 CentOS Linux 8；其他 RHEL 系发行版需分别验证。
