# Neo4j Schema Design

## Labels
| Label | 中文名 | 主键 | 依据 |
|---|---|---|---|
| Artifact | 乐器文物实例 | artifactId | music.rdf: 乐器；数据: 乐器/器物名 |
| InstrumentCategory | 乐器类别 | categoryId | music.rdf: 乐器分类及子类；补充体鸣类体系 |
| ExcavationSite | 出土地点/遗址/墓葬 | siteId | music.rdf: 出土地点；数据: 出土地点、墓葬、遗址 |
| Place | 地名/行政区 | placeId | 补充：支撑省市县层级与地点规范化 |
| HistoricalPeriod | 历史时期/年代 | periodId | music.rdf: 历史时期；数据: 历史时期、朝代、年代 |
| Material | 材质 | materialId | music.rdf: 材质；数据: 材料/材质 |
| Technique | 工艺/制作技术 | techniqueId | music.rdf: 制作工艺；数据: 工艺、铸造、烧制、雕刻等 |
| ShapeForm | 形制 | formId | music.rdf: 形制；数据: 形制纹饰文本 |
| Decoration | 纹饰/装饰 | decorationId | music.rdf: 纹饰；数据: 纹饰、图案、兽面纹等 |
| Inscription | 铭文 | inscriptionId | music.rdf: 铭文；数据: 铭文/题记 |
| Condition | 保存状况 | conditionId | music.rdf: 保存状况；数据: 保存状况 |
| AcousticProperty | 音乐性能 | acousticPropertyId | music.rdf: 音乐性能；数据: 音乐性能、音高、频率、调音痕迹 |
| Dimension | 尺寸/度量 | dimensionId | 补充：数据属性实体化，便于多部位多指标查询 |
| Identifier | 编号/田野号 | identifierId | music.rdf: hasAccessionNumber、hasSerialNumber；数据: 编号、田野号 |
| Part | 部位 | partId | 本体需补充：体鸣乐器常见部位，如钮、钲、鼓、枚、甬、孔等 |
| CollectionInstitution | 收藏/保管机构 | institutionId | music.rdf: 机构；数据: 藏处、收藏单位、保管单位 |
| Person | 人物 | personId | music.rdf: 人物；数据: 发现者、发掘者、作者等 |
| ArchaeologicalEvent | 考古事件 | eventId | 补充：发现/发掘/采集事件承接时间、地点、参与者 |
| Literature | 文献/书目来源 | literatureId | music.rdf: 文献；数据源: 中国音乐文物大系各卷 |
| Image | 图像/版图 | imageId | music.rdf: 图像；数据可扩展图片路径、页码 |
| ExtractionMention | 抽取证据片段 | mentionId | 补充：保留 NER/RE 来源、置信度、人工修订状态 |

## Relationships
| Type | 中文名 | 起点 | 终点 | 依据 |
|---|---|---|---|---|
| INSTANCE_OF | 属于类别 | Artifact | InstrumentCategory | rdf:type / 分类体系 |
| SUBCATEGORY_OF | 上位类别 | InstrumentCategory | InstrumentCategory | rdfs:subClassOf |
| EXCAVATED_AT | 出土于 | Artifact | ExcavationSite | music.rdf: unearthedAt |
| LOCATED_IN | 位于 | ExcavationSite|Institution|Place | Place | 地点层级补充 |
| DATED_TO | 年代为 | Artifact|ArchaeologicalEvent | HistoricalPeriod | music.rdf: belongsToPeriod |
| MADE_OF | 材质为 | Artifact|Part | Material | music.rdf: madeOf |
| MADE_BY_TECHNIQUE | 制作工艺为 | Artifact|Part | Technique | music.rdf: madeWithTechnique |
| HAS_FORM | 具有形制 | Artifact | ShapeForm | music.rdf: hasShape |
| HAS_DECORATION | 具有纹饰 | Artifact|Part | Decoration | music.rdf: hasDecoration |
| BEARS_INSCRIPTION | 带有铭文 | Artifact|Part | Inscription | music.rdf: bearsInscription |
| HAS_CONDITION | 保存状况为 | Artifact|Part | Condition | music.rdf: hasCondition；数据实体: 保存状况 |
| HAS_ACOUSTIC_PROPERTY | 具有音乐性能 | Artifact | AcousticProperty | music.rdf: hasAcousticProperty；字段: 音乐性能 |
| HAS_PART | 具有部位 | Artifact|Part | Part | 本体补充：部位结构 |
| HAS_DIMENSION | 具有尺寸 | Artifact|Part | Dimension | 数据属性实体化 |
| HAS_IDENTIFIER | 具有编号 | Artifact | Identifier | music.rdf: hasAccessionNumber/hasSerialNumber；字段: 编号、田野号 |
| COLLECTED_BY | 收藏/保管于 | Artifact | CollectionInstitution | music.rdf: collectedBy / heldBy |
| FORMERLY_HELD_BY | 曾藏于 | Artifact | CollectionInstitution | 字段: 原藏机构；本体 heldBy 的历史化补充 |
| DISCOVERED_IN_EVENT | 发现于事件 | Artifact | ArchaeologicalEvent | 事件化补充 |
| TRANSFERRED_IN_EVENT | 移交于事件 | Artifact | ArchaeologicalEvent | 字段: 移交时间；事件化补充 |
| EVENT_AT | 事件发生地点 | ArchaeologicalEvent | ExcavationSite|Place | 事件化补充 |
| INVOLVES_PERSON | 涉及人物 | ArchaeologicalEvent | Person | music.rdf: discoveredBy 等 |
| DOCUMENTED_IN | 记载于 | Artifact | Literature | music.rdf: documentedIn |
| HAS_IMAGE | 有图像 | Artifact | Image | music.rdf: depictedIn / hasImage |
| EVIDENCED_BY | 由片段支持 | Artifact|Relationship | ExtractionMention | NER/RE 溯源 |
| SAME_AS | 同义/归一 | Any | Any | 实体规范化补充 |
