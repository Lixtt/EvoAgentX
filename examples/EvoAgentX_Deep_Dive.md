# EvoAgentX 项目深度技术解析文档

本文档深入剖析 EvoAgentX 框架的技术实现，涵盖从工作流构建到执行的全生命周期细节，并重点阐述其**五大核心优化算法**（AFlow, TextGrad, EvoPrompt, MIPRO, SEW）的运行机制、详细提示词（Prompts）设计与算法伪代码。此外，文档还补充了框架在**记忆（Memory）**与**检索（RAG）**方面的技术细节。

---

## 1. 项目核心架构与价值

EvoAgentX 是一个**自进化多智能体系统（Self-Evolving Multi-Agent System）**。区别于传统的静态工作流框架，EvoAgentX 利用大模型（LLM）作为“元优化器（Meta-Optimizer）”，能够自动改进智能体的提示词甚至工作流的拓扑结构。

### 核心循环流程
系统的运行是一个不断上升的螺旋：
1.  **Generate (生成)**：LLM 根据目标生成初始的 Agent 和 Workflow 图结构。
2.  **Execute (执行)**：引擎调度多智能体协作完成任务，生成 Trace（轨迹）。
3.  **Evaluate (评估)**：基于验证集对执行结果打分，生成 Feedback（反馈）。
4.  **Optimize (优化)**：优化器根据反馈调整 Prompt 或图结构，进入下一轮循环。

---

## 2. 全生命周期运行流程详解

项目运行遵循闭环流程，每个阶段都由特定的智能体或引擎驱动。

### 第一阶段：创建与生成 (Creation & Generation)

此阶段的目标是将用户模糊的需求转化为可执行的代码级图结构。

#### 1. 任务规划 (Task Planning)
*   **核心功能**：将用户目标分解为逻辑子任务。
*   **关键 Prompt (`TASK_PLANNING_ACTION_PROMPT`)**:
```text
"给定用户目标，分析任务并将其分解为可执行的子任务。按最佳执行顺序组织这些子任务。

**任务拆分原则**:
- **简单性**: 每个子任务旨在实现一个具体的、明确定义的目标。
- **模块化**: 确保每个子任务是独立的、可重用的。
- **一致性**: 子任务必须在逻辑上支持用户的目标。

**子任务格式 (输出)**:
{
    "sub_tasks": [
        {
            "name": "subtask_name",
            "description": "...",
            "inputs": [{"name": "...", "type": "..."}],
            "outputs": [{"name": "...", "type": "..."}]
        }
    ]
}
"
```

#### 2. 智能体生成 (Agent Generation)
*   **核心功能**：为每个子任务生成具体的 Agent 定义。
*   **关键 Prompt (`AGENT_GENERATION_ACTION_PROMPT`)**:
```text
"你负责生成智能体来完成工作流中的特定子任务。

**Agent Prompt 组件生成规则**:
Agent 的 `prompt` 字段应是一个使用以下模板的字符串：

`### Objective`: 清晰地陈述 Agent 的目标。
`### Instructions`: 提供清晰且合乎逻辑的行动序列。使用 `<input>{{input_name}}</input>` 这样的占位符来引用输入变量。
`### Output Format`: 定义 JSON 输出结构。

**验证**: 确保子任务中定义的所有 `inputs` 都被至少一个创建的 Agent 使用。"
```

#### 3. 图构建 (Graph Construction)
*   **执行者**：框架核心逻辑 (`WorkFlowGenerator`)。
*   **结果**：将上述定义转化为 `WorkFlowGraph` 对象，这是一个有向无环图（DAG），节点为 Agent 实例，边代表数据流依赖。

### 第二阶段：执行与编排 (Execution & Orchestration)

图构建完成后，进入运行时环境。

#### 1. 工具调用 (Tool Calling)
*   **核心功能**：Agent 根据任务需求自主调用外部工具。
*   **关键 Prompt (`TOOL_CALLING_TEMPLATE`)**:
```text
"# 工具调用指南

