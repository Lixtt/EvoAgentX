# 完整工作流运行示例说明

## 文件说明

- `full_workflow_with_saving.py`: 完整的工作流运行脚本，包含所有中间产物的保存

## 快速开始

### 1. 环境准备

```bash
# 安装依赖
pip install evoagentx python-dotenv

# 设置环境变量（创建 .env 文件或导出）
export OPENAI_API_KEY="your-api-key"
export OPENAI_BASE_URL="https://api.openai.com/v1"  # 或你的 API 端点
```

### 2. 运行脚本

```bash
python examples/full_workflow_with_saving.py
```

### 3. 查看输出

脚本会在 `./data/full_workflow_demo/` 目录下创建以下结构：

```
data/full_workflow_demo/
├── storage.db                    # SQLite 数据库
├── index_cache/                  # RAG 索引缓存
└── executions/
    └── exec_YYYYMMDD_HHMMSS/     # 每次执行的记录
        ├── execution_report.json  # 执行报告
        ├── configs/
        │   ├── workflow_config.json
        │   └── agents_config.json
        ├── trajectory/
        │   ├── full_trajectory.json
        │   ├── messages.jsonl
        │   └── summary.json
        └── memory/
            ├── memory_mapping.json
            └── rag_index/        # RAG 索引文件
```

## 功能说明

### 1. 工作流生成
- 根据目标自动生成工作流图
- 包含节点、边、Agent 配置

### 2. 工作流执行
- 执行完整的工作流
- 记录所有执行轨迹

### 3. 中间产物保存
- ✅ 工作流配置（JSON + 数据库）
- ✅ Agent 配置（JSON + 数据库）
- ✅ 执行轨迹（JSON + JSONL）
- ✅ 执行摘要
- ✅ 记忆数据（数据库 + 向量索引）
- ✅ RAG 索引（文件 + 数据库）

### 4. 数据读取
脚本末尾包含数据读取示例（已注释），可以取消注释测试。

## 自定义配置

### 修改工作流目标

在脚本中修改：
```python
WORKFLOW_GOAL = "你的目标描述"
```

### 修改输出目录

```python
OUTPUT_BASE_DIR = Path("./your/custom/path")
```

### 修改 LLM 配置

```python
config = OpenAILLMConfig(
    model="your-model",
    openai_key="your-key",
    api_base="your-base-url",
    ...
)
```

### 禁用记忆功能

如果不需要记忆功能，可以注释掉相关代码：
```python
# memory_manager, long_term_memory = setup_memory(storage_handler, llm)
# memory_ids = await recorder.save_memory(workflow, memory_manager)
```

## 读取保存的数据

### Python 代码示例

```python
import json
from pathlib import Path
from evoagentx.workflow.workflow_graph import WorkFlowGraph

# 读取执行报告
exec_dir = Path("./data/full_workflow_demo/executions/exec_20241210_120000")
with open(exec_dir / "execution_report.json", "r") as f:
    report = json.load(f)

# 读取工作流配置
graph = WorkFlowGraph.from_file(str(exec_dir / "configs" / "workflow_config.json"))

# 读取轨迹（JSONL）
messages = []
with open(exec_dir / "trajectory" / "messages.jsonl", "r") as f:
    for line in f:
        messages.append(json.loads(line))
```

### 使用脚本中的读取函数

```python
from examples.full_workflow_with_saving import load_execution_data

# 读取执行数据
data = load_execution_data("exec_20241210_120000")
```

## 数据库查询

### 使用 SQLite 命令行工具

```bash
sqlite3 ./data/full_workflow_demo/storage.db

# 查看所有表
.tables

# 查看工作流
SELECT name, date FROM workflow;

# 查看记忆
SELECT memory_id, content, date FROM memory LIMIT 10;

# 查看 Agent
SELECT name, date FROM agent;
```

### 使用 Python

```python
from evoagentx.storages.base import StorageHandler
from evoagentx.storages.storages_config import StoreConfig, DBConfig

storage_config = StoreConfig(
    dbConfig=DBConfig(db_name="sqlite", path="./data/full_workflow_demo/storage.db")
)
storage_handler = StorageHandler(storageConfig=storage_config)

# 加载所有数据
all_data = storage_handler.load()

# 查看工作流
workflows = all_data.get("workflow", [])
for wf in workflows:
    print(f"工作流: {wf['name']}, 日期: {wf['date']}")

# 查看记忆
memories = all_data.get("memory", [])
for mem in memories[:5]:
    print(f"记忆 ID: {mem['memory_id']}, 内容: {mem['content'][:50]}...")
```

## 常见问题

### 1. API Key 错误
确保设置了正确的环境变量或直接在代码中配置。

### 2. 数据库锁定
如果数据库文件被锁定，确保没有其他进程在使用。

### 3. 记忆保存失败
如果使用向量索引但未配置 embedding 模型，记忆保存可能会失败。可以禁用向量存储或配置正确的 embedding 模型。

### 4. 文件权限错误
确保输出目录有写入权限。

## 扩展功能

### 添加实时状态监控

```python
# 在执行过程中添加状态回调
def status_callback(message, **kwargs):
    print(f"[{message.timestamp}] {message.agent}: {message.action}")

# 在 WorkFlow 执行前注册回调
# （需要修改 WorkFlow 代码以支持回调）
```

### 添加 WebSocket 推送

参考 `EvoAgentX_Frontend_API_Documentation.md` 中的 WebSocket 示例。

### 批量执行

```python
goals = ["目标1", "目标2", "目标3"]
for goal in goals:
    # 修改 WORKFLOW_GOAL
    # 运行主流程
    asyncio.run(main())
```

## 性能优化建议

1. **大量执行时**：考虑使用 PostgreSQL 替代 SQLite
2. **大量记忆时**：使用向量索引加速检索
3. **长时间运行**：定期清理旧的执行记录
4. **并发执行**：使用异步执行，注意数据库锁定

## 相关文档

- `EvoAgentX_Frontend_API_Documentation.md`: 前端开发接口文档
- `EvoAgentX_Deep_Dive.md`: 框架深度技术解析

