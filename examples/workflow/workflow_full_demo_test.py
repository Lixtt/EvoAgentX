"""
完整工作流演示：工具集成、执行、评估和优化

本脚本展示了 EvoAgentX 框架的完整工作流程：
1. 工具集成的工作流生成
2. 工作流执行
3. 评估器设置和评估
4. MIPRO 优化
5. 结果保存

运行前请确保：
- 已设置环境变量 OPENAI_API_KEY 和 OPENAI_BASE_URL
- 已安装所有依赖
"""

import os
import json
import sys
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
from typing import List, Dict, Any, Optional
import traceback

from evoagentx.models import OpenAILLMConfig, OpenAILLM
from evoagentx.workflow import WorkFlowGenerator, WorkFlowGraph, WorkFlow
from evoagentx.agents import AgentManager
from evoagentx.tools.file_tool import FileToolkit
from evoagentx.tools import ArxivToolkit
from evoagentx.evaluators import Evaluator
from evoagentx.optimizers.mipro_optimizer import WorkFlowMiproOptimizer
from evoagentx.benchmark.benchmark import Benchmark
from evoagentx.core.logging import logger
from evoagentx.core.callbacks import suppress_logger_info
from evoagentx.prompts import MiproPromptTemplate
import re

load_dotenv()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")


# ==================== 自定义基准测试数据集 ====================


class SimplePaperSearchBenchmark(Benchmark):
    """
    简单的论文搜索基准测试数据集

    用于演示工作流的评估和优化流程
    """

    def __init__(self, path: str = None, mode: str = "all", **kwargs):
        """
        初始化基准测试数据集

        Args:
            path: 数据集保存路径
            mode: 数据模式 ("all", "train", "dev", "test")
        """
        path = path or "examples/output/workflow_demo/benchmark_data"
        super().__init__(name="SimplePaperSearch", path=path, mode=mode, **kwargs)

    def _load_data(self):
        """加载基准测试数据"""
        # 创建示例数据
        self._train_data = [
            {
                "id": f"train_{i}",
                "keywords": keywords,
                "expected_output": f"Summary for {keywords}",
            }
            for i, keywords in enumerate(
                [
                    "machine learning",
                    "deep learning",
                    "natural language processing",
                    "computer vision",
                    "reinforcement learning",
                ]
            )
        ]

        self._dev_data = [
            {
                "id": f"dev_{i}",
                "keywords": keywords,
                "expected_output": f"Summary for {keywords}",
            }
            for i, keywords in enumerate(["neural networks", "transformer models"])
        ]

        self._test_data = [
            {
                "id": f"test_{i}",
                "keywords": keywords,
                "expected_output": f"Summary for {keywords}",
            }
            for i, keywords in enumerate(
                ["large language models", "multimodal learning"]
            )
        ]

        logger.info(
            f"Loaded {len(self._train_data)} train, "
            f"{len(self._dev_data)} dev, "
            f"{len(self._test_data)} test examples"
        )

    def _get_id(self, example: Any) -> Any:
        """获取示例 ID"""
        return example.get("id", "")

    def _get_label(self, example: Any) -> Any:
        """获取示例标签（期望输出）"""
        return example.get("expected_output", "")

    def get_input_keys(self) -> List[str]:
        """返回输入键列表"""
        return ["keywords"]

    def evaluate(self, prediction: Any, label: Any) -> dict:
        """
        评估预测结果

        Args:
            prediction: 预测输出
            label: 真实标签

        Returns:
            评估指标字典
        """
        # 简单的字符串匹配评估
        # 在实际应用中，可以使用更复杂的评估指标
        prediction_str = str(prediction).lower()
        label_str = str(label).lower()

        # 计算准确率（如果预测包含标签关键词）
        accuracy = (
            1.0 if label_str in prediction_str or prediction_str in label_str else 0.0
        )

        return {
            "accuracy": accuracy,
            "exact_match": 1.0 if prediction_str == label_str else 0.0,
        }


# ==================== 使用 MiproPromptTemplate 生成 Agent ====================


