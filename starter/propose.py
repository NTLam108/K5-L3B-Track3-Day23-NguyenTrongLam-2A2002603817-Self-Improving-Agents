import json
import re
import shutil
from pathlib import Path

# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.proposals import Proposal, parse_proposal, write_candidate_record

# Chỉ giữ các trường tóm tắt này của một event dev; mọi trường khác (có thể là
# văn bản riêng của evaluator) bị bỏ.
EVENT_FIELDS = ("suite", "passed", "attempt", "failed_tags")

SYSTEM_MESSAGE = (
    "You improve the configuration of a code-repair agent. You receive summaries of repeated "
    "failures on the dev split and the current configuration (system prompt, skills, memory). "
    "Propose exactly one change that addresses one failure cluster. Reply with exactly one JSON "
    "object with the keys change_type (edit_prompt, add_skill or add_memory), target_file, content, "
    "target_cluster, hypothesis, predicted_delta_pp and predicted_token_change_pct."
)


def _config(config_dir: Path) -> dict[str, str]:
    """Đường dẫn tương đối -> nội dung của các tệp cấu hình được phép sửa."""
    config_dir = Path(config_dir)
    config = {}
    prompt = config_dir / "system_prompt.md"
    if prompt.is_file():
        config["system_prompt.md"] = prompt.read_text(encoding="utf-8")
    skills = config_dir / "skills"
    if skills.is_dir():
        for path in sorted(skills.glob("*.md")):
            if path.is_file() and not path.is_symlink():
                config[f"skills/{path.name}"] = path.read_text(encoding="utf-8")
    memory = config_dir / "memory.jsonl"
    if memory.is_file():
        config["memory.jsonl"] = memory.read_text(encoding="utf-8")
    return config


def _summarize(event) -> dict:
    if not isinstance(event, dict):
        return {}
    return {key: event[key] for key in EVENT_FIELDS if key in event}


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    """Nhận các cụm dev và snapshot v0, trả messages chứa role và content.

    Message cuối có content là chuỗi JSON với 3 khóa split ("dev"), cards và
    config. Card lấy từ các cụm đầu danh sách theo đúng thứ tự nhận vào, tối
    đa min(3, max_cards) và không âm. Mỗi card có key, count (len task_ids) và
    events tóm tắt từ dev (chỉ giữ suite, passed, attempt, failed_tags).
    config ánh xạ đường dẫn tương đối (system_prompt.md, skills/*.md,
    memory.jsonl) sang nội dung của snapshot. Không gửi nội dung test hoặc
    metadata riêng của evaluator. Từ chối cụm ngoài dev
    bằng ValueError. Ví dụ 5 cụm dev với max_cards=9 cho tối đa 3 card.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    for cluster in clusters:
        if not isinstance(cluster, dict) or cluster.get("split", "dev") != "dev":
            raise ValueError("Proposer chỉ nhận cụm dev")
        for item in cluster.get("evidence") or []:
            if isinstance(item, dict) and item.get("split", "dev") != "dev":
                raise ValueError("Proposer chỉ nhận evidence dev")

    limit = max(0, min(3, int(max_cards)))
    cards = []
    for cluster in clusters[:limit]:
        cards.append({
            "key": cluster["key"],
            "count": len(cluster.get("task_ids") or []),
            "events": [_summarize(item.get("event")) for item in cluster.get("evidence") or []
                       if isinstance(item, dict)],
        })

    payload = {"split": "dev", "cards": cards, "config": _config(config_dir)}
    return [
        {"role": "system", "content": SYSTEM_MESSAGE},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False, sort_keys=True)},
    ]


def _check_target(proposal: Proposal) -> None:
    kind, target = proposal.change_type, proposal.target_file
    allowed = {"edit_prompt": target == "system_prompt.md", "add_memory": target == "memory.jsonl",
               "add_skill": bool(re.fullmatch(r"skills/[\w-]+\.md", target))}
    if not allowed.get(kind):
        raise ValueError("Đề xuất ngoài bề mặt được sửa")


def _apply(proposal: Proposal, base_dir: Path) -> tuple[str, str]:
    """Trả (nội dung trước, nội dung sau) của target_file, chưa ghi gì."""
    target = base_dir / proposal.target_file
    if proposal.change_type == "edit_prompt":
        before = target.read_text(encoding="utf-8")
        after = proposal.content
    elif proposal.change_type == "add_skill":
        if target.exists():
            raise ValueError("Skill đã tồn tại")
        before, after = "", proposal.content
    else:  # add_memory
        before = target.read_text(encoding="utf-8") if target.exists() else ""
        lines = [line for line in proposal.content.splitlines() if line.strip()]
        if not 1 <= len(lines) <= 5 or any(not isinstance(json.loads(line), dict) for line in lines):
            raise ValueError("Memory cần từ 1 đến 5 object JSON")
        prefix = before if not before or before.endswith("\n") else before + "\n"
        after = prefix + "".join(line + "\n" for line in lines)
    if not after.strip() or after.replace("\r\n", "\n") == before.replace("\r\n", "\n"):
        raise ValueError("Thay đổi rỗng")
    return before, after


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Áp Proposal lên bản sao snapshot base_dir và trả đường dẫn out_dir.

    Tạo đúng 1 thay đổi cấu hình, rồi gọi write_candidate_record(out_dir,
    proposal, before, after) với nội dung trước và sau của target_file để ghi
    diff cạnh out_dir và results/candidate.json. edit_prompt và add_skill thay
    hoặc tạo cả tệp, add_memory nối vào cuối memory.jsonl. Không sửa
    state.json: checksum memory do bước release tính lại, sửa ở đây sẽ thành
    tệp đổi thứ hai và bị guard từ chối. Giữ nguyên các tệp khác. Từ chối ghi đè thư mục
    ứng viên, skill trùng và thay đổi rỗng bằng ValueError. Lỗi đọc hoặc ghi
    có thể gây OSError. Ví dụ nối 3 dòng memory chỉ đổi 1 tệp và sinh 1 diff.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    base_dir, out_dir = Path(base_dir), Path(out_dir)
    if out_dir.exists():
        raise ValueError("Thư mục ứng viên đã tồn tại")
    _check_target(proposal)
    before, after = _apply(proposal, base_dir)  # kiểm hết trước khi ghi

    out_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(base_dir, out_dir)
    try:
        target = out_dir / proposal.target_file
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(after)
        write_candidate_record(out_dir, proposal, before, after)
    except BaseException:
        shutil.rmtree(out_dir, ignore_errors=True)
        raise
    return out_dir
