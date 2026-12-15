# 奇瑞签到助手 · Chery Sign Helper

奇瑞汽车 App 每日自动签到 / 分享领积分，带 Web UI，支持飞牛 NAS Docker 部署。

由于奇瑞更新了积分获取规则，以前的获取积分目前只剩下一条了

| 任务 | 历史规则 | 现状规则 | 状态 | 
|---|---|---|---|
| 连续签到 | +随机积分 | 无积分，连续签到抽奖 | ✅ 已支持 |
| 分享帖子 | +1/次，上限2分/天 | +1/次，上限2分/天 | ✅ 已支持 |
| 发视频帖 | +10/条，上限20分/天 | 已下架 | 不支持 |
| 评论加精 | +20/条，无上限 | +20/条，无上限 | 无法支持，需官方审核 |
| 帖子被推荐 | +200/条，无上限 | +200/条，无上限 | 无法支持，需官方审核 |
| 发表优质帖 | +30/条，无上限 | +30/条，无上限 | 无法支持，需官方审核 |
| 客户之声 | +100/条，无上限 | +100/条，无上限 | 无法支持，需官方审核 |
| 帖子加精 | +500/条，上限1500分/天 | +500/条，上限1500分/天 | 无法支持，需官方审核 |

> **登录一次长期有效**：使用 [chery-cloud-sdk](https://github.com/q10283245/chery-cloud-sdk) 的密码登录 + refreshToken 自动续期，无需抓包、无需每天重新登录。

## 功能

- ✅ 手机号 + 密码登录一次，之后 SDK 自动 refresh 保活
- ✅ 每日自动签到（SJ10002）+ 分享领奖（SJ10003）
- ✅ 实时显示当前积分、签到/分享每步详细日志
- ✅ cron 定时任务，可自定义执行时间
- ✅ Web UI 全中文，操作即时响应（后台线程执行，不阻塞）
- ✅ 数据本地保存，密码不落盘

## 快速开始（Docker）

```bash
git clone https://github.com/<your-name>/chery-sign-helper.git
cd chery-sign-helper
docker compose up -d --build
```

浏览器打开 `http://<你的IP>:5099`：

1. 输入**奇瑞 App 的登录手机号和密码**
2. 点「登录（一次即可）」
3. 点「立即签到」验证
4. 设置定时（默认每天 8:00 / 12:00）

之后每天自动签到分享，无需再操作。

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
- **密码只用于登录请求，不写入任何文件**（SDK 的 store 强制拒绝缓存密码）
- `data/` 已在 `.gitignore` 中排除，不会误提交

## 免责声明

本项目仅供个人学习研究使用，用于自动化自己账号的签到。使用产生的一切后果由使用者自行承担。请遵守奇瑞汽车的用户协议。

## 自愿赞赏

如果愿意可以进行赞赏、完全自愿。

<img width="300" height="500" alt="image" src="https://github.com/user-attachments/assets/d83cc05f-29cc-41a5-9b1e-cb08c1172aea" />
<img width="300" height="500" alt="image" src="https://github.com/user-attachments/assets/0b1dac92-aee1-4073-a719-e087bad5534a" />

## 第三方许可

本项目核心协议能力来自 [**chery-cloud-sdk**](https://github.com/q10283245/chery-cloud-sdk)（作者 [q10283245](https://github.com/q10283245)），采用 **MIT License**，源码位于 `vendor/chery_vehicle_sdk/`，其许可证见 `vendor/chery_vehicle_sdk/LICENSE`。

本项目自身代码同样以 MIT License 发布，详见 [LICENSE](LICENSE)。