你可以调用以下工具：
{tools_description}

**规则**:
- **仅**使用上面列出的工具。
- 在调用之前检查对话历史；不要重复成功的调用。
- **严格**按照下面的 JSON 格式输出。

**输出格式**:
<ToolCalling>
[
  {
     "function_name": "tool_name",
     "function_args": { "param1": "value1" }
  }
]
</ToolCalling>
"
```

#### 2. 节点执行与上下文组装
*   **上下文组装 (Context Assembly)**：引擎自动收集父节点的输出数据，填充当前 Agent Prompt 中的 `<input>{{var}}</input>` 占位符。
*   **记忆交互 (Memory Interaction)**：Agent 在执行前后可调用 `MemoryManager` 读取或写入长期记忆。

### 第三阶段：评估与优化 (Evaluation & Optimization)

这是 EvoAgentX 的核心差异化能力。

1.  **基准测试 (Benchmarking)**：
    *   在验证集（Validation Set）上运行完整工作流。
    *   **评估器 (Evaluator)**：计算硬指标（如代码运行通过率、答案准确率）或软指标（LLM 评分）。
2.  **优化循环 (Optimization Loop)**：
    *   收集 Trace（执行轨迹）、Prompt、Score 和 Error Logs。
    *   将这些数据喂给选定的**优化器**（如 TextGrad, AFlow）。
    *   优化器生成新的 Prompt 或图结构，替换旧版本，进入下一轮迭代。

---

## 3. 核心优化算法与提示词详解

本节展示五种优化器的具体工作机制及**详细提示词**。

### 3.1 AFlow 优化器 (AFlowOptimizer)
**机制**：同时优化图结构和 Prompt。它维护一个“经验池”，LLM 基于历史成功/失败案例提出代码修改建议。

#### 核心提示词 (`WORKFLOW_OPTIMIZE_PROMPT`)
此提示词用于指导 LLM 修改工作流图的代码。

```text
**[角色设定]**
你正在构建一个图和相应的提示词来共同解决 {type} 问题。

**[核心任务]**
参考给定的图和提示词（作为以前迭代的优秀样本），请**重构并优化**它们。

**[操作权限]**
你可以添加、修改或删除节点、参数或提示词。

**[输出约束 - 关键]**
1. **在 XML 标签中包含你的单次修改**: `<modification>...</modification>`。
2. **确保正确性**: 确保修改完整且正确，避免运行时错误。
3. **优化技术**: 考虑引入批判性思维方法，如审查、修正、集成、自问等。
4. **范围限制**: **每次只能修改一个细节**，且代码修改不能超过 5 行——保持专注，严禁大规模重写。
```

#### 算法伪代码
```python
Algorithm AFlow_Optimization:
    Input: Initial_Graph, Benchmark, Max_Rounds
    
    Experience_Pool = []  # 存储 (Graph_Code, Score, Logs)
    Current_Graph = Initial_Graph
    
    For Round in 1 to Max_Rounds:
        # 1. 执行与评估
        Results = Execute_Graph(Current_Graph, Benchmark.Validation_Set)
        Score = Calculate_Score(Results)
        Logs = Collect_Error_Logs(Results)
        
        # 2. 记录经验
        Experience_Pool.add({ "graph": Current_Graph.code, "score": Score, "log": Logs })
        
        # 3. LLM 生成优化建议 (Meta-Optimization)
        # 从经验池中采样最好的历史记录作为 Context
        Sample = Select_Top_Sample(Experience_Pool)
        Prompt = Format_Prompt(WORKFLOW_OPTIMIZE_PROMPT, Sample, Operator_Descriptions)
        
        # LLM 输出 XML 包裹的修改建议
        Response = LLM.Generate(Prompt) 
        # 解析出 <modification> 和 代码块
        Modification = Parse_Response(Response)
        
        # 4. 应用修改并更新图
        # 直接修改 Graph 的 Python 代码或 Prompt 文件
        New_Graph_Code = Apply_Patch(Current_Graph.code, Modification)
        Current_Graph = Load_Graph_From_Code(New_Graph_Code)
            
    Return Best_Graph_From_History