def generate_agents_with_mipro_template(
    wf_generator: WorkFlowGenerator,
    goal: str,
    workflow_graph: WorkFlowGraph,
) -> WorkFlowGraph:
    """
    生成 Agent，并直接将 prompt 转换为 MiproPromptTemplate

    这样生成的 Agent 从一开始就支持 MIPRO 优化

    Args:
        wf_generator: 工作流生成器
        goal: 工作流目标
        workflow_graph: 工作流图

    Returns:
        包含使用 MiproPromptTemplate 的 Agent 的工作流图
    """
    from evoagentx.agents.agent_generator import AgentGenerator
    from evoagentx.actions.agent_generation import AgentGenerationOutput
    from evoagentx.core.message import MessageType
    import re

    agent_generator: AgentGenerator = wf_generator.agent_generator
    workflow_desc = workflow_graph.get_workflow_description()
    agent_generation_action_name = agent_generator.agent_generation_action_name

    converted_count = 0
    for subtask in workflow_graph.nodes:
        subtask_fields = ["name", "description", "reason", "inputs", "outputs"]
        subtask_data = {
            key: value
            for key, value in subtask.to_dict(ignore=["class_name"]).items()
            if key in subtask_fields
        }
        subtask_desc = json.dumps(subtask_data, indent=4)
        agent_generation_action_data = {
            "goal": goal,
            "workflow": workflow_desc,
            "task": subtask_desc,
        }
        logger.info(f"Generating agents for subtask: {subtask_data['name']}")
        agents: AgentGenerationOutput = agent_generator.execute(
            action_name=agent_generation_action_name,
            action_input_data=agent_generation_action_data,
            return_msg_type=MessageType.RESPONSE,
        ).content

        # 处理生成的 Agent，将 prompt 转换为 MiproPromptTemplate
        generated_agents = []
        for agent in agents.generated_agents:
            agent_dict = agent.to_dict(ignore=["class_name"])

            # 获取原始的 prompt 字符串
            prompt_str = agent_dict.get("prompt", "")
            if prompt_str:
                # 从 prompt 字符串中提取 instruction
                instruction = ""

                # 尝试提取 Instructions 部分
                instructions_match = re.search(
                    r"### Instructions\s*\n(.*?)(?=### Output Format|$)",
                    prompt_str,
                    re.DOTALL,
                )
                if instructions_match:
                    instruction = instructions_match.group(1).strip()
                else:
                    # 如果没有找到 Instructions，尝试提取 Objective 部分
                    objective_match = re.search(
                        r"### Objective\s*\n(.*?)(?=### Instructions|### Output Format|$)",
                        prompt_str,
                        re.DOTALL,
                    )
                    if objective_match:
                        instruction = objective_match.group(1).strip()
                    else:
                        # 如果都没有，使用整个 prompt 的前 500 个字符作为 instruction
                        instruction = prompt_str[:500].strip()

                # 创建 MiproPromptTemplate 并替换 prompt
                prompt_template = MiproPromptTemplate(instruction=instruction)
                agent_dict["prompt_template"] = prompt_template.to_dict()
                # 保留原始 prompt 作为备份（CustomizeAgent 会优先使用 prompt_template）
                # agent_dict["prompt"] = prompt_str  # 可选：保留原始 prompt

                converted_count += 1
                print(
                    f"  ✓ 已为节点 '{subtask.name}' 生成 Agent '{agent_dict.get('name', 'unknown')}'（使用 MiproPromptTemplate）"
                )

            generated_agents.append(agent_dict)

        subtask.set_agents(agents=generated_agents)

    print(
        f"✓ Agent 生成完成：共生成 {converted_count} 个使用 MiproPromptTemplate 的 Agent\n"
    )
    return workflow_graph


# ==================== 工作流转换函数（已废弃，保留作为参考）====================


