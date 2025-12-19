"""
完整的 EvoAgentX 工作流运行示例，包含所有中间产物的保存

此脚本演示：
1. 工作流生成
2. 工作流执行
3. 保存执行轨迹
4. 保存工作流配置
5. 保存记忆数据
6. 保存工具产生的文件
7. 读取已保存的数据

运行前请确保：
1. 已设置环境变量 OPENAI_API_KEY 和 OPENAI_BASE_URL（或修改为其他 LLM 配置）
2. 已安装所需依赖：pip install evoagentx python-dotenv
"""

import os
import json
import asyncio
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

from evoagentx.models import OpenAILLMConfig, OpenAILLM
from evoagentx.workflow import WorkFlowGenerator, WorkFlowGraph, WorkFlow
from evoagentx.agents import AgentManager
from evoagentx.storages.base import StorageHandler
from evoagentx.storages.storages_config import StoreConfig, DBConfig, VectorStoreConfig
from evoagentx.memory.long_term_memory import LongTermMemory
from evoagentx.memory.memory_manager import MemoryManager
from evoagentx.rag.rag_config import (
    RAGConfig,
    IndexConfig,
    EmbeddingConfig,
    RetrievalConfig,
)
from evoagentx.core.message import Message, MessageType
from evoagentx.core.logging import logger

# 加载环境变量
load_dotenv()

# ==================== 配置区域 ====================

# 输出目录配置
OUTPUT_BASE_DIR = Path("./data/full_workflow_demo")
OUTPUT_BASE_DIR.mkdir(parents=True, exist_ok=True)

# LLM 配置
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL")

# 工作流目标
WORKFLOW_GOAL = "分析用户输入的一段文本，提取关键信息并生成摘要"

# ==================== 初始化组件 ====================


def setup_llm():
    """初始化 LLM"""
    config = OpenAILLMConfig(
        model="deepseek-chat",
        openai_key=OPENAI_API_KEY,
        api_base=OPENAI_BASE_URL,
        stream=False,
        output_response=True,
        max_tokens=4096,
    )
    return OpenAILLM(config=config)


def setup_storage():
    """初始化存储系统"""
    # 数据库配置
    db_config = DBConfig(db_name="sqlite", path=str(OUTPUT_BASE_DIR / "storage.db"))

    # 向量存储配置（可选）
    vector_config = VectorStoreConfig(
        vector_name="faiss", dimensions=1536, index_type="flat_l2"
    )

    # 存储配置
    storage_config = StoreConfig(
        dbConfig=db_config,
        vectorConfig=vector_config,
        path=str(OUTPUT_BASE_DIR / "index_cache"),
    )

    storage_handler = StorageHandler(storageConfig=storage_config)
    logger.info(f"存储系统已初始化，数据库路径: {storage_config.dbConfig.path}")
    return storage_handler


def setup_memory(storage_handler, llm):
    """初始化记忆系统"""
    # RAG 配置
    rag_config = RAGConfig(
        embedding=EmbeddingConfig(
            provider="openai", model_name="text-embedding-3-small", dimensions=1536
        ),
        index=IndexConfig(index_type="vector"),
        retrieval=RetrievalConfig(retrivel_type="vector", top_k=5),
    )

    # 创建长期记忆
    long_term_memory = LongTermMemory(
        storage_handler=storage_handler, rag_config=rag_config, memory_table="memory"
    )

    # 创建记忆管理器
    memory_manager = MemoryManager(
        memory=long_term_memory, llm=llm, use_llm_management=True
    )

    logger.info("记忆系统已初始化")
    return memory_manager, long_term_memory


# ==================== 执行记录器 ====================


