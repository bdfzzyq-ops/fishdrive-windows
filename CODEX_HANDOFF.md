# FishDrive 接手说明

仓库为 [bdfzzyq-ops/fishdrive-windows](https://github.com/bdfzzyq-ops/fishdrive-windows)，私有，主分支 `main`。本次换机交接基于 `44c221d`。先读本文和 [README.md](README.md)，再用 `git status -sb` 和 `git log -3 --oneline` 核实当前分支及用户已有修改。

## 换机交接

- 新电脑按 [AGENTS.md](AGENTS.md) 安装。先在旧机控制台按 0 停止，避免同一账号双机监听。GitHub 只同步源码和文档。新装需重新扫码、配置绑定并核对历史交付，旧机的去重记录不会自动同步。保留旧机 data 的离线私密备份，勿提交。不要向已交付订单重复发货。
- Windows x64 已验证复用现有 Python 和 Node、安装依赖、启动、健康检查、首页、退出和二次启动。缺少两个运行时的全新设备仍需验证。安装入口为 Install-Agent.ps1，agent_setup.py 可检查单账号配置。固定文字支持原文，无需 HTTPS 链接。
- 旧机曾开启真实发送和账号自动确认。一次实单通过手动完整发货发出文案，另行提交无需物流确认成功并收到平台通知。卖出订单接口曾返回 PERMISSION_EXCEPTION，本地待发货状态可来自交易提醒。下一步优先核实可信付款数据来源，禁止绕过付款校验。端到端自动交付、自动补货和 24 小时运行仍未验收。
- 以下为早期开发记录及验收计划，进度以本节为准。

## 用户目标和已确认的条件

用户销售网盘资料。希望在一台 Windows 电脑上双击运行，登录闲鱼后同步已发布商品，按商品绑定网盘链接、提取码和话术，确认买家付款后自动交付、在平台确认发货，并在售罄后补货。软件须能脱离 Codex、ChatGPT 及云工作区独立运行。中文界面，无需 AI API、模拟器或长期连接手机。扫码、登录过期和安全验证可以需要本人操作。

- 用户已确认个人账号无法进入闲鱼卖家中心，普通网页版可看聊天但没有发货入口。不要再要求用户到卖家中心截图。上游卖家接口是否对该账号开放是关键未知项。
- 首选 Windows 10/11 x64。用户有 NVIDIA 显卡，CPU 架构未实测。amd64 指 x86-64，兼容 Intel 和 AMD，不需要 CUDA。ARM64 原生支持未验证。
- 当前按每件商品一条可重复使用的固定链接设计。补货暂按售罄后重新上架理解，用户尚未明确重新上架还是回填数量。涉及真实库存变更前需明确商品范围、数量、重复上架保护和平台允许的操作方式。

## 从哪里开始

| 文件 | 职责 |
| --- | --- |
| [Start.cmd](Start.cmd)、[Setup-Windows.ps1](Setup-Windows.ps1) | 检测现有运行环境，缺失时下载、校验和安装，创建虚拟环境，安装依赖与 Chromium |
| [windows_local.py](windows_local.py)、[Start.py](Start.py) | 中文控制台、模式切换、初始密码、本机进程守护、Web 服务及账号监听 |
| [XianyuAutoAsync.py](XianyuAutoAsync.py) | 从 `_handle_auto_delivery` 追踪订单事件、归属检查、锁和拦截规则；新版实际交付进入 `app.drive_local.deliver` |
| [app/drive_local.py](app/drive_local.py) | 商品绑定、付款校验、持久化去重、消息应答、确认发货和在售检查 |
| [utils/seller_order_sync.py](utils/seller_order_sync.py)、[app/secure_confirm.py](app/secure_confirm.py) | 获取订单详情及平台确认。请求失败或字段不齐时保留人工核对 |
| [app/db_manager.py](app/db_manager.py)、[app/reply_server.py](app/reply_server.py) | 账号设置、订单、商品绑定和管理 API。手动发货另有执行路径 |
| [CardList.tsx](frontend/components/CardList.tsx)、[ItemList.tsx](frontend/components/ItemList.tsx) | 生成网盘交付话术及绑定商品。预编译文件在 `static/` |
| [tests/test_drive_local.py](tests/test_drive_local.py) | 本地交付的模拟回归测试 |

上游为 [23Star/xianyu-super-butler](https://github.com/23Star/xianyu-super-butler/tree/68e4da0e48f82c928f6b8d7a8046e6af04264e53)。保留 [AGPL-3.0](LICENSE) 和 [上游说明](UPSTREAM.md)。上游镜像不含本项目修改。主线是 Windows 本机版，Docker 备选构建此前因依赖下载失败，未完成验证。

## 运行和验证

1. 在独立测试目录解压仓库，双击 `Start.cmd`。脚本复用 64 位 Python 3.11/3.12 和 Node.js 22 及以上 LTS。缺少时安装当前用户 Python 3.12.10，解压专用 Node.js 24.24.0 至 `%LOCALAPPDATA%\FishDrive\runtime`。仅进程内调整 PATH。修改版本时同步核对官方文件、哈希和 Python 签名。
2. 打开 http://127.0.0.1:17880 ，用 `admin` 和控制台选项 6 显示的初始密码登录。健康检查为 `GET /health`。保持本机监听。控制台选项 0 停止服务。
3. 先用空数据目录。已有安装先停机备份，检查 `data/mode.txt`。模式会跨重启保留。选项 2 为预演，3 为真实发消息，4 为真实发送并尝试平台确认，后两者需输入 LIVE。确认还要求账号开启自动确认。选项 5 查看记录。**预演只约束新版自动交付，手动按钮仍可能执行真实操作。**
4. 有本人授权的测试账号时，扫码、同步在售商品、新建固定文字、生成网盘话术、绑定一个单规格商品并设数量 1。保持预演，核查真实订单事件是否到达、详情是否含账号对应的订单号、买家、商品、付款时间和待发货状态。若权限不足，记录脱敏错误并停止，不能用买家消息或截图作为付款依据。
5. 在仓库根目录运行以下命令。前端重建需要完整 Node.js 和 npm，启动器自带的便携 Node 仅供运行。

```powershell
python -m unittest discover -s tests -p test_drive_local.py
python -m compileall -q app utils windows_local.py Start.py XianyuAutoAsync.py
# 仅在修改前端时执行以下步骤
cd frontend
npm ci
npm run build
cd ..
git status --short
```

本次交接从 GitHub 重新拉取，9 项模拟测试通过。此前 Linux 环境已验证管理服务、健康检查、首页和静态资源，PowerShell 模拟测试覆盖首次安装与再次启动复用，已核对两个下载包哈希。未在真实 Windows 执行安装器，未跑完整上游测试套件，也未使用真实账号发消息、发货或修改库存。

## 开发顺序与验收标准

1. **Windows 首次启动。** 在缺少 Python 和 Node 的 Windows x64 用户环境运行，验证含中文和空格的路径、普通用户权限、下载中断重试、第二次启动复用、初始密码登录和正常退出。确认真正使用本机 Node，管理页和健康检查均可访问。对 ARM64 添加架构提示，避免仅靠系统位数判断。
2. **验证个人账号能力。** 增加只读诊断，区分未登录、商品同步失败、订单接口无权、字段缺失和没有订单。接口未证实时保持预演。提前确认订单详情来源能否独立核实买家与商品。若账号无法获取可信订单，保留手动辅助，并评估平台授权渠道。
3. **验证交付和异常恢复。** 在用户明确授权的单笔测试范围内，先只发消息并核实收件人及内容。消息服务应答不代表已读，`system_shipped` 不等同于平台确认发货。另用符合条件的订单验证平台确认并回查状态。测试重复事件、退款、断网、重启、人工发货和旧订单。预演或离线错过的订单没有可靠自动回放，需补只读对账与人工恢复入口。
4. **补货。** 当前仅在发货接口成功约 20 秒后调用 `get_all_items()` 检查在售状态。缺失不一定代表售罄，可能是下架、违规或分页不完整。先验证授权能力，区分下架原因，再设计每商品独立开关、库存上限、持久化去重、变更前后回查和失败提醒。新商品 ID 变化时需核实绑定。无可用权限时仅提示，不宣称补货成功。
5. **常驻验收。** 连续运行 24 小时，记录断线恢复、登录失效、进程重启、漏单与重复发送。确认健康检查可区分后台在线与账号监听在线。核查日志增长和睡眠影响。每轮交付列出实测、模拟和未验证部分。

## 数据与安全

- `data/xianyu_data.db` 为业务库，`data/drive.sqlite` 的 jobs 表按账号和订单号去重。发消息前先占位。超时或中断后不得盲目删除记录和重发。已发送的订单切换模式后不会自动补确认。
- `data/checks.log` 为预演和异常，`data/server.log` 为服务输出。不得提交密码、Cookie、真实资料链接、订单明细、日志、数据库、浏览器配置和备份。不要让用户在聊天中发送令牌。不要绕过权限、验证码或平台风控。
- 保持仓库私有。不要覆盖用户修改。提交前检查差异，更新 README 与测试。没有真实测试环境时，明确给出剩余验证步骤。
