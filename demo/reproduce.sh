#!/usr/bin/env bash
# 一键复现 demo 实测：下载两篇公开论文 -> 抽骨架 -> 锚点三级校验。
# 网络或 pdftotext 不可用时明确失败，不生成伪造结果。
set -euo pipefail
cd "$(dirname "$0")"
command -v pdftotext >/dev/null || { echo "缺少 pdftotext"; exit 1; }
# 兼容本地 challenge 布局与 GitHub 仓库根布局
if [ -d ../submission/scripts ]; then SCRIPTS=../submission/scripts; else SCRIPTS=../scripts; fi
mkdir -p papers reproduced
fetch() {
  local name="$1" url="$2"
  if [ ! -s "papers/$name.txt" ]; then
    curl -fSL --retry 3 --max-time 90 -o "papers/$name.pdf" "$url"
    pdftotext "papers/$name.pdf" "papers/$name.txt"
  fi
}
fetch attention https://arxiv.org/pdf/1706.03762
fetch ligo https://arxiv.org/pdf/1602.03837
python3 "$SCRIPTS/extract_structure.py" papers/attention.txt > reproduced/attention-skeleton.json
python3 "$SCRIPTS/extract_structure.py" papers/ligo.txt > reproduced/ligo-skeleton.json
python3 "$SCRIPTS/verify_anchors.py" result.json papers/attention.txt > reproduced/attention-verify.json
python3 "$SCRIPTS/verify_anchors.py" ligo-2016/result.json papers/ligo.txt > reproduced/ligo-verify.json
python3 - <<'PY'
import json
for name in ['attention','ligo']:
    sk=json.load(open(f'reproduced/{name}-skeleton.json'))
    r=json.load(open(f'reproduced/{name}-verify.json'))['summary']
    print(name, 'skeleton=',len(sk), 'L1=',r['level_1']['rate'], 'L2=',r['level_2']['rate'])
PY
