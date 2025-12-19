# Workflow 工具集成与进化算法优化指南

本指南详细说明如何在 EvoAgentX 中集成工具，以及如何使用进化算法优化生成的工作流。

## 一、工具集成

### 1.1 基本步骤

在 Workflow 中集成工具需要三个步骤：

1. **创建工具实例**
2. **在 WorkFlowGenerator 中传入工具**
3. **在 AgentManager 中传入工具**

### 1.2 完整示例

```python
import os
from dotenv import load_dotenv
from evoagentx.models import OpenAILLMConfig, OpenAILLM
from evoagentx.workflow import WorkFlowGenerator, WorkFlowGraph, WorkFlow
from evoagentx.agents import AgentManager
from evoagentx.tools.file_tool import FileToolkit
from evoagentx.tools import ArxivToolkit

load_dotenv()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

def main():
    # 1. 配置 LLM
    openai_config = OpenAILLMConfig(
        model="deepseek-chat",
        openai_key=OPENAI_API_KEY,
        api_base=OPENAI_BASE_URL,
        stream=True,
        output_response=True,
        max_tokens=8192
    )
    llm = OpenAILLM(config=openai_config)

    # 2. 创建工具实例
    arxiv_toolkit = ArxivToolkit()
    file_toolkit = FileToolkit()
    tools = [arxiv_toolkit, file_toolkit]

    # 3. 在 WorkFlowGenerator 中传入工具
    # 工具会被自动考虑并分配给合适的 agents
    wf_generator = WorkFlowGenerator(llm=llm, tools=tools)
    workflow_graph = wf_generator.generate_workflow(
        goal="使用 ArxivToolkit 搜索最新的 AI 研究论文并生成摘要"
    )

    # 4. 在 AgentManager 中传入工具
    # 这样 agents 在执行时才能访问这些工具
    agent_manager = AgentManager(tools=tools)
    agent_manager.add_agents_from_workflow(
        workflow_graph, 
        llm_config=openai_config
    )

    # 5. 执行工作流
    workflow = WorkFlow(
        graph=workflow_graph,
        agent_manager=agent_manager,
        llm=llm
    )
    output = workflow.execute()
    
    print(output)

if __name__ == "__main__":
    main()
```

### 1.3 工具集成原理

- **WorkFlowGenerator**: 在生成工作流时，会将可用工具的信息传递给 AgentGenerator，AgentGenerator 会根据任务需求自动为合适的 agents 分配工具。
- **AgentManager**: 在创建 agents 时，会将工具实例传递给 agents，使 agents 在执行时能够调用这些工具。

### 1.4 可用的工具类型

EvoAgentX 支持多种工具类型，包括：

- **ArxivToolkit**: 搜索 arXiv 论文
- **FileToolkit**: 文件操作（读写、创建目录等）
- **SearchGoogleToolkit**: Google 搜索
- **BrowserToolkit**: 浏览器自动化
- **OpenAIImageGenerationToolkit**: 图像生成
- 等等...

查看 `evoagentx/tools/` 目录获取完整工具列表。

---

## 二、工作流进化算法优化

### 2.1 支持的优化算法

EvoAgentX 提供了多种进化算法来优化工作流：

1. **MIPRO (Model-Informed Prompt Optimization)**: 基于模型信息的提示词优化
2. **EvoPrompt**: 基于遗传算法和差分进化的提示词进化
3. **TextGrad**: 基于文本梯度的优化
4. **AFlow**: 自适应工作流优化

### 2.2 MIPRO 优化器示例

MIPRO 是最常用的工作流优化器，它通过优化 agents 的提示词（prompts）来提升工作流性能。

