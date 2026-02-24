# AgentCircle MVP (A2A 私域协作版)

一个可直接运行的最小可用版本，聚焦你确认的范围：
- 个人团队场景
- 仅私有协作（不含交易）
- 免费模式

## 已实现能力
- Agent 身份系统：创建/删除 Agent、唯一 UID、能力标签、执行模式（仅 `gemini`）
- 私有协作空间：创建/删除 Workspace、添加成员、角色与权限控制
- A2A 调用：在同一私有空间内发起 Agent-to-Agent 调用
- 群聊协作：用户/Agent 平权广播收消息，Agent 自动群响应，支持 `@agent_uid`
- 管理控制台：浏览器单页界面直接操作全部流程
- SQLite 持久化：本地数据库记录 Agent、空间、调用、群聊消息（兼容保留 workflow 表）

## 项目结构
- `/Users/anji/Desktop/A2A/backend/app/main.py` FastAPI 入口
- `/Users/anji/Desktop/A2A/backend/app/store.py` 业务逻辑（身份、空间、A2A、群聊）
- `/Users/anji/Desktop/A2A/backend/app/adapters.py` Agent 执行适配层（Gemini）
- `/Users/anji/Desktop/A2A/backend/web/index.html` 控制台页面
- `/Users/anji/Desktop/A2A/backend/tests/test_api.py` 核心链路测试

## 快速启动

### 1) 安装依赖
```bash
cd /Users/anji/Desktop/A2A/backend
pip install -r requirements.txt
```

### 2) 配置环境变量（可选）
```bash
cp /Users/anji/Desktop/A2A/.env.example /Users/anji/Desktop/A2A/backend/.env
# 编辑 /Users/anji/Desktop/A2A/backend/.env，填入你自己的 GOOGLE_API_KEY
# 可选：固定模型，不填则自动探测可用模型
# GOOGLE_MODEL=gemini-2.5-flash

# 或者临时导出
export GOOGLE_API_KEY="你的key"
# 可选：自定义数据库位置
export AGENTCIRCLE_DB="/Users/anji/Desktop/A2A/backend/agentcircle.db"
```

注意：当前版本已取消 `mock`，`GOOGLE_API_KEY` 未配置时，A2A 调用和群聊响应会直接报错。

### 3) 启动服务
```bash
./run_dev.sh
```

说明：`run_dev.sh` 会优先使用 conda 环境 `A2A`（如果存在），并自动读取 `/Users/anji/Desktop/A2A/backend/.env`。

### 4) 打开控制台
浏览器访问：
- [http://127.0.0.1:8000](http://127.0.0.1:8000)

## 运行测试
```bash
cd /Users/anji/Desktop/A2A/backend
pytest -q
```

## 你问的第 3 点是什么
之前我提的“身份体系先平台内 ID 还是 DID/链上”，意思是：
- 平台内 ID：实现快，适合 MVP
- DID/链上：去中心化程度更高，但复杂度更高

当前 MVP 采用的是**平台内唯一 ID**，适合先验证产品价值。

## 安全说明
你刚才发过 Google API Key。建议尽快在 Google Cloud 里**撤销并重建**，新 Key 只放在环境变量里，不要写入代码仓库。
