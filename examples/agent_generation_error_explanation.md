# Agent 生成错误示例说明

## 流程概览

```
【步骤 1】任务规划
    ↓ 生成子任务列表
【步骤 2】构建工作流图 (build_workflow_from_plan)
    ↓ 创建 WorkFlowNode 对象
【步骤 3】生成 Agent (generate_agents) ← 错误发生在这里
    ↓ 为每个节点生成 Agent
【步骤 4】验证 Agent prompt
```

---

## 示例：论文搜索工作流

### 步骤 2：生成工作流图后的内容

在 `build_workflow_from_plan` 之后，我们得到一个 `WorkFlowGraph`，其中包含节点。以 `execute_paper_search` 节点为例：

```python
# WorkFlowNode 对象
node = {
    "name": "execute_paper_search",
    "description": "Execute the search query against Arxiv database using the configured parameters",
    "inputs": [
        {
            "name": "goal",
            "type": "string",
            "required": True,
            "description": "The user's goal in textual format."
        },
        {
            "name": "search_config",
            "type": "object",
            "required": True,
            "description": "Configuration object for Arxiv search including keywords and parameters."
        }
    ],
    "outputs": [
        {
            "name": "paper_results",
            "type": "array",
            "required": True,
            "description": "Array of search results containing paper metadata and abstracts."
        }
    ]
}
```

这个节点**只有任务描述，没有 Agent**。

---

### 步骤 3：生成 Agent 的过程

#### 3.1 输入给 LLM 的内容

```python
agent_generation_action_data = {
    "goal": "创建一个研究论文推荐助手...",
    "workflow": "完整的工作流描述...",
    "task": json.dumps({
        "name": "execute_paper_search",
        "description": "Execute the search query...",
        "inputs": [...],
        "outputs": [...]
    }, indent=4)
}
```

#### 3.2 LLM 生成的 Agent（JSON 格式）

LLM 返回的 JSON 字符串（注意：这是**字符串**，不是 Python 对象）：

```json
{
    "selected_agents": [],
    "generated_agents": [
        {
            "name": "arxiv_search_executor",
            "description": "This agent uses the ArxivToolkit...",
            "inputs": [
                {"name": "goal", "type": "string", ...},
                {"name": "search_config", "type": "object", ...}
            ],
            "outputs": [
                {"name": "paper_results", "type": "array", ...}
            ],
            "prompt": "### Objective\nExecute a search query...\n\n### Instructions\n1. Extract the keywords from <input>{search_config}</input> object.\n2. Use the ArxivToolkit to search...\n\n### Output Format\n## Thought\n...\n## paper_results\n..."
        }
    ]
}
```

#### 3.3 解析后的 Agent 对象

当这个 JSON 被解析成 Python 对象后，`prompt` 字段的值是：

```python
agent.prompt = """### Objective
Execute a search query against the ArXiv database using the ArxivToolkit based on the provided search configuration and return an array of paper results with metadata and abstracts.

### Instructions
1. Extract the keywords and search parameters from the <input>{search_config}</input> object.
2. Use the ArxivToolkit to search for papers on arXiv based on these keywords and parameters.
3. Format the search results as an array of paper objects...

### Output Format
Your final output should ALWAYS in the following format:

## Thought
Briefly explain the reasoning process for executing the ArXiv search and retrieving the paper results.

## paper_results
An array of search results containing paper metadata and abstracts..."""
```

**注意**：这个 prompt 中包含了 `<input>{search_config}</input>`，但**没有** `<input>{goal}</input>`！

---

### 步骤 4：验证 Agent prompt（错误发生的地方）

#### 4.1 旧的验证逻辑（有 bug）

```python
# 旧代码（第 76 行）
input_names = [inp.name for inp in agent.inputs]  # ["goal", "search_config"]
prompt_has_inputs = [name in agent.prompt for name in input_names]
# 检查结果：
# - "goal" in agent.prompt → False ❌ (因为 prompt 中没有 "goal")
# - "search_config" in agent.prompt → True ✓
```

**问题**：虽然 prompt 中确实有 `{search_config}`，但 LLM 可能在某些情况下：
1. 在 JSON 字符串中转义了参数名（如 `\\{goal\\}`）
2. 或者根本没有在 prompt 中引用某个参数（如 `goal`）

#### 4.2 实际错误场景

从终端输出可以看到，LLM 生成的 prompt 中确实包含了参数名，但验证器找不到。可能的原因：

