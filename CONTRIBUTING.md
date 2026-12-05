# 贡献指南

感谢你愿意为 WorkOut 出一份力！🎉

## 开始之前

- 提 Bug / 提需求：请先搜索 [Issues](https://github.com/383486041/workOut/issues)，避免重复。
- 大改动（重构、新特性）：先开一个 Issue 讨论方向，再动手写代码。

## 开发环境

```bash
git clone https://github.com/383486041/workOut.git
cd workOut
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements-dev.txt
python main.py
```

要求：Windows 10/11 + Python 3.9+（开发建议 3.11+）。

## 测试

```bash
pytest                      # 全部用例（含压测，约 2~3 分钟）
pytest -m "not slow"        # 跳过压测
pytest tests/test_ui_smoke.py -q
pytest tests/test_stress.py -s   # 压测 + 基准输出
ruff check .
```

新增功能请配套测试：

| 目录 | 内容 |
| --- | --- |
| `tests/test_*.py` | 纯逻辑单测（协议、边缘、配置、调度、传输、文件、会话、发现） |
| `tests/test_platform.py` | 真实 Win32 能力（SendInput / 钩子 / OLE 拖放 / 剪贴板） |
| `tests/test_ui_smoke.py` | 界面冒烟（所有窗口与页面都能创建、刷新、绘制） |
| `tests/test_stress.py` | 压测与基准 |

## 代码风格

- 遵循 `ruff` 默认规则（见 `pyproject.toml`），行宽 120；
- **注释写「为什么」，不写「是什么」**；
- 平台相关代码请通过抽象层隔离（参考 `InputBackend` / `Clipboard`），保证可测试；
- 绘制代码请加 `@safe_paint`，避免异常导致进程 abort。

## 提交规范

使用 [Conventional Commits](https://www.conventionalcommits.org/)：

```
feat(link): 支持多设备网格布局
fix(popup): 修复高分屏下卡片居中偏移
docs(readme): 补充跨屏排错说明
perf(files): 提升分片发送吞吐
test(session): 补充拖拽识别用例
```

## 提交 PR

1. Fork 并创建分支：`git checkout -b feat/your-feature`
2. 提交改动并确保 `pytest` 与 `ruff check .` 通过
3. 推送到你的 Fork，发起 PR，并填写 PR 模板
4. CI 会在 Windows 上跑完整测试套件

## 行为准则

参与本项目即表示你同意遵守 [行为准则](CODE_OF_CONDUCT.md)。