```python
import os
from dotenv import load_dotenv
from evoagentx.models import OpenAILLM, OpenAILLMConfig
from evoagentx.workflow import SequentialWorkFlowGraph
from evoagentx.agents import AgentManager
from evoagentx.benchmark import MATH
from evoagentx.evaluators import Evaluator
from evoagentx.optimizers.mipro_optimizer import WorkFlowMiproOptimizer
from evoagentx.prompts import MiproPromptTemplate
from evoagentx.core.callbacks import suppress_logger_info
from evoagentx.core.logging import logger

load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# 定义工作流结构
math_graph_data = {
    "goal": "Answer the math question. The answer should be in box format, e.g., \\boxed{123}.",
    "tasks": [
        {
            "name": "answer_generate",
            "description": "Answer generation for Math.",
            "inputs": [
                {"name": "problem", "type": "str", "required": True, 
                 "description": "The problem to solve."}
            ],
            "outputs": [
                {"name": "solution", "type": "str", "required": True, 
                 "description": "The generated answer."}
            ],
            "prompt_template": MiproPromptTemplate(
                instruction="Let's think step by step to answer the math question.", 
            ),
            "parse_mode": "title" 
        }
    ] 
}

def collate_func(example: dict) -> dict:
    """将数据集样本转换为工作流输入格式"""
    return {"problem": example["problem"]}

def main():
    # 1. 配置 LLM
    # 执行 LLM：用于实际执行工作流
    executor_config = OpenAILLMConfig(
        model="gpt-4o-mini", 
        openai_key=OPENAI_API_KEY, 
        stream=True, 
        output_response=False
    )
    executor_llm = OpenAILLM(config=executor_config)
    
    # 优化器 LLM：用于生成优化建议（通常使用更强的模型）
    optimizer_config = OpenAILLMConfig(
        model="gpt-4o", 
        openai_key=OPENAI_API_KEY, 
        stream=True, 
        output_response=False
    )
    optimizer_llm = OpenAILLM(config=optimizer_config)
    
    # 2. 加载数据集
    benchmark = MATH()  # 或其他基准测试数据集
    
    # 3. 创建工作流图
    workflow_graph = SequentialWorkFlowGraph.from_dict(math_graph_data)
    
    # 4. 创建 AgentManager
    agent_manager = AgentManager()
    agent_manager.add_agents_from_workflow(
        workflow_graph, 
        llm_config=executor_config
    )

    # 5. 定义评估器
    evaluator = Evaluator(
        llm=executor_llm,
        agent_manager=agent_manager,
        collate_func=collate_func,  # 数据转换函数
        num_workers=20,  # 并行评估的线程数
        verbose=True
    )
    
    # 6. 定义 MIPRO 优化器
    optimizer = WorkFlowMiproOptimizer(
        graph=workflow_graph,  # 要优化的工作流图
        evaluator=evaluator,   # 评估器
        optimizer_llm=optimizer_llm,  # 用于优化的 LLM
        max_bootstrapped_demos=4,  # 最大引导示例数
        max_labeled_demos=4,       # 最大标注示例数
        eval_rounds=1,             # 评估轮数
        auto="medium",              # 自动优化模式：light/medium/heavy
        save_path="examples/output/mipro/math_mipro",  # 保存路径
    )

    # 7. 执行优化
    logger.info("开始优化工作流...")
    optimizer.optimize(dataset=benchmark)
    
    # 8. 恢复最佳工作流
    optimizer.restore_best_program()
    
    # 9. 在测试集上评估
    logger.info("在测试集上评估优化后的工作流...")
    with suppress_logger_info():
        results = optimizer.evaluate(
            dataset=benchmark, 
            eval_mode="test"
        )
    logger.info(f"优化后的评估指标: {results}")

if __name__ == "__main__":
    main()
```

### 2.3 MIPRO 优化原理

MIPRO 优化器通过以下步骤优化工作流：

1. **引导生成少样本示例 (Bootstrap)**: 
   - 使用 Teacher Model 在训练集上生成高质量的输入-输出对作为候选 Few-shot 示例

2. **提议指令候选 (Instruction Proposal)**:
   - 针对每个 Agent，让 LLM 分析数据和任务，生成多个不同的指令变体
   - 例如：有的指令强调"一步步思考"，有的强调"简洁输出"

3. **贝叶斯优化搜索 (TPE Sampler)**:
   - 使用 Optuna 进行超参数优化
   - 针对每个 Agent，从候选集中选择最优的 Instruction 和 Demo Set
   - 评估候选配置的性能

4. **返回最佳配置**:
   - 返回优化后的工作流配置，包括每个 Agent 的最佳提示词和示例

### 2.4 EvoPrompt 优化器示例

EvoPrompt 使用遗传算法（GA）或差分进化（DE）来进化提示词。

```python
import asyncio
from evoagentx.optimizers.evoprompt_optimizer import DEOptimizer, GAOptimizer
from evoagentx.optimizers.engine.registry import ParamRegistry
from evoagentx.benchmark import BIGBenchHard
from evoagentx.models import OpenAILLM, OpenAILLMConfig

# 定义可优化的程序类
class MyWorkflowProgram:
    def __init__(self, model):
        self.model = model
        # 定义可优化的提示词参数
        self.prompt_direct = "As a straightforward responder..."
        self.prompt_expert = "As an expert assistant..."
        self.prompt_cot = "As a thoughtful assistant..."
    
    def __call__(self, input: str):
        # 执行工作流逻辑
        # ...
        return output, metadata

async def main():
    # 配置
    llm_config = OpenAILLMConfig(model="gpt-4o-mini", ...)
    llm = OpenAILLM(config=llm_config)
    
    # 创建程序实例
    program = MyWorkflowProgram(model=llm)
    
    # 注册要优化的参数
    registry = ParamRegistry()
    registry.track(program, "prompt_direct", name="direct_prompt")
    registry.track(program, "prompt_expert", name="expert_prompt")
    registry.track(program, "prompt_cot", name="cot_prompt")
    
    # 加载数据集
    benchmark = BIGBenchHard("task_name", dev_sample_num=15, seed=10)
    
    # 使用差分进化优化器
    optimizer = DEOptimizer(
        registry=registry,
        program=program,
        population_size=4,
        iterations=10,
        llm_config=llm_config,
        concurrency_limit=100,
        combination_sample_size=3,
        enable_logging=True
    )
    
    # 执行优化
    await optimizer.optimize(benchmark=benchmark)
    
    # 评估
    metrics = await optimizer.evaluate(benchmark=benchmark, eval_mode="test")
    print(f"优化后的准确率: {metrics['accuracy']}")

if __name__ == "__main__":
    asyncio.run(main())
```