class ExecutionRecorder:
    """记录工作流执行的所有中间产物"""

    def __init__(self, execution_id: str, storage_handler: StorageHandler):
        self.execution_id = execution_id
        self.storage_handler = storage_handler
        self.exec_dir = OUTPUT_BASE_DIR / "executions" / execution_id
        self.exec_dir.mkdir(parents=True, exist_ok=True)

        # 创建子目录
        (self.exec_dir / "trajectory").mkdir(exist_ok=True)
        (self.exec_dir / "configs").mkdir(exist_ok=True)
        (self.exec_dir / "memory").mkdir(exist_ok=True)
        (self.exec_dir / "tools").mkdir(exist_ok=True)

        logger.info(f"执行记录器已初始化，输出目录: {self.exec_dir}")

    def save_workflow_config(self, graph: WorkFlowGraph):
        """保存工作流配置"""
        # 保存为 JSON
        config_path = self.exec_dir / "configs" / "workflow_config.json"
        graph.save_module(str(config_path))
        logger.info(f"✓ 工作流配置已保存: {config_path}")

        # 保存到数据库
        try:
            workflow_data = {
                "name": self.execution_id,
                "content": graph.get_config(),
                "date": datetime.now().isoformat(),
            }
            self.storage_handler.save_workflow(workflow_data, table="workflow")
            logger.info("✓ 工作流配置已保存到数据库")
        except Exception as e:
            logger.warning(f"保存到数据库失败: {e}")

        return config_path

    def save_agents_config(self, graph: WorkFlowGraph):
        """保存所有 Agent 配置"""
        agents_data = []
        for node in graph.nodes:
            for agent_dict in node.agents or []:
                if isinstance(agent_dict, dict):
                    agent_data = {
                        "name": agent_dict.get("name", "unknown"),
                        "content": agent_dict,
                        "date": datetime.now().isoformat(),
                    }
                    agents_data.append(agent_data)

                    # 保存到数据库
                    try:
                        self.storage_handler.save_agent(agent_data, table="agent")
                    except Exception as e:
                        logger.warning(f"保存 Agent {agent_data['name']} 失败: {e}")

        # 保存为 JSON 文件
        agents_path = self.exec_dir / "configs" / "agents_config.json"
        with open(agents_path, "w", encoding="utf-8") as f:
            json.dump(agents_data, f, indent=2, ensure_ascii=False, default=str)
        logger.info(f"✓ Agent 配置已保存: {agents_path} (共 {len(agents_data)} 个)")

        return agents_path

    def save_trajectory(self, workflow: WorkFlow):
        """保存执行轨迹"""
        env = workflow.environment

        # 完整的轨迹数据
        trajectory_data = {
            "execution_id": self.execution_id,
            "workflow_id": workflow.workflow_id,
            "goal": workflow.graph.goal,
            "start_time": datetime.now().isoformat(),
            "trajectory": [
                {
                    "step_index": idx,
                    "message": {
                        "message_id": step.message.message_id,
                        "timestamp": step.message.timestamp,
                        "agent": step.message.agent,
                        "action": step.message.action,
                        "msg_type": (
                            step.message.msg_type.value
                            if step.message.msg_type
                            else None
                        ),
                        "wf_goal": step.message.wf_goal,
                        "wf_task": step.message.wf_task,
                        "wf_task_desc": step.message.wf_task_desc,
                        "content": (
                            str(step.message.content)[:500] + "..."
                            if len(str(step.message.content)) > 500
                            else str(step.message.content)
                        ),
                        "prompt": (
                            step.message.prompt[:200] + "..."
                            if step.message.prompt and len(step.message.prompt) > 200
                            else step.message.prompt
                        ),
                        "next_actions": step.message.next_actions,
                    },
                    "status": step.status.value,
                    "error": step.error,
                }
                for idx, step in enumerate(env.trajectory)
            ],
            "task_execution_history": env.task_execution_history,
            "execution_data": env.execution_data,
            "node_states": {
                node.name: {
                    "status": node.status.value if node.status else "pending",
                    "is_complete": node.is_complete,
                    "inputs": [inp.name for inp in node.inputs],
                    "outputs": [out.name for out in node.outputs],
                }
                for node in workflow.graph.nodes
            },
        }

        # 保存完整轨迹
        trajectory_path = self.exec_dir / "trajectory" / "full_trajectory.json"
        with open(trajectory_path, "w", encoding="utf-8") as f:
            json.dump(trajectory_data, f, indent=2, ensure_ascii=False, default=str)
        logger.info(
            f"✓ 完整轨迹已保存: {trajectory_path} (共 {len(env.trajectory)} 条消息)"
        )

        # 保存为 JSONL（每行一条消息，便于流式读取）
        jsonl_path = self.exec_dir / "trajectory" / "messages.jsonl"
        with open(jsonl_path, "w", encoding="utf-8") as f:
            for step in env.trajectory:
                msg_data = step.message.to_dict()
                msg_data["status"] = step.status.value
                msg_data["error"] = step.error
                f.write(json.dumps(msg_data, ensure_ascii=False, default=str) + "\n")
        logger.info(f"✓ 消息流已保存: {jsonl_path}")

        # 保存执行摘要
        summary = {
            "execution_id": self.execution_id,
            "workflow_id": workflow.workflow_id,
            "goal": workflow.graph.goal,
            "total_messages": len(env.trajectory),
            "completed_tasks": env.task_execution_history,
            "execution_data_keys": list(env.execution_data.keys()),
            "is_complete": workflow.graph.is_complete,
            "timestamp": datetime.now().isoformat(),
        }
        summary_path = self.exec_dir / "trajectory" / "summary.json"
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        logger.info(f"✓ 执行摘要已保存: {summary_path}")

        return trajectory_path, jsonl_path, summary_path

    async def save_memory(self, workflow: WorkFlow, memory_manager: MemoryManager):
        """保存重要消息到记忆"""
        env = workflow.environment

        # 筛选重要消息（响应和命令类型）
        original_messages = [
            step.message
            for step in env.trajectory
            if step.message.msg_type in [MessageType.RESPONSE, MessageType.COMMAND]
            and step.message.content
        ]

        if not original_messages:
            logger.info("没有需要保存到记忆的消息")
            return []

        # 将消息内容转换为可序列化的格式
        # 如果 content 是对象，转换为字符串或字典
        import json as json_lib

        def serialize_content(content):
            """将内容转换为可序列化的格式"""
            if content is None:
                return None
            # 如果是字符串，直接返回
            if isinstance(content, str):
                return content
            # 如果是字典或列表，递归处理内部元素
            if isinstance(content, dict):
                try:
                    # 递归序列化字典中的值
                    serialized_dict = {
                        k: serialize_content(v) for k, v in content.items()
                    }
                    # 验证是否可以 JSON 序列化
                    json_lib.dumps(serialized_dict, ensure_ascii=False)
                    return serialized_dict
                except (TypeError, ValueError):
                    return str(content)
            if isinstance(content, list):
                try:
                    # 递归序列化列表中的元素
                    serialized_list = [serialize_content(item) for item in content]
                    # 验证是否可以 JSON 序列化
                    json_lib.dumps(serialized_list, ensure_ascii=False)
                    return serialized_list
                except (TypeError, ValueError):
                    return str(content)
            # 如果是 LLMOutputParser 对象（如 TaskSchedulerOutput），使用 get_structured_data
            if hasattr(content, "get_structured_data"):
                try:
                    structured_data = content.get_structured_data()
                    # 递归处理结构化数据中的嵌套对象
                    return serialize_content(structured_data)
                except Exception:
                    pass
            # 如果有 to_dict 方法，使用它
            if hasattr(content, "to_dict"):
                try:
                    dict_data = content.to_dict()
                    # 递归处理字典中的嵌套对象
                    return serialize_content(dict_data)
                except Exception:
                    pass
            # 如果有 __dict__，递归序列化属性
            if hasattr(content, "__dict__"):
                try:
                    dict_data = {
                        k: serialize_content(v)
                        for k, v in content.__dict__.items()
                        if not k.startswith("_")
                    }
                    # 验证是否可以 JSON 序列化
                    json_lib.dumps(dict_data, ensure_ascii=False)
                    return dict_data
                except Exception:
                    pass
            # 最后尝试转换为字符串
            return str(content)

        # 创建新的消息对象，content 已序列化
        serializable_messages = []
        for msg in original_messages:
            try:
                serialized_content = serialize_content(msg.content)
                # 验证序列化后的内容是否可以 JSON 序列化
                try:
                    json_lib.dumps(serialized_content, ensure_ascii=False)
                except (TypeError, ValueError) as json_err:
                    # 如果仍然无法序列化，转换为字符串
                    logger.warning(
                        f"序列化后的内容仍无法 JSON 序列化，转换为字符串: {json_err}"
                    )
                    serialized_content = str(serialized_content)

                # 创建新消息，使用序列化后的内容
                new_msg = Message(
                    content=serialized_content,
                    agent=msg.agent,
                    action=msg.action,
                    msg_type=msg.msg_type,
                    prompt=msg.prompt,
                    next_actions=msg.next_actions,
                    wf_goal=msg.wf_goal,
                    wf_task=msg.wf_task,
                    wf_task_desc=msg.wf_task_desc,
                    timestamp=msg.timestamp,
                    message_id=msg.message_id,
                )
                serializable_messages.append(new_msg)
            except Exception as e:
                logger.warning(f"无法序列化消息 {msg.message_id} 的内容: {e}")
                # 如果转换失败，使用字符串形式
                try:
                    new_msg = Message(
                        content=str(msg.content),
                        agent=msg.agent,
                        action=msg.action,
                        msg_type=msg.msg_type,
                        prompt=msg.prompt,
                        next_actions=msg.next_actions,
                        wf_goal=msg.wf_goal,
                        wf_task=msg.wf_task,
                        wf_task_desc=msg.wf_task_desc,
                        timestamp=msg.timestamp,
                        message_id=msg.message_id,
                    )
                    serializable_messages.append(new_msg)
                except Exception as e2:
                    logger.error(f"完全无法处理消息 {msg.message_id}: {e2}")

        if not serializable_messages:
            logger.warning("没有可序列化的消息")
            return []

        # 保存到记忆
        memory_ids = await memory_manager.handle_memory(
            action="add", data=serializable_messages
        )

        logger.info(f"✓ 已保存 {len(memory_ids)} 条消息到记忆")

        # 保存记忆 ID 映射
        memory_mapping = {
            "execution_id": self.execution_id,
            "memory_ids": memory_ids,
            "message_count": len(serializable_messages),
            "timestamp": datetime.now().isoformat(),
        }
        mapping_path = self.exec_dir / "memory" / "memory_mapping.json"
        with open(mapping_path, "w", encoding="utf-8") as f:
            json.dump(memory_mapping, f, indent=2, ensure_ascii=False)

        return memory_ids

    def save_execution_report(
        self, workflow: WorkFlow, result: str, memory_ids: list = None
    ):
        """保存执行报告"""
        report = {
            "execution_id": self.execution_id,
            "workflow_id": workflow.workflow_id,
            "goal": workflow.graph.goal,
            "result": result,
            "memory_ids": memory_ids or [],
            "completed_at": datetime.now().isoformat(),
            "files_saved": {
                "workflow_config": str(
                    self.exec_dir / "configs" / "workflow_config.json"
                ),
                "agents_config": str(self.exec_dir / "configs" / "agents_config.json"),
                "trajectory": str(
                    self.exec_dir / "trajectory" / "full_trajectory.json"
                ),
                "messages_jsonl": str(self.exec_dir / "trajectory" / "messages.jsonl"),
                "summary": str(self.exec_dir / "trajectory" / "summary.json"),
                "memory_mapping": (
                    str(self.exec_dir / "memory" / "memory_mapping.json")
                    if memory_ids
                    else None
                ),
            },
        }

        report_path = self.exec_dir / "execution_report.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)

        logger.info(f"✓ 执行报告已保存: {report_path}")
        return report_path


