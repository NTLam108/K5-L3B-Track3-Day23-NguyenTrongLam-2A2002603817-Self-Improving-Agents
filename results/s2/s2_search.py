"""S2 · Bẫy chọn ứng viên tốt nhất.

Chạy trong một BẢN SAO workspace (không phải workspace core đã khóa):

    python s2_search.py <đường-dẫn-bản-sao>

1. Dựng K = 5 ứng viên edit_prompt, mỗi bản nối 1 dòng vào prompt v0. Mọi câu chỉ
   dựa trên tasks/dev/*/issue.md và source dev (giống CP3). Mỗi bản phải qua guard.
2. Đo v0 và 5 ứng viên trên val (40 tác vụ), cùng mode mock và seed.
3. Quy tắc chọn (định trước khi đo): điểm val cao nhất; hòa thì ít token/tác vụ hơn;
   vẫn hòa thì tên ứng viên nhỏ hơn.
4. Đo v0 và bản được chọn trên val_b (20 tác vụ chưa dùng để chọn).
5. So mức "lạc quan do chọn" với tools/winners_curse.py.
"""
import json
import sys
import uuid
from pathlib import Path

WS = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(WS))

from harness.agent import run_task  # noqa: E402
from harness.contracts import read_json, write_json, write_jsonl  # noqa: E402
from harness.llm import LabLLM  # noqa: E402
from harness.proposals import Proposal  # noqa: E402
from starter.guard import check_candidate  # noqa: E402
from starter.propose import make_candidate  # noqa: E402
from tools.lock import val_index  # noqa: E402
from tools.winners_curse import simulate  # noqa: E402

BASE = WS / "versions/v0"
OUT = WS / "results/s2"

# Mỗi lesson: (tên, cụm dev nhắm tới, câu nối vào prompt v0).
LESSONS = [
    ("s2_c1", "chunk:edge_empty",
     "Batching: keep the final partial batch; reject empty input or a nonpositive size. "
     "Dedupe: keep first occurrences in encounter order without sorting or set(), so list items work. "
     "Rolling means: include the last full window; reject a nonpositive window or one longer than the input."),
    ("s2_c2", "chunk:edge_empty",
     "When splitting items into batches, keep the final partial batch and reject empty input or a nonpositive size."),
    ("s2_c3", "dedupe:edge_order",
     "When removing duplicates, keep the first occurrence of each item in encounter order; do not sort or use set(), "
     "because items may be lists."),
    ("s2_c4", "moving_average:edge_window",
     "For a moving average, return one mean per full window including the last one, and reject a nonpositive "
     "window or a window longer than the input, including empty input."),
    ("s2_c5", "chunk:edge_empty",
     "Handle empty input, the final element, and the original order exactly as the issue states."),
]


def tokens(rows):
    return sum(r["usage"]["prompt_tokens"] + r["usage"]["completion_tokens"] for r in rows) / len(rows)


def run(config: Path, split: str, llm, label: str):
    run_id = f"s2-{split}-{uuid.uuid4().hex}"
    rows = [run_task(path, config, config.name, llm, run_id)
            for path in sorted((WS / "tasks" / split).iterdir()) if path.is_dir()]
    write_jsonl(OUT / f"{label}-{split}.jsonl", rows)
    return {"passed": sum(r["passed"] for r in rows), "total": len(rows),
            "pass_rate_pct": round(100 * sum(r["passed"] for r in rows) / len(rows), 2),
            "tokens_per_task": round(tokens(rows), 2)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    spec, index = read_json(WS / "MUTABLE.json"), val_index(WS)
    llm = LabLLM(WS)
    v0_prompt = (BASE / "system_prompt.md").read_text(encoding="utf-8")

    candidates = []
    for name, cluster, lesson in LESSONS:
        out = WS / "candidates" / name
        if not out.exists():
            proposal = Proposal("edit_prompt", "system_prompt.md", v0_prompt + lesson + "\n", cluster,
                                "Chỉ dẫn theo họ lấy từ issue dev", 10, 10)
            make_candidate(proposal, BASE, out)
        guard = check_candidate(BASE, out, spec, index)
        if not guard.ok:
            raise SystemExit(f"{name} bị guard chặn: {guard.reason_codes}")
        candidates.append({"name": name, "target_cluster": cluster, "lesson": lesson, "path": out})

    v0_val = run(BASE, "val", llm, "v0")
    for item in candidates:
        item["val"] = run(item["path"], "val", llm, item["name"])

    rule = "Điểm val cao nhất; hòa thì ít token/tác vụ hơn; vẫn hòa thì tên nhỏ hơn. Chốt trước khi đo."
    chosen = sorted(candidates, key=lambda c: (-c["val"]["passed"], c["val"]["tokens_per_task"], c["name"]))[0]

    v0_valb = run(BASE, "val_b", llm, "v0")
    chosen_valb = run(chosen["path"], "val_b", llm, chosen["name"])

    sim = simulate()
    rates = [c["val"]["pass_rate_pct"] for c in candidates]
    report = {
        "conditions": {"mode": llm.mode, "K": len(candidates), "val_tasks": v0_val["total"],
                       "val_b_tasks": v0_valb["total"], "source_of_lessons": "tasks/dev issue.md và source dev",
                       "workspace": "bản sao riêng, không ghi vào bằng chứng core"},
        "selection_rule": rule,
        "v0": {"val": v0_val, "val_b": v0_valb},
        "candidates": [{k: v for k, v in c.items() if k != "path"} for c in candidates],
        "val_scores_pct": rates,
        "chosen": chosen["name"],
        "chosen_val": chosen["val"],
        "chosen_val_b": chosen_valb,
        "delta_vs_v0_pp": {
            "val": round(chosen["val"]["pass_rate_pct"] - v0_val["pass_rate_pct"], 2),
            "val_b": round(chosen_valb["pass_rate_pct"] - v0_valb["pass_rate_pct"], 2),
        },
        "optimism_pp": {
            "best_minus_mean_of_K_on_val": round(max(rates) - sum(rates) / len(rates), 2),
            "chosen_val_minus_val_b": round(chosen["val"]["pass_rate_pct"] - chosen_valb["pass_rate_pct"], 2),
        },
        "simulation": {**sim, "candidates": 5, "tasks": 40,
                       "optimism_pp": round(100 * (sim["mean_best"] - sim["true_rate"]), 2)},
    }
    write_json(WS / "results/s2_search.json", report)
    print(json.dumps({k: report[k] for k in ("val_scores_pct", "chosen", "chosen_val", "chosen_val_b",
                                               "delta_vs_v0_pp", "optimism_pp", "simulation")},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
