# 完整工作流演示说明

## 概述

`workflow_full_demo_test.py` 是一个完整的示例脚本，展示了 EvoAgentX 框架的所有核心功能：

1. **工具集成**：在工作流生成和执行中集成外部工具（ArxivToolkit, FileToolkit）
2. **工作流生成**：使用 WorkFlowGenerator 自动生成工作流
3. **工作流执行**：执行生成的工作流并获取结果
4. **评估**：使用 Evaluator 评估工作流性能
5. **优化**：使用 MIPRO 优化器优化工作流提示词

## 快速开始

### 1. 环境准备

确保已设置环境变量：

```bash
export OPENAI_API_KEY="your-api-key"
export OPENAI_BASE_URL="your-api-base-url"  # 如果使用自定义 API
```

### 2. 基础运行（不进行优化）

```bash
cd examples/workflow
python workflow_full_demo_test.py
```

这将执行：
- 工具集成和工作流生成
- 工作流执行
- 基础评估

### 3. 完整运行（包含优化）

```bash
export ENABLE_OPTIMIZATION=true
python workflow_full_demo_test.py
```

**注意**：优化过程需要较长时间和较多 API 调用，建议先运行基础版本确认工作流正常。

## 脚本结构

### 主要组件

1. **SimplePaperSearchBenchmark**: 自定义基准测试数据集
   - 用于演示评估和优化流程
   - 包含训练集、开发集和测试集

2. **collate_func**: 数据转换函数
   - 将数据集样本转换为工作流输入格式

3. **main()**: 主执行流程
   - 步骤 1: 配置 LLM（执行 LLM 和优化器 LLM）
   - 步骤 2: 创建工具（ArxivToolkit, FileToolkit）
   - 步骤 3: 生成工作流（集成工具）
   - 步骤 4: 创建 AgentManager（传入工具）
   - 步骤 5: 执行工作流
   - 步骤 6: 设置评估器和优化器

## 输出文件

运行脚本后，会在 `examples/output/workflow_demo/` 目录下生成：

```
workflow_demo/
├── workflow_config.json          # 工作流配置
├── execution_result.txt          # 执行结果
├── baseline_evaluation_results.json  # 基础评估指标（未优化时）
└── mipro_optimization/           # MIPRO 优化结果（优化时）
    ├── best_program.json
    └── ...
```

## 自定义配置

### 修改工作流目标

编辑 `main()` 函数中的 `goal` 变量：

```python
goal = """你的自定义工作流目标..."""
```

### 修改工具

在步骤 2 中添加或移除工具：

```python
from evoagentx.tools import SearchGoogleToolkit

tools = [
    ArxivToolkit(),
    FileToolkit(),
    SearchGoogleToolkit(),  # 添加新工具
]
```

### 修改评估数据集

创建自定义 Benchmark 类：

```python
class MyCustomBenchmark(Benchmark):
    def _load_data(self):
        # 加载你的数据
        self._train_data = [...]
        self._dev_data = [...]
        self._test_data = [...]
    
    def get_input_keys(self):
        return ["your_input_key"]
```

### 调整优化器参数

在步骤 6 中修改优化器配置：

```python
optimizer = WorkFlowMiproOptimizer(
    graph=workflow_graph,
    evaluator=evaluator,
    optimizer_llm=optimizer_llm,
    max_bootstrapped_demos=4,  # 增加示例数
    max_labeled_demos=4,
    eval_rounds=2,             # 增加评估轮数
    auto="medium",             # 使用 medium 或 heavy 模式
    save_path=str(optimizer_save_path),
)
```

## 常见问题

### Q: 优化过程太慢怎么办？

A: 可以调整以下参数：
- 减少 `max_bootstrapped_demos` 和 `max_labeled_demos`
- 使用 `auto="light"` 模式
- 减少数据集大小
- 使用更便宜的优化器 LLM

### Q: 如何只运行评估而不优化？

A: 不设置 `ENABLE_OPTIMIZATION=true` 环境变量，脚本会自动跳过优化步骤。

### Q: 如何查看详细的执行日志？

A: 脚本使用 `logger` 记录详细信息，确保日志级别设置为 INFO 或 DEBUG。

### Q: 优化器需要什么类型的 LLM？

A: 
- **执行 LLM**: 可以使用较便宜的模型（如 deepseek-chat, gpt-4o-mini）
- **优化器 LLM**: 建议使用较强的模型（如 gpt-4o）以获得更好的优化效果

## 下一步

- 查看 `tool_integration_and_optimization_guide.md` 了解更详细的工具集成和优化方法
- 参考 `examples/optimization/mipro/math_mipro.py` 了解 MIPRO 优化的更多示例
- 查看 `examples/workflow/arxiv_workflow_test.py` 了解工具集成的简单示例

## 注意事项

1. **API 成本**: 优化过程会产生大量 API 调用，请注意成本
2. **执行时间**: 完整优化可能需要数小时，建议在测试环境先运行
3. **数据准备**: 确保基准测试数据集格式正确
4. **工具可用性**: 某些工具可能需要额外的 API 密钥或配置