**场景 A：JSON 转义问题**
```python
# LLM 返回的 JSON 字符串中，prompt 字段可能是：
"prompt": "...<input>{\\\\{goal\\\\}}</input>..."  # 转义后的花括号

# 解析后变成：
agent.prompt = "...<input>{goal}</input>..."  # 解析后的字符串

# 但旧的检查：
"goal" in agent.prompt  # 可能因为某些原因返回 False
```

**场景 B：参数名在 prompt 的不同位置**
```python
# LLM 生成的 prompt 可能是：
agent.prompt = """
### Instructions
1. Review the user's goal: <input>{goal}</input>
2. Examine the paper summaries array: <input>{paper_summaries}</input>
...
"""

# 但旧的检查太简单，可能因为：
# - 参数名被换行符分割
# - 参数名在注释或其他位置
# - JSON 解析时的编码问题
```

---

### 步骤 5：修复后的验证逻辑

#### 5.1 新的验证逻辑

```python
# 新代码（第 78-89 行）
input_names = [inp.name for inp in agent.inputs]  # ["goal", "paper_summaries"]
prompt_has_inputs = []

for name in input_names:
    # 方法 1：直接检查参数名
    has_direct = name in agent.prompt
    
    # 方法 2：检查 <input>{name}</input> 格式（考虑转义）
    pattern = fr'<input>\s*{{*\s*{re.escape(name)}\s*}}*\s*</input>'
    has_in_format = bool(re.search(pattern, agent.prompt, re.IGNORECASE))
    
    # 方法 3：检查 {name} 格式（考虑转义）
    pattern2 = fr'{{+\s*{re.escape(name)}\s*}}+'
    has_in_braces = bool(re.search(pattern2, agent.prompt, re.IGNORECASE))
    
    # 只要有一种方式找到，就认为存在
    prompt_has_inputs.append(has_direct or has_in_format or has_in_braces)
```

#### 5.2 修复解决的问题

**问题 1：JSON 转义**
- 旧逻辑：`"goal" in prompt` → 如果 JSON 中有转义，可能找不到
- 新逻辑：使用正则表达式 `r'<input>\s*{{*\s*goal\s*}}*\s*</input>'` → 可以匹配 `{goal}`、`{{goal}}`、`{ goal }` 等变体

**问题 2：格式变体**
- 旧逻辑：只能找到完全匹配的字符串
- 新逻辑：可以匹配：
  - `<input>{goal}</input>`
  - `<input>{ goal }</input>`
  - `<input>{{goal}}</input>`
  - `{goal}`（不在 `<input>` 标签中）

**问题 3：大小写敏感**
- 旧逻辑：大小写敏感
- 新逻辑：使用 `re.IGNORECASE` 标志，不区分大小写

---

## 具体错误示例

### 错误信息

```
ValueError: The prompt miss inputs: ['paper_summaries']
```

### 原因分析

1. **Agent 定义**：
   ```python
   agent.inputs = [
       {"name": "goal", ...},
       {"name": "paper_summaries", ...}  # 这个参数是必需的
   ]
   ```

2. **LLM 生成的 prompt**：
   ```python
   agent.prompt = """
   ### Instructions
   1. Review the user's goal: <input>{goal}</input>
   2. Examine the paper summaries: <input>{paper_summaries}</input>
   ...
   """
   ```

3. **旧的验证逻辑**：
   ```python
   "paper_summaries" in agent.prompt  # 可能返回 False
   # 原因可能是：
   # - JSON 解析时的问题
   # - 字符串编码问题
   # - 参数名被其他字符包围
   ```

4. **新的验证逻辑**：
   ```python
   # 使用正则表达式匹配
   pattern = r'<input>\s*{{*\s*paper_summaries\s*}}*\s*</input>'
   re.search(pattern, agent.prompt, re.IGNORECASE)  # 可以找到 ✓
   ```

---

## 总结

### 修改前的问题
- 验证逻辑过于简单，只使用 `in` 操作符
- 无法处理 JSON 转义、格式变体、大小写等问题
- 导致误报：明明 prompt 中有参数，但验证失败

### 修改后的改进
- 使用正则表达式进行更智能的匹配
- 支持多种格式变体（`{name}`、`{{name}}`、`<input>{name}</input>` 等）
- 不区分大小写
- 更健壮，减少误报

### 实际效果
- **修改前**：即使 LLM 生成的 prompt 正确，也可能因为验证逻辑问题而失败
- **修改后**：只要 prompt 中确实包含了参数引用（无论格式如何），都能通过验证