# ==================== 主执行流程 ====================


async def main():
    """主执行流程"""
    print("=" * 80)
    print("EvoAgentX 完整工作流运行示例（含中间产物保存）")
    print("=" * 80)
    print()

    # 1. 初始化组件
    print("【步骤 1/6】初始化组件...")
    llm = setup_llm()
    storage_handler = setup_storage()
    memory_manager, long_term_memory = setup_memory(storage_handler, llm)
    print("✓ 组件初始化完成\n")

    # 2. 生成工作流
    print(f"【步骤 2/6】生成工作流...")
    print(f"目标: {WORKFLOW_GOAL}\n")

    wf_generator = WorkFlowGenerator(llm=llm)
    workflow_graph = wf_generator.generate_workflow(goal=WORKFLOW_GOAL)

    print(f"✓ 工作流生成完成")
    print(f"  - 节点数: {len(workflow_graph.nodes)}")
    print(f"  - 边数: {len(workflow_graph.edges)}")
    print(f"  - 节点列表: {[node.name for node in workflow_graph.nodes]}\n")

    # 可选：显示工作流图
    # workflow_graph.display()

    # 3. 创建执行记录器
    execution_id = f"exec_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    recorder = ExecutionRecorder(execution_id, storage_handler)

    # 4. 保存工作流配置
    print("【步骤 3/6】保存工作流配置...")
    recorder.save_workflow_config(workflow_graph)
    recorder.save_agents_config(workflow_graph)
    print()

    # 5. 创建工作流实例并执行
    print("【步骤 4/6】执行工作流...")
    agent_manager = AgentManager()
    agent_manager.add_agents_from_workflow(workflow_graph, llm_config=llm.config)

    workflow = WorkFlow(
        graph=workflow_graph,
        agent_manager=agent_manager,
        llm=llm,
        workflow_id=execution_id,
    )

    # 执行工作流 - 直接获取工作流节点的实际必需输入参数
    # 获取初始节点的必需输入参数
    initial_nodes = workflow_graph.find_initial_nodes()

    # 收集所有初始节点的必需输入参数
    required_params = {}  # {param_name: {"type": ..., "description": ..., "node": ...}}

    print("正在分析工作流所需输入参数...")
    for node_name in initial_nodes:
        node = workflow_graph.get_node(node_name)
        print(f"\n初始节点 '{node_name}' 的必需输入参数:")

        for param in node.inputs:
            if param.required:
                required_params[param.name] = {
                    "type": param.type,
                    "description": param.description,
                    "node": node_name,
                }
                print(f"  - {param.name} ({param.type}): {param.description}")

    if not required_params:
        print("\n✓ 未找到任何必需输入参数，使用空输入")
        inputs = {}
    else:
        # 设置用户输入文本
        user_text = (
            "人工智能（AI）是计算机科学的一个分支，旨在创建能够执行通常需要人类智能的任务的系统。"
            "机器学习是 AI 的一个子领域，它使计算机能够从数据中学习，而无需明确编程。"
            "深度学习是机器学习的一个子集，使用神经网络来模拟人脑的工作方式。"
        )

        # 根据实际的参数名直接设置值
        # 这里我们直接使用参数名，不做任何猜测或推断
        inputs = {}

        print("\n根据参数名设置输入值:")
        for param_name, param_info in required_params.items():
            # 直接根据参数名设置值，不做硬编码匹配
            # 规则1: 如果参数名是 "goal"，使用工作流目标
            if param_name == "goal":
                inputs[param_name] = WORKFLOW_GOAL
                print(f"  ✓ {param_name} = WORKFLOW_GOAL")
            # 规则2: 对于所有其他字符串类型参数，使用用户文本
            elif param_info["type"].lower() in ["string", "str", "text"]:
                inputs[param_name] = user_text
                print(
                    f"  ✓ {param_name} = user_text (字符串类型: {param_info['type']})"
                )
            # 规则3: 其他类型参数未设置
            else:
                print(
                    f"  ⚠ {param_name} ({param_info['type']}) 未设置，可能需要手动提供"
                )

    print(f"\n最终输入参数: {list(inputs.keys())}")
    if inputs:
        for param_name, value in inputs.items():
            if isinstance(value, str) and len(value) > 50:
                print(f"  - {param_name}: {value[:50]}...")
            else:
                print(f"  - {param_name}: {value}")
    print()

    try:
        result = await workflow.async_execute(inputs=inputs)
        print(f"\n✓ 工作流执行完成")
        print(f"结果: {result[:200]}...\n")
    except Exception as e:
        print(f"\n✗ 工作流执行失败: {e}")
        raise

    # 6. 保存执行轨迹
    print("【步骤 5/6】保存执行轨迹...")
    recorder.save_trajectory(workflow)
    print()

    # 7. 保存记忆
    print("【步骤 6/6】保存记忆数据...")
    memory_ids = await recorder.save_memory(workflow, memory_manager)
    print()

    # 8. 保存执行报告
    recorder.save_execution_report(workflow, result, memory_ids)

    # 9. 保存记忆索引（可选）
    try:
        long_term_memory.save(save_path=str(recorder.exec_dir / "memory" / "rag_index"))
        logger.info("✓ RAG 索引已保存")
    except Exception as e:
        logger.warning(f"保存 RAG 索引失败: {e}")

    # 10. 打印总结
    print("=" * 80)
    print("执行完成！所有中间产物已保存")
    print("=" * 80)
    print(f"\n执行 ID: {execution_id}")
    print(f"输出目录: {recorder.exec_dir}")
    print("\n保存的文件:")
    print(f"  📁 {recorder.exec_dir / 'configs'}")
    print("     - workflow_config.json (工作流配置)")
    print("     - agents_config.json (Agent 配置)")
    print(f"  📁 {recorder.exec_dir / 'trajectory'}")
    print("     - full_trajectory.json (完整轨迹)")
    print("     - messages.jsonl (消息流)")
    print("     - summary.json (执行摘要)")
    print(f"  📁 {recorder.exec_dir / 'memory'}")
    print("     - memory_mapping.json (记忆映射)")
    print("     - rag_index/ (RAG 索引)")
    print("  📄 execution_report.json (执行报告)")
    print(f"\n数据库文件: {OUTPUT_BASE_DIR / 'storage.db'}")
    print(f"索引缓存: {OUTPUT_BASE_DIR / 'index_cache'}")
    print()


