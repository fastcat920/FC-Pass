# FC-Pass

FC-Pass 是一个可独立部署的网络转发面板。本项目基于 [Nekopass v0.20.4](https://github.com/hajidishu/nekopass/tree/b92969ea79b33ba0b7cdc474b80803593a50ffb6) 移植，沿用 [GPL-3.0](LICENSE)。面板、节点、服务管理工具及打包脚本已适配 FC-Pass。

安装和更新使用 [fastcat920/FC-Pass Releases](https://github.com/fastcat920/FC-Pass/releases) 的发布文件。

### 核心特性

- 开源免费，采用 GPL-3.0 许可证。
- 支持 TCP、UDP 分别创建规则，提供直转与隧道中转。
- raw(tcp)、h2、raw(udp) 均可搭配明文、TLS 或全随机加密（ChaCha20-Poly1305 / AES-256-GCM）；HTTP/3 固定 TLS，支持 TCP / UDP 与 Fallback 网站。
- TLS 入站支持多用户共用端口，按 SNI 分流，透传客户端与目标之间的 TLS 连接。
- uTLS模拟指纹，支持 Chrome、Firefox 等握手指纹。
- 基于h2的加密隧道，以及未认证访问的伪装网站fallback回退(防止主动探测)。
- 支持自签名、手动导入和 ACME 自动申请、续期证书。
- 套餐提供初始套餐资源配置，管理员可单独调整用户额度、已用流量、限速和权限。
- 支持带宽、IP、连接数和规则数量限制，以及不限资源、永不到期设置。
- 带宽按用户在各节点独立限速，双向业务流量支持按入口和出口倍率计费。
- 流量额度耗尽后暂停计费线路，0 倍线路仍可使用；套餐到期停止转发，周期套餐每月重置流量。
- 支持余额购买、手动或自动续费套餐、余额充值及订单和余额明细。
- 支持节点分组、入口与出口权限控制，节点配置无需手动编辑，由面板主控统一下发。
- 提供 CPU、内存、磁盘、实时网络速率、连接数和负载探针。
- 集成 DDNS功能，支持动态 IPv4、IPv6 地址更新。
- 直转规则可选择服务器分组作为入口。组内可用成员共用监听端口，支持 TCP、UDP 和 TCP+UDP。规则详情可查看各成员的同步结果。
- 支持转发规则分组、批量管理、负载均衡、Proxy Protocol 等特性
- 兼容 nyanpass导出的规则格式，转发规则可以从nyanpass无缝迁移
- 提供一键安装、CLI 服务管理，以及面板和节点在线更新。

## 安装面板

Debian / Ubuntu / CentOS Linux 8，amd64 / arm64：

```bash
wget https://github.com/fastcat920/FC-Pass/releases/latest/download/install-panel.sh -O install-panel.sh && sudo bash install-panel.sh
```

安装完成显示管理员账号和随机密码。网页默认 `8080`，节点控制端口 `9443`；网页 HTTPS 自行配置 Nginx。

清空数据重新安装：`sudo bash install-panel.sh --reinstall`。会删除全部面板数据并生成新的管理员密码，执行前自行备份；加 `--yes` 不再确认。

## 安装节点

在后台「节点管理」复制安装命令，到节点服务器以 root 执行。

## 服务管理

交互菜单：`sudo fc-passctl`。`panel` 可替换为 `agent`：

```bash
sudo fc-passctl panel start        # 启动
sudo fc-passctl panel stop         # 停止
sudo fc-passctl panel restart      # 重启
sudo fc-passctl panel status       # 状态
sudo fc-passctl panel enable       # 开机自启
sudo fc-passctl panel disable      # 关闭自启
sudo fc-passctl panel logs         # 日志
sudo fc-passctl panel edit         # 编辑配置
sudo fc-passctl panel check-update # 检查更新
sudo fc-passctl panel update       # 更新
sudo fc-passctl agent configure    # 节点连接配置
sudo fc-passctl panel reset-password # 重置管理员密码
```

每次推送到 `main` 后，GitHub Actions 都会为本次推送的最后一个提交排队发布，自动递增补丁版本号，测试通过后构建并发布安装包。连续推送最多可排队等待 100 次，已发布的提交重跑时沿用原版本。测试通过且 GitHub Release 显示为 Latest 后，在面板服务器执行 `sudo fc-passctl panel update`。

节点也可在后台「节点管理」更新。老版本节点需先重新执行一次新版安装命令，以安装更新服务。更新保留配置及状态，服务重启会中断现有连接。
## 文档

安装、节点接入和协议配置见 [本地文档](docs/index.md)。发布后的文档站地址为

https://fastcat920.github.io/FC-Pass/

>文档由ai总结，目前缺少人工润色，但是不影响你查看

## 编译

需要 Go（版本见 `go.mod`）、Node.js 22.12+ 和 Python 3.9+。在项目根目录执行：

```bash
npm --prefix web ci
npm --prefix web run build
go build -o dist/bin/fc-pass ./cmd/fc-pass
go build -o dist/bin/fc-pass-agent ./cmd/fc-pass-agent
```

前端输出到 `web/dist/`，二进制输出到 `dist/bin/`，目标平台默认为当前系统。

打包 Linux amd64 / arm64 发布文件，需要 PowerShell 7，任选其一：

```bash
pwsh -File scripts/package-panel.ps1  # 面板和节点完整发布包
pwsh -File scripts/package-agent.ps1  # 仅节点发布文件
```

产物位于 `dist/oss/fc-pass/`，可用 `-Version v0.19.3` 指定版本号。

## 如何贡献？

Fork 本仓库，新建分支，完成修改后向本仓库提交 PR。一个 PR 尽量只处理一个功能或问题，说明修改内容和验证结果。

提交者应能说明修改的行为及其验证方式。

提交前运行：

```bash
go test ./...
go vet ./...
npm --prefix web test
npm --prefix web run build
python scripts/check-public.py
```

数据库相关改动需将 `FC_PASS_TEST_DATABASE_URL` 指向独立、名称以 `_test` 结尾的 PostgreSQL 测试库；未设置时数据库测试会跳过。文档站改动需额外执行 `npm --prefix docs ci` 和 `npm --prefix docs run build`。

不要提交运行配置、密钥、私钥、数据库或日志；`.local/`、`.tools/`、`dist/` 和 `node_modules/` 不属于源代码。

## 鸣谢

感谢 Nekopass 作者及贡献者。上游设计参考了 [nyanpass](https://nyanpass.pages.dev/) 和 [Xray-core](https://github.com/XTLS/Xray-core)。第三方组件保留原有许可证和来源说明。
