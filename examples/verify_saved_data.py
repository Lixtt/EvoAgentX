"""
验证保存的执行数据

此脚本用于验证 full_workflow_with_saving.py 保存的数据是否完整和正确。
"""

import json
import sys
from pathlib import Path
from evoagentx.workflow.workflow_graph import WorkFlowGraph
from evoagentx.storages.base import StorageHandler
from evoagentx.storages.storages_config import StoreConfig, DBConfig

def check_file_exists(file_path: Path, description: str) -> bool:
    """检查文件是否存在"""
    exists = file_path.exists()
    status = "✓" if exists else "✗"
    print(f"{status} {description}: {file_path}")
    if exists:
        size = file_path.stat().st_size
        print(f"    大小: {size:,} 字节")
    return exists


def verify_execution(execution_id: str, base_dir: Path = Path("./data/full_workflow_demo")):
    """验证执行记录"""
    print("=" * 80)
    print(f"验证执行记录: {execution_id}")
    print("=" * 80)
    print()
    
    exec_dir = base_dir / "executions" / execution_id
    
    if not exec_dir.exists():
        print(f"❌ 执行目录不存在: {exec_dir}")
        return False
    
    print("【文件检查】")
    print("-" * 80)
    
    # 检查必需文件
    required_files = {
        "execution_report.json": exec_dir / "execution_report.json",
        "workflow_config.json": exec_dir / "configs" / "workflow_config.json",
        "agents_config.json": exec_dir / "configs" / "agents_config.json",
        "full_trajectory.json": exec_dir / "trajectory" / "full_trajectory.json",
        "messages.jsonl": exec_dir / "trajectory" / "messages.jsonl",
        "summary.json": exec_dir / "trajectory" / "summary.json",
    }
    
    all_exist = True
    for desc, path in required_files.items():
        if not check_file_exists(path, desc):
            all_exist = False
    
    print()
    
    # 检查可选文件
    print("【可选文件检查】")
    print("-" * 80)
    optional_files = {
        "memory_mapping.json": exec_dir / "memory" / "memory_mapping.json",
        "rag_index": exec_dir / "memory" / "rag_index",
    }
    
    for desc, path in optional_files.items():
        check_file_exists(path, desc)
    
    print()
    
    # 验证 JSON 文件格式
    print("【JSON 格式验证】")
    print("-" * 80)
    
    try:
        # 验证执行报告
        with open(exec_dir / "execution_report.json", "r", encoding="utf-8") as f:
            report = json.load(f)
        print("✓ execution_report.json 格式正确")
        print(f"  执行 ID: {report.get('execution_id')}")
        print(f"  工作流目标: {report.get('goal', 'N/A')[:50]}...")
        print(f"  保存的文件数: {len(report.get('files_saved', {}))}")
    except Exception as e:
        print(f"✗ execution_report.json 格式错误: {e}")
        all_exist = False
    
    try:
        # 验证轨迹摘要
        with open(exec_dir / "trajectory" / "summary.json", "r", encoding="utf-8") as f:
            summary = json.load(f)
        print("✓ summary.json 格式正确")
        print(f"  总消息数: {summary.get('total_messages', 0)}")
        print(f"  完成任务数: {len(summary.get('completed_tasks', []))}")
    except Exception as e:
        print(f"✗ summary.json 格式错误: {e}")
        all_exist = False
    
    try:
        # 验证完整轨迹
        with open(exec_dir / "trajectory" / "full_trajectory.json", "r", encoding="utf-8") as f:
            trajectory = json.load(f)
        print("✓ full_trajectory.json 格式正确")
        print(f"  轨迹步骤数: {len(trajectory.get('trajectory', []))}")
        print(f"  执行数据键数: {len(trajectory.get('execution_data', {}))}")
    except Exception as e:
        print(f"✗ full_trajectory.json 格式错误: {e}")
        all_exist = False
    
    try:
        # 验证 JSONL
        message_count = 0
        with open(exec_dir / "trajectory" / "messages.jsonl", "r", encoding="utf-8") as f:
            for line in f:
                json.loads(line)
                message_count += 1
        print(f"✓ messages.jsonl 格式正确")
        print(f"  消息行数: {message_count}")
    except Exception as e:
        print(f"✗ messages.jsonl 格式错误: {e}")
        all_exist = False
    
    try:
        # 验证工作流配置
        graph = WorkFlowGraph.from_file(str(exec_dir / "configs" / "workflow_config.json"))
        print("✓ workflow_config.json 格式正确，可以加载")
        print(f"  节点数: {len(graph.nodes)}")
        print(f"  边数: {len(graph.edges)}")
    except Exception as e:
        print(f"✗ workflow_config.json 格式错误: {e}")
        all_exist = False
    
    print()
    
    # 验证数据库
    print("【数据库验证】")
    print("-" * 80)
    
    db_path = base_dir / "storage.db"
    if db_path.exists():
        try:
            storage_config = StoreConfig(
                dbConfig=DBConfig(db_name="sqlite", path=str(db_path))
            )
            storage_handler = StorageHandler(storageConfig=storage_config)
            
            # 加载数据
            all_data = storage_handler.load()
            
            print("✓ 数据库连接成功")
            print(f"  工作流记录数: {len(all_data.get('workflow', []))}")
            print(f"  Agent 记录数: {len(all_data.get('agent', []))}")
            print(f"  记忆记录数: {len(all_data.get('memory', []))}")
            print(f"  历史记录数: {len(all_data.get('history', []))}")
            print(f"  索引记录数: {len(all_data.get('indexing', []))}")
            
            # 检查当前执行是否在数据库中
            workflows = all_data.get('workflow', [])
            found = any(wf.get('name') == execution_id for wf in workflows)
            if found:
                print(f"✓ 执行记录 {execution_id} 已在数据库中")
            else:
                print(f"⚠ 执行记录 {execution_id} 未在数据库中")
        except Exception as e:
            print(f"✗ 数据库验证失败: {e}")
    else:
        print("⚠ 数据库文件不存在")
    
    print()
    
    # 总结
    print("=" * 80)
    if all_exist:
        print("✓ 验证通过：所有必需文件存在且格式正确")
    else:
        print("✗ 验证失败：部分文件缺失或格式错误")
    print("=" * 80)
    
    return all_exist