# ==================== 数据读取示例 ====================


def load_execution_data(execution_id: str):
    """读取已保存的执行数据"""
    exec_dir = OUTPUT_BASE_DIR / "executions" / execution_id

    if not exec_dir.exists():
        print(f"执行记录不存在: {execution_id}")
        return None

    print(f"\n读取执行记录: {execution_id}")
    print("-" * 80)

    # 读取执行报告
    report_path = exec_dir / "execution_report.json"
    if report_path.exists():
        with open(report_path, "r", encoding="utf-8") as f:
            report = json.load(f)
        print(f"执行目标: {report['goal']}")
        print(f"执行结果: {report['result'][:200]}...")
        print(f"保存的文件: {len(report['files_saved'])} 个")

    # 读取轨迹摘要
    summary_path = exec_dir / "trajectory" / "summary.json"
    if summary_path.exists():
        with open(summary_path, "r", encoding="utf-8") as f:
            summary = json.load(f)
        print("\n轨迹统计:")
        print(f"  - 总消息数: {summary['total_messages']}")
        print(f"  - 完成任务: {summary['completed_tasks']}")
        print(f"  - 执行数据键: {summary['execution_data_keys']}")

    # 读取工作流配置
    config_path = exec_dir / "configs" / "workflow_config.json"
    if config_path.exists():
        graph = WorkFlowGraph.from_file(str(config_path))
        print("\n工作流配置:")
        print(f"  - 节点数: {len(graph.nodes)}")
        print(f"  - 边数: {len(graph.edges)}")

    return {
        "report": report if report_path.exists() else None,
        "summary": summary if summary_path.exists() else None,
        "config_path": str(config_path) if config_path.exists() else None,
    }


if __name__ == "__main__":
    # 运行主流程
    asyncio.run(main())

    # 示例：读取数据（取消注释以测试）
    # execution_id = "exec_20241210_120000"  # 替换为实际的执行 ID
    # load_execution_data(execution_id)