def convert_workflow_to_optimizable(workflow_graph: WorkFlowGraph) -> WorkFlowGraph:
    """
    将工作流转换为支持 MIPRO 优化的版本

    将 Agent 的普通字符串 prompt 转换为 MiproPromptTemplate 对象

    Args:
        workflow_graph: 原始工作流图

    Returns:
        转换后的工作流图（支持优化）
    """
    print("【转换步骤】将工作流转换为支持优化的版本...")

    converted_count = 0
    for node in workflow_graph.nodes:
        if not node.agents:
            continue

        for agent in node.agents:
            # 检查是否已经有 prompt_template（可能是对象或字典格式）
            prompt_template = agent.get("prompt_template")
            if prompt_template:
                # 如果是字典格式，检查 class_name 是否为 MiproPromptTemplate
                if isinstance(prompt_template, dict):
                    if prompt_template.get("class_name") == "MiproPromptTemplate":
                        continue  # 已经是 MiproPromptTemplate 字典，跳过
                elif isinstance(prompt_template, MiproPromptTemplate):
                    continue  # 已经是 MiproPromptTemplate 对象，跳过

            # 获取原始的 prompt 字符串
            prompt_str = agent.get("prompt", "")
            if not prompt_str:
                continue

            # 从 prompt 字符串中提取 instruction
            # 通常格式是：### Objective\n...\n### Instructions\n...\n### Output Format\n...
            instruction = ""

            # 尝试提取 Instructions 部分
            instructions_match = re.search(
                r"### Instructions\s*\n(.*?)(?=### Output Format|$)",
                prompt_str,
                re.DOTALL,
            )
            if instructions_match:
                instruction = instructions_match.group(1).strip()
            else:
                # 如果没有找到 Instructions，尝试提取 Objective 部分
                objective_match = re.search(
                    r"### Objective\s*\n(.*?)(?=### Instructions|### Output Format|$)",
                    prompt_str,
                    re.DOTALL,
                )
                if objective_match:
                    instruction = objective_match.group(1).strip()
                else:
                    # 如果都没有，使用整个 prompt 的前 500 个字符作为 instruction
                    instruction = prompt_str[:500].strip()

            # 创建 MiproPromptTemplate
            prompt_template = MiproPromptTemplate(instruction=instruction)

            # 将 prompt_template 转换为字典格式（确保序列化正确）
            # CustomizeAgent.from_dict() 会自动处理字典格式的 prompt_template
            agent["prompt_template"] = prompt_template.to_dict()

            converted_count += 1
            print(
                f"  ✓ 已转换节点 '{node.name}' 的 Agent '{agent.get('name', 'unknown')}'"
            )

    print(f"✓ 转换完成：共转换 {converted_count} 个 Agent\n")
    return workflow_graph


# ==================== 日志记录类 ====================


class ExecutionLogger:
    """执行日志记录器，同时输出到终端和文件"""

    def __init__(self, log_file: Path):
        self.log_file = log_file
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self.file_handle = open(log_file, "w", encoding="utf-8")
        self.original_stdout = sys.stdout
        self.original_stderr = sys.stderr

    def write(self, message: str):
        """写入日志（同时输出到终端和文件）"""
        self.original_stdout.write(message)
        self.file_handle.write(message)
        self.file_handle.flush()

    def flush(self):
        """刷新缓冲区"""
        self.original_stdout.flush()
        self.file_handle.flush()

    def close(self):
        """关闭日志文件"""
        if self.file_handle:
            self.file_handle.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# ==================== 数据转换函数 ====================


def create_collate_func(workflow_graph: WorkFlowGraph, goal: str):
    """
    创建数据转换函数，将数据集样本映射到工作流输入格式

    Args:
        workflow_graph: 工作流图
        goal: 工作流目标

    Returns:
        collate_func 函数
    """

    def collate_func(example: dict) -> dict:
        """
        将数据集样本转换为工作流输入格式

        Args:
            example: 数据集样本字典

        Returns:
            工作流输入字典
        """
        # 找到初始节点（没有输入依赖的节点）
        initial_nodes = workflow_graph.find_initial_nodes()

        # 构建输入字典
        inputs = {}

        # 为每个初始节点设置输入
        for node in initial_nodes:
            for param in node.inputs:
                param_name = (
                    param.name if isinstance(param, dict) else param.get("name", "")
                )
                param_type = (
                    param.type if isinstance(param, dict) else param.get("type", "")
                )

                # 根据参数名映射输入
                if param_name == "goal":
                    inputs[param_name] = goal
                elif param_name in [
                    "user_research_keywords",
                    "keywords",
                    "user_input_text",
                    "text",
                    "input_text",
                    "input",
                    "content",
                ]:
                    # 从 example 中获取 keywords
                    inputs[param_name] = example.get("keywords", "")
                elif param_name in ["max_results", "max_papers"]:
                    inputs[param_name] = example.get("max_results", 5)
                elif param_name in ["date_from", "start_date"]:
                    inputs[param_name] = example.get("date_from", "2024-01-01")
                else:
                    # 尝试从 example 中直接获取
                    if param_name in example:
                        inputs[param_name] = example[param_name]

        return inputs

    return collate_func


