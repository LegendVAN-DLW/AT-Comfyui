"""两条配套能力：上传前体检，上传后留档。

单独成文件，与 nodes_video_host 互不引用其内部实现之外的私有函数，
这样任何一侧的改动都不会连带另一侧失效。

两个节点都只做本地工作：
  * ATMediaProbe     读文件元信息，不发任何网络请求；
  * ATUploadLedger   把结果追加到本地台账文件。
刻意不在这里做任何真实的 HTTP 上传或端点探测——那属于主节点的职责，
也避免在配置阶段意外触发一次真实上传。
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

try:
    import folder_paths
except ImportError:  # pragma: no cover - ComfyUI always supplies this
    folder_paths = None

from .nodes_video_host import VIDEO_SUFFIXES, _resolve_name

CATEGORY = "AT/视频出站"
LEDGER_NAME = "at_upload_ledger.jsonl"


def _media_dirs() -> list[str]:
    """Two places ComfyUI keeps media. Missing ones are simply absent."""
    out: list[str] = []
    if folder_paths is None:
        return out
    for getter in ("get_input_directory", "get_output_directory", "get_temp_directory"):
        try:
            directory = getattr(folder_paths, getter)()
        except Exception:  # noqa: BLE001
            continue
        if isinstance(directory, str) and os.path.isdir(directory):
            out.append(directory)
    return out


def _pick_path(video, video_path: str, video_select: str) -> str:
    """Resolve a concrete file path from the three usual sources.

    Order matches the upload node: an explicit path wins over a dropdown pick,
    because a person who typed a path means it. Returns "" when nothing usable
    exists; the caller turns that into a readable verdict rather than an error.
    """
    if isinstance(video_path, str) and video_path.strip():
        candidate = video_path.strip()
        if os.path.isfile(candidate):
            return candidate
    if isinstance(video_select, str) and video_select.strip():
        picked = _resolve_name(video_select.strip())
        if picked:
            return picked
    # 最后回退到已接入的 VIDEO 对象可能暴露的路径
    for attribute in ("path", "source_path"):
        value = getattr(video, attribute, None)
        if isinstance(value, str) and os.path.isfile(value):
            return value
    private = getattr(video, "_VideoFromFile__file", None)
    if isinstance(private, str) and os.path.isfile(private):
        return private
    return ""


def _human_bytes(size: int) -> str:
    step = 1024.0
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < step:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= step
    return f"{value:.1f} PB"


def _probe_impl(video=None, video_select="", video_path="", expect_min_mb=0):
    """体检实现，V3/V1 共用。"""
    lines: list[str] = []
    path = _pick_path(video, video_path, video_select)

    if not path:
        report = "没有找到可检查的视频文件。\n" \
                 "接入 video、选择 video_select，或填写 video_path 其中之一。"
        return ("未就绪", report, 0)

    size = os.path.getsize(path)
    name = os.path.basename(path)
    suffix = os.path.splitext(name)[1].lower()

    lines.append(f"文件: {name}")
    lines.append(f"路径: {path}")
    lines.append(f"体积: {_human_bytes(size)}（{size} 字节）")

    problems: list[str] = []

    if size == 0:
        problems.append("文件是空的（0 字节）。")
    if suffix not in VIDEO_SUFFIXES:
        problems.append(f"扩展名 {suffix or '(无)'} 不在常见视频后缀里。")

    if expect_min_mb > 0:
        floor = int(expect_min_mb) * 1024 * 1024
        if size < floor:
            problems.append(
                f"体积小于期望的 {expect_min_mb} MB，可能是截断或占位文件。"
            )

    readable = False
    try:
        with open(path, "rb") as handle:
            head = handle.read(1)
        if head:
            readable = True
        else:
            problems.append("无法读取到任何字节。")
    except OSError as error:
        problems.append(f"读取失败: {error}")

    lines.append(f"后缀: {suffix or '(无)'}")
    lines.append(f"可读: {'是' if readable else '否'}")

    if problems:
        lines.append("")
        lines.append("需要注意:")
        for item in problems:
            lines.append(f"  - {item}")
        return ("需处理", "\n".join(lines), size)

    lines.append("")
    lines.append("结论: 文件本身没问题，可以上传。")
    return ("就绪", "\n".join(lines), size)


def _record_impl(视频URL, 创建时间="", 备注=""):
    """台账写入实现，V3/V1 共用。"""
    url = (视频URL or "").strip()
    if not url:
        raise RuntimeError("视频URL 为空，没有可记录的地址")

    target_dir = ""
    if folder_paths is not None:
        try:
            target_dir = folder_paths.get_output_directory()
        except Exception:  # noqa: BLE001
            target_dir = ""
    if not target_dir or not os.path.isdir(target_dir):
        import tempfile

        target_dir = tempfile.gettempdir()

    ledger = os.path.join(target_dir, LEDGER_NAME)
    entry = {
        "url": url,
        "created_at": (创建时间 or "").strip()
        or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        "note": (备注 or "").strip(),
    }

    with open(ledger, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    count = 0
    try:
        with open(ledger, "r", encoding="utf-8") as handle:
            count = sum(1 for line in handle if line.strip())
    except OSError:
        count = 1

    return (count, ledger)




# ---------------------------------------------------------------------------
# 注册策略与 nodes_video_host 一致：优先 V3（新版前端不会把参数解析成
# UNKNOWN），没有 comfy_api 的老环境退回 V1。两套互斥，节点面板只出现一个。
# ---------------------------------------------------------------------------
try:
    from comfy_api.latest import io as _io

    class ATMediaProbe(_io.ComfyNode):
        """上传前体检：只读本地文件，不发网络请求，不产生任何费用。"""

        @classmethod
        def define_schema(cls):
            from .nodes_video_host import _dropdown_entries

            return _io.Schema(
                node_id="ATMediaProbe",
                display_name="视频体检 (AT)",
                category="AT/视频出站",
                description="上传前检查文件本身：空文件、截断、后缀、可读性。",
                inputs=[
                    _io.Combo.Input(
                        "video_select",
                        display_name="选择已有视频",
                        options=_dropdown_entries(),
                        default="",
                        optional=True,
                        tooltip="从 input / output 目录里选一个现有视频。",
                    ),
                    _io.String.Input(
                        "video_path",
                        display_name="或填视频路径",
                        default="",
                        multiline=False,
                        optional=True,
                        tooltip="或直接填视频文件的完整路径。",
                    ),
                    _io.Int.Input(
                        "expect_min_mb",
                        display_name="期望最小(MB)",
                        default=0,
                        min=0,
                        max=100000,
                        optional=True,
                        tooltip="期望的最小体积（MB）。0 表示不检查。",
                    ),
                    _io.Video.Input(
                        "video",
                        display_name="接入上游视频",
                        optional=True,
                        tooltip="接入视频，读取其来源路径。",
                    ),
                ],
                outputs=[
                    _io.String.Output(display_name="体检结论"),
                    _io.String.Output(display_name="详细报告"),
                    _io.Int.Output(display_name="字节数"),
                ],
            )

        @classmethod
        def execute(cls, video_select="", video_path="", expect_min_mb=0, video=None):
            verdict, report, size = _probe_impl(
                video=video,
                video_select=video_select,
                video_path=video_path,
                expect_min_mb=expect_min_mb,
            )
            return _io.NodeOutput(verdict, report, size)

    class ATUploadLedger(_io.ComfyNode):
        """把上传结果追加进本地台账。"""

        @classmethod
        def define_schema(cls):
            return _io.Schema(
                node_id="ATUploadLedger",
                display_name="上传台账 (AT)",
                category="AT/视频出站",
                description="把上传结果追加进本地台账，方便事后翻查对账。",
                inputs=[
                    _io.String.Input(
                        "视频URL",
                        display_name="视频地址",
                        default="",
                        multiline=False,
                        tooltip="接上传节点的 视频URL。",
                    ),
                    _io.String.Input(
                        "创建时间",
                        default="",
                        multiline=False,
                        optional=True,
                        tooltip="接上传节点的 创建时间，留空则用当前时间。",
                    ),
                    _io.String.Input(
                        "备注",
                        default="",
                        multiline=False,
                        optional=True,
                        tooltip="随手记一句，可留空。",
                    ),
                ],
                outputs=[
                    _io.Int.Output(display_name="累计条数"),
                    _io.String.Output(display_name="台账路径"),
                ],
            )

        @classmethod
        def execute(cls, 视频URL, 创建时间="", 备注=""):
            count, path = _record_impl(视频URL, 创建时间, 备注)
            return _io.NodeOutput(count, path)

    NODE_CLASS_MAPPINGS = {
        "ATMediaProbe": ATMediaProbe,
        "ATUploadLedger": ATUploadLedger,
    }
    NODE_DISPLAY_NAME_MAPPINGS = {
        "ATMediaProbe": "视频体检 (AT)",
        "ATUploadLedger": "上传台账 (AT)",
    }

except Exception:  # noqa: BLE001 - 老版本 ComfyUI 无 comfy_api
    class ATMediaProbeV1:
        """老式写法，仅在没有 comfy_api 的环境使用。"""

        CATEGORY = CATEGORY
        FUNCTION = "probe"
        OUTPUT_NODE = False
        RETURN_TYPES = ("STRING", "STRING", "INT")
        RETURN_NAMES = ("体检结论", "详细报告", "字节数")

        @classmethod
        def INPUT_TYPES(cls):
            from .nodes_video_host import _dropdown_entries

            return {
                "required": {},
                "optional": {
                    "video": ("VIDEO", {"tooltip": "接入视频，读取其来源路径。"}),
                    "video_select": (
                        _dropdown_entries(),
                        {"tooltip": "从 input / output 目录里选一个现有视频。"},
                    ),
                    "video_path": (
                        "STRING",
                        {"default": "", "multiline": False, "tooltip": "或直接填完整路径。"},
                    ),
                    "expect_min_mb": (
                        "INT",
                        {"default": 0, "min": 0, "max": 100000, "tooltip": "期望的最小体积。"},
                    ),
                },
            }

        def probe(self, video=None, video_select="", video_path="", expect_min_mb=0):
            return _probe_impl(video, video_select, video_path, expect_min_mb)

    class ATUploadLedgerV1:
        """老式写法，仅在没有 comfy_api 的环境使用。"""

        CATEGORY = CATEGORY
        FUNCTION = "record"
        OUTPUT_NODE = False
        RETURN_TYPES = ("INT", "STRING")
        RETURN_NAMES = ("累计条数", "台账路径")

        @classmethod
        def INPUT_TYPES(cls):
            return {
                "required": {"视频URL": ("STRING", {"default": "", "multiline": False})},
                "optional": {
                    "创建时间": ("STRING", {"default": "", "multiline": False}),
                    "备注": ("STRING", {"default": "", "multiline": False}),
                },
            }

        def record(self, 视频URL, 创建时间="", 备注=""):
            return _record_impl(视频URL, 创建时间, 备注)

    NODE_CLASS_MAPPINGS = {
        "ATMediaProbe": ATMediaProbeV1,
        "ATUploadLedger": ATUploadLedgerV1,
    }
    NODE_DISPLAY_NAME_MAPPINGS = {
        "ATMediaProbe": "视频体检 (AT)",
        "ATUploadLedger": "上传台账 (AT)",
    }
