# -*- coding: utf-8 -*-
"""
一键导入「乐器文物」Neo4j 图谱：严格本体对齐版

请通过环境变量 NEO4J_PASSWORD 设置数据库密码。

本版特点：
1. RDF 文件作为本体层导入：类会标记为 :OntologyClass，数据属性标记为 :OntologyDataProperty，对象属性标记为 :OntologyObjectProperty。
2. JSON 文件作为实例层导入：所有器物/实体实例都尽量用 (:实例)-[:INSTANCE_OF]->(:OntologyClass) 连接到 RDF 本体类。
3. 不创建任何“占位本体类”。如果找不到对应本体类、数据属性或对象属性，直接写入 error JSON log。
4. 数据属性值默认不作为实例节点，而是作为关系属性写到：
      (:实例)-[:HAS_DATA_PROPERTY {value: ...}]->(:OntologyDataProperty)
   这样更符合 OWL/RDF 中“数据属性连接 literal”的思想，也避免把数值/描述伪装成本体实例。
5. 导入结束后自动运行一致性检查，并生成：
      neo4j_import_error_log.json
      neo4j_import_consistency_report.json

运行方式：
    python one_click_import_neo4j_strict_instanceof.py
"""

import os

# =========================
# CONFIG：运行环境配置
# =========================
NEO4J_URI = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.environ.get("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.environ.get("NEO4J_PASSWORD")

# 建议把脚本和数据文件放在同一个文件夹；如不在同一目录，改成绝对路径。
JSON_PATH = r"完整器物条目_便于查看.json"
RDF_PATH = r"../../ontology/乐器文物.rdf"

# 是否先清空数据库。想重建干净图谱时改 True。
CLEAR_DATABASE = False

# 是否导入 RDF 本体。严格 instanceof 对齐需要 RDF，本项建议保持 True。
IMPORT_RDF = True

# 数据属性值是否建成 DataValue 节点。
# 严格本体一致性建议 False：数据值是 literal，不是本体实例。
# 如果改 True，而 RDF 中没有“数据属性值”类，就会在 error log 中记录缺失本体类。
DATA_VALUES_AS_NODES = False

# 是否在出现本体类缺失等错误时停止导入。
# False：继续导入可导入部分，并把问题写进 error log。
STOP_ON_FATAL_CONSISTENCY_ERRORS = False

BATCH_SIZE = 800

# WARNING 会全部写入 error log；默认不逐条打印，避免几千条 warning 刷屏。
PRINT_WARNINGS_TO_CONSOLE = False
MAX_WARNINGS_TO_CONSOLE = 20

ERROR_LOG_PATH = "neo4j_import_error_log.json"
CONSISTENCY_REPORT_PATH = "neo4j_import_consistency_report.json"
# =========================

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import traceback
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def ensure_package(import_name: str, pip_name: Optional[str] = None):
    """缺少依赖时自动 pip install。"""
    pip_name = pip_name or import_name
    if importlib.util.find_spec(import_name) is None:
        print(f"[依赖] 未检测到 {import_name}，正在安装 {pip_name} ...")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", pip_name])
        except Exception as exc:
            print(f"[错误] 自动安装 {pip_name} 失败。请手动运行：pip install {pip_name}")
            raise exc


ensure_package("neo4j")
if IMPORT_RDF:
    ensure_package("rdflib")

from neo4j import GraphDatabase  # noqa: E402

if IMPORT_RDF:
    from rdflib import Graph, Literal, URIRef, BNode, RDF, RDFS, OWL  # noqa: E402


# JSON 关系标签 → Neo4j 关系类型。
RELATION_MAP = {
    "出土自": "EXCAVATED_FROM",
    "出土地": "EXCAVATED_FROM",
    "出土于": "EXCAVATED_FROM",
    "现藏于": "HELD_BY",
    "收藏于": "HELD_BY",
    "原藏于": "FORMERLY_HELD_BY",
    "制作于时期": "PRODUCED_IN_PERIOD",
    "时代为": "PRODUCED_IN_PERIOD",
    "材质为": "HAS_MATERIAL",
    "有材质": "HAS_MATERIAL",
    "有部件": "HAS_PART",
    "部件为": "HAS_PART",
    "有纹饰": "HAS_DECORATION",
    "纹饰为": "HAS_DECORATION",
    "记载于": "DOCUMENTED_IN",
    "引用文献": "DOCUMENTED_IN",
    "依据文献": "DOCUMENTED_IN",
    "属于乐器类型": "HAS_INSTRUMENT_TYPE",
    "乐器类型为": "HAS_INSTRUMENT_TYPE",
    "具有音乐性能": "HAS_MUSIC_PERFORMANCE",
    "有音乐性能": "HAS_MUSIC_PERFORMANCE",
    "有保存状况": "HAS_CONDITION",
}

# JSON 关系标签 → RDF/OWL 对象属性 localName 候选。
RELATION_TO_OBJECT_PROPERTY = {
    "出土自": ["excavatedFrom", "hasFindSpot"],
    "出土地": ["excavatedFrom", "hasFindSpot"],
    "出土于": ["excavatedFrom", "hasFindSpot"],
    "现藏于": ["heldBy"],
    "收藏于": ["heldBy"],
    "原藏于": ["heldBy"],
    "制作于时期": ["producedInPeriod"],
    "时代为": ["producedInPeriod"],
    "材质为": ["hasMaterial"],
    "有材质": ["hasMaterial"],
    "有部件": ["hasPart"],
    "部件为": ["hasPart"],
    "有纹饰": ["hasDecoration"],
    "纹饰为": ["hasDecoration"],
    "记载于": ["documentedIn"],
    "引用文献": ["documentedIn"],
    "依据文献": ["documentedIn"],
    "具有音乐性能": ["hasAcousticProperty"],
    "有音乐性能": ["hasAcousticProperty"],
    "有保存状况": ["hasCondition"],
}

# JSON 实体类型 → 本体类候选。
TYPE_TO_CLASS_CANDIDATES = {
    "乐器": ["乐器"],
    "乐器部件": ["乐器部件"],
    "出土地点": ["出土地点", "E53_Place"],
    "机构": ["机构", "E39_Actor"],
    "历史时期": ["历史时期", "E52_Time-Span"],
    "材质": ["材质", "E57_Material"],
    "纹饰": ["纹饰"],
    "文献": ["文献", "E31_Document"],
    "音乐性能": ["音乐性能"],
    "乐器类型": ["乐器"],
    "保存状况": ["保存状况", "E3_Condition_State"],
    "数据属性值": ["数据属性值", "属性值", "数据属性"],
}

# 这些类型的实体，如果名称本身也是本体类，则同时连接到具体类。
# 例如“甬”既是一个部件实例名，也是本体里的“甬”类。
SPECIFIC_CLASS_TYPES = {"乐器部件", "材质", "纹饰", "音乐性能", "保存状况", "乐器类型"}

# 有些 NER 会把编号/尺寸抽成“实体”，但从本体语义看它们应当是 literal 数据属性，
# 不应该创建实例节点，也就不需要 INSTANCE_OF。
ENTITY_TYPE_AS_DATA_PROPERTY = {
    "馆藏号": ["有馆藏号", "hasAccessionNumber"],
    "田野号": ["有田野号", "hasSerialNumber"],
    "编号": ["有馆藏号", "hasAccessionNumber"],
    "数据属性": ["尺寸说明", "hasDimensionNote"],
}

DATA_PROPERTY_ALIASES = {
    "relation": ["尺寸说明", "hasDimensionNote", "形制描述", "structureDescription"],
    "数据属性": ["尺寸说明", "hasDimensionNote"],
    "形状说明": ["形制描述", "structureDescription"],
    "形制描述": ["structureDescription", "形制描述"],
    "全重": ["hasWeight", "有重量"],
    "有重量": ["hasWeight", "partWeight", "有重量"],
    "全长": ["overallLength", "全长"],
    "全高": ["overallHeight", "全高"],
    "全宽": ["overallWidth", "全宽"],
    "全径": ["overallDiameter", "全径"],
    "全体厚度": ["overallThickness", "全体厚度"],
    "有长度": ["partLength", "有长度"],
    "有宽度": ["partWidth", "有宽度"],
    "有高度": ["partHeight", "有高度"],
    "有直径": ["partDiameter", "有直径"],
    "有厚度": ["partThickness", "有厚度"],
    "有间距": ["partSpacing", "有间距"],
    "有数量": ["partCount", "有数量"],
}

NODE_KIND_LABEL = {
    "出土地点": "Place",
    "机构": "Institution",
    "历史时期": "Period",
    "乐器部件": "Part",
    "材质": "Material",
    "纹饰": "Decoration",
    "文献": "Literature",
    "音乐性能": "MusicPerformance",
    "乐器类型": "InstrumentType",
    "保存状况": "Condition",
}


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def sha(text: Any, n: int = 16) -> str:
    return hashlib.sha1(str(text).encode("utf-8", errors="ignore")).hexdigest()[:n]


def clean_text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, str):
        return re.sub(r"\s+", " ", v).strip()
    return str(v).strip()


