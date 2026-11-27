# Parametric CAD Design Skill 1.0

适用于 Agent Skills 目录规范的通用 CAD 需求澄清与参数化交互技能。

## 使用
将整个 `parametric-cad-design` 文件夹放入目标 Agent 支持的技能目录。Codex 项目可按实际版本支持的目录配置安装，例如项目内 `.agents/skills/parametric-cad-design/`。使用 `$parametric-cad-design`（支持显式 skill 调用的宿主）或自然语言要求使用本技能。自研 Agent 可先读取 SKILL.md 的 metadata，再按需加载正文和参考文件。

## 本地原型
直接用浏览器打开 `assets/liberte-preview.html`，无需服务器。操作滑块、数值、关键点拖动、正视/剖面和 A/B 叠加；确认本地候选或导出状态 JSON。它仅用于 Liberté 案例的代理外观，未接 CAD 内核，不证明真实壁厚、曲面质量或干涉。其他产品需实现相应的视图与适配器。浏览器页面导出的状态可以交给 Agent 或预检脚本。候选提交和版本确认是本地操作，不连接任何账户。

## 数值检查
Python 3.8+，仅标准库：

```
python scripts/check_state.py examples/liberte-000.json
python -m unittest discover -s tests -v
```

状态 schema 是参考接口；脚本不做完整 schema 验证或量纲推理，不是 CAD 校验器。对新产品必须根据真实工程语义定义约束。通过只代表声明式数值关系无已检测冲突。测试包含正常案例及异常案例。

## 自研 Agent 集成
阅读 references/state-and-api.md，按宿主能力实现状态事务、视觉渲染、测量、构建与验证接口。建议以确定性程序管理参数、依赖和验证证据，大模型只负责意图、方案、解释与审查。未提供真实 CAD 适配器、Web 后端或跨项目 3D 编辑器；不得宣称生产就绪。

规范参考：https://agentskills.io/specification 和 https://learn.chatgpt.com/docs/build-skills 。
