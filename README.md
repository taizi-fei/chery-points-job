# 奇瑞签到助手 · Chery Sign Helper

奇瑞汽车 App 每日自动签到 / 分享领积分，带 Web UI，支持飞牛 NAS Docker 部署。

> **每天自动登录**：只需在界面输入一次手机号 + 密码，之后每次签到前自动重新登录拿全新 token，彻底避免 token 隔天失效的问题。基于 [chery-cloud-sdk](https://github.com/q10283245/chery-cloud-sdk)。

## 功能

- ✅ 手机号 + 密码输入一次，保存在本机，每天签到前自动重新登录
- ✅ 每日自动签到（SJ10002）+ 分享领奖（SJ10003）
- ✅ 实时显示当前积分、签到/分享每步详细日志
- ✅ cron 定时任务，可自定义执行时间
- ✅ **Webhook 通知**：签到结果自动推送到飞书/钉钉/企业微信群机器人
- ✅ Web UI 全中文，操作即时响应（后台线程执行，不阻塞）
- ✅ 数据本地保存（账号密码仅存本机 `data/config.json`，不会上传）

## 快速开始（Docker）

```bash
git clone https://github.com/<your-name>/chery-sign-helper.git
cd chery-sign-helper
docker compose up -d --build
```

浏览器打开 `http://<你的IP>:5099`：

1. 输入**奇瑞 App 的登录手机号和密码**，点「登录」
2. 账号密码保存在本机，之后每天签到前自动重新登录
3. 点「立即签到」验证
4. 设置定时（默认每天 8:00 / 12:00）
5. （可选）配置 Webhook 通知，签到结果自动推送到飞书群

之后每天自动签到分享，无需再操作。

## Webhook 通知（签到结果推送）

签到完成后自动推送结果到飞书/钉钉/企业微信群机器人：

1. 在飞书群添加「自定义机器人」，复制 Webhook 地址（`https://open.feishu.cn/open-apis/bot/v2/hook/xxx`）
2. 安全校验建议选「自定义关键词」填 `奇瑞`
3. 在网页「📢 Webhook 通知」区块粘贴地址，类型选「自动识别」
4. 点「测试通知」验证，收到即成功，再点「保存」

推送内容示例：
```
奇瑞签到 ✅成功

结果: 成功，分享OK
积分: 229
时间: 2026-12-15 18:30:00
```

> 类型自动识别：含 feishu.cn → 飞书，dingtalk → 钉钉，qyapi.weixin.qq.com → 企微，其他 → 通用 `{"title","body"}` 格式。

## 数据安全

- 账号密码保存在本机 `data/config.json`（仅用于每日自动登录）
- `data/` 已在 `.gitignore` 排除，**不会提交/上传到 GitHub**
- 推送时只上传代码文件，不上传任何本地数据

## 手动运行（非 Docker）

```bash
pip install requests cryptography pycryptodome
python service.py
```

## 项目结构

```
.
├── service.py                 # Web 服务：UI + REST API + 定时调度
├── html/index.html            # 前端页面
├── Dockerfile
├── docker-compose.yml
├── services/daily.py          # GitHub Actions 用的命令行签到脚本
└── vendor/chery_vehicle_sdk/  # 官方 SDK（见下方署名）
```

## GitHub Actions 自动签到

如果不想自己跑服务器，可以用 GitHub Actions（`.github/workflows/daily.yml`）：

1. 在仓库 **Settings → Secrets and variables → Actions** 添加：
   - `CHERY_PHONE`：手机号
   - `CHERY_PASSWORD`：奇瑞 App 登录密码
   - `CHERY_DEVICE_ID`：任意固定 UUID（如 `550e8400-e29b-41d4-a716-446655440000`）
2. Actions 会每 8:00 / 12:00 (UTC+8) 自动签到

> ⚠️ 注意：GitHub Actions 是海外 IP，奇瑞服务端可能风控返回 401。国内环境（飞牛 NAS / 国内服务器）更稳定。

## 数据与安全

- 登录态保存在 `data/session.json`（含 accessToken / refreshToken / deviceId）
- 账号密码保存在本机 `data/config.json`（用于每日自动重新登录）
- 以上文件都在 `data/` 下，已被 `.gitignore` 排除，不会误提交或上传

## 免责声明

本项目仅供个人学习研究使用，用于自动化自己账号的签到。使用产生的一切后果由使用者自行承担。请遵守奇瑞汽车的用户协议。

## 第三方许可

本项目核心协议能力来自 [**chery-cloud-sdk**](https://github.com/q10283245/chery-cloud-sdk)（作者 [q10283245](https://github.com/q10283245)），采用 **MIT License**，源码位于 `vendor/chery_vehicle_sdk/`，其许可证见 `vendor/chery_vehicle_sdk/LICENSE`。

本项目自身代码同样以 MIT License 发布，详见 [LICENSE](LICENSE)。
