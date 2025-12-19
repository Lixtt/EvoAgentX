# EvoAgentX 前端实时界面开发接口文档

本文档面向需要开发前端实时界面的开发者，详细说明如何保存和读取 EvoAgentX 框架运行过程中产生的所有中间产物，包括执行轨迹、记忆、工作流配置、优化过程等。

---

## 目录

1. [核心概念](#核心概念)
2. [存储配置](#存储配置)
3. [执行轨迹保存与读取](#执行轨迹保存与读取)
4. [记忆管理接口](#记忆管理接口)
5. [工作流配置保存与读取](#工作流配置保存与读取)
6. [优化过程数据保存](#优化过程数据保存)
7. [实时状态获取](#实时状态获取)
8. [工具文件管理](#工具文件管理)
9. [RAG 索引管理](#rag-索引管理)
10. [完整示例](#完整示例)

---

## 核心概念

### 中间产物分类

EvoAgentX 运行过程中会产生以下类型的中间产物：

| 类型 | 说明 | 默认保存 | 存储位置 |
|------|------|---------|---------|
| **执行轨迹** | Message 序列、执行数据、任务历史 | ❌ 仅内存 | Environment 对象 |
| **工作流配置** | WorkFlowGraph 结构（节点/边/Agent） | ❌ 需手动保存 | JSON 文件或数据库 |
| **记忆数据** | 长期记忆、历史记录 | ✅ 可选 | SQLite/向量库/图库 |
| **优化过程** | 优化器中间产物（经验池/种群/评估结果） | ✅ 部分 | 文件系统 |
| **工具文件** | 工具执行产生的文件 | ✅ 可选 | `./workplace/` 目录 |
| **RAG 索引** | 向量索引、图索引元数据 | ✅ 可选 | SQLite/向量库/图库 |

### 存储后端

框架支持多种存储后端：

- **数据库存储**：SQLite（默认）、PostgreSQL（需配置）
- **向量存储**：FAISS（内存，需扩展持久化）、Qdrant（需配置）
- **图存储**：Neo4j（需配置）
- **文件存储**：本地文件系统、Supabase Storage（需配置）

---

## 存储配置

### 1. 初始化 StorageHandler

```python
from evoagentx.storages.base import StorageHandler
from evoagentx.storages.storages_config import StoreConfig, DBConfig, VectorStoreConfig, GraphStoreConfig

# 配置 SQLite 数据库
db_config = DBConfig(
    db_name="sqlite",
    path="./data/evoagentx.db"  # 数据库文件路径
)

# 配置向量存储（可选）
vector_config = VectorStoreConfig(
    vector_name="faiss",
    dimensions=1536,  # 与 embedding 模型维度一致
    index_type="flat_l2"
)

# 配置图存储（可选，用于 Graph RAG）
graph_config = GraphStoreConfig(
    graph_name="neo4j",
    uri="bolt://localhost:7687",
    username="neo4j",
    password="your_password",
    database="neo4j"
)

# 创建存储配置
storage_config = StoreConfig(
    dbConfig=db_config,
    vectorConfig=vector_config,  # 可选
    graphConfig=graph_config,    # 可选
    path="./data/index_cache"     # 索引缓存目录
)

# 初始化 StorageHandler
storage_handler = StorageHandler(storageConfig=storage_config)
```

### 2. 数据库表结构

StorageHandler 会自动创建以下表：

- **`agent`**：Agent 配置（name, content, date）
- **`workflow`**：工作流配置（name, content, date）
- **`memory`**：长期记忆（memory_id, content, date, key_words, entity_content, embedding）
- **`history`**：记忆变更历史（memory_id, old_memory, new_memory, event, created_at, updated_at）
- **`indexing`**：RAG 索引元数据（corpus_id, content, date, metadata）

---

## 执行轨迹保存与读取

### 1. 保存执行轨迹

执行轨迹默认只存在于内存（`Environment` 对象），需要手动保存。

#### 方法 1：保存整个 Environment

```python
from evoagentx.workflow.workflow import WorkFlow
from evoagentx.workflow.environment import Environment
import json

# 执行工作流
workflow = WorkFlow(graph=graph, llm=llm)
result = workflow.execute(inputs={"goal": "..."})

# 获取执行环境
env = workflow.environment

# 保存轨迹为 JSON
trajectory_data = {
    "workflow_id": workflow.workflow_id,
    "goal": graph.goal,
    "trajectory": [
        {
            "message": step.message.to_dict(),
            "status": step.status.value,
            "error": step.error
        }
        for step in env.trajectory
    ],
    "task_execution_history": env.task_execution_history,
    "execution_data": env.execution_data
}

# 保存到文件
with open(f"./data/trajectories/{workflow.workflow_id}.json", "w", encoding="utf-8") as f:
    json.dump(trajectory_data, f, indent=2, ensure_ascii=False, default=str)

# 或保存到数据库（需要自定义表结构）
# storage_handler.save({
#     "trajectory": [trajectory_data]
# })
```

#### 方法 2：实时保存每个 Message

```python
from evoagentx.core.message import Message
from evoagentx.workflow.environment import Environment

class TrajectorySaver:
    def __init__(self, storage_handler: StorageHandler, workflow_id: str):
        self.storage_handler = storage_handler
        self.workflow_id = workflow_id
        self.messages = []
    
    def on_message(self, message: Message):
        """在 Message 产生时立即保存"""
        msg_data = {
            "workflow_id": self.workflow_id,
            "message_id": message.message_id,
            "timestamp": message.timestamp,
            "agent": message.agent,
            "action": message.action,
            "msg_type": message.msg_type.value if message.msg_type else None,
            "wf_goal": message.wf_goal,
            "wf_task": message.wf_task,
            "content": str(message.content),
            "prompt": message.prompt,
            "next_actions": message.next_actions
        }
        self.messages.append(msg_data)
        
        # 可以实时写入数据库或文件
        # self._save_to_db(msg_data)
    
    def save_batch(self):
        """批量保存所有消息"""
        with open(f"./data/trajectories/{self.workflow_id}_messages.jsonl", "w", encoding="utf-8") as f:
            for msg in self.messages:
                f.write(json.dumps(msg, ensure_ascii=False) + "\n")

# 使用示例：在工作流执行过程中拦截 Message
trajectory_saver = TrajectorySaver(storage_handler, workflow.workflow_id)

# 需要修改 WorkFlow 代码，在 Environment.update() 后调用
# trajectory_saver.on_message(message)
```

### 2. 读取执行轨迹

```python
import json

# 从文件读取
with open(f"./data/trajectories/{workflow_id}.json", "r", encoding="utf-8") as f:
    trajectory_data = json.load(f)

# 从 JSONL 读取
messages = []
with open(f"./data/trajectories/{workflow_id}_messages.jsonl", "r", encoding="utf-8") as f:
    for line in f:
        messages.append(json.loads(line))

# 重建 Message 对象
from evoagentx.core.message import Message, MessageType

reconstructed_messages = []
for msg_data in messages:
    msg = Message(
        content=msg_data["content"],
        agent=msg_data.get("agent"),
        action=msg_data.get("action"),
        msg_type=MessageType(msg_data["msg_type"]) if msg_data.get("msg_type") else None,
        wf_goal=msg_data.get("wf_goal"),
        wf_task=msg_data.get("wf_task"),
        timestamp=msg_data.get("timestamp"),
        prompt=msg_data.get("prompt"),
        next_actions=msg_data.get("next_actions")
    )
    reconstructed_messages.append(msg)
```

---

## 记忆管理接口

### 1. 保存记忆

```python
from evoagentx.memory.long_term_memory import LongTermMemory
from evoagentx.memory.memory_manager import MemoryManager
from evoagentx.rag.rag_config import RAGConfig, IndexConfig, EmbeddingConfig, RetrievalConfig
from evoagentx.core.message import Message, MessageType

# 配置 RAG
rag_config = RAGConfig(
    embedding=EmbeddingConfig(
        provider="openai",
        model_name="text-embedding-3-small",
        dimensions=1536
    ),
    index=IndexConfig(
        index_type="vector"  # 或 "graph"
    ),
    retrieval=RetrievalConfig(
        retrivel_type="vector",
        top_k=5
    )
)

# 创建长期记忆
long_term_memory = LongTermMemory(
    storage_handler=storage_handler,
    rag_config=rag_config,
    memory_table="memory"
)

# 创建记忆管理器
memory_manager = MemoryManager(
    memory=long_term_memory,
    llm=llm,  # 可选，用于 LLM 辅助决策
    use_llm_management=True
)

# 添加记忆
messages_to_save = [
    Message(content="用户喜欢使用 Python 进行数据分析", msg_type=MessageType.REQUEST),
    Message(content="项目使用 FastAPI 框架", msg_type=MessageType.REQUEST)
]

memory_ids = await memory_manager.handle_memory(
    action="add",
    data=messages_to_save
)

# 记忆会自动保存到：
# 1. SQLite memory 表
# 2. 向量索引（FAISS/向量库）
# 3. 图索引（如果使用 Graph RAG）
```

### 2. 读取记忆

```python
# 搜索记忆
results = await memory_manager.handle_memory(
    action="search",
    user_prompt="用户的技术栈偏好",
    top_k=5
)

# results 是 List[Tuple[Message, str]]，每个元组包含 (Message, memory_id)

# 根据 memory_id 获取记忆
memory_ids = ["id1", "id2"]
memories = await memory_manager.handle_memory(
    action="get",
    data=memory_ids
)

# 从数据库直接读取
memory_data = storage_handler.load_memory(memory_id="id1", table="memory")
```

### 3. 更新/删除记忆

```python
# 更新记忆
update_result = await memory_manager.handle_memory(
    action="update",
    data=[("memory_id", Message(content="更新后的内容"))]
)

# 删除记忆
delete_result = await memory_manager.handle_memory(
    action="delete",
    data=["memory_id1", "memory_id2"]
)

# 清空所有记忆
await memory_manager.handle_memory(action="clear")
```

### 4. 保存/加载记忆索引

```python
# 保存所有记忆和索引到数据库
long_term_memory.save()

# 或保存到文件
long_term_memory.save(save_path="./data/memory_export")

# 加载记忆和索引
memory_ids = long_term_memory.load()  # 从数据库加载
# 或
memory_ids = long_term_memory.load(save_path="./data/memory_export")  # 从文件加载
```

---

## 工作流配置保存与读取

### 1. 保存工作流配置

```python
from evoagentx.workflow.workflow_graph import WorkFlowGraph

# 方法 1：保存为 JSON 文件
graph.save_module("./data/workflows/my_workflow.json")

# 方法 2：保存到数据库
workflow_data = {
    "name": graph.goal,  # 使用 goal 作为 name
    "content": graph.get_config(),  # 获取完整配置
    "date": datetime.now().isoformat()
}
storage_handler.save_workflow(workflow_data, table="workflow")

# 方法 3：保存为 YAML（需要自定义）
import yaml
with open("./data/workflows/my_workflow.yaml", "w", encoding="utf-8") as f:
    yaml.dump(graph.get_config(), f, allow_unicode=True)
```

### 2. 读取工作流配置

```python
# 从文件加载
graph = WorkFlowGraph.from_file("./data/workflows/my_workflow.json")

# 从数据库加载
workflow_data = storage_handler.load_workflow(workflow_id="workflow_name", table="workflow")
graph = WorkFlowGraph.from_dict(workflow_data["content"])

# 从字典创建
graph = WorkFlowGraph.from_dict(workflow_config_dict)
```

### 3. 保存 Agent 配置

```python
from evoagentx.agents.agent import Agent

# 保存单个 Agent
agent_data = {
    "name": agent.name,
    "content": agent.get_config(),  # Agent 的完整配置
    "date": datetime.now().isoformat()
}
storage_handler.save_agent(agent_data, table="agent")

# 批量保存工作流中的所有 Agent
for node in graph.nodes:
    for agent_dict in node.agents:
        if isinstance(agent_dict, dict):
            agent_data = {
                "name": agent_dict["name"],
                "content": agent_dict,
                "date": datetime.now().isoformat()
            }
            storage_handler.save_agent(agent_data, table="agent")
```

---

## 优化过程数据保存

### 1. AFlow 优化器数据

AFlow 优化器会自动保存以下文件：

```
optimized_path/
├── round_0/
│   ├── graph.py
│   ├── prompt.py
│   └── experience.json
├── round_1/
│   ├── graph.py
│   ├── prompt.py
│   ├── experience.json
│   └── log.json
├── results.json          # 所有轮次的评估结果
└── processed_experience.json  # 处理后的经验池
```

**读取接口：**

```python
from evoagentx.optimizers.aflow_optimizer import AFlowOptimizer
from evoagentx.utils.aflow_utils.data_utils import DataUtils
from evoagentx.utils.aflow_utils.experience_utils import ExperienceUtils
import json

# 读取评估结果
data_utils = DataUtils(root_path="./optimized_path")
results = data_utils.load_results("./optimized_path")

# 读取经验池
experience_utils = ExperienceUtils(root_path="./optimized_path")
processed_experience = experience_utils.load_experience()

# 读取特定轮次的日志
log_data = data_utils.load_log(cur_round=1, path="./optimized_path/round_1/log.json")
```

### 2. EvoPrompt 优化器数据

EvoPrompt 优化器（`enable_logging=True` 时）会保存：

```
node_evolution_logs_Evoprompt_<model>_<task>_<timestamp>/
├── generation_00_evolution.csv
├── generation_01_evolution.csv
├── combo_evaluation_gen_00.csv
├── optimization_summary_evoprompt.csv
├── best_config.json
├── performance_summary_OVERALL.png
└── individual_plots/
    ├── performance_plot_<metric1>.png
    └── performance_plot_<metric2>.png
```

**读取接口：**

```python
from evoagentx.optimizers.evoprompt_optimizer import EvopromptOptimizer
import json
import pandas as pd

# 读取最佳配置
with open("./logs/best_config.json", "r", encoding="utf-8") as f:
    best_config = json.load(f)

# 读取优化摘要
summary_df = pd.read_csv("./logs/optimization_summary_evoprompt.csv")

# 读取某代种群数据
generation_df = pd.read_csv("./logs/generation_00_evolution.csv")
```

### 3. TextGrad/MIPRO/SEW 优化器

这些优化器只保存最终的工作流配置：

```python
# TextGrad
textgrad_optimizer.save("./data/optimized/textgrad_workflow.json")

# MIPRO
mipro_optimizer.save("./data/optimized/mipro_workflow.json")

# SEW
sew_optimizer.save("./data/optimized/sew_workflow.json")
```

---

## 实时状态获取

### 1. 获取当前执行状态

```python
from evoagentx.workflow.workflow import WorkFlow

# 执行工作流（异步）
async def execute_with_status(workflow: WorkFlow, inputs: dict):
    # 可以通过 workflow.environment 实时获取状态
    status = {
        "workflow_id": workflow.workflow_id,
        "is_complete": workflow.graph.is_complete,
        "current_tasks": [node.name for node in workflow.graph.next()],
        "completed_tasks": workflow.environment.task_execution_history,
        "execution_data": workflow.environment.execution_data,
        "trajectory_length": len(workflow.environment.trajectory)
    }
    return status

# 轮询获取状态（前端可以定期调用）
def get_workflow_status(workflow: WorkFlow) -> dict:
    return {
        "workflow_id": workflow.workflow_id,
        "is_complete": workflow.graph.is_complete,
        "completed_tasks": workflow.environment.task_execution_history,
        "last_message": str(workflow.environment.trajectory[-1].message) if workflow.environment.trajectory else None,
        "execution_data": workflow.environment.execution_data
    }
```

### 2. 使用回调机制（需要扩展）

框架提供了 `CallbackManager`，可以扩展用于实时通知：

```python
from evoagentx.core.callbacks import Callback, callback_manager

class ExecutionStatusCallback(Callback):
    def __init__(self, websocket=None):
        self.websocket = websocket
    
    def run(self, message, workflow_id, **kwargs):
        """在每次 Message 产生时调用"""
        status = {
            "workflow_id": workflow_id,
            "message": message.to_dict(),
            "timestamp": message.timestamp
        }
        # 发送到前端（WebSocket）
        if self.websocket:
            asyncio.create_task(self.websocket.send_json(status))

# 注册回调（需要在 WorkFlow 执行前注册）
callback_manager.set_callback("execution_status", ExecutionStatusCallback(websocket))
```

### 3. 获取节点状态

```python
def get_node_statuses(graph: WorkFlowGraph) -> dict:
    """获取所有节点的执行状态"""
    statuses = {}
    for node in graph.nodes:
        statuses[node.name] = {
            "name": node.name,
            "status": node.status.value if node.status else "pending",
            "is_complete": node.is_complete,
            "inputs": [inp.name for inp in node.inputs],
            "outputs": [out.name for out in node.outputs]
        }
    return statuses
```

---

## 工具文件管理

### 1. 配置工具存储路径

```python
from evoagentx.tools.storage_handler import LocalStorageHandler

# 为不同工具配置存储路径
cmd_storage = LocalStorageHandler(base_path="./workplace/cmd")
python_storage = LocalStorageHandler(base_path="./workplace/python")
docker_storage = LocalStorageHandler(base_path="./workplace/docker")
file_storage = LocalStorageHandler(base_path="./workplace/storage")

# 在工具初始化时传入
from evoagentx.tools.cmd_toolkit import CMDToolkit
cmd_tool = CMDToolkit(storage_handler=cmd_storage)
```

### 2. 读取工具生成的文件

```python
# 列出所有文件
files = cmd_storage.list(path="./workplace/cmd", max_depth=3)

# 读取文件
file_content = cmd_storage.read("output.txt")

# 检查文件是否存在
exists = cmd_storage.exists("output.txt")
```

### 3. 保存工具执行结果

工具会自动保存文件，也可以通过 StorageHandler 手动保存：

```python
# 保存文本文件
cmd_storage.save("result.txt", "执行结果内容")

# 保存 JSON
import json
data = {"result": "success", "output": "..."}
cmd_storage.save("result.json", json.dumps(data, ensure_ascii=False))

# 保存图片（如果工具生成图片）
# image_storage.save("output.png", image_bytes)
```

---

## RAG 索引管理

### 1. 保存 RAG 索引

```python
from evoagentx.rag.rag import RAGEngine

# 创建 RAG 引擎
rag_engine = RAGEngine(config=rag_config, storage_handler=storage_handler)

# 添加文档并构建索引
corpus = rag_engine.read(file_paths=["./documents/"], corpus_id="my_corpus")
chunk_ids = rag_engine.add(index_type="vector", nodes=corpus, corpus_id="my_corpus")

# 保存索引到数据库
rag_engine.save(corpus_id="my_corpus", index_type="vector", table="indexing")

# 或保存到文件
rag_engine.save(
    output_path="./data/rag_indices/my_corpus",
    corpus_id="my_corpus",
    index_type="vector"
)
```

### 2. 读取 RAG 索引

```python
# 从数据库加载
rag_engine.load(corpus_id="my_corpus", index_type="vector", table="indexing")

# 从文件加载
rag_engine.load(
    source="./data/rag_indices/my_corpus",
    corpus_id="my_corpus",
    index_type="vector"
)
```

### 3. 查询 RAG 索引

```python
from evoagentx.rag.schema import Query

# 构建查询
query = Query(
    query_str="用户的技术栈偏好",
    top_k=5,
    metadata_filters={"wf_goal": "数据分析"}
)

# 执行查询
results = await rag_engine.query_async(query, corpus_id="my_corpus")

# results 包含：
# - corpus: 匹配的文档块
# - scores: 相似度分数
# - metadata: 元数据
```

---

## 完整示例

### 示例：保存完整执行流程的所有中间产物

```python
import asyncio
import json
from datetime import datetime
from pathlib import Path
from evoagentx.workflow.workflow import WorkFlow
from evoagentx.workflow.workflow_generator import WorkFlowGenerator
from evoagentx.storages.base import StorageHandler
from evoagentx.storages.storages_config import StoreConfig, DBConfig
from evoagentx.memory.long_term_memory import LongTermMemory
from evoagentx.memory.memory_manager import MemoryManager
from evoagentx.rag.rag_config import RAGConfig, IndexConfig, EmbeddingConfig, RetrievalConfig

class ExecutionRecorder:
    """记录工作流执行的所有中间产物"""
    
    def __init__(self, base_dir: str = "./data/executions"):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        
        # 初始化存储
        storage_config = StoreConfig(
            dbConfig=DBConfig(db_name="sqlite", path=str(self.base_dir / "storage.db"))
        )
        self.storage_handler = StorageHandler(storageConfig=storage_config)
        
        # 初始化记忆
        rag_config = RAGConfig(
            embedding=EmbeddingConfig(provider="openai", model_name="text-embedding-3-small"),
            index=IndexConfig(index_type="vector"),
            retrieval=RetrievalConfig(retrivel_type="vector", top_k=5)
        )
        self.memory = LongTermMemory(
            storage_handler=self.storage_handler,
            rag_config=rag_config
        )
        self.memory_manager = MemoryManager(memory=self.memory)
    
    async def record_execution(self, workflow: WorkFlow, inputs: dict):
        """记录一次完整的执行"""
        execution_id = workflow.workflow_id
        exec_dir = self.base_dir / execution_id
        exec_dir.mkdir(exist_ok=True)
        
        # 1. 保存工作流配置
        workflow_config_path = exec_dir / "workflow_config.json"
        workflow.graph.save_module(str(workflow_config_path))
        
        # 保存到数据库
        self.storage_handler.save_workflow({
            "name": execution_id,
            "content": workflow.graph.get_config(),
            "date": datetime.now().isoformat()
        })
        
        # 2. 执行工作流
        result = await workflow.async_execute(inputs=inputs)
        
        # 3. 保存执行轨迹
        trajectory_data = {
            "execution_id": execution_id,
            "goal": workflow.graph.goal,
            "inputs": inputs,
            "result": result,
            "trajectory": [
                {
                    "message": step.message.to_dict(),
                    "status": step.status.value,
                    "error": step.error
                }
                for step in workflow.environment.trajectory
            ],
            "task_execution_history": workflow.environment.task_execution_history,
            "execution_data": workflow.environment.execution_data,
            "timestamp": datetime.now().isoformat()
        }
        
        trajectory_path = exec_dir / "trajectory.json"
        with open(trajectory_path, "w", encoding="utf-8") as f:
            json.dump(trajectory_data, f, indent=2, ensure_ascii=False, default=str)
        
        # 4. 保存重要消息到记忆
        important_messages = [
            step.message for step in workflow.environment.trajectory
            if step.message.msg_type.value in ["response", "command"]
        ]
        if important_messages:
            memory_ids = await self.memory_manager.handle_memory(
                action="add",
                data=important_messages
            )
            trajectory_data["memory_ids"] = memory_ids
        
        # 5. 保存节点状态
        node_states = {}
        for node in workflow.graph.nodes:
            node_states[node.name] = {
                "status": node.status.value if node.status else "pending",
                "is_complete": node.is_complete
            }
        trajectory_data["node_states"] = node_states
        
        # 更新轨迹文件
        with open(trajectory_path, "w", encoding="utf-8") as f:
            json.dump(trajectory_data, f, indent=2, ensure_ascii=False, default=str)
        
        return {
            "execution_id": execution_id,
            "result": result,
            "trajectory_path": str(trajectory_path),
            "workflow_config_path": str(workflow_config_path)
        }
    
    def load_execution(self, execution_id: str) -> dict:
        """加载已保存的执行记录"""
        exec_dir = self.base_dir / execution_id
        
        # 加载轨迹
        with open(exec_dir / "trajectory.json", "r", encoding="utf-8") as f:
            trajectory_data = json.load(f)
        
        # 加载工作流配置
        from evoagentx.workflow.workflow_graph import WorkFlowGraph
        graph = WorkFlowGraph.from_file(str(exec_dir / "workflow_config.json"))
        
        return {
            "execution_id": execution_id,
            "trajectory": trajectory_data,
            "graph": graph
        }

# 使用示例
async def main():
    recorder = ExecutionRecorder(base_dir="./data/executions")
    
    # 生成工作流
    generator = WorkFlowGenerator(llm=llm)
    graph = generator.generate_workflow(goal="分析用户数据并生成报告")
    
    # 创建工作流
    workflow = WorkFlow(graph=graph, llm=llm)
    
    # 执行并记录
    execution_info = await recorder.record_execution(
        workflow=workflow,
        inputs={"user_id": "12345"}
    )
    
    print(f"执行完成，记录保存在: {execution_info['trajectory_path']}")
    
    # 加载记录
    loaded = recorder.load_execution(execution_info["execution_id"])
    print(f"加载了 {len(loaded['trajectory']['trajectory'])} 条消息")

if __name__ == "__main__":
    asyncio.run(main())
```

---

## API 接口设计建议

### RESTful API 端点

基于现有 FastAPI 应用，建议添加以下端点：

```python
# 执行轨迹相关
GET  /api/executions/{execution_id}/trajectory     # 获取执行轨迹
POST /api/executions/{execution_id}/trajectory    # 保存执行轨迹
GET  /api/executions/{execution_id}/messages       # 获取消息列表（分页）

# 记忆相关
GET  /api/memories                                  # 搜索记忆
POST /api/memories                                  # 添加记忆
PUT  /api/memories/{memory_id}                     # 更新记忆
DELETE /api/memories/{memory_id}                   # 删除记忆

# 工作流配置
GET  /api/workflows/{workflow_id}/config           # 获取配置
POST /api/workflows/{workflow_id}/config           # 保存配置
GET  /api/workflows/{workflow_id}/export           # 导出为 JSON/YAML

# 实时状态
GET  /api/executions/{execution_id}/status         # 获取当前状态
WS   /api/executions/{execution_id}/stream         # WebSocket 实时流
```

### WebSocket 实时推送

```python
from fastapi import WebSocket
import json

@app.websocket("/api/executions/{execution_id}/stream")
async def execution_stream(websocket: WebSocket, execution_id: str):
    await websocket.accept()
    
    # 注册回调
    callback = ExecutionStatusCallback(websocket)
    callback_manager.set_callback(f"execution_{execution_id}", callback)
    
    try:
        while True:
            # 保持连接
            await websocket.receive_text()
    except:
        callback_manager.clear_callback(f"execution_{execution_id}")
```

---

## 总结

### 关键要点

1. **执行轨迹**：默认不保存，需要手动调用 `Environment` 的序列化方法
2. **工作流配置**：使用 `save_module()` 保存为 JSON，或保存到数据库
3. **记忆数据**：通过 `MemoryManager` 自动保存到数据库和向量库
4. **优化过程**：AFlow/EvoPrompt 会自动保存文件，其他优化器只保存最终结果
5. **工具文件**：通过 `StorageHandler` 管理，默认保存在 `./workplace/` 目录
6. **RAG 索引**：通过 `RAGEngine.save/load` 管理，可保存到数据库或文件

### 最佳实践

1. **统一存储路径**：建议所有数据保存在 `./data/` 目录下，按类型分类
2. **定期备份**：SQLite 数据库和重要文件应定期备份
3. **实时保存**：对于长时间运行的工作流，建议实时保存轨迹
4. **索引优化**：大量记忆数据时，使用向量索引加速检索
5. **清理策略**：定期清理旧的执行记录和临时文件

---

## 附录：数据格式参考

### Message 格式

```json
{
  "message_id": "uuid",
  "timestamp": "2024-01-01 12:00:00",
  "agent": "AgentName",
  "action": "action_name",
  "msg_type": "response",
  "wf_goal": "工作流目标",
  "wf_task": "任务名称",
  "content": "消息内容",
  "prompt": "使用的提示词",
  "next_actions": ["action1", "action2"]
}
```

### WorkFlowGraph 配置格式

```json
{
  "goal": "工作流目标",
  "nodes": [
    {
      "name": "task1",
      "description": "任务描述",
      "inputs": [{"name": "input1", "type": "str", "required": true}],
      "outputs": [{"name": "output1", "type": "str", "required": true}],
      "agents": [{"name": "agent1", "prompt": "...", ...}]
    }
  ],
  "edges": [
    {"source": "task1", "target": "task2", "priority": 0}
  ]
}
```

---

**文档版本**：v1.0  
**最后更新**：2024-12-10  
**维护者**：EvoAgentX Team

