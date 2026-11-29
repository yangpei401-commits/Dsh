# 提交操作手册（过程文档，不属于 Skill 提交包）

## 交付物

- Skill 源目录：`submission/`（17 个 UTF-8 文本文件，含 `SKILL.md`、8 个 references、2 个 scripts、2 个 templates、1 个示例、README/QUICKSTART/GITHUB_URL.txt）。
- 打包：`submission.zip`（Skill 源文件包）；`submission-arm.zip`（实际成功上传的完整 ARM bundle）。
- 提交记录：`submission-record.json`（attempt 122678，平台已收包但评测 worker 未收到，未评分，需 CLI 重交）。
- 实测与复现：`demo/`（Attention、LIGO、中文合成样例、契约演练、`reproduce.sh`）。

## 提交前本地检查

```bash
find submission -type f | wc -l       # 17，限制 50
find submission -type l              # 应为空，禁止符号链接
du -sb submission                    # 约 106KB，限制 2MB
find submission -type f -size +500k  # 应为空
python3 -m py_compile submission/scripts/*.py
bash demo/reproduce.sh               # 需网络与 pdftotext
```

确认 `submission/GITHUB_URL.txt` 第一行为公开仓库链接，并用未登录浏览器打开确认可见。

## GitHub 同步（需在能访问 GitHub 且有凭据的环境）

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

## 正式提交（推荐通道）

本题历史有效提交（attempt 120404，84.33 分）使用 `@paper2arm/playground-cli 0.1.58`，`playground submit` 将 bundle 直传 Harbor worker。该 CLI 不在公共 npm，来源 `git.dp.tech` 在本沙箱不可达，因此需在已安装该 CLI 的环境执行。

提交前确认挑战仍开放、正式提交窗口以赛事通知为准；提交后在平台检查 attempt 的 `method/detail/harness/score`，避免只生成平台空 attempt。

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
