"""视频上传节点包（AT）。"""

from . import seal

try:
    _ok, _problems = seal.verify()
except Exception as _error:  # noqa: BLE001
    _ok, _problems = False, [f"seal unverifiable: {_error}"]

if not _ok:
    print("[AT] SEAL BROKEN at import -> " + "; ".join(_problems[:6]))

from .nodes_video_host import (
    NODE_CLASS_MAPPINGS as _HOST_CLASSES,
    NODE_DISPLAY_NAME_MAPPINGS as _HOST_NAMES,
)
from .nodes_media_tools import (
    NODE_CLASS_MAPPINGS as _TOOL_CLASSES,
    NODE_DISPLAY_NAME_MAPPINGS as _TOOL_NAMES,
)

NODE_CLASS_MAPPINGS = {**_HOST_CLASSES, **_TOOL_CLASSES}
NODE_DISPLAY_NAME_MAPPINGS = {**_HOST_NAMES, **_TOOL_NAMES}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]

print(
    f"[AT] seal={'ok' if _ok else 'BROKEN'} nodes={len(NODE_CLASS_MAPPINGS)} "
    f"{sorted(NODE_CLASS_MAPPINGS)}"
)
