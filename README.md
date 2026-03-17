# Email → Telegram 通知服务

通过 Resend Webhook 接收邮件，自动转发到 Telegram。

## 工作流程

```
收到邮件
  → Resend 触发 webhook POST /webhook
    → 验证 svix 签名
      → 调用 Resend API GET /emails/{id} 获取完整邮件
        → 格式化（发件人 / 收件人 / 主题 / 正文）
          → 推送到所有配置的 Telegram Chat ID
```

---

## 配置项（.env）

复制模板并填写：

```bash
cp .env.example .env
```

| 变量 | 说明 | 示例 |
|------|------|------|
| `RESEND_API_KEY` | Resend API Key | `re_xxxxxxxxxxxx` |
| `RESEND_WEBHOOK_SECRET` | Webhook 签名密钥（whsec_ 开头） | `whsec_xxxxxxxxxxxx` |
| `TG_BOT_TOKEN` | Telegram Bot Token | `123456789:ABCDEFxxxxx` |
| `TG_CHAT_IDS` | 接收通知的 Chat ID，逗号分隔 | `123456789,-1001234567890` |

### 如何获取各配置值

**RESEND_API_KEY**
- 登录 [resend.com](https://resend.com) → API Keys → Create API Key

**RESEND_WEBHOOK_SECRET**
- Resend → Webhooks → 创建 Webhook 后，页面会显示 Signing Secret（`whsec_...`）

**TG_BOT_TOKEN**
- 在 Telegram 中找 [@BotFather](https://t.me/BotFather) → `/newbot` → 复制 Token

**TG_CHAT_IDS**
- 个人 Chat ID：向 [@userinfobot](https://t.me/userinfobot) 发任意消息获取
- 群组 ID：将 bot 加入群组，访问 `https://api.telegram.org/bot<TOKEN>/getUpdates` 查看
- 频道：使用 `@频道用户名` 或数字 ID（bot 须为管理员）

---

## 部署

### 方式一：直接运行

```bash
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000
```

### 方式二：Docker Compose（推荐）

```bash
docker compose up -d
```

健康检查：

```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

---

## Resend 控制台配置

### 1. 配置 Webhook

1. 进入 Resend → **Webhooks** → **Add Webhook**
2. **Endpoint URL** 填写：`https://你的域名/webhook`
3. **Events** 勾选：`email.received`
4. 保存后复制 **Signing Secret**，填入 `.env` 的 `RESEND_WEBHOOK_SECRET`

### 2. 配置 Receiving Email 路由

1. 进入 Resend → **Emails** → **Receiving**
2. 添加域名并配置 MX 记录（按 Resend 指引操作）
3. 添加路由规则，将收件地址指向第一步创建的 Webhook

---

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/webhook` | Resend Webhook 接收入口 |
| `GET` | `/health` | 健康检查 |

---

## Telegram 消息格式

```
📧 新邮件通知

发件人： sender@example.com
收件人： you@yourdomain.com
主题：   Hello World

邮件正文内容...（超过 3000 字符自动截断）
```

---

## 安全说明

- 服务默认验证 Resend 的 svix 签名，防止伪造请求
- 若未配置 `RESEND_WEBHOOK_SECRET`，签名验证跳过（仅限测试环境）
- 生产环境务必配置签名密钥并通过 HTTPS 暴露服务