def norm_key(v: Any) -> str:
    s = clean_text(v)
    s = s.replace(" ", "").replace("　", "")
    return s.lower()


def first_nonempty(*values: Any) -> str:
    for v in values:
        s = clean_text(v)
        if s:
            return s
    return ""


def script_dir() -> Path:
    try:
        return Path(__file__).resolve().parent
    except Exception:
        return Path.cwd()


def resolve_path(path_str: str) -> Path:
    p = Path(path_str)
    if p.exists():
        return p.resolve()
    p2 = script_dir() / path_str
    if p2.exists():
        return p2.resolve()
    return p.resolve()


def resolve_output_path(path_str: str) -> Path:
    p = Path(path_str)
    if p.is_absolute():
        return p
    return script_dir() / p


def safe_rel_type(zh: str) -> str:
    zh = clean_text(zh) or "关联"
    if zh in RELATION_MAP:
        return RELATION_MAP[zh]
    ascii_part = re.sub(r"[^0-9A-Za-z_]+", "_", zh).strip("_").upper()
    if ascii_part and not ascii_part[0].isdigit():
        return ascii_part[:80]
    return "REL_" + sha(zh, 12).upper()


def safe_prop_key(zh: str) -> str:
    zh = clean_text(zh) or "data"
    ascii_part = re.sub(r"[^0-9A-Za-z_]+", "_", zh).strip("_").lower()
    if ascii_part and not ascii_part[0].isdigit():
        return ascii_part[:80]
    return "prop_" + sha(zh, 12)


def local_name(uri: Any) -> str:
    s = str(uri)
    if "#" in s:
        return s.rsplit("#", 1)[-1]
    return s.rstrip("/").rsplit("/", 1)[-1]


def rdf_node_id(term: Any) -> str:
    if IMPORT_RDF and isinstance(term, BNode):
        return "rdf_bnode:" + sha(str(term), 24)
    return "rdf:" + sha(str(term), 24)


def rdf_literal_id(predicate: Any, lit: Any) -> str:
    datatype = clean_text(getattr(lit, "datatype", ""))
    lang = clean_text(getattr(lit, "language", ""))
    return "rdf_lit:" + sha("|".join([str(predicate), str(lit), datatype, lang]), 24)


def kg_node_id(record_id: str, type_zh: str, name: str, artifact_name: str) -> str:
    type_zh = clean_text(type_zh)
    name = clean_text(name)
    artifact_name = clean_text(artifact_name)

    if type_zh == "乐器" and (not name or name == artifact_name or name in artifact_name or artifact_name in name):
        return f"artifact:{record_id}"
    if type_zh == "乐器部件":
        # 部件按器物局部化，避免所有器物的“孔/甬/器身”被合并。
        return f"part:{record_id}:{sha(name)}"
    return f"entity:{sha(type_zh)}:{sha(name)}"


class ErrorLogger:
    def __init__(self):
        self.entries: List[Dict[str, Any]] = []

    def log(self, level: str, code: str, message: str, **context):
        entry = {
            "time": now_iso(),
            "level": level,
            "code": code,
            "message": message,
            "context": self._json_safe(context),
        }
        self.entries.append(entry)
        if level in {"ERROR", "FATAL"}:
            print(f"[{level}] {code}: {message}")
        elif level == "WARNING":
            warning_count = sum(1 for e in self.entries if e["level"] == "WARNING")
            if PRINT_WARNINGS_TO_CONSOLE and warning_count <= MAX_WARNINGS_TO_CONSOLE:
                print(f"[警告] {code}: {message}")

    def warning(self, code: str, message: str, **context):
        self.log("WARNING", code, message, **context)

    def error(self, code: str, message: str, **context):
        self.log("ERROR", code, message, **context)

    def fatal(self, code: str, message: str, **context):
        self.log("FATAL", code, message, **context)

    def counts(self) -> Dict[str, int]:
        d = defaultdict(int)
        for e in self.entries:
            d[e["level"]] += 1
            d["TOTAL"] += 1
        return dict(d)

    def _json_safe(self, obj: Any) -> Any:
        try:
            json.dumps(obj, ensure_ascii=False)
            return obj
        except Exception:
            if isinstance(obj, dict):
                return {k: self._json_safe(v) for k, v in obj.items()}
            if isinstance(obj, (list, tuple, set)):
                return [self._json_safe(v) for v in obj]
            return str(obj)

    def write(self, path: Path, summary: Optional[Dict[str, Any]] = None):
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "generated_at": now_iso(),
            "summary": summary or {},
            "counts": self.counts(),
            "entries": self.entries,
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[日志] 已写入：{path}")