```

---

### 3.2 TextGrad 优化器 (TextGradOptimizer)
**机制**：文本梯度下降。LLM 扮演 Loss Function 计算“文本批评”，并扮演反向传播引擎计算“文本梯度”，最后扮演优化器更新 Prompt。

#### 核心提示词 1: 损失计算 (`GENERAL_LOSS_PROMPT`)
用于评估 Agent 的输出质量，生成 Text Loss。

```text
"评估以下对任务的回复，并将其与提供的正确答案进行比较。
你的评估应涵盖以下几点，以简明的要点列表形式呈现：
- **正确性**: 回复是否正确解决了任务？
- **完整性**: 是否涵盖了所有方面？
- **清晰度**: 是否清晰且易于理解？
- **建议**: 如何改进或澄清回复？"
```

#### 核心提示词 2: 优化器更新 (`OPTIMIZER_SYSTEM_PROMPT`)
用于根据梯度更新 Prompt。

```text
"你是优化系统的一部分，负责改进文本变量（即 Prompt）。
你将被要求创造性地、批判性地改进指令提示词或系统提示词。

**[核心机制]**
你将收到一些反馈（梯度），利用这些反馈来改进变量。

**[输出格式]**
你**必须**通过发送包含在 `{new_variable_start_tag} {{improved variable}} {new_variable_end_tag}` 标签中的改进后的变量来给出你的回复。
你在标签之间发送的文本将直接替换原变量。"
```

#### 算法伪代码
```python
Algorithm TextGrad_Optimization:
    Input: Workflow_Graph, Dataset, Max_Steps
    
    # 将图中的 Prompt 转换为 TextGrad 的 Variable 对象（可求导）
    Optimizable_Variables = Get_All_Prompts(Workflow_Graph)
    
    For Step in 1 to Max_Steps:
        Batch_Data = Sample_Batch(Dataset)
        
        # 1. 前向传播 (Forward)
        # 执行工作流，构建计算图，记录每个 Prompt 对输出的贡献路径
        Outputs = Workflow_Graph.Execute(Batch_Data)
        
        # 2. 计算 Loss (LLM 评估)
        # Loss 是 LLM 生成的一段文本，描述输出与期望的差距
        Loss_Text = LLM_Evaluate(Outputs, Ground_Truth, GENERAL_LOSS_PROMPT)
        Loss_Variable = Variable(Loss_Text)
        
        # 3. 反向传播 (Backward)
        # 系统根据计算图，询问 LLM：“基于这个 Loss，前面的 System Prompt 应该如何修改？”
        # LLM 生成针对每个 Prompt 的具体修改建议（即“文本梯度”）
        Loss_Variable.Backward() 
        
        # 4. 优化器更新 (Optimizer Step)
        # 将 (旧 Prompt, 文本梯度) 发给 LLM，生成新 Prompt
        For Var in Optimizable_Variables:
            Gradient = Var.Get_Gradient()
            New_Prompt_Content = LLM_Update(Var.Value, Gradient, OPTIMIZER_SYSTEM_PROMPT)
            Var.Value = New_Prompt_Content
            
    Return Optimized_Workflow_Graph
```

---

### 3.3 EvoPrompt 优化器 (EvoPromptOptimizer)
**机制**：基于进化算法（GA/DE）。维护 Prompt 种群，通过变异和交叉生成新一代。

#### 核心提示词
*   **重写/初始化 (`ParaphraseAgent`)**:
```text
"任务：生成用户提供的指令的一个语义对等但措辞不同的版本。
输入：{instruction}
请提供改写后的版本..."
```

*   **遗传算法交叉 (`GA_Agent`)**:
```text
"请按步骤生成更好的提示词。
1. **交叉 (Crossover)**：将以下两个提示词（Prompt 1 和 Prompt 2）交叉生成一个新的提示词。
   Prompt 1: {parent1}
   Prompt 2: {parent2}
