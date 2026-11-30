# 提交操作手册（过程文档，不属于 Skill 提交包）

## 交付物

- Skill 源目录：`submission/`（19 个 UTF-8 文本文件，含 `SKILL.md`、8 个 references、4 个 scripts、2 个 templates、1 个示例、README/QUICKSTART/GITHUB_URL.txt）。
- 打包：`submission.zip`（Skill 源文件包）；`playground-arm.zip`（CLI 生成并实际提交到 worker 的官方 bundle）；`submission-arm.zip` 为早期手工包，不再使用。
- 提交记录：`submission-record.json`（最新 attempt **127237** 为 80.67 分；上一版 126537 为 77.0 分；旧 attempt 122678 未进入评测）。
- 实测与复现：`demo/`（Attention、LIGO、中文合成样例、契约演练、`reproduce.sh`）。

## 提交前本地检查

```bash
find submission -type f | wc -l       # 19，限制 50
find submission -type l              # 应为空，禁止符号链接
du -sb submission                    # 应小于 2MB
find submission -type f -size +500k  # 应为空
python3 -m py_compile submission/scripts/*.py
bash demo/reproduce.sh               # 需网络与 pdftotext
```

确认 `submission/GITHUB_URL.txt` 第一行为公开仓库链接，并用未登录浏览器打开确认可见。

## GitHub 同步（已完成）

2026-11-29 已通过 GitHub API 同步 42 个文件，最新 commit：`725cc9af6a43071ae11fa2254885ce1c5ad6e88e`。未登录只读检查已确认 `QUICKSTART.md`、`references/extraction-patterns.md`、`scripts/selftest.py`、`demo/benchmark.md`、`demo/workflow.png` 均可公开访问。

建议仓库同时包含 Skill 与实测材料：

```text
SKILL.md / README.md / QUICKSTART.md / GITHUB_URL.txt
references/ scripts/ templates/ examples/
demo/                  # 实测案例、benchmark.md、reproduce.sh、workflow.png
```

```bash
cd <Dsh 仓库目录>
cp -r <本目录>/submission/. .
cp -r <本目录>/demo ./demo
git add -A
git commit -m "paper-structured-notes: contract drill, Chinese headings, verification fixes"
git push
```

## 正式提交（已完成，等待评分）

官方 CLI 安装：

```bash
curl -fsSL https://play.bohrium.com/install.sh | bash
playground --version   # 0.1.58
```

本次先 dry-run，再通过默认打包方式提交（不要直接上传手工 bundle）：

```bash
playground submit --challenge-id product-arena-06-6d8cf72b \
  --outputs submission --skill submission --trace <真实trace> --dry-run
playground submit --challenge-id product-arena-06-6d8cf72b \
  --outputs submission --skill submission --trace <真实trace>
playground status --attempt-id 127237 --bundle
```

最新提交：attempt **127237** 已完成评分：`status=scored`、`outcome=partial`、**80.67 分**，Harbor 完整执行且 `harbor_errors=0`、`trace_factor=1.0`。

上一版 attempt **126537**：**77.0 分**。历史较高提交 attempt **120404**：**84.33 分**。

## 平台 API 尝试（未进入实际评测，勿重复）

2026-11-28 通过平台 API 上传完整 ARM bundle，attempt **122678** 曾显示 `bundleStatus=ready`、`status=submitted`。但后续真实状态为：

- `status=pending_review`、`execStatus=failed`
- `execLog`：评测 worker **未收到提交包**，本次没有评分，请重新提交
- 因此：**平台 bundle ready 不等于 Harbor worker 收到包**；该通道未完成有效评测，不要重复上传
- 真实记录：`submission-record.json`

`submission-arm.zip` 的内容仍完整（`skills/`、manifest、execution、characterization、trace），可保留作为提交材料，但正式提交应使用下方 playground-cli。

## 误提交回滚

若误建空 attempt，可删除：

```bash
curl -X DELETE -H "Authorization: Bearer $PLAYGROUND_TOKEN" \
  https://play.bohrium.com/api/attempts/<attempt_id>
```