class OntologyIndex:
    def __init__(self):
        self.classes_by_key: Dict[str, List[str]] = defaultdict(list)
        self.object_props_by_key: Dict[str, List[str]] = defaultdict(list)
        self.data_props_by_key: Dict[str, List[str]] = defaultdict(list)
        self.class_uris: set = set()
        self.object_prop_uris: set = set()
        self.data_prop_uris: set = set()
        self.uri_labels: Dict[str, List[str]] = defaultdict(list)

    def _add_key(self, table: Dict[str, List[str]], key: str, uri: str):
        k = norm_key(key)
        if not k:
            return
        if uri not in table[k]:
            table[k].append(uri)

    def add_class(self, uri: str, names: Sequence[str]):
        self.class_uris.add(uri)
        for name in names:
            self._add_key(self.classes_by_key, name, uri)
            if name not in self.uri_labels[uri]:
                self.uri_labels[uri].append(name)

    def add_object_property(self, uri: str, names: Sequence[str]):
        self.object_prop_uris.add(uri)
        for name in names:
            self._add_key(self.object_props_by_key, name, uri)
            if name not in self.uri_labels[uri]:
                self.uri_labels[uri].append(name)

    def add_data_property(self, uri: str, names: Sequence[str]):
        self.data_prop_uris.add(uri)
        for name in names:
            self._add_key(self.data_props_by_key, name, uri)
            if name not in self.uri_labels[uri]:
                self.uri_labels[uri].append(name)

    def _find(self, table: Dict[str, List[str]], candidates: Sequence[str], logger: ErrorLogger,
              code_for_ambiguous: str, context: Dict[str, Any]) -> Optional[str]:
        for cand in candidates:
            key = norm_key(cand)
            if not key:
                continue
            matches = table.get(key, [])
            if not matches:
                continue
            # 如果多个类/属性同名，不创建新节点，选择排序后的第一个，并写 warning。
            matches = sorted(matches)
            if len(matches) > 1:
                logger.warning(
                    code_for_ambiguous,
                    f"本体中名称 {cand} 匹配到多个 URI，已选择排序后的第一个。",
                    candidate=cand,
                    selected_uri=matches[0],
                    all_matches=matches,
                    **context,
                )
            return matches[0]
        return None

    def find_class(self, candidates: Sequence[str], logger: ErrorLogger, context: Dict[str, Any]) -> Optional[str]:
        return self._find(self.classes_by_key, candidates, logger, "AMBIGUOUS_ONTOLOGY_CLASS", context)

    def find_object_property(self, candidates: Sequence[str], logger: ErrorLogger, context: Dict[str, Any]) -> Optional[str]:
        return self._find(self.object_props_by_key, candidates, logger, "AMBIGUOUS_OBJECT_PROPERTY", context)

    def find_data_property(self, candidates: Sequence[str], logger: ErrorLogger, context: Dict[str, Any]) -> Optional[str]:
        return self._find(self.data_props_by_key, candidates, logger, "AMBIGUOUS_DATA_PROPERTY", context)

    def class_name(self, uri: str) -> str:
        labels = self.uri_labels.get(uri, [])
        return labels[0] if labels else local_name(uri)


def add_node(nodes: Dict[str, Dict[str, Any]], node_id: str, props: Dict[str, Any]):
    if not node_id:
        return
    old = nodes.get(node_id, {})
    merged = dict(old)
    for k, v in props.items():
        if v not in [None, ""]:
            merged[k] = v
    merged["id"] = node_id
    nodes[node_id] = merged


def append_json_list_prop(nodes: Dict[str, Dict[str, Any]], node_id: str, prop_name: str, obj: Dict[str, Any]):
    if node_id not in nodes:
        return
    nodes[node_id].setdefault(prop_name, [])
    nodes[node_id][prop_name].append(json.dumps(obj, ensure_ascii=False, sort_keys=True))


def relation_obj(start_id: str, end_id: str, rel_type: str, key_parts: Sequence[Any], props: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "start_id": start_id,
        "end_id": end_id,
        "rel_type": rel_type,
        "key": sha("|".join([clean_text(p) for p in key_parts]), 24),
        "props": {k: clean_text(v) for k, v in props.items() if v not in [None, ""]},
    }


def dedup_append_relation(relations: List[Dict[str, Any]], seen: set, rel: Dict[str, Any]):
    sig = (rel["start_id"], rel["rel_type"], rel["end_id"], rel["key"])
    if sig not in seen:
        seen.add(sig)
        relations.append(rel)


def parse_rdf_and_build_index(rdf_path: Path, logger: ErrorLogger) -> Tuple[Optional[Any], OntologyIndex]:
    idx = OntologyIndex()
    if not IMPORT_RDF:
        logger.error("RDF_IMPORT_DISABLED", "IMPORT_RDF=False，无法建立实例到本体类的 INSTANCE_OF 对齐。")
        return None, idx
    if not rdf_path.exists():
        logger.fatal("RDF_FILE_NOT_FOUND", "找不到 RDF 本体文件，无法进行严格本体对齐。", rdf_path=str(rdf_path))
        return None, idx

    print(f"[读取] RDF 本体：{rdf_path}")
    g = Graph()
    try:
        g.parse(str(rdf_path), format="xml")
    except Exception:
        try:
            g.parse(str(rdf_path))
        except Exception as exc:
            logger.fatal("RDF_PARSE_FAILED", "RDF 本体解析失败。", rdf_path=str(rdf_path), error=str(exc))
            return None, idx

    class_uris = set(g.subjects(RDF.type, OWL.Class)) | set(g.subjects(RDF.type, RDFS.Class))
    obj_props = set(g.subjects(RDF.type, OWL.ObjectProperty))
    data_props = set(g.subjects(RDF.type, OWL.DatatypeProperty))

    for uri in class_uris:
        if isinstance(uri, BNode):
            continue
        names = [local_name(uri)] + [str(x) for x in g.objects(uri, RDFS.label)]
        idx.add_class(str(uri), names)

    for uri in obj_props:
        if isinstance(uri, BNode):
            continue
        names = [local_name(uri)] + [str(x) for x in g.objects(uri, RDFS.label)]
        idx.add_object_property(str(uri), names)

    for uri in data_props:
        if isinstance(uri, BNode):
            continue
        names = [local_name(uri)] + [str(x) for x in g.objects(uri, RDFS.label)]
        idx.add_data_property(str(uri), names)

    print(f"[本体索引] 类 {len(idx.class_uris)}，对象属性 {len(idx.object_prop_uris)}，数据属性 {len(idx.data_prop_uris)}")
    return g, idx


