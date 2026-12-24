# Neo4j 导入方案

## 原则

- 不导入 `music.rdf` 中已有伪实例；仅使用类、对象属性、数据属性和层级作为 Schema/词表依据。
- 真实实例来自 `处理完数据` 的人工修订 JSON 与 xlsx 筛选结果。
- 以 `Artifact` 为中心，复杂描述拆为可检索节点，抽取证据保留为 `ExtractionMention`。

## 推荐导入顺序

1. 执行 `constraints.cypher`。
2. 导入本体词表：`InstrumentCategory`、`Part`、`Decoration`、`Material`、`HistoricalPeriod`。
3. 导入 xlsx 的 `Artifact` 主表。
4. 依据字段映射导入机构、地点、时期、文献、编号、音乐性能等实体及关系。
5. 依据 NER/RE JSON 导入部位、尺寸、纹饰、铭文、保存状况，并连接 `ExtractionMention`。
6. 执行归一审核：同名异物、异名同物、地点层级、省市县拆解、低置信关系。

## 关键映射文件

- `source_field_mapping.csv`: xlsx 字段/NER 标签到图谱节点与关系的映射。
- `dimension_relation_mapping.csv`: 标注关系标签到 `Dimension.metric` 的映射。
- `labels.csv` 与 `relationships.csv`: 最终 Schema 清单。
