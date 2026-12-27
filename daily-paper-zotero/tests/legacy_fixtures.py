"""仅测试使用：模拟磁盘上无 v1.7.1 标记的旧任务，不给产品提供降级开关。"""
from pathlib import Path
from datetime import datetime, timezone
import io
import struct
from zoneinfo import ZoneInfo
import daily


def spring_transition_fixture():
    """合成单次 DST 切换 TZif，只用于测试 2026 年春季日历计算，不依赖系统 tzdata。"""
    stamp = int(datetime(2026, 3, 8, 7, tzinfo=timezone.utc).timestamp())
    header = b'TZif\x00' + b'\x00' * 15 + struct.pack('>6l', 0, 0, 0, 1, 2, 8)
    data = struct.pack('>lB', stamp, 1) + struct.pack('>lBB', -18000, 0, 0)
    data += struct.pack('>lBB', -14400, 1, 4) + b'EST\x00EDT\x00'
    return ZoneInfo.from_file(io.BytesIO(header + data), key='Synthetic/Spring2026')


def legacy_prepare(*args, **kwargs):
    result = daily.prepare(*args, **kwargs)
    path = Path(result['run_dir']) / 'run.json'
    manifest = daily.read_json(path)
    manifest.pop('screening_policy')
    manifest.pop('screening_workflow_version')
    manifest['workflow_version'] = '1.4.0'
    # 明确构造旧磁盘任务；不修改 prepare 默认值，也不向产品传降级参数。
    daily.atomic_json(path, manifest)
    return result
