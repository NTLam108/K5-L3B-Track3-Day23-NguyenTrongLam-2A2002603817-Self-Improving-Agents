import copy
import json
from dataclasses import dataclass


class SplitError(ValueError):
    pass


@dataclass
class Cluster:
    key: str
    task_ids: list[str]
    evidence: list[dict]
    hypothesis: str = ""
    split: str = "dev"


def load_dev_trace(path: str) -> list[dict]:
    """Đọc tệp UTF-8 JSONL tại path, trả danh sách object theo thứ tự tệp.

    Bỏ dòng trắng, tệp rỗng cho danh sách rỗng. Một dòng thiếu split hoặc
    có split khác dev làm hỏng cả lượt đọc và gây SplitError. Tệp thiếu gây
    OSError, JSON lỗi gây ValueError. Ví dụ 2 dòng dev và 1 dòng trắng cho 2 row.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Tác vụ và trace.
    """
    rows = []
    with open(path, encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            row = json.loads(line)  # JSONDecodeError là ValueError
            if not isinstance(row, dict):
                raise ValueError(f"Dòng {number} không phải object JSON")
            _require_dev(row, number)
            rows.append(row)
    return rows


def _require_dev(row: dict, where) -> None:
    if row.get("split") != "dev":
        raise SplitError(f"Dòng {where}: split phải là dev, nhận {row.get('split')!r}")


def _failed_events(row: dict) -> list[dict]:
    """Các event test_result thật bị trượt của một dòng trace, giữ thứ tự gốc."""
    events = row.get("events") or []
    return [event for event in events
            if isinstance(event, dict) and event.get("type") == "test_result" and event.get("passed") is False]


def _first_tag(row: dict, failed: list[dict]) -> str | None:
    tags = row.get("failed_tags") or []
    if tags:
        return str(tags[0])
    for event in failed:
        if event.get("failed_tags"):
            return str(event["failed_tags"][0])
    return None


def cluster_failures(rows: list[dict], min_size: int = 3) -> list[Cluster]:
    """Nhận trace dev và kích thước cụm tối thiểu, trả các Cluster tất định.

    Cụm dùng khóa family:tag đầu tiên, chỉ gồm tác vụ trượt, tính task_id
    duy nhất. Evidence lưu tối thiểu 2 event test_result thật dưới dạng
    {task_id, split, event}. hypothesis ban đầu rỗng. Loại cụm nhỏ hoặc
    thiếu evidence. Từ chối split khác dev bằng SplitError và min_size < 1
    bằng ValueError. Ví dụ 3 tác vụ cùng họ và tag đủ evidence tạo 1 cụm
    với min_size=3, còn 2 tác vụ tạo 0 cụm.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Hàm học viên.
    """
    if isinstance(min_size, bool) or not isinstance(min_size, int) or min_size < 1:
        raise ValueError("min_size phải là số nguyên >= 1")
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Phần tử {index} không phải object")
        _require_dev(row, index)

    groups: dict[str, dict] = {}
    for row in rows:
        if row.get("passed") is not False:
            continue
        failed = _failed_events(row)
        tag = _first_tag(row, failed)
        if tag is None:
            continue
        key = f"{row.get('family')}:{tag}"
        group = groups.setdefault(key, {"task_ids": [], "evidence": [], "seen": set()})
        task_id = row["task_id"]
        if task_id not in group["task_ids"]:
            group["task_ids"].append(task_id)
        for event in failed:
            marker = (task_id, json.dumps(event, sort_keys=True, ensure_ascii=False))
            if marker in group["seen"]:
                continue
            group["seen"].add(marker)
            group["evidence"].append({"task_id": task_id, "split": "dev", "event": copy.deepcopy(event)})

    clusters = [Cluster(key=key, task_ids=sorted(group["task_ids"]), evidence=group["evidence"])
                for key, group in groups.items()
                if len(group["task_ids"]) >= min_size and len(group["evidence"]) >= 2]
    # Tất định: cụm lớn trước, hòa thì theo khóa.
    clusters.sort(key=lambda cluster: (-len(cluster.task_ids), cluster.key))
    return clusters