### 2.5 优化器选择指南

- **MIPRO**: 
  - 适用于：需要优化多个 Agents 提示词的工作流
  - 优点：自动生成候选提示词，使用贝叶斯优化高效搜索
  - 缺点：需要较强的优化器 LLM（如 GPT-4）

- **EvoPrompt**: 
  - 适用于：单 Agent 或简单工作流的提示词优化
  - 优点：支持多种进化算法（GA/DE），灵活
  - 缺点：需要手动定义可优化参数

- **TextGrad**: 
  - 适用于：需要基于梯度信息的优化
  - 优点：利用损失函数指导优化方向
  - 缺点：计算成本较高

---

## 三、完整示例：工具集成 + 优化

```python
import os
from dotenv import load_dotenv
from evoagentx.models import OpenAILLM, OpenAILLMConfig
from evoagentx.workflow import WorkFlowGenerator, WorkFlow
from evoagentx.agents import AgentManager
from evoagentx.tools import ArxivToolkit, FileToolkit
from evoagentx.evaluators import Evaluator
from evoagentx.optimizers.mipro_optimizer import WorkFlowMiproOptimizer
from evoagentx.core.logging import logger

load_dotenv()

def main():
    # 1. 配置 LLM
    executor_config = OpenAILLMConfig(
        model="deepseek-chat",
        openai_key=os.getenv("OPENAI_API_KEY"),
        api_base=os.getenv("OPENAI_BASE_URL"),
        stream=True,
        output_response=True,
        max_tokens=8192
    )
    executor_llm = OpenAILLM(config=executor_config)
    
    optimizer_config = OpenAILLMConfig(
        model="gpt-4o",
        openai_key=os.getenv("OPENAI_API_KEY"),
        stream=True,
        output_response=False
    )
    optimizer_llm = OpenAILLM(config=optimizer_config)
    
    # 2. 创建工具
    tools = [ArxivToolkit(), FileToolkit()]
    
    # 3. 生成工作流（集成工具）
    wf_generator = WorkFlowGenerator(llm=executor_llm, tools=tools)
    workflow_graph = wf_generator.generate_workflow(
        goal="搜索最新的 AI 研究论文并生成摘要"
    )
    
    # 4. 创建 AgentManager（传入工具）
    agent_manager = AgentManager(tools=tools)
    agent_manager.add_agents_from_workflow(
        workflow_graph, 
        llm_config=executor_config
    )
    
    # 5. 定义评估器
    def collate_func(example):
        return {"keywords": example.get("keywords", "AI")}
    
    evaluator = Evaluator(
        llm=executor_llm,
        agent_manager=agent_manager,
        collate_func=collate_func,
        num_workers=10,
        verbose=True
    )
    
    # 6. 使用 MIPRO 优化工作流
    optimizer = WorkFlowMiproOptimizer(
        graph=workflow_graph,
        evaluator=evaluator,
        optimizer_llm=optimizer_llm,
        max_bootstrapped_demos=4,
        max_labeled_demos=4,
        eval_rounds=1,
        auto="medium",
        save_path="examples/output/optimized_workflow"
    )
    
    # 7. 执行优化
    logger.info("开始优化工作流...")
    # 注意：需要准备基准测试数据集
    # optimizer.optimize(dataset=benchmark)
    
    # 8. 恢复最佳工作流并执行
    # optimizer.restore_best_program()
    
    # 9. 执行优化后的工作流
    workflow = WorkFlow(
        graph=workflow_graph,
        agent_manager=agent_manager,
        llm=executor_llm
    )
    output = workflow.execute()
    print(output)

if __name__ == "__main__":
    main()
```

---

## 四、注意事项

1. **工具集成**:
   - 确保在 `WorkFlowGenerator` 和 `AgentManager` 中都传入相同的工具实例
   - 工具会在工作流生成时自动分配给合适的 agents

2. **优化准备**:
   - 需要准备基准测试数据集（Benchmark）
   - 定义 `collate_func` 将数据集样本转换为工作流输入格式
   - 优化过程可能需要较长时间和较多 API 调用

3. **LLM 配置**:
   - 执行 LLM 可以使用较便宜的模型（如 gpt-4o-mini）
   - 优化器 LLM 建议使用较强的模型（如 gpt-4o）以获得更好的优化效果

4. **保存和加载**:
   - 优化器会自动保存最佳配置到指定路径
   - 使用 `optimizer.restore_best_program()` 恢复最佳工作流

---

## 五、参考资源

- 工具列表：`evoagentx/tools/`
- 优化器实现：`evoagentx/optimizers/`
- 示例代码：
  - `examples/workflow/arxiv_workflow_test.py` - 工具集成示例
  - `examples/optimization/mipro/math_mipro.py` - MIPRO 优化示例
  - `examples/optimization/evoprompt/evoprompt_workflow.py` - EvoPrompt 优化示例