2. **变异 (Mutate)**：对第1步生成的提示词进行变异，生成最终的进化提示词。
严格保留原始 XML 标签结构。"
```

*   **差分进化 (`DE_Agent`)**:
```text
"1. 识别两个 Donor Prompts 之间的差异部分。
2. 随机变异这些差异部分。
3. 将变异部分结合到最佳 Prompt 中。
4. 将结果与当前 Prompt 进行交叉。"
```

#### 算法伪代码 (GA策略)
```python
Algorithm EvoPrompt_GA_Optimization:
    Input: Initial_Prompt, Population_Size, Iterations
    
    # 1. 初始化种群
    Population = [Initial_Prompt]
    While len(Population) < Population_Size:
        # 使用 LLM 重写生成多样化初始种群
        Population.append(LLM_Paraphrase(Initial_Prompt))
        
    For Generation in 1 to Iterations:
        # 2. 评估适应度
        Scores = Evaluate_On_DevSet(Population)
        
        # 3. 选择父代 (Roulette Wheel Selection)
        Parents = Select_Parents_Based_On_Score(Population, Scores)
        
        # 4. 进化产生子代
        Children = []
        While len(Children) < Population_Size:
            Parent1, Parent2 = Select_Pair(Parents)
            # 调用 LLM 进行交叉和变异
            Child = LLM_GA_Evolve(Parent1, Parent2)
            Children.append(Child)
            
        # 5. 更新种群 (保留精英 + 新子代)
        Population = Select_Survivors(Population + Children)
        
    Return Best_Prompt_In_Population
```

---

### 3.4 MIPRO 优化器 (MiproOptimizer)
**机制**：**多提示词指令提议优化器**。它将 Prompt 优化建模为超参数搜索问题，利用贝叶斯优化（TPE）在“指令候选集”和“少样本示例集”中寻找最佳组合。

#### 关键提示词机制
MIPRO 不使用单一的固定 Prompt，而是利用 `GroundedProposer` 动态生成候选。

*   **指令提议 (Instruction Proposal)**:
    系统将 **[数据摘要]** (Data Summary)、**[程序代码]** (Program Code) 和 **[历史示例]** (Few-shot Demos) 发送给 LLM，并要求：
```text
"针对这个任务提议 N 个可能提高表现的不同指令。"
```

#### 算法伪代码
```python
Algorithm MIPRO_Optimization:
    Input: Program (Workflow), Dataset, Num_Candidates, Trials
    
    # 1. 引导生成少样本示例 (Bootstrap)
    # 利用 Teacher Model 在训练集上生成高质量的输入-输出对作为候选 Few-shot
    Demo_Candidates = Bootstrap_Demos(Program, Dataset.Train)
    
    # 2. 提议指令候选 (Instruction Proposal)
    Instruction_Candidates = []
    For each Agent in Program:
        # 让 LLM 分析数据和任务，生成多个不同的指令变体
        # 例如：有的指令强调“一步步思考”，有的强调“简洁输出”
        Candidates = LLM_Propose_Instructions(Agent, Dataset.Train)
        Instruction_Candidates.append(Candidates)
        
    # 3. 贝叶斯优化搜索 (TPE Sampler)
    Study = Create_Optuna_Study()
    
    Function Objective(Trial):
        # a. 参数采样
        # 针对每个 Agent，从候选集中选择一个 Instruction 索引和一个 Demo Set 索引
        # 这是一个组合优化问题
        Selected_Config = {
            Agent_i: {
                "instruction": Trial.Suggest_Categorical(Instruction_Candidates[i]),
                "demos": Trial.Suggest_Categorical(Demo_Candidates[i])
            }
        }
        
        # b. 应用配置并评估
        Candidate_Program = Apply_Config(Program, Selected_Config)
        Score = Evaluate(Candidate_Program, Dataset.Validation)
        Return Score
        
    Study.Optimize(Objective, n_trials=Trials)
    
    Return Best_Program_Config