# ==================== 主函数 ====================


def main():
    """主执行流程"""

    # 创建输出目录
    output_dir = Path("examples/output/workflow_demo")
    output_dir.mkdir(parents=True, exist_ok=True)

    # 创建日志文件
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = output_dir / f"execution_log_{timestamp}.txt"
    execution_summary = {
        "start_time": datetime.now().isoformat(),
        "steps": [],
        "errors": [],
        "optimization_enabled": False,
        "optimization_success": False,
    }

    # 使用日志记录器
    with ExecutionLogger(log_file) as log:
        print("=" * 80)
        print("EvoAgentX 完整工作流演示")
        print("=" * 80)
        print(f"日志文件: {log_file}")
        print()

        # ==================== 步骤 1: 配置 LLM ====================
        print("【步骤 1/6】配置 LLM...")
        execution_summary["steps"].append(
            {"step": 1, "name": "配置 LLM", "status": "开始"}
        )

        # 执行 LLM：用于实际执行工作流（可以使用较便宜的模型）
        executor_config = OpenAILLMConfig(
            model="deepseek-chat",
            openai_key=OPENAI_API_KEY,
            api_base=OPENAI_BASE_URL,
            stream=True,
            output_response=True,
            max_tokens=8192,
        )
        executor_llm = OpenAILLM(config=executor_config)

        # 优化器 LLM：用于生成优化建议（建议使用较强的模型）
        optimizer_config = OpenAILLMConfig(
            model="deepseek-chat",
            openai_key=OPENAI_API_KEY,
            api_base=OPENAI_BASE_URL,
            stream=True,
            output_response=False,
            max_tokens=8192,
        )
        optimizer_llm = OpenAILLM(config=optimizer_config)

        print("✓ LLM 配置完成\n")
        execution_summary["steps"][-1]["status"] = "完成"

        # ==================== 步骤 2: 创建工具 ====================
        print("【步骤 2/6】创建工具...")
        execution_summary["steps"].append(
            {"step": 2, "name": "创建工具", "status": "开始"}
        )

        arxiv_toolkit = ArxivToolkit()
        file_toolkit = FileToolkit()
        tools = [arxiv_toolkit, file_toolkit]

        print(f"✓ 已创建 {len(tools)} 个工具:")
        for tool in tools:
            print(f"  - {tool.name}")
        print()
        execution_summary["steps"][-1]["status"] = "完成"

        # ==================== 步骤 3: 生成工作流（集成工具）====================
        print("【步骤 3/6】生成工作流（集成工具）...")
        execution_summary["steps"].append(
            {"step": 3, "name": "生成工作流", "status": "开始"}
        )

        goal = """创建一个研究论文推荐助手，该助手能够：
1. 使用 ArxivToolkit 根据用户提供的关键词搜索最新的相关论文
2. 对搜索结果进行总结
3. 将摘要整理成格式良好的 Markdown 文档

输出：daily_paper_digest.md"""

        print(f"工作流目标: {goal[:100]}...\n")

        # 在 WorkFlowGenerator 中传入工具
        wf_generator = WorkFlowGenerator(llm=executor_llm, tools=tools)

        # 生成工作流计划
        print("正在生成工作流计划...")
        plan = wf_generator.generate_plan(goal=goal)

        # 构建工作流图
        print("正在构建工作流图...")
        workflow_graph = wf_generator.build_workflow_from_plan(goal=goal, plan=plan)

        print(f"✓ 工作流图构建完成")
        print(f"  - 节点数: {len(workflow_graph.nodes)}")
        print(f"  - 边数: {len(workflow_graph.edges)}")
        print(f"  - 节点列表: {[node.name for node in workflow_graph.nodes]}\n")

        # 在生成 Agent 时直接使用 MiproPromptTemplate
        print("正在生成 Agent（使用 MiproPromptTemplate）...")
        workflow_graph = generate_agents_with_mipro_template(
            wf_generator, goal, workflow_graph
        )

        print(f"✓ 工作流生成完成\n")

        # 保存工作流配置
        workflow_save_path = output_dir / "workflow_config.json"
        workflow_graph.save_module(str(workflow_save_path))
        print(f"✓ 工作流配置已保存: {workflow_save_path}\n")

        # 保存工作流节点信息
        nodes_info = []
        for node in workflow_graph.nodes:
            node_info = {
                "name": node.name,
                "description": node.description,
                "inputs": [
                    {"name": p.name, "type": p.type, "required": p.required}
                    for p in node.inputs
                ],
                "outputs": [
                    {"name": p.name, "type": p.type, "required": p.required}
                    for p in node.outputs
                ],
                "agents": (
                    [
                        {
                            "name": a.get("name", ""),
                            "has_prompt_template": "prompt_template" in a,
                        }
                        for a in node.agents
                    ]
                    if node.agents
                    else []
                ),
            }
            nodes_info.append(node_info)

        nodes_info_path = output_dir / "workflow_nodes_info.json"
        with open(nodes_info_path, "w", encoding="utf-8") as f:
            json.dump(nodes_info, f, indent=2, ensure_ascii=False)
        print(f"✓ 工作流节点信息已保存: {nodes_info_path}\n")

        execution_summary["steps"][-1]["status"] = "完成"

        # ==================== 步骤 4: 创建 AgentManager（传入工具）====================
        print("【步骤 4/6】创建 AgentManager（传入工具）...")
        execution_summary["steps"].append(
            {"step": 4, "name": "创建 AgentManager", "status": "开始"}
        )

        agent_manager = AgentManager(tools=tools)
        agent_manager.add_agents_from_workflow(
            workflow_graph, llm_config=executor_config
        )

        print(f"✓ 已创建 {len(agent_manager.agents)} 个 Agents\n")
        execution_summary["steps"][-1]["status"] = "完成"

        # ==================== 步骤 5: 执行工作流 ====================
        print("【步骤 5/6】执行工作流...")
        execution_summary["steps"].append(
            {"step": 5, "name": "执行工作流", "status": "开始"}
        )

        workflow = WorkFlow(
            graph=workflow_graph, agent_manager=agent_manager, llm=executor_llm
        )

        # 构建正确的输入参数（映射到工作流节点的实际输入）
        initial_nodes = workflow_graph.find_initial_nodes()
        test_inputs = {}
        for node in initial_nodes:
            for param in node.inputs:
                param_name = (
                    param.name if isinstance(param, dict) else param.get("name", "")
                )
                if param_name == "goal":
                    test_inputs[param_name] = goal
                elif param_name in ["user_research_keywords", "keywords"]:
                    test_inputs[param_name] = "machine learning, deep learning"
                elif param_name in ["max_results", "max_papers"]:
                    test_inputs[param_name] = 5
                elif param_name in ["date_from", "start_date"]:
                    test_inputs[param_name] = "2024-01-01"

        print(f"输入参数: {test_inputs}\n")
        print("正在执行工作流...")

        execution_result = {
            "success": False,
            "output": None,
            "error": None,
            "execution_data": None,
        }

        try:
            output = workflow.execute(inputs=test_inputs)
            print(f"\n✓ 工作流执行完成")
            print(f"输出长度: {len(output)} 字符")
            print(f"输出预览: {output[:200]}...\n")

            execution_result["success"] = True
            execution_result["output"] = output
            execution_result["execution_data"] = (
                workflow.environment.execution_data
                if hasattr(workflow, "environment")
                else None
            )

            # 保存执行结果
            result_path = output_dir / "execution_result.txt"
            with open(result_path, "w", encoding="utf-8") as f:
                f.write(output)
            print(f"✓ 执行结果已保存: {result_path}\n")

            # 保存执行数据
            if execution_result["execution_data"]:
                execution_data_path = output_dir / "execution_data.json"
                with open(execution_data_path, "w", encoding="utf-8") as f:
                    json.dump(
                        execution_result["execution_data"],
                        f,
                        indent=2,
                        ensure_ascii=False,
                        default=str,
                    )
                print(f"✓ 执行数据已保存: {execution_data_path}\n")

            execution_summary["steps"][-1]["status"] = "完成"
            execution_summary["steps"][-1]["output_length"] = len(output)

        except Exception as e:
            error_msg = str(e)
            error_trace = traceback.format_exc()
            logger.error(f"工作流执行失败: {error_msg}")
            print(f"✗ 工作流执行失败: {error_msg}\n")
            print(f"错误详情:\n{error_trace}\n")

            execution_result["success"] = False
            execution_result["error"] = error_msg
            execution_result["traceback"] = error_trace
            execution_summary["steps"][-1]["status"] = "失败"
            execution_summary["steps"][-1]["error"] = error_msg
            execution_summary["errors"].append(
                {"step": 5, "error": error_msg, "traceback": error_trace}
            )

            # 保存错误信息
            error_path = output_dir / "execution_error.json"
            with open(error_path, "w", encoding="utf-8") as f:
                json.dump(execution_result, f, indent=2, ensure_ascii=False)
            print(f"✓ 错误信息已保存: {error_path}\n")

        # ==================== 步骤 6: 评估和优化 ====================
        print("【步骤 6/6】设置评估器和优化器...")
        execution_summary["steps"].append(
            {"step": 6, "name": "评估和优化", "status": "开始"}
        )

        # 加载基准测试数据集
        benchmark = SimplePaperSearchBenchmark(mode="all")

        # 创建正确的 collate_func（需要知道工作流图结构）
        collate_func = create_collate_func(workflow_graph, goal)

        # 创建评估器
        evaluator = Evaluator(
            llm=executor_llm,
            agent_manager=agent_manager,
            collate_func=collate_func,
            num_workers=4,  # 并行评估线程数
            verbose=True,
        )

        print("✓ 评估器创建完成\n")

        # 尝试执行优化（如果工作流支持的话）
        enable_optimization = True
        optimizer = None

        # 创建 MIPRO 优化器
        print("创建 MIPRO 优化器...")
        optimizer_save_path = output_dir / "mipro_optimization"
        try:
            optimizer = WorkFlowMiproOptimizer(
                graph=workflow_graph,
                evaluator=evaluator,
                optimizer_llm=optimizer_llm,
                max_bootstrapped_demos=2,  # 为了演示，使用较小的值
                max_labeled_demos=2,
                eval_rounds=1,
                auto="light",  # light/medium/heavy，light 模式更快
                save_path=str(optimizer_save_path),
            )
            print("✓ 优化器创建完成\n")
            enable_optimization = True
        except ValueError as e:
            if "No optimizable parameters found" in str(e):
                print(f"⚠ 警告: {e}")
                print(
                    "提示: 工作流中的 Agent 需要使用 MiproPromptTemplate 才能进行优化。"
                )
                print("跳过优化步骤，继续执行基础评估...\n")
                enable_optimization = False
                optimizer = None
            else:
                raise

        if enable_optimization and optimizer is not None:
            execution_summary["optimization_enabled"] = True
            print("=" * 80)
            print("开始 MIPRO 优化（这可能需要较长时间）...")
            print("=" * 80)
            print()

            optimization_log = {
                "start_time": datetime.now().isoformat(),
                "steps": [],
                "errors": [],
                "results": None,
            }

            try:
                print("开始优化过程...")
                optimizer.optimize(dataset=benchmark)
                print("\n✓ 优化完成")
                optimization_log["steps"].append({"step": "optimize", "status": "完成"})

                # 恢复最佳工作流
                optimizer.restore_best_program()
                print("✓ 已恢复最佳工作流配置\n")
                optimization_log["steps"].append(
                    {"step": "restore_best", "status": "完成"}
                )

                # 在测试集上评估优化后的工作流
                print("在测试集上评估优化后的工作流...")
                with suppress_logger_info():
                    results = optimizer.evaluate(dataset=benchmark, eval_mode="test")
                print(f"\n✓ 优化后的评估指标: {results}")

                optimization_log["results"] = results
                optimization_log["end_time"] = datetime.now().isoformat()
                execution_summary["optimization_success"] = True

                # 保存优化结果
                optimization_result_path = output_dir / "optimization_results.json"
                with open(optimization_result_path, "w", encoding="utf-8") as f:
                    json.dump(results, f, indent=2, ensure_ascii=False)
                print(f"✓ 优化结果已保存: {optimization_result_path}\n")

                # 保存优化日志
                optimization_log_path = output_dir / "optimization_log.json"
                with open(optimization_log_path, "w", encoding="utf-8") as f:
                    json.dump(optimization_log, f, indent=2, ensure_ascii=False)
                print(f"✓ 优化日志已保存: {optimization_log_path}\n")

            except Exception as e:
                error_msg = str(e)
                error_trace = traceback.format_exc()
                logger.error(f"优化过程失败: {error_msg}")
                print(f"✗ 优化过程失败: {error_msg}\n")
                print(f"错误详情:\n{error_trace}\n")

                optimization_log["errors"].append(
                    {"error": error_msg, "traceback": error_trace}
                )
                optimization_log["end_time"] = datetime.now().isoformat()
                execution_summary["optimization_success"] = False
                execution_summary["errors"].append(
                    {"step": "optimization", "error": error_msg}
                )

                # 保存优化错误日志
                optimization_log_path = output_dir / "optimization_log.json"
                with open(optimization_log_path, "w", encoding="utf-8") as f:
                    json.dump(optimization_log, f, indent=2, ensure_ascii=False)
                print(f"✓ 优化错误日志已保存: {optimization_log_path}\n")

                enable_optimization = False  # 优化失败，继续执行基础评估

        if not enable_optimization:
            print("=" * 80)
            print("优化步骤已跳过（工作流不兼容 MIPRO 优化器）")
            print("=" * 80)
            print()

            # 执行基础评估（不进行优化）
            print("执行基础评估...")
            try:
                with suppress_logger_info():
                    baseline_results = evaluator._evaluate_graph(
                        graph=workflow_graph,
                        data=benchmark.get_dev_data(),
                        benchmark=benchmark,
                        verbose=True,
                    )
                print(f"\n✓ 基础评估指标: {baseline_results}")

                # 保存评估结果
                eval_result_path = output_dir / "baseline_evaluation_results.json"
                with open(eval_result_path, "w", encoding="utf-8") as f:
                    json.dump(baseline_results, f, indent=2, ensure_ascii=False)
                print(f"✓ 评估结果已保存: {eval_result_path}\n")
            except Exception as e:
                logger.error(f"评估过程失败: {e}")
                print(f"✗ 评估过程失败: {e}\n")

        # ==================== 总结 ====================
        execution_summary["end_time"] = datetime.now().isoformat()
        if execution_summary["steps"]:
            execution_summary["steps"][-1]["status"] = "完成"

        print("=" * 80)
        print("完整工作流演示完成！")
        print("=" * 80)
        print()
        print("生成的文件:")
        print(f"  📁 {output_dir}")
        print(f"     - execution_log_{timestamp}.txt (完整执行日志)")
        print(f"     - execution_summary.json (执行摘要)")
        print(f"     - workflow_config.json (工作流配置)")
        print(f"     - workflow_nodes_info.json (工作流节点信息)")
        if execution_result.get("success"):
            print(f"     - execution_result.txt (执行结果)")
            if execution_result.get("execution_data"):
                print(f"     - execution_data.json (执行数据)")
        else:
            print(f"     - execution_error.json (执行错误)")
        if enable_optimization:
            print(f"     - mipro_optimization/ (优化结果目录)")
            print(f"     - optimization_log.json (优化日志)")
            if execution_summary["optimization_success"]:
                print(f"     - optimization_results.json (优化指标)")
        else:
            print(f"     - baseline_evaluation_results.json (基础评估指标)")
        print()
        print("提示:")
        print("  - 工作流已自动转换为支持 MIPRO 优化的版本")
        print("  - 所有 Agent 的 prompt 已转换为 MiproPromptTemplate")
        print("  - 优化过程会自动执行（如果优化器创建成功）")
        print("  - 优化过程可能需要较长时间和较多 API 调用")
        print("  - 如果优化失败，会自动执行基础评估")
        print(f"  - 详细日志请查看: {log_file}")
        print()

        # 保存执行摘要
        summary_path = output_dir / "execution_summary.json"
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(execution_summary, f, indent=2, ensure_ascii=False)
        print(f"✓ 执行摘要已保存: {summary_path}\n")


if __name__ == "__main__":
    main()
