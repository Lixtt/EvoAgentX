# 工具集成机制详解

本文档详细说明 EvoAgentX 框架中工具如何传递给 Agent，以及工具调用的完整流程。

## 目录

1. [工具信息传递流程](#工具信息传递流程)
2. [工具调用机制](#工具调用机制)
3. [WorkFlowGenerator 中的工具信息](#workflowgenerator-中的工具信息)
4. [完整示例](#完整示例)

---

## 工具信息传递流程

### 1. 工作流生成阶段

当使用 `WorkFlowGenerator` 生成工作流时，工具信息通过以下路径传递：

```
WorkFlowGenerator (tools) 
  → AgentGenerator (tools)
    → AgentGeneration.execute() 
      → 将工具信息添加到生成 prompt 中
        → LLM 生成 agent 配置（包含 tool_names）
```

**关键代码位置：**

```python
# evoagentx/workflow/workflow_generator.py
class WorkFlowGenerator:
    tools: Optional[List[Toolkit]] = Field(default=None, description="A list of tools that can be used in the workflow.")
    
    def init_module(self):
        if self.agent_generator is None:
            self.agent_generator = AgentGenerator(llm=self.llm, tools=self.tools)
```

```python
# evoagentx/actions/agent_generation.py
class AgentGeneration:
    def execute(self, ...):
        if self.tools:
            tool_description = [
                {
                    tool.name: [
                        s["function"]["description"] for s in tool.get_tool_schemas()
                    ],
                }
                for tool in self.tools
            ]
            prompt_params_values["tools"] = AGENT_GENERATION_TOOLS_PROMPT.format(tools_description=tool_description)
```

**生成的 Agent 配置中会包含：**

```json
{
  "name": "arxiv_search_agent",
  "tool_names": ["ArxivToolkit"],
  "prompt": "...",
  ...
}
```

### 2. Agent 创建阶段

当 `AgentManager.add_agents_from_workflow()` 创建 Agent 时：

```python
# evoagentx/agents/agent_manager.py
def add_agents_from_workflow(self, workflow_graph, llm_config, ...):
    for node in workflow_graph.nodes:
        for agent_data in node.agents:
            # 根据 tool_names 解析实际工具对象
            self.update_tools(agent_data)  # 将 tool_names 转换为 tools
            agent = CustomizeAgent.from_dict(agent_data, ...)
            self.agents.append(agent)
```

**关键点：**
- `tool_names` 只是工具名称列表（如 `["ArxivToolkit"]`）
- `AgentManager.update_tools()` 会根据 `tool_names` 从 `AgentManager.tools` 中找到对应的工具对象
- 最终创建的 `CustomizeAgent` 会包含实际的工具对象列表

---

## 工具调用机制

### 1. Prompt 中的工具信息

**重要：生成的 prompt 中并不直接包含工具调用指令，而是在执行时动态添加。**

当 Agent 执行 Action 时，`CustomizeAction.prepare_action_prompt()` 会：

```python
# evoagentx/actions/customize_action.py
def prepare_action_prompt(self, inputs, system_prompt, **kwargs):
    if self.prompt:
        prompt = self.prompt.format(**prompt_params_values)
        if self.tools:
            # 动态添加工具调用模板
            tools_schemas = [j["function"] for i in [tool.get_tool_schemas() for tool in self.tools] for j in i]
            prompt += "\n\n" + TOOL_CALLING_TEMPLATE.format(tools_description=tools_schemas)
        return prompt
```

**TOOL_CALLING_TEMPLATE 包含：**
- 可用工具列表和描述
- 工具调用格式说明
- 工具调用示例

### 2. LLM 输出解析

LLM 的输出会被解析，查找 `<ToolCalling>...</ToolCalling>` 标签：

```python
# evoagentx/actions/customize_action.py
def _extract_tool_calls(self, llm_output: str) -> List[dict]:
    pattern = r"<ToolCalling>\s*(.*?)\s*</ToolCalling>"
    matches = re.findall(pattern, llm_output, re.DOTALL)
    # 解析 JSON 格式的工具调用
    ...
```

**工具调用格式：**

```xml
<ToolCalling>
[
  {
    "function_name": "arxiv_search",
    "function_args": {
      "query": "machine learning",
      "max_results": 5
    }
  }
]
</ToolCalling>
```

### 3. 工具执行

解析到工具调用后，会执行工具：

```python
# evoagentx/actions/customize_action.py
def execute(self, ...):
    while True:
        llm_response = llm.generate(messages=conversation)
        tool_call_args = self._extract_tool_calls(llm_response.content)
        
        if not tool_call_args:
            break  # 没有工具调用，结束循环
        
        # 执行工具调用
        results = self._calling_tools(tool_call_args)
        
        # 将工具调用结果添加到对话历史
        conversation.append({
            "role": "assistant", 
            "content": TOOL_CALLING_HISTORY_PROMPT.format(
                iteration_number=time_out,
                tool_call_args=f"{tool_call_args}",
                results=f"{results}"
            )
        })
```

**关键点：**
- 工具调用是**迭代式**的：LLM 可以多次调用工具
- 每次工具调用结果会添加到对话历史中
- LLM 可以根据工具结果决定是否需要继续调用工具
- 最多执行 `max_tool_try` 次迭代（默认 2 次）

### 4. 输出提取

工具调用完成后，从最终 LLM 输出中提取结构化结果：

```python
def _extract_output(self, llm_output, llm, **kwargs):
    # 使用 parse_mode 解析输出
    # 如果解析失败，使用 LLM 进行二次提取
    ...
```

---

## WorkFlowGenerator 中的工具信息

### 1. 工具信息可见性

**是的，`WorkFlowGenerator` 可以看到工具信息。**

```python
# evoagentx/workflow/workflow_generator.py
class WorkFlowGenerator:
    tools: Optional[List[Toolkit]] = Field(default=None, description="A list of tools that can be used in the workflow.")
    
    def get_tool_info(self):
        self.tool_info = [
            {
                tool.name: [
                    s["function"]["description"] for s in tool.get_tool_schemas()
                ],
            }
            for tool in self.tools
        ]
```

### 2. 工具信息如何影响生成

**在生成 Agent 时，工具信息会被添加到 prompt 中：**

```python
# evoagentx/prompts/tool_calling.py
AGENT_GENERATION_TOOLS_PROMPT = """
In the following Tools Description section, you are offered with the following tools. 
A short description of each functionality is also provided for each tool.
You should assign tools to agent if you think it would be helpful for the agent to use the tool.
A sample output for tool argument looks like this following line (The example tools are not real tools): 
tools: ["File Tool", "Browser Tool"]

**Tools Description**
{tools_description}
"""
```

**这意味着：**
- LLM 在生成 Agent 时可以看到所有可用工具
- LLM 会根据任务需求决定哪些 Agent 需要使用哪些工具
- 生成的 Agent 配置中会包含 `tool_names` 字段

### 3. 工具信息传递路径

```
用户代码: WorkFlowGenerator(tools=[ArxivToolkit, FileToolkit])
  ↓
WorkFlowGenerator.tools
  ↓
AgentGenerator(tools=self.tools)
  ↓
AgentGeneration.execute() 
  ↓
prompt_params_values["tools"] = AGENT_GENERATION_TOOLS_PROMPT.format(...)
  ↓
LLM 生成 agent 配置（包含 tool_names）
  ↓
WorkFlowGraph.nodes[].agents[].tool_names = ["ArxivToolkit"]
```

---

## 完整示例

### 示例：Arxiv 论文搜索 Agent

**1. 工作流生成阶段：**

```python
tools = [ArxivToolkit()]
wf_generator = WorkFlowGenerator(llm=llm, tools=tools)
workflow_graph = wf_generator.generate_workflow(goal="搜索论文...")
```

**2. 生成的 Agent 配置：**

```json
{
  "name": "arxiv_search_agent",
  "tool_names": ["ArxivToolkit"],
  "prompt": "### Objective\nUse the ArxivToolkit to search...",
  ...
}
```

**3. Agent 创建阶段：**

```python
agent_manager = AgentManager(tools=tools)  # 传入实际工具对象
agent_manager.add_agents_from_workflow(workflow_graph, llm_config)
# update_tools() 会将 tool_names 转换为实际工具对象
```

**4. 执行阶段：**

```python
# CustomizeAction.prepare_action_prompt() 会动态添加工具调用模板
prompt = agent.prompt.format(goal=goal)
prompt += "\n\n" + TOOL_CALLING_TEMPLATE.format(tools_description=...)

# LLM 输出可能包含：
"""
我需要搜索论文，让我调用工具。

<ToolCalling>
[{
  "function_name": "arxiv_search",
  "function_args": {
    "query": "machine learning",
    "max_results": 5
  }
}]
</ToolCalling>
"""

# 代码解析并执行工具调用
results = action._calling_tools(tool_call_args)

# 工具结果添加到对话历史，LLM 继续处理
```

---

## 总结

### 关键要点

1. **工具信息传递：**
   - 生成阶段：工具信息通过 prompt 传递给 LLM，LLM 决定哪些 Agent 需要工具
   - 创建阶段：`tool_names` 被解析为实际工具对象
   - 执行阶段：工具调用模板动态添加到 prompt 中

2. **工具调用机制：**
   - **不是**根据输出格式自动调用
   - LLM 需要在输出中显式包含 `<ToolCalling>` 标签
   - 工具调用是迭代式的，LLM 可以根据结果决定是否继续调用

3. **WorkFlowGenerator 的工具可见性：**
   - **可以**看到工具信息
   - 工具信息会影响 Agent 生成过程
   - LLM 会根据工具能力决定 Agent 配置

### 为什么生成的 prompt 中没有工具信息？

**设计原因：**
- 生成的 prompt 是**任务描述**，告诉 Agent "做什么"
- 工具调用信息是**执行时动态添加**的，告诉 Agent "怎么做"
- 这样设计的好处：
  - 生成的 prompt 更简洁，专注于任务本身
  - 工具调用格式统一，便于维护
  - 可以根据实际可用的工具动态调整

### 工具调用流程图

```
执行开始
  ↓
准备 prompt（包含工具调用模板）
  ↓
LLM 生成响应
  ↓
解析工具调用（查找 <ToolCalling> 标签）
  ↓
有工具调用？
  ├─ 是 → 执行工具 → 将结果添加到对话历史 → 继续循环
  └─ 否 → 提取最终输出 → 结束
```

---

## 相关文件

- `evoagentx/workflow/workflow_generator.py` - 工作流生成器
- `evoagentx/actions/agent_generation.py` - Agent 生成逻辑
- `evoagentx/actions/customize_action.py` - 工具调用执行逻辑
- `evoagentx/agents/agent_manager.py` - Agent 管理，工具解析
- `evoagentx/prompts/tool_calling.py` - 工具调用相关 prompt 模板


