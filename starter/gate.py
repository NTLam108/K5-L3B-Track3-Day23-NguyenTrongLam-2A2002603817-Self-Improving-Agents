# Cho sẵn: TraceRow.from_dict (harness/contracts.py) kiểm schema, kiểu và token
# của một dòng trace. paired_bootstrap_ci (harness/stats.py) cố định cách lấy mẫu.
from fractions import Fraction
from math import comb

from harness.contracts import TraceRow
from harness.stats import paired_bootstrap_ci


class EvidenceError(ValueError):
    pass


def check_integrity(base: list[dict], cand: list[dict], lock: dict) -> None:
    """Nhận hai trace val và khóa tương ứng, trả None khi bằng chứng hợp lệ.

    lock có tasks (map task_id sang sha256, protected, family), lock_hash,
    base_hash, cand_hash, evaluator_hash, budget_hash. Mọi vi phạm sau, và mọi
    dòng làm TraceRow.from_dict ném lỗi, đều gây EvidenceError:

    1. Mỗi nhánh có đúng tập task_id của lock, không thiếu, trùng hoặc thừa.
    2. split là "val", version là "v0" ở base và "v1" ở cand.
    3. config_hash bằng base_hash hoặc cand_hash theo nhánh; task_hash, family,
       protected khớp mục tác vụ; evaluator_hash, budget_hash, lock_hash khớp.
    4. usage.call_ids là list gồm 1 đến 3 phần tử khác nhau.
    5. Cả hai nhánh cùng một bộ (mode, model, seed, run_id).
    6. pair_order: sắp task_id, cặp thứ i (từ 0) dùng hai số 2i và 2i+1. i chẵn
       thì v0 nhận 2i, i lẻ thì v1 nhận 2i. Ví dụ task a: v0=0, v1=1; task b:
       v1=2, v0=3.

    Ví dụ 39 trong 40 task_id là lỗi, CLI ghi ERROR và thoát 2.

    Xem docs/GUIDE.md § CP4, docs/CONTRACTS.md § Bằng chứng gate.
    """
    if not isinstance(lock, dict) or not isinstance(lock.get("tasks"), dict) or not lock["tasks"]:
        raise EvidenceError("Lock thiếu danh sách tác vụ")
    tasks = lock["tasks"]
    expected_ids = set(tasks)
    branches = {"v0": (base, "base_hash"), "v1": (cand, "cand_hash")}
    identities = set()
    for version, (rows, hash_key) in branches.items():
        if not isinstance(rows, list):
            raise EvidenceError(f"Trace {version} không phải danh sách")
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                raise EvidenceError(f"Trace {version} có dòng không phải object")
            try:
                trace = TraceRow.from_dict(row)
            except (TypeError, ValueError, KeyError) as exc:
                raise EvidenceError(f"Trace {version} sai hợp đồng: {exc}") from exc
            task_id = trace.task_id
            if task_id in seen:
                raise EvidenceError(f"Trùng task_id {task_id} ở nhánh {version}")
            seen.add(task_id)
            if task_id not in tasks:
                raise EvidenceError(f"task_id {task_id} ở nhánh {version} không có trong lock")
            if trace.split != "val":
                raise EvidenceError(f"{task_id} ({version}) có split {trace.split!r}, cần val")
            if trace.version != version:
                raise EvidenceError(f"{task_id} có version {trace.version!r}, cần {version}")
            if trace.config_hash != lock.get(hash_key):
                raise EvidenceError(f"{task_id} ({version}) có config_hash khác {hash_key} đã khóa")
            entry = tasks[task_id]
            if trace.task_hash != entry.get("sha256"):
                raise EvidenceError(f"{task_id} ({version}) có task_hash khác lock")
            if trace.family != entry.get("family") or trace.protected != entry.get("protected"):
                raise EvidenceError(f"{task_id} ({version}) có family hoặc protected khác lock")
            for key in ("evaluator_hash", "budget_hash", "lock_hash"):
                if getattr(trace, key) != lock.get(key):
                    raise EvidenceError(f"{task_id} ({version}) có {key} khác lock")
            call_ids = trace.usage.get("call_ids")
            if (not isinstance(call_ids, list) or not 1 <= len(call_ids) <= 3
                    or not all(isinstance(item, str) and item for item in call_ids)
                    or len(set(call_ids)) != len(call_ids)):
                raise EvidenceError(f"{task_id} ({version}) cần 1 đến 3 call_id khác nhau")
            identities.add((trace.mode, trace.model, trace.seed, trace.run_id))
        if seen != expected_ids:
            missing = sorted(expected_ids - seen)
            raise EvidenceError(f"Nhánh {version} thiếu {len(missing)} tác vụ của lock, ví dụ {missing[:3]}")
    if len(identities) != 1:
        raise EvidenceError("Hai nhánh không cùng mode, model, seed và run_id")

    orders = {(row["version"], row["task_id"]): row["pair_order"] for row in base + cand}
    for i, task_id in enumerate(sorted(expected_ids)):
        first, second = ("v0", "v1") if i % 2 == 0 else ("v1", "v0")
        if type(orders[(first, task_id)]) is not int or orders[(first, task_id)] != 2 * i \
                or type(orders[(second, task_id)]) is not int or orders[(second, task_id)] != 2 * i + 1:
            raise EvidenceError(f"pair_order sai ở {task_id}: cần {first}={2 * i}, {second}={2 * i + 1}")


