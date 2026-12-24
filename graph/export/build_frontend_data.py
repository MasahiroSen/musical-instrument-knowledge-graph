"""Build frontend records from export_graph.py output and legacy type mapping."""

import argparse
from collections import defaultdict
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", required=True, type=Path)
    parser.add_argument("--types", type=Path,
                        default=Path(__file__).with_name("legacy_instrument_types.json"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    graph = json.loads(args.graph.read_text(encoding="utf-8"))
    types = json.loads(args.types.read_text(encoding="utf-8"))
    nodes = {node["id"]: node for node in graph["nodes"]}
    outgoing = defaultdict(list)
    for edge in graph["relationships"]:
        if edge["source"] not in nodes or edge["target"] not in nodes:
            raise ValueError("Graph export contains a dangling relationship")
        outgoing[edge["source"]].append(edge)

    def name(node):
        props = node["properties"]
        return str(props.get("名称") or props.get("name") or "")

    def target_names(node_id, relation_type):
        return "；".join(dict.fromkeys(
            name(nodes[edge["target"]]) for edge in outgoing[node_id]
            if edge["type"] == relation_type and name(nodes[edge["target"]])
        ))

    records = []
    for node in graph["nodes"]:
        if "乐器" not in node["labels"]:
            continue
        props = node["properties"]
        record_id = props.get("记录ID")
        if not record_id:
            raise ValueError("Instrument node is missing 记录ID")
        direct = outgoing[node["id"]]
        part_nodes = [nodes[e["target"]] for e in direct if e["type"] == "有部件"]
        related_edges = list(direct)
        for part in part_nodes:
            related_edges.extend(e for e in outgoing[part["id"]] if e["type"] != "instance of")

        entities = []
        seen = set()
        for edge in related_edges:
            target = nodes[edge["target"]]
            if target["id"] in seen or "本体类" in target["labels"]:
                continue
            seen.add(target["id"])
            entities.append({"id": target["id"], "label": target["labels"][0] if target["labels"] else "实体",
                             "text": name(target), "properties": target["properties"]})

        relations = [{"subject": {"text": name(nodes[e["source"]])},
                      "label": e["type"],
                      "object": {"text": name(nodes[e["target"]])},
                      "properties": e["properties"]}
                     for e in related_edges if e["type"] != "instance of"]
        legacy_type = types.get(record_id, "")
        records.append({
            "record_id": record_id,
            "器物名称": name(node),
            "乐器类型": legacy_type,
            "乐器类型来源": "旧前端数据，按记录ID匹配" if legacy_type else "最终图谱和旧前端均无类型",
            "数量": "",
            "时代": target_names(node["id"], "制作于时期"),
            "机构": target_names(node["id"], "现藏于"),
            "编号": props.get("有馆藏号", ""),
            "出土时间": "",
            "移交时间": "",
            "出土地点": target_names(node["id"], "出土自"),
            "原藏机构": "",
            "音乐性能": target_names(node["id"], "有音乐性能"),
            "文献": target_names(node["id"], "记载于"),
            "图谱属性": props,
            "标注部分": {"id": record_id,
                       "text": "\n".join(str(props[k]) for k in ("考古资料描述", "形制描述") if props.get(k)),
                       "entities": entities, "relations": relations},
        })

    records.sort(key=lambda item: item["record_id"])
    if len({r["record_id"] for r in records}) != len(records):
        raise ValueError("Duplicate instrument record IDs in graph")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Built {len(records)} records; {sum(bool(r['乐器类型']) for r in records)} have a legacy type")


if __name__ == "__main__":
    main()