def list_all_executions(base_dir: Path = Path("./data/full_workflow_demo")):
    """列出所有执行记录"""
    executions_dir = base_dir / "executions"
    
    if not executions_dir.exists():
        print(f"执行目录不存在: {executions_dir}")
        return []
    
    executions = []
    for exec_dir in executions_dir.iterdir():
        if exec_dir.is_dir() and exec_dir.name.startswith("exec_"):
            report_path = exec_dir / "execution_report.json"
            if report_path.exists():
                try:
                    with open(report_path, "r", encoding="utf-8") as f:
                        report = json.load(f)
                    executions.append({
                        "id": exec_dir.name,
                        "goal": report.get("goal", "N/A"),
                        "completed_at": report.get("completed_at", "N/A"),
                        "path": str(exec_dir)
                    })
                except:
                    executions.append({
                        "id": exec_dir.name,
                        "goal": "N/A",
                        "completed_at": "N/A",
                        "path": str(exec_dir)
                    })
    
    return sorted(executions, key=lambda x: x["completed_at"], reverse=True)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        # 验证指定的执行 ID
        execution_id = sys.argv[1]
        verify_execution(execution_id)
    else:
        # 列出所有执行并让用户选择
        print("查找所有执行记录...")
        print()
        
        executions = list_all_executions()
        
        if not executions:
            print("未找到任何执行记录")
            print("请先运行: python examples/full_workflow_with_saving.py")
            sys.exit(1)
        
        print("找到的执行记录:")
        print("-" * 80)
        for idx, exec_info in enumerate(executions, 1):
            print(f"{idx}. {exec_info['id']}")
            print(f"   目标: {exec_info['goal'][:60]}...")
            print(f"   完成时间: {exec_info['completed_at']}")
            print()
        
        if len(executions) == 1:
            execution_id = executions[0]['id']
            print(f"自动验证: {execution_id}")
            print()
            verify_execution(execution_id)
        else:
            try:
                choice = input("请选择要验证的执行记录编号（或直接输入执行 ID）: ").strip()
                
                if choice.isdigit():
                    idx = int(choice) - 1
                    if 0 <= idx < len(executions):
                        execution_id = executions[idx]['id']
                    else:
                        print("无效的编号")
                        sys.exit(1)
                else:
                    execution_id = choice
                
                print()
                verify_execution(execution_id)
            except KeyboardInterrupt:
                print("\n已取消")
                sys.exit(0)

