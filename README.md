# 中国传统乐器文物知识图谱

围绕中国传统乐器考古文物，整理本体与文物数据，构建 Neo4j 知识图谱，并提供文物检索和统计可视化演示。项目研究范围以体鸣类传统乐器文物为主。

![Schema 主图](docs/images/Schema主图.png)

## 项目组成

- **本体**：`ontology/` 保存 OWL、RDF 本体和设计表，描述乐器文物及其类别、部件、出土地点、时代等概念。
- **图谱**：`graph/` 保存期末 Schema、示例查询、另一版严格本体对齐导入脚本及其数据。期末 Neo4j 数据库快照作为单独的 Release 附件发布。
- **可视化**：`visualization/` 是 Vue 3 + D3 的前端演示，提供文物检索、详情、相似文物及统计图表。

可视化前端读取从最终图谱导出的 `visualization/src/data/artifacts.json`，不直接连接 Neo4j，也不会实时同步。图谱未保存乐器类型，1080 条通过记录 ID 从旧前端补充，90 条保持未知；类型归一化规则及统计口径见 [前端 README](visualization/README.md)。

## 目录

```text
ontology/               OWL、RDF 和本体设计表
graph/import/           严格本体对齐导入脚本和输入数据
graph/export/           图谱导出、前端转换和旧类型映射
graph/schema/final/     期末材料中的 Schema 图和表
graph/schema/proposed/  单独的 Neo4j Schema 设计方案
graph/queries/          期末关键子图和 Cypher 查询
visualization/          Vue + D3 前端演示
docs/                   图谱、数据来源和发布说明及项目图片
release-assets/         待发布的 Neo4j 快照，不纳入 Git 版本记录
```

## 运行可视化系统

需要 Node.js 和 npm。在仓库根目录运行：

```bash
cd visualization
npm ci
npm run dev
```

浏览器打开终端提示的地址，通常是 `http://localhost:5173/`。构建和预览：

```bash
npm run build
npm run preview
```

目前使用 HTML5 history 路由；部署到静态网站时需根据部署路径配置 Vite base，并处理子路径刷新和回退，不能直接假设 GitHub Pages 已可用。

## 本体和图谱

可以在 Protégé 等工具中打开 `ontology/中国音乐文物本体.owl` 或 `ontology/乐器文物.rdf`。两者均为项目中保留的本体文件；尚未确认它们与期末 Neo4j 快照的精确版本对应关系。

期末图谱快照可从仓库 Releases 下载，附件名为 `instrument-knowledge-graph.dump`；本地副本位于被 Git 忽略的 `release-assets/知识图谱文件.dump`。备份已在 Neo4j Community 2026.11.0 的独立环境恢复并查询，创建快照时的 Neo4j 版本尚待确认。`graph/queries/` 保存原期末查询文档。

`graph/import/` 提供另一份严格本体对齐导入脚本和输入数据，**不能认定其能够重建期末快照**。脚本配置及历史检查结果见 [图谱说明](docs/graph.md)；`graph/schema/proposed/` 为另一份设计方案，不应直接当作期末快照的实际 Schema。

## 数据来源和使用范围

项目材料主要参考《中国音乐文物大系》等文献。仓库包含从文献整理和抽取的文物记录、文本及标注；前端数据和导入数据的来源与公开再分发权限尚需逐项核对。请阅读 [数据来源说明](docs/data-sources.md)。

本项目尚未指定开源许可证；在确认项目成员权利、第三方数据和素材使用许可前，请勿将其理解为允许任意再分发。

## 当前限制

- 前端使用最终图谱的离线导出，不是 Neo4j 的在线查询界面。
- 数据库快照已在隔离目录用 Neo4j Community 2026.11.0 恢复并查询；创建时的 Neo4j 版本及其与另一套导入脚本的对应关系尚未确认。
- 历史导入报告有错误与警告；不同数据产物的记录数和构建口径并不一定一致。
- 数据来自既有图谱与旧前端的类型字段，仍需结合原始资料核对；地域统计根据图谱中的出土地点匹配省份，无法确定时记为未知。
- GitHub 公开发布之前，还需确认文物文本、图像、团队成果及其他第三方内容的公开权限。见 [发布检查](docs/release-checklist.md)。