def ontology_class_candidates_for_node(props: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """返回 specific_candidates, generic_candidates。"""
    kind = clean_text(props.get("kind"))
    type_zh = clean_text(props.get("type_zh"))
    name = clean_text(props.get("name"))

    if kind == "artifact":
        specific = []
        instrument_type = clean_text(props.get("instrument_type"))
        if instrument_type:
            specific.append(instrument_type)
        return specific, TYPE_TO_CLASS_CANDIDATES.get("乐器", ["乐器"])

    if type_zh in SPECIFIC_CLASS_TYPES:
        specific = [name] if name else []
    else:
        specific = []

    generic = TYPE_TO_CLASS_CANDIDATES.get(type_zh, [type_zh] if type_zh else [])
    return specific, generic


def add_instance_of_alignment(nodes: Dict[str, Dict[str, Any]], relations: List[Dict[str, Any]], seen: set,
                              node_id: str, ontology: OntologyIndex, logger: ErrorLogger,
                              record_id: str, context_extra: Optional[Dict[str, Any]] = None):
    props = nodes.get(node_id)
    if not props:
        return
    context_extra = context_extra or {}
    type_zh = clean_text(props.get("type_zh"))
    name = clean_text(props.get("name"))
    kind = clean_text(props.get("kind"))

    specific_candidates, generic_candidates = ontology_class_candidates_for_node(props)
    matched_uris: List[Tuple[str, str]] = []

    if specific_candidates:
        uri = ontology.find_class(
            specific_candidates,
            logger,
            {"record_id": record_id, "node_id": node_id, "node_name": name, "node_type_zh": type_zh, **context_extra},
        )
        if uri:
            matched_uris.append((uri, "specific"))
        else:
            # 具体类缺失通常不算致命，因为还可以落到通用类。
            logger.warning(
                "MISSING_SPECIFIC_ONTOLOGY_CLASS",
                "实例名称没有匹配到具体本体类，将尝试连接通用本体类。",
                record_id=record_id,
                node_id=node_id,
                node_name=name,
                node_type_zh=type_zh,
                candidates=specific_candidates,
                **context_extra,
            )

    generic_uri = ontology.find_class(
        generic_candidates,
        logger,
        {"record_id": record_id, "node_id": node_id, "node_name": name, "node_type_zh": type_zh, **context_extra},
    ) if generic_candidates else None

    if generic_uri:
        if generic_uri not in [u for u, _ in matched_uris]:
            matched_uris.append((generic_uri, "generic"))
    else:
        logger.error(
            "MISSING_GENERIC_ONTOLOGY_CLASS",
            "实例类型没有匹配到通用本体类，因此该实例不会创建 INSTANCE_OF。",
            record_id=record_id,
            node_id=node_id,
            node_name=name,
            node_type_zh=type_zh,
            node_kind=kind,
            candidates=generic_candidates,
            **context_extra,
        )

    if not matched_uris:
        return

    for uri, match_level in matched_uris:
        class_id = rdf_node_id(URIRef(uri))
        rel = relation_obj(
            node_id,
            class_id,
            "INSTANCE_OF",
            [record_id, node_id, "INSTANCE_OF", uri, match_level],
            {
                "type_zh": "实例属于",
                "record_id": record_id,
                "source": "ontology_alignment",
                "match_level": match_level,
                "ontology_class_uri": uri,
                "ontology_class_name": ontology.class_name(uri),
            },
        )
        dedup_append_relation(relations, seen, rel)



def data_property_candidates(prop_zh: str, data_property: str, value: str, subject_type_zh: str = "") -> List[str]:
    """根据 JSON 数据属性标签、值和主体类型，生成 RDF 数据属性候选。"""
    prop_zh = clean_text(prop_zh)
    data_property = clean_text(data_property)
    value = clean_text(value)
    subject_type_zh = clean_text(subject_type_zh)

    cands: List[str] = []

    # 上下文优先：同样叫“有重量”，乐器整体和部件重量在本体里是两个数据属性。
    if prop_zh in {"有重量", "全重"} or data_property in {"有重量", "全重"}:
        if subject_type_zh == "乐器部件":
            cands.extend(["partWeight", "有重量"])
        else:
            cands.extend(["hasWeight", "有重量"])

    for key in [data_property, prop_zh]:
        if key in DATA_PROPERTY_ALIASES:
            cands.extend(DATA_PROPERTY_ALIASES[key])
        if key:
            cands.append(key)

    # 如果原标签很脏但值明显是尺寸说明，优先落到 hasDimensionNote。
    dimension_words = ["长", "宽", "高", "厚", "径", "距", "厘米", "cm", "CM", "通高", "外径", "内径"]
    if any(w in value or w in prop_zh or w in data_property for w in dimension_words):
        cands.extend(["hasDimensionNote", "尺寸说明"])

    cands.extend([safe_prop_key(data_property), safe_prop_key(prop_zh)])

    # 去重但保留顺序。
    seen = set()
    out = []
    for c in cands:
        k = norm_key(c)
        if k and k not in seen:
            seen.add(k)
            out.append(c)
    return out

def build_graph_from_json(json_path: Path, ontology: OntologyIndex, logger: ErrorLogger) -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    print(f"[读取] JSON 实例数据：{json_path}")
    with json_path.open("r", encoding="utf-8-sig") as f:
        data = json.load(f)

    records = data.get("器物条目", [])
    print(f"[解析] 器物条目数：{len(records)}")

    nodes: Dict[str, Dict[str, Any]] = {}
    relations: List[Dict[str, Any]] = []
    relation_seen = set()

    stats = {
        "records": len(records),
        "relation_endpoint_fallback_nodes": 0,
        "data_property_assertions": 0,
        "unresolved_data_properties": 0,
    }

    for idx_rec, rec in enumerate(records, 1):
        record_id = clean_text(rec.get("record_id")) or f"record_{idx_rec:05d}"
        basic = rec.get("基本信息", {}) or {}
        full = rec.get("完整原文", {}) or {}
        entities = rec.get("实体", {}) or {}

        artifact_name = first_nonempty(
            basic.get("器物名称"),
            next((e.get("规范名") or e.get("text") for e in entities.get("乐器", []) if e.get("规范名") or e.get("text")), ""),
            record_id,
        )
        artifact_id = f"artifact:{record_id}"

        add_node(nodes, artifact_id, {
            "id": artifact_id,
            "kind": "artifact",
            "label_en": "Instrument",
            "type_zh": "乐器",
            "name": artifact_name,
            "record_id": record_id,
            "instrument_type": basic.get("乐器类型", ""),
            "quantity": basic.get("数量", ""),
            "period_text": basic.get("时代", ""),
            "institution_text": basic.get("机构", ""),
            "catalog_no": basic.get("编号", ""),
            "excavation_time": basic.get("出土时间", ""),
            "transfer_time": basic.get("移交时间", ""),
            "excavation_place_text": basic.get("出土地点", ""),
            "former_institution_text": basic.get("原藏机构", ""),
            "music_performance_text": basic.get("音乐性能", ""),
            "literature_text": basic.get("文献", ""),
            "archaeology_text": full.get("考古资料", ""),
            "form_text": full.get("形制纹饰", ""),
            "music_text": full.get("音乐性能", ""),
        })
        add_instance_of_alignment(nodes, relations, relation_seen, artifact_id, ontology, logger, record_id)

        # 当前记录内的实体名 → node_id，用于关系端点解析。
        lookup: Dict[Tuple[str, str], str] = {}
        artifact_aliases = {artifact_name}

        for ent in entities.get("乐器", []) or []:
            for candidate in [ent.get("text"), ent.get("规范名")]:
                c = clean_text(candidate)
                if c:
                    artifact_aliases.add(c)
                    lookup[("乐器", c)] = artifact_id

        for type_zh, ent_list in entities.items():
            type_zh = clean_text(type_zh)
            for ent in ent_list or []:
                name = first_nonempty(ent.get("规范名"), ent.get("text"))
                text = clean_text(ent.get("text"))
                if not name:
                    logger.warning(
                        "EMPTY_ENTITY_NAME",
                        "实体缺少规范名和原文 text，已跳过该实体。",
                        record_id=record_id,
                        entity_type_zh=type_zh,
                        entity=ent,
                    )
                    continue

                # 编号、馆藏号、田野号、裸数据属性本质上是 literal，不作为实例节点导入。
                if type_zh in ENTITY_TYPE_AS_DATA_PROPERTY:
                    candidates = ENTITY_TYPE_AS_DATA_PROPERTY[type_zh]
                    dp_uri = ontology.find_data_property(
                        candidates,
                        logger,
                        {"record_id": record_id, "entity_type_zh": type_zh, "entity_value": name},
                    )
                    payload = {
                        "property_zh": type_zh,
                        "data_property": candidates[0],
                        "value": name,
                        "source": clean_text(ent.get("来源", "")),
                        "from_entity_type": type_zh,
                    }
                    append_json_list_prop(nodes, artifact_id, "data_properties_json", payload)
                    if dp_uri:
                        rel = relation_obj(
                            artifact_id,
                            rdf_node_id(URIRef(dp_uri)),
                            "HAS_DATA_PROPERTY",
                            [record_id, artifact_id, dp_uri, type_zh, name],
                            {
                                "type_zh": "数据属性断言",
                                "record_id": record_id,
                                "property_zh": type_zh,
                                "data_property": candidates[0],
                                "value": name,
                                "source": clean_text(ent.get("来源", "")),
                                "ontology_property_uri": dp_uri,
                            },
                        )
                        dedup_append_relation(relations, relation_seen, rel)
                        stats["data_property_assertions"] += 1
                    else:
                        append_json_list_prop(nodes, artifact_id, "unresolved_data_properties_json", payload)
                        stats["unresolved_data_properties"] += 1
                        logger.error(
                            "MISSING_ONTOLOGY_DATA_PROPERTY",
                            "实体类型应作为数据属性处理，但没有匹配到 RDF 数据属性。",
                            record_id=record_id,
                            entity_type_zh=type_zh,
                            entity_value=name,
                            candidates=candidates,
                        )
                    continue

                if type_zh == "乐器" and (name in artifact_aliases or artifact_name in name or name in artifact_name):
                    lookup[(type_zh, name)] = artifact_id
                    if text:
                        lookup[(type_zh, text)] = artifact_id
                    continue

                node_id = kg_node_id(record_id, type_zh, name, artifact_name)
                add_node(nodes, node_id, {
                    "id": node_id,
                    "kind": "entity",
                    "label_en": NODE_KIND_LABEL.get(type_zh, "Entity"),
                    "type_zh": type_zh,
                    "name": name,
                    "record_id": record_id if type_zh == "乐器部件" else "",
                    "text": text,
                    "source": ent.get("来源", ""),
                    "option_label": ent.get("标注选项标签", ""),
                })
                lookup[(type_zh, name)] = node_id
                if text:
                    lookup[(type_zh, text)] = node_id

                add_instance_of_alignment(nodes, relations, relation_seen, node_id, ontology, logger, record_id)

        def resolve_endpoint(type_zh: str, name: str, reason: str) -> str:
            type_zh = clean_text(type_zh)
            name = clean_text(name)
            if not name:
                logger.error(
                    "EMPTY_RELATION_ENDPOINT",
                    "关系端点名称为空，无法创建该关系。",
                    record_id=record_id,
                    endpoint_type_zh=type_zh,
                    reason=reason,
                )
                return ""
            if type_zh in ENTITY_TYPE_AS_DATA_PROPERTY:
                logger.error(
                    "RELATION_ENDPOINT_IS_LITERAL_TYPE",
                    "对象关系端点属于 literal 数据属性类型，不应作为实例节点创建；该关系将被跳过。",
                    record_id=record_id,
                    endpoint_type_zh=type_zh,
                    endpoint_name=name,
                    reason=reason,
                )
                return ""
            if type_zh == "乐器" or name in artifact_aliases or name == artifact_name:
                return artifact_id
            if (type_zh, name) in lookup:
                return lookup[(type_zh, name)]
            if name == artifact_name or name in artifact_aliases:
                return artifact_id

            # 不创建占位本体类；但关系端点本身是实例数据，若关系中出现而实体列表缺失，创建实例节点并记录 warning。
            node_id = kg_node_id(record_id, type_zh, name, artifact_name)
            add_node(nodes, node_id, {
                "id": node_id,
                "kind": "entity",
                "label_en": NODE_KIND_LABEL.get(type_zh, "Entity"),
                "type_zh": type_zh,
                "name": name,
                "record_id": record_id if type_zh == "乐器部件" else "",
                "source": "relation_endpoint_fallback",
            })
            lookup[(type_zh, name)] = node_id
            stats["relation_endpoint_fallback_nodes"] += 1
            logger.warning(
                "RELATION_ENDPOINT_NOT_IN_ENTITY_LIST",
                "关系端点没有出现在实体列表中，已创建实例节点并尝试 INSTANCE_OF 对齐。",
                record_id=record_id,
                node_id=node_id,
                endpoint_type_zh=type_zh,
                endpoint_name=name,
                reason=reason,
            )
            add_instance_of_alignment(
                nodes,
                relations,
                relation_seen,
                node_id,
                ontology,
                logger,
                record_id,
                {"created_by": "relation_endpoint_fallback"},
            )
            return node_id

        # 显式对象关系 + 推断关系
        for rel_group_name in ["对象关系", "推断关系"]:
            for r in rec.get(rel_group_name, []) or []:
                rel_zh = first_nonempty(r.get("关系"), r.get("关系标签"))
                s_type = clean_text(r.get("主体类型"))
                s_name = clean_text(r.get("主体"))
                o_type = clean_text(r.get("客体类型"))
                o_name = clean_text(r.get("客体"))

                s_id = resolve_endpoint(s_type, s_name, f"{rel_group_name}.主体")
                o_id = resolve_endpoint(o_type, o_name, f"{rel_group_name}.客体")
                if not (s_id and o_id and rel_zh):
                    logger.error(
                        "INVALID_OBJECT_RELATION",
                        "对象关系缺少主体、客体或关系标签，已跳过。",
                        record_id=record_id,
                        relation_group=rel_group_name,
                        relation=r,
                    )
                    continue

                rel_type = safe_rel_type(rel_zh)
                obj_prop_uri = ontology.find_object_property(
                    RELATION_TO_OBJECT_PROPERTY.get(rel_zh, []) + [rel_zh, rel_type],
                    logger,
                    {"record_id": record_id, "relation_zh": rel_zh, "relation_group": rel_group_name},
                )
                if not obj_prop_uri:
                    logger.warning(
                        "MISSING_ONTOLOGY_OBJECT_PROPERTY",
                        "对象关系没有匹配到 RDF 对象属性；关系仍会导入，但会在关系属性中标记 ontology_property_uri 为空。",
                        record_id=record_id,
                        relation_zh=rel_zh,
                        relation_type=rel_type,
                        candidates=RELATION_TO_OBJECT_PROPERTY.get(rel_zh, []) + [rel_zh, rel_type],
                        relation_group=rel_group_name,
                    )

                rel = relation_obj(
                    s_id,
                    o_id,
                    rel_type,
                    [record_id, s_id, rel_zh, o_id, rel_group_name, clean_text(r.get("来源", ""))],
                    {
                        "type_zh": rel_zh,
                        "record_id": record_id,
                        "source": first_nonempty(r.get("来源"), rel_group_name),
                        "evidence": r.get("依据", ""),
                        "subject_type_zh": s_type,
                        "object_type_zh": o_type,
                        "ontology_property_uri": obj_prop_uri or "",
                    },
                )
                dedup_append_relation(relations, relation_seen, rel)

        # 数据属性关系：默认不创建 DataValue 实例节点，而是连接到 OntologyDataProperty，value 写在关系属性里。
        for r in rec.get("数据属性关系", []) or []:
            prop_zh = first_nonempty(r.get("关系标签"), r.get("数据属性"), "数据属性")
            data_property = clean_text(r.get("数据属性"))
            s_type = clean_text(r.get("主体类型"))
            s_name = clean_text(r.get("主体"))
            value = clean_text(r.get("值"))
            if not value:
                logger.warning(
                    "EMPTY_DATA_PROPERTY_VALUE",
                    "数据属性关系缺少值，已跳过。",
                    record_id=record_id,
                    data_property_relation=r,
                )
                continue
            s_id = resolve_endpoint(s_type, s_name, "数据属性关系.主体")
            if not s_id:
                logger.error(
                    "INVALID_DATA_PROPERTY_SUBJECT",
                    "数据属性关系无法解析主体，已跳过。",
                    record_id=record_id,
                    data_property_relation=r,
                )
                continue

            dp_candidates = data_property_candidates(prop_zh, data_property, value, s_type)
            data_prop_uri = ontology.find_data_property(
                dp_candidates,
                logger,
                {"record_id": record_id, "subject_id": s_id, "property_zh": prop_zh, "data_property": data_property},
            )

            data_payload = {
                "property_zh": prop_zh,
                "data_property": data_property,
                "value": value,
                "source": clean_text(r.get("来源", "")),
                "confidence": clean_text(r.get("confidence", "")),
                "subject_type_zh": s_type,
            }
            append_json_list_prop(nodes, s_id, "data_properties_json", data_payload)

            if data_prop_uri:
                dp_id = rdf_node_id(URIRef(data_prop_uri))
                rel = relation_obj(
                    s_id,
                    dp_id,
                    "HAS_DATA_PROPERTY",
                    [record_id, s_id, data_prop_uri, prop_zh, data_property, value],
                    {
                        "type_zh": "数据属性断言",
                        "record_id": record_id,
                        "property_zh": prop_zh,
                        "data_property": data_property,
                        "value": value,
                        "source": clean_text(r.get("来源", "")),
                        "confidence": clean_text(r.get("confidence", "")),
                        "subject_type_zh": s_type,
                        "ontology_property_uri": data_prop_uri,
                    },
                )
                dedup_append_relation(relations, relation_seen, rel)
                stats["data_property_assertions"] += 1
            else:
                stats["unresolved_data_properties"] += 1
                append_json_list_prop(nodes, s_id, "unresolved_data_properties_json", data_payload)
                logger.error(
                    "MISSING_ONTOLOGY_DATA_PROPERTY",
                    "数据属性关系没有匹配到 RDF 数据属性；未创建数据属性关系，只保存在主体节点的 unresolved_data_properties_json 中。",
                    record_id=record_id,
                    subject_id=s_id,
                    subject_type_zh=s_type,
                    subject_name=s_name,
                    property_zh=prop_zh,
                    data_property=data_property,
                    value=value,
                    candidates=dp_candidates,
                )

            if DATA_VALUES_AS_NODES:
                value_id = "value:" + sha("|".join([record_id, s_id, prop_zh, data_property, value]), 24)
                add_node(nodes, value_id, {
                    "id": value_id,
                    "kind": "data_value",
                    "label_en": "DataValue",
                    "type_zh": "数据属性值",
                    "name": value,
                    "value": value,
                    "record_id": record_id,
                    "property_zh": prop_zh,
                    "data_property": data_property,
                    "source": r.get("来源", ""),
                    "confidence": clean_text(r.get("confidence", "")),
                })
                add_instance_of_alignment(nodes, relations, relation_seen, value_id, ontology, logger, record_id)
                rel = relation_obj(
                    s_id,
                    value_id,
                    "HAS_DATA_VALUE",
                    [record_id, s_id, value_id, prop_zh],
                    {
                        "type_zh": "数据属性值",
                        "record_id": record_id,
                        "property_zh": prop_zh,
                        "data_property": data_property,
                        "source": clean_text(r.get("来源", "")),
                        "confidence": clean_text(r.get("confidence", "")),
                    },
                )
                dedup_append_relation(relations, relation_seen, rel)

        if idx_rec % 200 == 0:
            print(f"[解析] 已处理 {idx_rec}/{len(records)} 条，节点 {len(nodes)}，关系 {len(relations)}")

    stats["nodes"] = len(nodes)
    stats["relations"] = len(relations)
    print(f"[完成] JSON 解析完成：节点 {len(nodes)}，关系 {len(relations)}")
    return nodes, relations, stats


def iter_batches(items: List[Any], batch_size: int) -> Iterable[List[Any]]:
    for i in range(0, len(items), batch_size):
        yield items[i:i + batch_size]


def run_write(session, cypher: str, params: Optional[Dict[str, Any]] = None):
    params = params or {}

    def work(tx):
        return tx.run(cypher, **params).consume()

    try:
        return session.execute_write(work)
    except AttributeError:
        return session.write_transaction(work)


def run_read(session, cypher: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    params = params or {}

    def work(tx):
        return [dict(r) for r in tx.run(cypher, **params)]

    try:
        return session.execute_read(work)
    except AttributeError:
        return session.read_transaction(work)


def setup_database(session):
    if CLEAR_DATABASE:
        print("[清空] 正在清空数据库 ...")
        run_write(session, "MATCH (n) DETACH DELETE n")

    print("[初始化] 创建约束和索引 ...")
    statements = [
        "CREATE CONSTRAINT kg_node_id IF NOT EXISTS FOR (n:KGNode) REQUIRE n.id IS UNIQUE",
        "CREATE INDEX instrument_name IF NOT EXISTS FOR (n:Instrument) ON (n.name)",
        "CREATE INDEX kg_type_name IF NOT EXISTS FOR (n:KGNode) ON (n.type_zh, n.name)",
        "CREATE INDEX kg_record_id IF NOT EXISTS FOR (n:KGNode) ON (n.record_id)",
        "CREATE INDEX ontology_uri IF NOT EXISTS FOR (n:RDFResource) ON (n.uri)",
    ]
    for st in statements:
        try:
            run_write(session, st)
        except Exception as exc:
            print(f"[提示] 索引/约束语句可能因 Neo4j 版本较旧而失败，可忽略或手动处理：{st}\n  {exc}")


def import_rdf_graph(session, g: Optional[Any], ontology: OntologyIndex):
    if g is None:
        return

    print("[导入] RDF 本体层 ...")
    rdf_nodes: Dict[str, Dict[str, Any]] = {}
    rdf_relations: List[Dict[str, Any]] = []

    for s, p, o in g:
        s_id = rdf_node_id(s)
        s_uri = str(s)
        add_node(rdf_nodes, s_id, {
            "id": s_id,
            "kind": "rdf_resource",
            "label_en": "RDFResource",
            "type_zh": "RDF资源",
            "name": local_name(s),
            "uri": s_uri,
            "source": "RDF",
            "is_ontology_class": s_uri in ontology.class_uris,
            "is_object_property": s_uri in ontology.object_prop_uris,
            "is_data_property": s_uri in ontology.data_prop_uris,
        })

        pred_name = local_name(p)
        rel_type = safe_rel_type(pred_name)

        if isinstance(o, Literal):
            o_id = rdf_literal_id(p, o)
            add_node(rdf_nodes, o_id, {
                "id": o_id,
                "kind": "rdf_literal",
                "label_en": "RDFLiteral",
                "type_zh": "RDF字面量",
                "name": str(o),
                "value": str(o),
                "datatype": clean_text(o.datatype),
                "language": clean_text(o.language),
                "source": "RDF",
            })
        else:
            o_id = rdf_node_id(o)
            o_uri = str(o)
            add_node(rdf_nodes, o_id, {
                "id": o_id,
                "kind": "rdf_resource",
                "label_en": "RDFResource",
                "type_zh": "RDF资源",
                "name": local_name(o),
                "uri": o_uri,
                "source": "RDF",
                "is_ontology_class": o_uri in ontology.class_uris,
                "is_object_property": o_uri in ontology.object_prop_uris,
                "is_data_property": o_uri in ontology.data_prop_uris,
            })

        rdf_relations.append(relation_obj(
            s_id,
            o_id,
            rel_type,
            [s_id, str(p), o_id],
            {
                "type_zh": pred_name,
                "predicate_uri": str(p),
                "source": "RDF",
            },
        ))

    print(f"[解析] RDF triples: {len(g)}，RDF 节点 {len(rdf_nodes)}，RDF 关系 {len(rdf_relations)}")

    rows = list(rdf_nodes.values())
    cypher_nodes = """
    UNWIND $rows AS row
    MERGE (n:KGNode {id: row.id})
    SET n += row
    WITH n, row
    FOREACH (_ IN CASE WHEN row.kind = 'rdf_resource' THEN [1] ELSE [] END | SET n:RDFResource)
    FOREACH (_ IN CASE WHEN row.kind = 'rdf_literal' THEN [1] ELSE [] END | SET n:RDFLiteral)
    FOREACH (_ IN CASE WHEN row.is_ontology_class = true THEN [1] ELSE [] END | SET n:OntologyClass)
    FOREACH (_ IN CASE WHEN row.is_object_property = true THEN [1] ELSE [] END | SET n:OntologyObjectProperty)
    FOREACH (_ IN CASE WHEN row.is_data_property = true THEN [1] ELSE [] END | SET n:OntologyDataProperty)
    """
    for batch in iter_batches(rows, BATCH_SIZE):
        run_write(session, cypher_nodes, {"rows": batch})

    import_relations_grouped(session, rdf_relations, prefix="RDF")
    print("[完成] RDF 本体层导入完成")


def import_kg_nodes(session, nodes: Dict[str, Dict[str, Any]]):
    rows = list(nodes.values())
    print(f"[导入] JSON 实例节点：{len(rows)}")
    cypher = """
    UNWIND $rows AS row
    MERGE (n:KGNode {id: row.id})
    SET n += row
    WITH n, row
    FOREACH (_ IN CASE WHEN row.kind = 'artifact' THEN [1] ELSE [] END | SET n:Instrument)
    FOREACH (_ IN CASE WHEN row.kind = 'entity' THEN [1] ELSE [] END | SET n:Entity)
    FOREACH (_ IN CASE WHEN row.kind = 'data_value' THEN [1] ELSE [] END | SET n:DataValue)
    """
    for i, batch in enumerate(iter_batches(rows, BATCH_SIZE), 1):
        run_write(session, cypher, {"rows": batch})
        if i % 10 == 0:
            print(f"  已写入节点批次 {i}")


def import_relations_grouped(session, relations: List[Dict[str, Any]], prefix: str = "KG"):
    grouped = defaultdict(list)
    for r in relations:
        grouped[r["rel_type"]].append(r)
    print(f"[导入] {prefix} 关系：{len(relations)}，关系类型 {len(grouped)}")

    for rel_type, rels in grouped.items():
        cypher = f"""
        UNWIND $rows AS row
        MATCH (a:KGNode {{id: row.start_id}})
        MATCH (b:KGNode {{id: row.end_id}})
        MERGE (a)-[r:`{rel_type}` {{key: row.key}}]->(b)
        SET r += row.props
        """
        for batch in iter_batches(rels, BATCH_SIZE):
            run_write(session, cypher, {"rows": batch})
        print(f"  {rel_type}: {len(rels)}")


def run_consistency_checks(session, logger: ErrorLogger, build_stats: Dict[str, Any]) -> Dict[str, Any]:
    print("[检查] 正在运行导入后一致性检查 ...")

    q = {}

    q["instance_nodes"] = run_read(session, """
        MATCH (n:KGNode)
        WHERE n.kind IN ['artifact','entity','data_value']
        RETURN count(n) AS count
    """)[0]["count"]

    missing = run_read(session, """
        MATCH (n:KGNode)
        WHERE n.kind IN ['artifact','entity','data_value']
          AND NOT (n)-[:INSTANCE_OF]->(:OntologyClass)
        RETURN count(n) AS count,
               collect({id:n.id, name:n.name, type_zh:n.type_zh, kind:n.kind, record_id:n.record_id})[0..100] AS samples
    """)[0]
    q["instance_nodes_without_instanceof"] = missing["count"]
    q["instance_nodes_without_instanceof_samples"] = missing["samples"]
    if missing["count"]:
        logger.error(
            "INSTANCE_OF_COVERAGE_FAILED",
            "存在实例节点没有 INSTANCE_OF 指向 OntologyClass。",
            count=missing["count"],
            samples=missing["samples"],
        )

    bad_target = run_read(session, """
        MATCH (:KGNode)-[r:INSTANCE_OF]->(c:KGNode)
        WHERE NOT c:OntologyClass
        RETURN count(r) AS count,
               collect({target_id:c.id, target_name:c.name, target_labels:labels(c)})[0..50] AS samples
    """)[0]
    q["instanceof_to_non_ontology_class"] = bad_target["count"]
    q["instanceof_to_non_ontology_class_samples"] = bad_target["samples"]
    if bad_target["count"]:
        logger.error(
            "INSTANCE_OF_TARGET_NOT_ONTOLOGY_CLASS",
            "存在 INSTANCE_OF 关系指向非 OntologyClass 节点。",
            count=bad_target["count"],
            samples=bad_target["samples"],
        )

    q["ontology_classes"] = run_read(session, "MATCH (c:OntologyClass) RETURN count(c) AS count")[0]["count"]
    q["ontology_object_properties"] = run_read(session, "MATCH (p:OntologyObjectProperty) RETURN count(p) AS count")[0]["count"]
    q["ontology_data_properties"] = run_read(session, "MATCH (p:OntologyDataProperty) RETURN count(p) AS count")[0]["count"]

    rel_missing_prop = run_read(session, """
        MATCH ()-[r]->()
        WHERE type(r) IN ['EXCAVATED_FROM','HELD_BY','FORMERLY_HELD_BY','PRODUCED_IN_PERIOD','HAS_MATERIAL','HAS_PART','HAS_DECORATION','DOCUMENTED_IN','HAS_MUSIC_PERFORMANCE','HAS_CONDITION']
          AND (r.ontology_property_uri IS NULL OR r.ontology_property_uri = '')
        RETURN count(r) AS count,
               collect({rel_type:type(r), type_zh:r.type_zh, record_id:r.record_id})[0..50] AS samples
    """)[0]
    q["object_relations_without_ontology_property"] = rel_missing_prop["count"]
    q["object_relations_without_ontology_property_samples"] = rel_missing_prop["samples"]
    if rel_missing_prop["count"]:
        logger.warning(
            "OBJECT_RELATION_PROPERTY_ALIGNMENT_INCOMPLETE",
            "部分对象关系没有对齐到 RDF 对象属性。",
            count=rel_missing_prop["count"],
            samples=rel_missing_prop["samples"],
        )

    data_prop_missing = run_read(session, """
        MATCH ()-[r:HAS_DATA_PROPERTY]->(p:KGNode)
        WHERE NOT p:OntologyDataProperty
        RETURN count(r) AS count,
               collect({target_id:p.id, target_name:p.name, record_id:r.record_id})[0..50] AS samples
    """)[0]
    q["data_property_assertions_to_non_data_property"] = data_prop_missing["count"]
    q["data_property_assertions_to_non_data_property_samples"] = data_prop_missing["samples"]
    if data_prop_missing["count"]:
        logger.error(
            "DATA_PROPERTY_TARGET_NOT_ONTOLOGY_DATA_PROPERTY",
            "存在 HAS_DATA_PROPERTY 指向非 OntologyDataProperty 节点。",
            count=data_prop_missing["count"],
            samples=data_prop_missing["samples"],
        )

    q["build_stats"] = build_stats
    q["error_counts_after_checks"] = logger.counts()
    return q


def write_report(report_path: Path, report: Dict[str, Any]):
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[报告] 已写入：{report_path}")


def print_check_queries():
    print("\n[完成] 全部导入结束。可以在 Neo4j Browser 里运行这些查询检查：\n")
    queries = [
        ("统计节点", "MATCH (n) RETURN labels(n) AS labels, count(*) AS count ORDER BY count DESC;"),
        ("统计关系", "MATCH ()-[r]->() RETURN type(r) AS rel, count(*) AS count ORDER BY count DESC;"),
        ("检查实例是否都有 INSTANCE_OF", "MATCH (n:KGNode) WHERE n.kind IN ['artifact','entity','data_value'] AND NOT (n)-[:INSTANCE_OF]->(:OntologyClass) RETURN n.id, n.name, n.type_zh, n.record_id LIMIT 100;"),
        ("查看某件器物的本体类型", "MATCH (i:Instrument {name:'庙底沟陶钟'})-[:INSTANCE_OF]->(c:OntologyClass) RETURN i.name, c.name, c.uri;"),
        ("查看某件器物邻接图", "MATCH p=(i:Instrument {name:'庙底沟陶钟'})-[*1..2]-(n) RETURN p LIMIT 80;"),
        ("查看部件和部件本体类", "MATCH (i:Instrument {name:'庙底沟陶钟'})-[:HAS_PART]->(p)-[:INSTANCE_OF]->(c:OntologyClass) RETURN p.name, p.type_zh, c.name, c.uri;"),
        ("查看数据属性断言", "MATCH (i:Instrument {name:'庙底沟陶钟'})-[r:HAS_DATA_PROPERTY]->(dp:OntologyDataProperty) RETURN i.name, dp.name, r.property_zh, r.value LIMIT 50;"),
    ]
    for title, q in queries:
        print(f"--- {title} ---")
        print(q)
        print()


def main():
    logger = ErrorLogger()
    error_log_path = resolve_output_path(ERROR_LOG_PATH)
    report_path = resolve_output_path(CONSISTENCY_REPORT_PATH)

    try:
        if not NEO4J_PASSWORD or NEO4J_PASSWORD == "在这里输入你的Neo4j密码":
            logger.fatal("NEO4J_PASSWORD_NOT_SET", "请先设置环境变量 NEO4J_PASSWORD。")
            logger.write(error_log_path)
            sys.exit(1)

        json_path = resolve_path(JSON_PATH)
        rdf_path = resolve_path(RDF_PATH)
        if not json_path.exists():
            logger.fatal("JSON_FILE_NOT_FOUND", "找不到 JSON 实例数据文件。", json_path=str(json_path))
            logger.write(error_log_path)
            sys.exit(1)

        rdf_graph, ontology = parse_rdf_and_build_index(rdf_path, logger)
        if not rdf_graph and STOP_ON_FATAL_CONSISTENCY_ERRORS:
            logger.write(error_log_path)
            sys.exit(1)

        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        try:
            driver.verify_connectivity()
        except Exception as exc:
            logger.fatal(
                "NEO4J_CONNECTION_FAILED",
                "无法连接 Neo4j。请检查 Neo4j 是否启动、Bolt 地址、用户名和密码。",
                neo4j_uri=NEO4J_URI,
                error=str(exc),
            )
            logger.write(error_log_path)
            sys.exit(1)

        with driver.session() as session:
            setup_database(session)
            import_rdf_graph(session, rdf_graph, ontology)
            nodes, relations, build_stats = build_graph_from_json(json_path, ontology, logger)

            if STOP_ON_FATAL_CONSISTENCY_ERRORS and logger.counts().get("ERROR", 0):
                logger.write(error_log_path, summary={"stopped_before_importing_json": True, "build_stats": build_stats})
                print("[停止] 已发现 ERROR，且 STOP_ON_FATAL_CONSISTENCY_ERRORS=True。JSON 实例未写入 Neo4j。")
                sys.exit(1)

            import_kg_nodes(session, nodes)
            import_relations_grouped(session, relations, prefix="JSON/KG")
            report = run_consistency_checks(session, logger, build_stats)

        driver.close()

        summary = {
            "json_path": str(json_path),
            "rdf_path": str(rdf_path),
            "clear_database": CLEAR_DATABASE,
            "data_values_as_nodes": DATA_VALUES_AS_NODES,
            "report_path": str(report_path),
            "build_stats": report.get("build_stats", {}),
            "instance_nodes_without_instanceof": report.get("instance_nodes_without_instanceof"),
            "error_counts": logger.counts(),
        }
        logger.write(error_log_path, summary=summary)
        write_report(report_path, report)
        print_check_queries()

        counts = logger.counts()
        if counts.get("ERROR", 0) or counts.get("FATAL", 0):
            print(f"[注意] 导入完成，但发现 ERROR/FATAL：{counts}。请优先查看 {error_log_path.name}")
        else:
            print("[结果] 导入完成，未发现 ERROR/FATAL。WARNING 也请按需查看 error log。")

    except Exception as exc:
        logger.fatal("UNHANDLED_EXCEPTION", "脚本运行时出现未处理异常。", error=str(exc), traceback=traceback.format_exc())
        logger.write(error_log_path)
        raise


if __name__ == "__main__":
    main()