```

---

### 3.5 SEW 优化器 (SEWOptimizer)
**机制**：**结构进化工作流 (Structure Evolution Workflow)**。通过将工作流转换为不同的中间表示（Python代码、YAML、BPMN），利用 LLM 对这些表示进行“变异”。

#### 关键提示词 (Mutation Prompts)
SEW 使用一系列精心设计的“变异算子”来激发 LLM 的创造力。

```text
*   "以一种任何有自尊的 LLM 都不会做的方式修改此指令！"
    (旨在打破常规。)
*   "想象你需要遵循此指令。如果你想成为世界第一，你会对自己说什么？"
    (旨在增强角色感。)
*   "使用系统思维：将问题视为更大系统的一部分..."
    (改变思考风格。)
```

#### 算法伪代码
```python
Algorithm SEW_Optimization:
    Input: Initial_Graph, Representation_Scheme (e.g., "python", "yaml")
    
    Current_Graph = Initial_Graph
    
    For Step in 1 to Max_Steps:
        # 1. 转换表示
        # 将图结构转换为特定的文本格式，LLM 对不同格式的理解偏差能带来多样性
        Graph_Repr = Convert_To_Scheme(Current_Graph, Scheme)
        
        # 2. 生成变异 Prompt
        # 从算子库中随机选择一个变异风格 (Mutation Style)
        Mutation_Style = Random_Select(Mutation_Prompts)
        Prompt = Construct_Prompt(Graph_Repr, Mutation_Style)
        
        # 3. LLM 变异结构
        # LLM 输出新的图表示文本
        New_Graph_Repr = LLM.Generate(Prompt)
        
        # 4. 解析与评估
        New_Graph = Parse_From_Scheme(New_Graph_Repr, Scheme)
        Score = Evaluate(New_Graph)
        
        # 5. 贪婪更新
        If Score > Best_Score:
            Current_Graph = New_Graph
            Best_Score = Score
            
    Return Current_Graph
```

---

## 4. 记忆与检索增强 (Memory & RAG)

### 4.1 动态记忆管理 (Memory Manager)
EvoAgentX 配备了长期记忆模块，支持智能体在运行过程中动态读写记忆。

*   **核心逻辑**: 在每次交互后，Memory Manager 会分析新的上下文，决定是**新增**一条记忆、**更新**已有记忆，还是**删除**过时记忆。
*   **提示词 (`MANAGER_PROMPT`)**:
```text
"根据输入数据，决定对批次中的每一条记忆执行 **add**、**update** 或 **delete**。
规则：
- 缺乏 ID 且内容新颖 -> Add
- 包含 ID 且内容更新 -> Update
- 显式删除指令 -> Delete"
```

### 4.2 检索增强生成 (RAG)
框架集成了高级 RAG 技术以增强 Agent 的知识获取能力。

*   **HyDE (Hypothetical Document Embedding)**:
    *   **逻辑**: 在检索前，先让 LLM 生成一个“假设的完美文档”，然后用该文档的向量去检索真实文档，解决查询与文档语义空间不匹配的问题。
    *   **提示词**: 
```text
"分析查询语言，用相同语言生成一个假设文档。该文档应是一个简短、连贯的段落，假装它就是能回答该查询的知识库文档。"
```

*   **Graph RAG (实体关系提取)**:
    *   **逻辑**: 从非结构化文本中提取实体（Entities）和关系（Relations），构建知识图谱。
    *   **提示词**: 
        *   `ENTITY_EXTRACT_PROMPT`: 
```text
"提取实体及其类型（人、组织等）。"
```
        *   `RELATION_EXTRACT_PROMPT`: 
```text
"识别实体间明确的有向关系（为...工作、位于...）。"
```
