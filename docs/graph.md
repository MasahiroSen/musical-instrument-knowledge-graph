# 图谱材料说明

## 期末图谱快照

`release-assets/知识图谱文件.dump` 是期末材料中的 Neo4j 数据库备份。该文件不进入 Git 提交；发布时可添加到 GitHub Release。`graph/schema/final/`、`graph/queries/` 是同期保存的 Schema 与查询材料，但尚未通过恢复数据库验证它们和快照完全一致。

该备份的存储格式为 `block-block-1.1`，工具报告格式引入于 Neo4j 5.14.0；这不等于创建备份时的 Neo4j 软件版本。已在隔离目录使用 Neo4j Community 2026.11.0 加载并启动备份副本，实际查询到 1170 个乐器节点。请勿覆盖已有数据库。

当前待发布副本的 SHA-256：`CECEA9C3840B78FD8D976E1060F4D161076909971E1C5E29A0B8B889A8F54C1A`。

## 重新生成前端数据

前端所用文件由图谱快照导出：文物节点属性、乐器的直接关系和部件的关联关系来自图谱；类型字段从 `graph/export/legacy_instrument_types.json` 按记录 ID 补充。脚本不生成置信度或推测缺失字段。图谱导出保存节点、标签、属性及关系，Neo4j element ID 仅用于单次导出内部连接。

启动一个已恢复期末快照的独立数据库后，安装 `neo4j` Python driver，在仓库根目录执行：

```bash
python -m pip install neo4j
python graph/export/export_graph.py --uri bolt://localhost:7687 --database neo4j --output graph-snapshot.json
python graph/export/build_frontend_data.py --graph graph-snapshot.json --output visualization/src/data/artifacts.json
```

如数据库启用了认证，请先通过环境变量同时设置 `NEO4J_USER` 与 `NEO4J_PASSWORD`；导出使用只读会话。`graph-snapshot.json` 包含整个数据库，应按数据公开权限妥善保管，不建议直接提交。

## 严格本体对齐导入脚本

`graph/import/one_click_import_neo4j_strict_instanceof.py` 是项目中另一份导入实现，读取同目录下的 `完整器物条目_便于查看.json` 及 `ontology/乐器文物.rdf`。它使用 `INSTANCE_OF` 连接实例和本体类；其建模方式、历史统计与期末报告中的图谱描述存在差异，因此不要假定它重建的是上述期末快照。

脚本需要 Python、Neo4j Python driver 和 RDFLib。请事先自行安装依赖，并准备独立测试数据库：

```bash
python -m pip install neo4j rdflib
```

通过环境变量配置 `NEO4J_PASSWORD`，可选设置 `NEO4J_URI`（默认 `bolt://localhost:7687`）和 `NEO4J_USER`（默认 `neo4j`）。例如在 PowerShell 中：

```powershell
$env:NEO4J_PASSWORD = Read-Host 'Neo4j password'
python graph/import/one_click_import_neo4j_strict_instanceof.py
Remove-Item Env:NEO4J_PASSWORD
```

原脚本缺少 Python 依赖时会尝试自动安装。`CLEAR_DATABASE` 默认为 `False`；它有清空数据库的选项，调整之前务必确认目标数据库。运行会向目标数据库写入，并覆盖脚本目录内同名的导入报告。

随附的 `docs/reports/neo4j_import_consistency_report.json` 是历史运行结果，记录 1225 条 records、10955 个实例节点、54347 条关系，以及 12 条 ERROR 和 4714 条 WARNING。这些是该次导入的统计，尚未验证与期末快照一致，也不能代替当前运行检查。

## 其他 Schema

`graph/schema/proposed/` 是独立的 Neo4j 设计方案，包含英文标签、关系、约束和映射文件；它并非已经证明的期末数据库结构。使用之前应先结合实际数据库核对，不能直接将约束当成期末图谱的恢复步骤。