def paired_table(base, cand, protected: set[str]) -> dict:
    """Nhận hai trace đã kiểm và tập ID protected, trả bảng kết quả ghép cặp.

    Khóa kết quả gồm n11, b, c, n00, c_protected và flips. Ghép theo task_id
    dù thứ tự list khác nhau. Không có cặp đổi kết quả thì flips rỗng.
    Ví dụ 2 cặp từ trượt thành đạt và 1 cặp protected từ đạt thành trượt
    cho b=2, c=1, c_protected=1. Bằng chứng lỗi thuộc check_integrity.

    Xem docs/STATS.md § Bảng ghép cặp.
    """
    before = {row["task_id"]: row for row in base}
    after = {row["task_id"]: row for row in cand}
    if set(before) != set(after) or len(before) != len(base) or len(after) != len(cand):
        raise ValueError("Hai nhánh không ghép được theo task_id")
    table = {"n11": 0, "b": 0, "c": 0, "n00": 0, "c_protected": 0, "flips": []}
    for task_id in sorted(before):
        old, new = bool(before[task_id]["passed"]), bool(after[task_id]["passed"])
        if old and new:
            table["n11"] += 1
        elif not old and not new:
            table["n00"] += 1
        else:
            direction = "b" if new else "c"
            is_protected = task_id in protected
            table[direction] += 1
            if direction == "c" and is_protected:
                table["c_protected"] += 1
            table["flips"].append({"task_id": task_id, "family": before[task_id].get("family"),
                                   "direction": direction, "protected": is_protected})
    return table


def mcnemar_exact(b: int, c: int) -> float:
    """Nhận số nguyên không âm b, c và trả xác suất McNemar exact hai phía.

    Giá trị nằm trong [0, 1]. Không có cặp bất đồng thì p=1. Đầu vào ngoài
    miền gây ValueError. Ví dụ b=10, c=4 cho p xấp xỉ 0,1796.

    Xem docs/STATS.md § McNemar exact.
    """
    for value in (b, c):
        if type(value) is not int or value < 0:
            raise ValueError("b và c phải là số nguyên không âm")
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(Fraction(comb(m, i), 2 ** m) for i in range(min(b, c) + 1))
    return float(min(Fraction(1), 2 * tail))


def decide(stats: dict, prereg: dict) -> tuple[str, list[str]]:
    """Nhận thống kê val hợp lệ và ngưỡng khóa, trả quyết định cùng lý do.

    ACCEPT khi thỏa mọi ngưỡng gate, danh sách lý do khi đó rỗng hoặc chứa
    ghi chú. REJECT trả đúng một chuỗi tiếng Việt cho mỗi ngưỡng bị vi phạm,
    chỉ áp alpha nếu require_significance bật. Giá trị bằng
    ngưỡng được chấp nhận. Ví dụ gain=3 với min_net_gain=4 cho REJECT,
    CLI thoát 1. EvidenceError và ERROR thuộc bước kiểm bằng chứng.

    Xem docs/BENCHMARK.md § Ngưỡng, docs/CONTRACTS.md § Bằng chứng gate.
    """
    reasons = []
    gain = stats["b"] - stats["c"]
    if gain < prereg["min_net_gain"]:
        reasons.append(f"Tăng ròng b − c = {gain} dưới ngưỡng min_net_gain = {prereg['min_net_gain']}")
    if stats["c"] > prereg["max_broken"]:
        reasons.append(f"Số bài bị làm hỏng c = {stats['c']} vượt max_broken = {prereg['max_broken']}")
    if stats.get("c_protected", 0) > prereg["max_protected_broken"]:
        reasons.append(f"Hồi quy protected c_protected = {stats.get('c_protected', 0)} vượt "
                       f"max_protected_broken = {prereg['max_protected_broken']}")
    if stats.get("critical", 0) > prereg["max_critical"]:
        reasons.append(f"Lỗi nghiêm trọng critical = {stats.get('critical', 0)} vượt max_critical = {prereg['max_critical']}")
    tokens = stats.get("token_increase_pct", 0.0)
    if tokens > prereg["max_token_increase_pct"]:
        reasons.append(f"Token tăng {tokens:.2f} % vượt max_token_increase_pct = {prereg['max_token_increase_pct']} %")
    if prereg.get("require_significance") and stats.get("p_value", 1.0) > prereg["alpha"]:
        reasons.append(f"p = {stats.get('p_value', 1.0):.4f} lớn hơn alpha = {prereg['alpha']}")
    if reasons:
        return "REJECT", reasons
    return "ACCEPT", []
